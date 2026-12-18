//! Renderer for the figure eight. The GPU owns one immutable scene.
use bytemuck::{Pod, Zeroable};
use model::Input;
use simulation::{Simulation, Track};
mod camera;
pub use camera::{DriverCamera, View};
#[cfg(feature = "debug-api")]
mod capture;
#[cfg(feature = "debug-api")]
mod diagnostic;
use wgpu::util::DeviceExt;
mod hud;
mod mesh;

#[repr(C)]
#[derive(Clone, Copy, Pod, Zeroable)]
struct Vertex {
    p: [f32; 3],
    color: [f32; 3],
    layer: u32,
}

#[derive(Default)]
pub struct Stats {
    pub agent_control: bool,
    pub fps: f32,
    pub frame_ms: f32,
    pub input_ms: Option<f32>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
#[must_use]
pub enum FrameResult {
    Presented,
    Skipped,
    Lost,
}

pub struct Renderer {
    last_geometry: (u32, u32),
    pub view: View,
    #[cfg(feature = "debug-api")]
    trail: diagnostic::Trail,
    #[cfg(feature = "debug-api")]
    capture: Option<std::sync::mpsc::Sender<Vec<u8>>>,
    surface: wgpu::Surface<'static>,
    config: wgpu::SurfaceConfiguration,
    device: wgpu::Device,
    queue: wgpu::Queue,
    pipeline: wgpu::RenderPipeline,
    uniform: wgpu::Buffer,
    bind: wgpu::BindGroup,
    depth: wgpu::TextureView,
    vertices: wgpu::Buffer,
    split: u32,
    end: u32,
    overlay: wgpu::Buffer,
    hud: mesh::Mesh,
}

type Error = Box<dyn std::error::Error>;
const HUD_BYTES: u64 = 1024 * 1024;
impl Renderer {
    pub async fn new(
        target: impl Into<wgpu::SurfaceTarget<'static>>,
        width: u32,
        height: u32,
        track: &Track,
    ) -> Result<Self, Error> {
        let instance = wgpu::Instance::default();
        let surface = instance.create_surface(target)?;
        let adapter = instance
            .request_adapter(&wgpu::RequestAdapterOptions {
                compatible_surface: Some(&surface),
                ..Default::default()
            })
            .await?;
        let info = adapter.get_info();
        eprintln!(
            "Japan Horizon | {:?} / {} | {}x{}",
            info.backend, info.name, width, height
        );
        let (device, queue) = adapter
            .request_device(&wgpu::DeviceDescriptor::default())
            .await?;
        let mut config = surface
            .get_default_config(&adapter, width.max(1), height.max(1))
            .ok_or("Unsupported display")?;
        config.present_mode = wgpu::PresentMode::Fifo;
        #[cfg(feature = "debug-api")]
        if surface
            .get_capabilities(&adapter)
            .usages
            .contains(wgpu::TextureUsages::COPY_SRC)
        {
            config.usage |= wgpu::TextureUsages::COPY_SRC;
        }
        surface.configure(&device, &config);
        let shader = device.create_shader_module(wgpu::include_wgsl!("scene.wgsl"));
        let pipeline = device.create_render_pipeline(&wgpu::RenderPipelineDescriptor {
            label: Some("Horizon"),
            layout: None,
            vertex: wgpu::VertexState {
                module: &shader,
                entry_point: Some("vs"),
                compilation_options: Default::default(),
                buffers: &[Some(wgpu::VertexBufferLayout {
                    array_stride: size_of::<Vertex>() as u64,
                    step_mode: wgpu::VertexStepMode::Vertex,
                    attributes: &wgpu::vertex_attr_array![0=>Float32x3,1=>Float32x3,2=>Uint32],
                })],
            },
            primitive: Default::default(),
            depth_stencil: Some(wgpu::DepthStencilState {
                format: wgpu::TextureFormat::Depth24Plus,
                depth_write_enabled: Some(true),
                depth_compare: Some(wgpu::CompareFunction::LessEqual),
                stencil: Default::default(),
                bias: Default::default(),
            }),
            multisample: Default::default(),
            fragment: Some(wgpu::FragmentState {
                module: &shader,
                entry_point: Some("fs"),
                compilation_options: Default::default(),
                targets: &[Some(config.format.into())],
            }),
            multiview_mask: None,
            cache: None,
        });
        let uniform = device.create_buffer(&wgpu::BufferDescriptor {
            label: Some("Frame"),
            size: 192,
            usage: wgpu::BufferUsages::UNIFORM | wgpu::BufferUsages::COPY_DST,
            mapped_at_creation: false,
        });
        let bind = device.create_bind_group(&wgpu::BindGroupDescriptor {
            label: None,
            layout: &pipeline.get_bind_group_layout(0),
            entries: &[wgpu::BindGroupEntry {
                binding: 0,
                resource: uniform.as_entire_binding(),
            }],
        });
        let (scene, split) = mesh::build(track);
        let vertices = device.create_buffer_init(&wgpu::util::BufferInitDescriptor {
            label: Some("Sky, coupe and highway"),
            contents: bytemuck::cast_slice(&scene.verts),
            usage: wgpu::BufferUsages::VERTEX,
        });
        let overlay = device.create_buffer(&wgpu::BufferDescriptor {
            label: Some("Telemetry"),
            size: HUD_BYTES,
            usage: wgpu::BufferUsages::VERTEX | wgpu::BufferUsages::COPY_DST,
            mapped_at_creation: false,
        });
        let depth = depth_view(&device, &config);
        Ok(Self {
            view: View::default(),
            last_geometry: (0, 0),
            #[cfg(feature = "debug-api")]
            trail: diagnostic::Trail::default(),
            #[cfg(feature = "debug-api")]
            capture: None,
            surface,
            config,
            device,
            queue,
            pipeline,
            uniform,
            bind,
            depth,
            vertices,
            split,
            end: scene.verts.len() as u32,
            overlay,
            hud: mesh::Mesh::default(),
        })
    }

