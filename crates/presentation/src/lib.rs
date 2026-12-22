//! The GPU owns one immutable scene. The optional desktop preview can replace it between frames.
use bytemuck::{Pod, Zeroable};
use glam::{Mat4, Vec3};
use model::Input;
use simulation::{Car, Simulation, Track};
mod camera;
pub use camera::{DriverCamera, View};
#[cfg(feature = "debug-api")]
mod capture;
#[cfg(feature = "debug-api")]
mod diagnostic;
mod hud;
pub use hud::atlas::{MapHit, map_hit};
mod mesh;
mod pause;
pub use pause::{Graphics, PauseView, pause_hit};
#[cfg(all(feature = "art-dev", not(target_os = "android")))]
mod reload;
mod scene;
mod skid;
mod street;
mod studio;
pub use studio::StudioMap;
mod visibility;

// The low bits identify a texture array layer. Decals use edge clamping instead of tiling.
const CLAMP: u32 = 1 << 31;

fn baked() -> jh_art::Pack {
    jh_art::unpack(include_bytes!(concat!(env!("OUT_DIR"), "/starter.jha")))
        .expect("validated art pack")
}

#[repr(C)]
#[derive(Clone, Copy, Pod, Zeroable)]
struct Vertex {
    p: [f32; 3],
    color: [f32; 3],
    layer: u32,
    uv: [f32; 2],
    material: u32,
}

// Matches Frame in scene.wgsl. Every field starts on a vec4 boundary.
#[repr(C)]
#[derive(Clone, Copy, Pod, Zeroable)]
struct Frame {
    vp: [f32; 16],
    car: [f32; 16],
    screen: [f32; 4],
    eye: [f32; 4],
    deck: [f32; 16],
    wheels: [[f32; 16]; 4],
}

// Contact plane in car coordinates. Tires stay on the road while the sprung
// body pitches and rolls independently about its center of mass.
fn contact_plane(sim: &Simulation) -> Mat4 {
    let c = &sim.car;
    let road = sim.ground();
    Mat4::from_translation(Vec3::new(c.x, c.y, c.z))
        * Mat4::from_rotation_y(-road.yaw)
        * Mat4::from_rotation_x(road.pitch)
        * Mat4::from_rotation_y(road.yaw - c.yaw)
}

fn wheel_pose(car: &Car, deck: Mat4, i: usize) -> Mat4 {
    let [right, forward] = car.hub_offset(i);
    // Scale the circular section of the hub-local mesh, preserving tire width.
    let radius = car.radius_m();
    let scale = radius / Car::WHEEL_RADIUS;
    // Positive rotation drives the contact patch toward +Z as the car goes -Z.
    deck * Mat4::from_translation(Vec3::new(right, radius, -forward))
        * Mat4::from_rotation_y(-car.wheel_steer(i))
        * Mat4::from_rotation_x(-car.wheels[i].angle_rad)
        * Mat4::from_scale(Vec3::new(1., scale, scale))
}

