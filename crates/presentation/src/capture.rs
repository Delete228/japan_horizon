//! Explicit debug-only surface readback. No staging buffer or wait in normal frames.
use super::Renderer;
use std::sync::mpsc::{self, Sender};
use wgpu::{Buffer, TextureFormat as F};

impl Renderer {
    pub fn request_screenshot(&mut self, sender: Sender<Vec<u8>>) {
        if let Some(old) = self.capture.replace(sender) {
            let _ = old.send(vec![]);
        }
    }
    pub(super) fn copy_frame(
        &self,
        enc: &mut wgpu::CommandEncoder,
        tex: &wgpu::Texture,
    ) -> Option<Buffer> {
        self.capture.as_ref()?;
        if !tex.usage().contains(wgpu::TextureUsages::COPY_SRC)
            || !matches!(
                tex.format(),
                F::Bgra8Unorm | F::Bgra8UnormSrgb | F::Rgba8Unorm | F::Rgba8UnormSrgb
            )
        {
            return None;
        }
        let pitch = (tex.width() * 4).next_multiple_of(wgpu::COPY_BYTES_PER_ROW_ALIGNMENT);
        let bytes = pitch as u64 * tex.height() as u64;
        if bytes > 64 * 1024 * 1024 {
            return None;
        }
        let buffer = self.device.create_buffer(&wgpu::BufferDescriptor {
            label: Some("Capture"),
            size: bytes,
            usage: wgpu::BufferUsages::COPY_DST | wgpu::BufferUsages::MAP_READ,
            mapped_at_creation: false,
        });
        enc.copy_texture_to_buffer(
            tex.as_image_copy(),
            wgpu::TexelCopyBufferInfo {
                buffer: &buffer,
                layout: wgpu::TexelCopyBufferLayout {
                    offset: 0,
                    bytes_per_row: Some(pitch),
                    rows_per_image: None,
                },
            },
            tex.size(),
        );
        Some(buffer)
    }
    pub(super) fn read_png(&self, buffer: Buffer) -> Option<Vec<u8>> {
        let (tx, rx) = mpsc::channel();
        buffer.map_async(wgpu::MapMode::Read, .., move |status| {
            let _ = tx.send(status);
        });
        self.device
            .poll(wgpu::PollType::Wait {
                submission_index: None,
                timeout: Some(std::time::Duration::from_secs(2)),
            })
            .ok()?;
        rx.try_recv().ok()?.ok()?;
        let (w, h) = (self.config.width, self.config.height);
        let channels = matches!(self.config.format, F::Bgra8Unorm | F::Bgra8UnormSrgb);
        let mapped = buffer.get_mapped_range(..).ok()?;
        let mut rgba = Vec::with_capacity((w * h * 4) as usize);
        for row in mapped.chunks_exact(mapped.len() / h as usize) {
            rgba.extend_from_slice(&row[..w as usize * 4]);
        }
        if channels {
            for pixel in rgba.as_chunks_mut::<4>().0 {
                pixel.swap(0, 2);
            }
        }
        let mut out = Vec::new();
        let mut encoder = png::Encoder::new(&mut out, w, h);
        encoder.set_color(png::ColorType::Rgba);
        encoder.set_compression(png::Compression::Fast);
        encoder.write_header().ok()?.write_image_data(&rgba).ok()?;
        Some(out)
    }
}