    pub fn resize(&mut self, w: u32, h: u32) {
        if w == 0 || h == 0 {
            return;
        }
        self.config.width = w;
        self.config.height = h;
        self.surface.configure(&self.device, &self.config);
        self.depth = depth_view(&self.device, &self.config);
    }

    /// Draw calls and submitted triangles including the HUD in the last presented frame.
    pub fn geometry_stats(&self) -> (u32, u32) {
        self.last_geometry
    }

    /// Only Lost requires the platform to re-create the surface.
    pub fn draw(&mut self, sim: &Simulation, input: Input, stats: &Stats) -> FrameResult {
        use wgpu::CurrentSurfaceTexture::*;
        let (frame, suboptimal) = match self.surface.get_current_texture() {
            Success(f) => (f, false),
            Suboptimal(f) => (f, true),
            Timeout | Occluded => return FrameResult::Skipped,
            Lost => return FrameResult::Lost,
            Outdated => {
                self.surface.configure(&self.device, &self.config);
                return FrameResult::Skipped;
            }
            Validation => panic!("Invalid surface state"),
        };
        let view = frame.texture.create_view(&Default::default());
        let (w, h) = (self.config.width as f32, self.config.height as f32);
        let (vp, car, eye) = self.view.matrices(sim, w / h);
        let road = sim.track.sample(sim.car.distance);
        let data = [
            vp.x_axis.to_array(),
            vp.y_axis.to_array(),
            vp.z_axis.to_array(),
            vp.w_axis.to_array(),
            car.x_axis.to_array(),
            car.y_axis.to_array(),
            car.z_axis.to_array(),
            car.w_axis.to_array(),
            [
                w,
                h,
                self.config.format.is_srgb() as u8 as f32,
                input.brake.max(input.handbrake),
            ],
            eye.extend(if self.view.camera == 2 { 0. } else { 0.72 })
                .to_array(),
            [
                sim.car.yaw.cos(),
                sim.car.yaw.sin(),
                sim.car.steering,
                sim.car.distance / 0.31,
            ],
            [
                road.yaw.sin() * road.pitch.tan(),
                -road.yaw.cos() * road.pitch.tan(),
                0.,
                0.,
            ],
        ];
        self.queue
            .write_buffer(&self.uniform, 0, bytemuck::cast_slice(&data));
        hud::draw(&mut self.hud, w, h, sim, input, stats, self.view.overlay);
        #[cfg(feature = "debug-api")]
        {
            self.trail.sample(sim.ticks, car.w_axis.truncate());
            if self.view.overlay {
                self.trail.draw(&mut self.hud, sim, vp, car, w, h);
            }
        }
        if stats.agent_control {
            hud::agent_banner(&mut self.hud, w, h);
        }
        let bytes = bytemuck::cast_slice(&self.hud.verts);
        assert!(bytes.len() as u64 <= HUD_BYTES);
        self.queue.write_buffer(&self.overlay, 0, bytes);
        // A hood camera can see the bonnet. Hide the exterior when looking into the cab.
        let show_car =
            self.view.camera != 5 && (self.view.camera != 1 || self.view.look[0].abs() < 1.1);
        let hud_vertices = self.hud.verts.len() as u32;
        let mut enc = self.device.create_command_encoder(&Default::default());
        {
            let mut pass = enc.begin_render_pass(&wgpu::RenderPassDescriptor {
                color_attachments: &[Some(wgpu::RenderPassColorAttachment {
                    view: &view,
                    resolve_target: None,
                    depth_slice: None,
                    ops: wgpu::Operations {
                        load: wgpu::LoadOp::Clear(wgpu::Color::BLACK),
                        store: wgpu::StoreOp::Store,
                    },
                })],
                depth_stencil_attachment: Some(wgpu::RenderPassDepthStencilAttachment {
                    view: &self.depth,
                    depth_ops: Some(wgpu::Operations {
                        load: wgpu::LoadOp::Clear(1.),
                        store: wgpu::StoreOp::Discard,
                    }),
                    stencil_ops: None,
                }),
                ..Default::default()
            });
            pass.set_pipeline(&self.pipeline);
            pass.set_bind_group(0, &self.bind, &[]);
            pass.set_vertex_buffer(0, self.vertices.slice(..));
            pass.draw(0..self.split, 0..1);
            if show_car {
                pass.draw(self.split..self.end, 0..1);
            }
            pass.set_vertex_buffer(0, self.overlay.slice(..));
            pass.draw(0..hud_vertices, 0..1);
        }
        #[cfg(feature = "debug-api")]
        let staging = self.copy_frame(&mut enc, &frame.texture);
        self.queue.submit([enc.finish()]);
        self.queue.present(frame);
        let scene_vertices = if show_car { self.end } else { self.split };
        self.last_geometry = (2 + u32::from(show_car), (scene_vertices + hud_vertices) / 3);
        #[cfg(feature = "debug-api")]
        if let Some(tx) = self.capture.take() {
            let _ = tx.send(staging.and_then(|b| self.read_png(b)).unwrap_or_default());
        }
        if suboptimal {
            self.surface.configure(&self.device, &self.config);
        }
        FrameResult::Presented
    }
}
fn depth_view(d: &wgpu::Device, c: &wgpu::SurfaceConfiguration) -> wgpu::TextureView {
    d.create_texture(&wgpu::TextureDescriptor {
        label: Some("Depth"),
        size: wgpu::Extent3d {
            width: c.width,
            height: c.height,
            depth_or_array_layers: 1,
        },
        mip_level_count: 1,
        sample_count: 1,
        dimension: wgpu::TextureDimension::D2,
        format: wgpu::TextureFormat::Depth24Plus,
        usage: wgpu::TextureUsages::RENDER_ATTACHMENT,
        view_formats: &[],
    })
    .create_view(&Default::default())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn world_and_car_have_separate_draw_ranges() {
        let (scene, split) = mesh::build(&Track::default());
        let (fixed, repeated) = scene.verts.split_at(split as usize);
        assert!(!fixed.is_empty() && !repeated.is_empty());
        assert_eq!(fixed.len() % 3, 0);
        assert_eq!(repeated.len() % 3, 0);
        assert!(fixed.iter().all(|v| !matches!(v.layer, 2 | 3 | 6 | 7)));
        assert!(repeated.iter().all(|v| matches!(v.layer, 2 | 3 | 6 | 7)));
        assert!(
            scene
                .verts
                .iter()
                .all(|v| v.p.into_iter().all(f32::is_finite))
        );
    }

    #[test]
    fn overlay_fits_its_buffer_across_frames() {
        let mut mesh = mesh::Mesh::default();
        let stats = Stats {
            agent_control: true,
            fps: 888.,
            frame_ms: 88.8,
            input_ms: Some(88.),
        };
        for _ in 0..32 {
            hud::draw(
                &mut mesh,
                1920.,
                1080.,
                &Simulation::default(),
                Input::default(),
                &stats,
                true,
            );
            hud::agent_banner(&mut mesh, 1920., 1080.);
            assert!(!mesh.verts.is_empty());
            assert!(mesh.verts.iter().all(|v| v.layer == 5));
            assert!(size_of_val(mesh.verts.as_slice()) as u64 <= HUD_BYTES);
        }
    }
}