#[derive(Default)]
pub struct Stats {
    pub menu: Option<PauseView>,
    pub stick_response: model::StickResponse,
    pub agent_control: bool,
    pub lower_panel: bool,
    pub fps: f32,
    pub frame_ms: f32,
    /// Measured fixed steps per wall-clock second.
    pub physics_hz: f32,
    /// Mean elapsed time in milliseconds per fixed step, if any ran.
    pub step_ms: Option<f32>,
    pub input_ms: Option<f32>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
#[must_use]
pub enum FrameResult {
    Presented,
    Skipped,
    Lost,
}

struct Pipelines {
    scene: wgpu::RenderPipeline,
    skid: wgpu::RenderPipeline,
}

pub struct Renderer {
    last_geometry: (u32, u32),
    pub view: View,
    chase: camera::Chase,
    #[cfg(feature = "debug-api")]
    trail: diagnostic::Trail,
    #[cfg(feature = "debug-api")]
    capture: Option<std::sync::mpsc::Sender<Vec<u8>>>,
    surface: wgpu::Surface<'static>,
    config: wgpu::SurfaceConfiguration,
    device: wgpu::Device,
    queue: wgpu::Queue,
    pipeline: Pipelines,
    msaa_pipeline: Option<Pipelines>,
    graphics: Graphics,
    af_supported: bool,
    uniform: wgpu::Buffer,
    scene: scene::Scene,
    city: Option<mesh::City>,
    materials: scene::Materials,
    #[cfg(all(feature = "art-dev", not(target_os = "android")))]
    preview: Option<reload::Watcher>,
    targets: Targets,
    street: street::Street,
    skids: skid::Skids,
    overlay: wgpu::Buffer,
    hud: mesh::Mesh,
}

type Error = Box<dyn std::error::Error>;
const HUD_BYTES: u64 = 150_000 * size_of::<Vertex>() as u64;
const STREAM_BYTES: u64 = HUD_BYTES + (skid::MAX_VERTICES * size_of::<Vertex>()) as u64;
// Reversed depth needs floating-point precision near zero. Depth24Plus can
// resolve to an integer format on mobile, losing that precision at distance.
const DEPTH_FORMAT: wgpu::TextureFormat = wgpu::TextureFormat::Depth32Float;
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
        let layout = scene::Materials::layout(&device);
        let pipeline_layout = device.create_pipeline_layout(&wgpu::PipelineLayoutDescriptor {
            label: Some("Shared world and HUD layout"),
            bind_group_layouts: &[Some(&layout)],
            ..Default::default()
        });
        let make_pipeline = |count, skid: bool| {
            device.create_render_pipeline(&wgpu::RenderPipelineDescriptor {
                label: Some(if skid { "Tire marks" } else { "Horizon" }),
                layout: Some(&pipeline_layout),
                vertex: wgpu::VertexState {
                    module: &shader,
                    entry_point: Some("vs"),
                    compilation_options: Default::default(),
                    buffers: &[Some(wgpu::VertexBufferLayout {
                        array_stride: size_of::<Vertex>() as u64,
                        step_mode: wgpu::VertexStepMode::Vertex,
                        attributes: &wgpu::vertex_attr_array![
                            0=>Float32x3, 1=>Float32x3, 2=>Uint32, 3=>Float32x2, 4=>Uint32
                        ],
                    })],
                },
                primitive: Default::default(),
                depth_stencil: Some(wgpu::DepthStencilState {
                    format: DEPTH_FORMAT,
                    depth_write_enabled: Some(!skid),
                    depth_compare: Some(wgpu::CompareFunction::GreaterEqual),
                    stencil: Default::default(),
                    bias: Default::default(),
                }),
                multisample: wgpu::MultisampleState {
                    count,
                    ..Default::default()
                },
                fragment: Some(wgpu::FragmentState {
                    module: &shader,
                    entry_point: Some(if skid { "fs_skid" } else { "fs" }),
                    compilation_options: Default::default(),
                    targets: &[Some(wgpu::ColorTargetState {
                        format: config.format,
                        blend: skid.then_some(wgpu::BlendState::ALPHA_BLENDING),
                        write_mask: wgpu::ColorWrites::ALL,
                    })],
                }),
                multiview_mask: None,
                cache: None,
            })
        };
        let pipelines = |count| Pipelines {
            scene: make_pipeline(count, false),
            skid: make_pipeline(count, true),
        };
        let pipeline = pipelines(1);
        let msaa_pipeline = if supports_msaa(
            adapter.get_texture_format_features(config.format).flags,
            adapter.get_texture_format_features(DEPTH_FORMAT).flags,
        ) {
            try_msaa(&device, || pipelines(4))
        } else {
            None
        };
        let af_supported = adapter
            .get_downlevel_capabilities()
            .flags
            .contains(wgpu::DownlevelFlags::ANISOTROPIC_FILTERING);
        let uniform = device.create_buffer(&wgpu::BufferDescriptor {
            label: Some("Frame"),
            size: size_of::<Frame>() as u64,
            usage: wgpu::BufferUsages::UNIFORM | wgpu::BufferUsages::COPY_DST,
            mapped_at_creation: false,
        });
        let art = baked();
        let materials =
            scene::Materials::new(&art, &device, &queue, &layout, &uniform, af_supported);
        let scene = scene::Prepared::new(track, &art).upload(&device);
        let overlay = device.create_buffer(&wgpu::BufferDescriptor {
            label: Some("Dynamic geometry"),
            size: STREAM_BYTES,
            usage: wgpu::BufferUsages::VERTEX | wgpu::BufferUsages::COPY_DST,
            mapped_at_creation: false,
        });
        let targets = Targets::new(&device, &config, 1);
        Ok(Self {
            view: View::default(),
            chase: camera::Chase::default(),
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
            msaa_pipeline,
            af_supported,
            graphics: Graphics::default(),
            uniform,
            scene,
            city: mesh::City::new(track),
            materials,
            #[cfg(all(feature = "art-dev", not(target_os = "android")))]
            preview: reload::Watcher::start(track, art)?,
            targets,
            street: street::Street::default(),
            skids: skid::Skids::default(),
            overlay,
            hud: mesh::Mesh {
                verts: Vec::with_capacity(STREAM_BYTES as usize / size_of::<Vertex>()),
                ..Default::default()
            },
        })
    }

    /// Replace a world between frames. Driving and display preferences are independent.
    pub fn set_track(&mut self, track: &Track) {
        let art = baked();
        self.city = mesh::City::new(track);
        self.scene = scene::Prepared::new(track, &art).upload(&self.device);
        #[cfg(all(feature = "art-dev", not(target_os = "android")))]
        {
            self.preview = None;
            scene::Materials::write(&self.materials.texture, &self.queue, &art.mips);
            self.preview = reload::Watcher::start(track, art).unwrap_or_else(|err| {
                eprintln!("Japan Horizon | Artwork preview unavailable | {err}");
                None
            });
        }
        self.last_geometry = (0, 0);
        self.chase = camera::Chase::default();
        self.skids = skid::Skids::default();
        self.street = street::Street::default();
        #[cfg(feature = "debug-api")]
        {
            self.trail = diagnostic::Trail::default();
        }
    }

    /// Bind the presentation archive that was opened with this exact map.
    pub fn attach_buildings(&mut self, archive: std::sync::Arc<StudioMap>) {
        if let Some(city) = &mut self.city {
            city.attach(archive);
        }
    }

    pub fn resize(&mut self, w: u32, h: u32) {
        if w == 0 || h == 0 || (w, h) == (self.config.width, self.config.height) {
            return;
        }
        self.config.width = w;
        self.config.height = h;
        self.surface.configure(&self.device, &self.config);
        self.reset_targets();
    }

    pub fn msaa_supported(&self) -> bool {
        self.msaa_pipeline.is_some()
    }

    pub fn af_supported(&self) -> bool {
        self.af_supported
    }

    /// Apply a menu change between frames. Anisotropy only selects a cached binding.
    #[must_use]
    pub fn set_graphics(&mut self, requested: Graphics) -> Graphics {
        let next = supported_graphics(requested, self.msaa_supported(), self.af_supported);
        let change_samples = self.graphics.msaa != next.msaa;
        self.graphics = next;
        if change_samples {
            self.reset_targets();
        }
        self.graphics
    }

    fn reset_targets(&mut self) {
        if self.graphics.msaa == 4 {
            if let Some(targets) =
                try_msaa(&self.device, || Targets::new(&self.device, &self.config, 4))
            {
                self.targets = targets;
                return;
            }
            // A resize can exhaust memory even if the format supports MSAA.
            // Remember the failure until a new surface is created.
            self.msaa_pipeline = None;
            self.graphics.msaa = 1;
            // Switching on failed. Keep the existing 1x depth buffer. Only
            // a resize of a previously active 4x target needs a new one.
            if self.targets.color.is_none() {
                return;
            }
        }
        self.targets = Targets::new(&self.device, &self.config, 1);
    }

    /// Draw calls and submitted triangles including the HUD in the last presented frame.
    pub fn geometry_stats(&self) -> (u32, u32) {
        self.last_geometry
    }

    /// Only Lost requires the platform to re-create the surface.
    pub fn draw(&mut self, sim: &Simulation, input: Input, stats: &Stats) -> FrameResult {
        use wgpu::CurrentSurfaceTexture::*;
        #[cfg(all(feature = "art-dev", not(target_os = "android")))]
        if let Some(ready) = self.preview.as_ref().and_then(reload::Watcher::next) {
            if let Some(geometry) = ready.geometry {
                self.scene = geometry.upload(&self.device);
            }
            scene::Materials::write(&self.materials.texture, &self.queue, &ready.mips);
            eprintln!("Japan Horizon | Updated artwork");
        }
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
        let chase = self.chase.update(sim, self.view.chase_percent);
        let (vp, car, eye) = self
            .view
            .matrices_for_city(sim, w / h, chase, self.city.as_ref());
        if let Some(city) = &mut self.city {
            city.update(&self.device, eye, vp);
        }
        let deck = contact_plane(sim);
        let data = Frame {
            vp: vp.to_cols_array(),
            car: car.to_cols_array(),
            screen: [
                w,
                h,
                self.config.format.is_srgb() as u8 as f32,
                input.brake.max(input.handbrake),
            ],
            eye: eye
                .extend(match self.view.camera {
                    2 => 0.,
                    4 if self.city.is_some() => 0.17,
                    _ => 0.72,
                })
                .to_array(),
            deck: deck.to_cols_array(),
            wheels: std::array::from_fn(|i| wheel_pose(&sim.car, deck, i).to_cols_array()),
        };
        self.queue
            .write_buffer(&self.uniform, 0, bytemuck::bytes_of(&data));
        hud::draw(&mut self.hud, w, h, sim, input, stats, self.view.overlay);
        #[cfg(feature = "debug-api")]
        {
            self.trail.sample(sim.ticks, car.w_axis.truncate());
            if self.view.overlay && stats.menu.is_none() && !sim.atlas.open {
                self.trail.draw(&mut self.hud, sim, vp, deck, w, h);
            }
        }
        if stats.agent_control {
            hud::agent_banner(&mut self.hud, w, h);
        }
        if !sim.atlas.open {
            self.street.draw(&mut self.hud, sim);
        }
        let hud_vertices = self.hud.verts.len() as u32;
        assert!(size_of_val(self.hud.verts.as_slice()) as u64 <= HUD_BYTES);
        self.skids.draw(&mut self.hud.verts, sim, deck);
        let stream_vertices = self.hud.verts.len() as u32;
        let bytes = bytemuck::cast_slice(&self.hud.verts);
        assert!(bytes.len() as u64 <= STREAM_BYTES);
        self.queue.write_buffer(&self.overlay, 0, bytes);
        // In hood view, hide the car's exterior when looking into the cab.
        let show_car =
            self.view.camera != 5 && (self.view.camera != 1 || self.view.look[0].abs() < 1.1);
        let selected = self.scene.vehicles.range(sim.setup().base);
        let mut calls = 1 + u32::from(show_car);
        let mut submitted = if show_car { selected.len() as u32 } else { 0 };
        let mut enc = self.device.create_command_encoder(&Default::default());
        {
            let mut pass = enc.begin_render_pass(&wgpu::RenderPassDescriptor {
                color_attachments: &[Some(wgpu::RenderPassColorAttachment {
                    view: self.targets.color.as_ref().unwrap_or(&view),
                    resolve_target: self.targets.color.as_ref().map(|_| &view),
                    depth_slice: None,
                    ops: wgpu::Operations {
                        load: wgpu::LoadOp::Clear(wgpu::Color::BLACK),
                        store: if self.targets.color.is_some() {
                            wgpu::StoreOp::Discard
                        } else {
                            wgpu::StoreOp::Store
                        },
                    },
                })],
                depth_stencil_attachment: Some(wgpu::RenderPassDepthStencilAttachment {
                    view: &self.targets.depth,
                    depth_ops: Some(wgpu::Operations {
                        load: wgpu::LoadOp::Clear(0.),
                        store: wgpu::StoreOp::Discard,
                    }),
                    stencil_ops: None,
                }),
                ..Default::default()
            });
            let pipeline = match (&self.msaa_pipeline, &self.targets.color) {
                (Some(multisampled), Some(_)) => multisampled,
                _ => &self.pipeline,
            };
            pass.set_pipeline(&pipeline.scene);
            pass.set_bind_group(0, self.materials.binding(self.graphics.af), &[]);
            pass.set_vertex_buffer(0, self.scene.vertices.slice(..));
            for visible in self.scene.visibility.visible(vp, eye) {
                submitted += visible.len() as u32;
                calls += 1;
                pass.draw(visible, 0..1);
            }
            if show_car {
                pass.draw(selected.clone(), 0..1);
            }
            if let Some(city) = &self.city {
                let (draws, vertices) = city.draw(&mut pass, vp, eye);
                calls += draws;
                submitted += vertices;
            }
            pass.set_vertex_buffer(0, self.overlay.slice(..));
            pass.draw(0..hud_vertices, 0..1);
            if stream_vertices > hud_vertices {
                pass.set_pipeline(&pipeline.skid);
                pass.draw(hud_vertices..stream_vertices, 0..1);
                calls += 1;
            }
        }
        #[cfg(feature = "debug-api")]
        let staging = self.copy_frame(&mut enc, &frame.texture);
        self.queue.submit([enc.finish()]);
        self.queue.present(frame);
        self.last_geometry = (calls, (submitted + stream_vertices) / 3);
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

fn supports_msaa(
    color: wgpu::TextureFormatFeatureFlags,
    depth: wgpu::TextureFormatFeatureFlags,
) -> bool {
    use wgpu::TextureFormatFeatureFlags as F;
    color.contains(F::MULTISAMPLE_X4 | F::MULTISAMPLE_RESOLVE) && depth.contains(F::MULTISAMPLE_X4)
}

fn supported_graphics(requested: Graphics, msaa: bool, af: bool) -> Graphics {
    Graphics {
        msaa: if msaa && requested.msaa == 4 { 4 } else { 1 },
        af: if af && matches!(requested.af, 2 | 4) {
            requested.af
        } else {
            1
        },
    }
}

// Native wgpu resolves these scopes synchronously. Keep the optional resources
// isolated so a driver rejecting 4x cannot invalidate the normal render path.
fn try_msaa<T>(device: &wgpu::Device, create: impl FnOnce() -> T) -> Option<T> {
    let internal = device.push_error_scope(wgpu::ErrorFilter::Internal);
    let oom = device.push_error_scope(wgpu::ErrorFilter::OutOfMemory);
    let validation = device.push_error_scope(wgpu::ErrorFilter::Validation);
    let value = create();
    let invalid = pollster::block_on(validation.pop());
    let exhausted = pollster::block_on(oom.pop());
    let failed = pollster::block_on(internal.pop());
    if let Some(err) = invalid.or(exhausted).or(failed) {
        eprintln!("Japan Horizon | MSAA disabled | {err}");
        None
    } else {
        Some(value)
    }
}

struct Targets {
    depth: wgpu::TextureView,
    // The surface is always single-sampled. Only allocate an extra color
    // attachment when resolving 4x samples into that surface.
    color: Option<wgpu::TextureView>,
}

impl Targets {
    fn new(device: &wgpu::Device, config: &wgpu::SurfaceConfiguration, samples: u32) -> Self {
        let attachment = |label, format| {
            device
                .create_texture(&wgpu::TextureDescriptor {
                    label: Some(label),
                    size: wgpu::Extent3d {
                        width: config.width,
                        height: config.height,
                        depth_or_array_layers: 1,
                    },
                    mip_level_count: 1,
                    sample_count: samples,
                    dimension: wgpu::TextureDimension::D2,
                    format,
                    usage: wgpu::TextureUsages::RENDER_ATTACHMENT
                        | wgpu::TextureUsages::TRANSIENT_ATTACHMENT,
                    view_formats: &[],
                })
                .create_view(&Default::default())
        };
        Self {
            depth: attachment("Depth", DEPTH_FORMAT),
            color: (samples > 1).then(|| attachment("MSAA color", config.format)),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use simulation::Setup;

    #[test]
    fn graphics_require_both_multisampled_formats_and_a_color_resolve() {
        use wgpu::TextureFormatFeatureFlags as F;
        let x4 = F::MULTISAMPLE_X4;
        let resolve = F::MULTISAMPLE_RESOLVE;
        assert!(supports_msaa(x4 | resolve, x4));
        assert!(!supports_msaa(x4, x4));
        assert!(!supports_msaa(resolve, x4));
        assert!(!supports_msaa(x4 | resolve, F::empty()));
        let both = Graphics { msaa: 4, af: 4 };
        assert_eq!(
            supported_graphics(both, true, false),
            Graphics { msaa: 4, af: 1 }
        );
        assert_eq!(
            supported_graphics(both, false, true),
            Graphics { msaa: 1, af: 4 }
        );
        assert_eq!(
            supported_graphics(Graphics { msaa: 3, af: 0 }, true, true),
            Graphics::default()
        );
    }

    #[test]
    fn steering_and_spin_keep_each_tire_on_its_own_hub_and_contact_plane() {
        check_tire_pose(Simulation::default());
        let mut setup = Setup::b600();
        setup.track_m -= 0.02;
        setup.wheelbase_m += 0.02;
        setup.wheel_radius_m -= 0.01;
        setup.toe_deg = 0.3;
        check_tire_pose(Simulation::with_setup(setup).unwrap());
    }

    fn check_tire_pose(mut sim: Simulation) {
        for distance in [0., 64., 176.] {
            sim.teleport(distance, 0.);
            sim.car.yaw += 0.3;
            let deck = contact_plane(&sim);
            let local = deck.inverse();
            for steer in [-0.57, 0., 0.57] {
                sim.car.steering = steer;
                for i in 0..4 {
                    let [right, forward] = sim.car.hub_offset(i);
                    let hub = Vec3::new(right, sim.car.radius_m(), -forward);
                    let pose = local * wheel_pose(&sim.car, deck, i);
                    let bottom = -Vec3::Y * Car::WHEEL_RADIUS;
                    let heading = pose.transform_vector3(-Vec3::Z).normalize();
                    assert!((pose.transform_point3(bottom).y).abs() < 0.0001);
                    let desired = sim.car.wheel_steer(i).sin();
                    assert!((heading.x - desired).abs() < 0.0001);
                    for sign in [-1., 1.] {
                        sim.car.wheels[i].angle_rad = sign * std::f32::consts::FRAC_PI_2;
                        let spun = local * wheel_pose(&sim.car, deck, i);
                        assert!(spun.transform_point3(Vec3::ZERO).distance(hub) < 0.0001);
                        // Forward roll moves the contact patch backward about its hub.
                        let expected = hub - sign * heading * sim.car.radius_m();
                        assert!(spun.transform_point3(bottom).distance(expected) < 0.0001);
                    }
                    sim.car.wheels[i].angle_rad = 0.;
                }
            }
        }
    }

    #[test]
    fn tires_clear_the_wells_at_full_lock_on_level_ground_and_slopes() {
        check_clearance(Simulation::default());
        for base in simulation::Base::PLAYABLE {
            check_clearance(Simulation::with_setup(base.setup()).unwrap());
        }
    }

    fn check_clearance(mut sim: Simulation) {
        let (scene, _, vehicles) = mesh::build(&sim.track);
        let range = vehicles.range(sim.setup().base);
        for distance in [0., 64., 176.] {
            sim.teleport(distance, 0.);
            let deck = contact_plane(&sim);
            let (_, body, _) = View::default().matrices(&sim, 1.);
            for steer in [-0.57, 0., 0.57] {
                sim.car.steering = steer;
                for i in 0..4 {
                    let wheel = body.inverse() * wheel_pose(&sim.car, deck, i);
                    let z = -sim.car.hub_offset(i)[1];
                    let mut found = false;
                    for v in &scene.verts[range.start as usize..range.end as usize] {
                        if v.layer == 7 + i as u32 {
                            let p = wheel.transform_point3(v.p.into());
                            assert!(p.y < 0.69 && p.x.abs() > 0.40 && (p.z - z).abs() < 0.37);
                            found = true;
                        }
                    }
                    assert!(found);
                }
            }
        }
    }

    #[test]
    fn world_and_car_have_separate_draw_ranges() {
        let (scene, split, vehicles) = mesh::build(&Track::default());
        let mut cursor = split;
        for base in simulation::Base::PLAYABLE {
            let range = vehicles.range(base);
            assert_eq!(range.start, cursor);
            assert!(!range.is_empty() && range.len() % 3 == 0);
            cursor = range.end;
        }
        assert_eq!(cursor as usize, scene.verts.len());
        let (fixed, repeated) = scene.verts.split_at(split as usize);
        assert!(!fixed.is_empty() && !repeated.is_empty());
        assert_eq!(fixed.len() % 3, 0);
        assert_eq!(repeated.len() % 3, 0);
        assert!(fixed.iter().all(|v| !matches!(v.layer, 2 | 3 | 6..=10)));
        assert!(repeated.iter().all(|v| matches!(v.layer, 2 | 3 | 6..=10)));
        assert!(
            scene
                .verts
                .iter()
                .all(|v| v.p.into_iter().all(f32::is_finite))
        );
        assert!(scene.verts.iter().any(|v| v.material & !CLAMP != 0));
        for triangle in scene.verts.as_chunks::<3>().0 {
            let material = triangle[0].material;
            assert!(material & !CLAMP < jh_art::LAYERS);
            assert!(
                triangle
                    .iter()
                    .all(|v| { v.material == material && v.uv.into_iter().all(f32::is_finite) })
            );
        }
    }

    #[test]
    fn overlay_fits_its_buffer_across_frames() {
        let mut mesh = mesh::Mesh::default();
        let stats = Stats {
            menu: None,
            stick_response: model::StickResponse::Linear,
            agent_control: true,
            lower_panel: false,
            fps: 888.,
            frame_ms: 88.8,
            physics_hz: 888.,
            step_ms: Some(0.8888),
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
            assert!(mesh.verts.iter().all(|v| v.layer == 5 && v.material == 0));
            assert!(size_of_val(mesh.verts.as_slice()) as u64 <= HUD_BYTES);
        }
    }

    #[test]
    fn dense_urban_frames_fit_the_dynamic_buffer_with_map_and_ownership_badge() {
        let mut street = street::Street::default();
        let mut sim = Simulation::default();
        let mut mesh = mesh::Mesh::default();
        for x in (-980..-321).step_by(36) {
            for z in (-295..185).step_by(36) {
                sim.car.x = x as f32;
                sim.car.z = z as f32;
                sim.car.yaw = (x as f32 + z as f32) * 0.1;
                hud::draw(
                    &mut mesh,
                    1920.,
                    1080.,
                    &sim,
                    Input::default(),
                    &Stats::default(),
                    true,
                );
                hud::agent_banner(&mut mesh, 1920., 1080.);
                street.draw(&mut mesh, &sim);
                // Reserve space for debug paths, wheels and gravel debris.
                assert!(size_of_val(mesh.verts.as_slice()) as u64 + 128 * 1024 <= HUD_BYTES);
            }
        }
    }
}
