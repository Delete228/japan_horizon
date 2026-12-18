//! CPU preparation and GPU upload are separate so artwork edits never mutate a live draw range.
use super::{Vertex, mesh, visibility::Visibility};
use jh_art::{LAYERS, Pack, SIZE};
use simulation::Track;
use wgpu::util::DeviceExt;

pub(super) struct Prepared {
    vertices: Vec<Vertex>,
    visibility: Visibility,
    vehicles: mesh::Vehicles,
}

pub(super) struct Scene {
    pub vertices: wgpu::Buffer,
    pub visibility: Visibility,
    pub vehicles: mesh::Vehicles,
}

pub(super) struct Materials {
    pub bind: wgpu::BindGroup,
    #[cfg(all(feature = "art-dev", not(target_os = "android")))]
    pub texture: wgpu::Texture,
}

impl Prepared {
    pub fn new(track: &Track, art: &Pack) -> Self {
        let (mesh, split, vehicles) = mesh::build_with_art(track, art);
        Self {
            visibility: Visibility::new(&mesh.verts[..split as usize]),
            vehicles,
            vertices: mesh.verts,
        }
    }

    pub fn upload(self, device: &wgpu::Device) -> Scene {
        let vertices = device.create_buffer_init(&wgpu::util::BufferInitDescriptor {
            label: Some("Sky, vehicles and world"),
            contents: bytemuck::cast_slice(&self.vertices),
            usage: wgpu::BufferUsages::VERTEX,
        });
        Scene {
            vertices,
            visibility: self.visibility,
            vehicles: self.vehicles,
        }
    }
}

impl Materials {
    pub fn new(
        art: &Pack,
        device: &wgpu::Device,
        queue: &wgpu::Queue,
        pipeline: &wgpu::RenderPipeline,
        uniform: &wgpu::Buffer,
    ) -> Self {
        let texture = device.create_texture(&wgpu::TextureDescriptor {
            label: Some("World and vehicle materials"),
            size: wgpu::Extent3d {
                width: SIZE,
                height: SIZE,
                depth_or_array_layers: LAYERS,
            },
            mip_level_count: art.mips.len() as u32,
            sample_count: 1,
            dimension: wgpu::TextureDimension::D2,
            format: wgpu::TextureFormat::Rgba8UnormSrgb,
            usage: wgpu::TextureUsages::TEXTURE_BINDING | wgpu::TextureUsages::COPY_DST,
            view_formats: &[],
        });
        Self::write(&texture, queue, &art.mips);
        let view = texture.create_view(&wgpu::TextureViewDescriptor {
            dimension: Some(wgpu::TextureViewDimension::D2Array),
            ..Default::default()
        });
        let sampler = |mode| {
            device.create_sampler(&wgpu::SamplerDescriptor {
                address_mode_u: mode,
                address_mode_v: mode,
                mag_filter: wgpu::FilterMode::Linear,
                min_filter: wgpu::FilterMode::Linear,
                mipmap_filter: wgpu::MipmapFilterMode::Linear,
                ..Default::default()
            })
        };
        let repeat = sampler(wgpu::AddressMode::Repeat);
        let clamp = sampler(wgpu::AddressMode::ClampToEdge);
        let bind = device.create_bind_group(&wgpu::BindGroupDescriptor {
            label: Some("Frame and materials"),
            layout: &pipeline.get_bind_group_layout(0),
            entries: &[
                wgpu::BindGroupEntry {
                    binding: 0,
                    resource: uniform.as_entire_binding(),
                },
                wgpu::BindGroupEntry {
                    binding: 1,
                    resource: wgpu::BindingResource::TextureView(&view),
                },
                wgpu::BindGroupEntry {
                    binding: 2,
                    resource: wgpu::BindingResource::Sampler(&repeat),
                },
                wgpu::BindGroupEntry {
                    binding: 3,
                    resource: wgpu::BindingResource::Sampler(&clamp),
                },
            ],
        });
        Self {
            bind,
            #[cfg(all(feature = "art-dev", not(target_os = "android")))]
            texture,
        }
    }

    pub fn write(texture: &wgpu::Texture, queue: &wgpu::Queue, mips: &[Vec<u8>]) {
        // Each level is already packed across all layers by the offline compiler.
        for (level, pixels) in mips.iter().enumerate() {
            let side = SIZE >> level;
            queue.write_texture(
                wgpu::TexelCopyTextureInfo {
                    mip_level: level as u32,
                    ..texture.as_image_copy()
                },
                pixels,
                wgpu::TexelCopyBufferLayout {
                    offset: 0,
                    bytes_per_row: Some(side * 4),
                    rows_per_image: Some(side),
                },
                wgpu::Extent3d {
                    width: side,
                    height: side,
                    depth_or_array_layers: LAYERS,
                },
            );
        }
    }
}

#[cfg(test)]
mod tests {
    #[test]
    fn material_shader_validates_without_a_graphics_device() {
        use wgpu::naga::{front::wgsl, valid};
        let shader = wgsl::parse_str(include_str!("scene.wgsl")).unwrap();
        valid::Validator::new(valid::ValidationFlags::all(), valid::Capabilities::empty())
            .validate(&shader)
            .unwrap();
    }
}
