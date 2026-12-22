//! Offline vehicle comparison. Uses an offscreen target and the normal scene shader.
//! cargo test --locked -p presentation --features debug-api vehicle_frames -- --ignored
//! Optional filters accept comma-separated names, e.g. JH_VEHICLE=suv JH_VIEW=side,hood.

use super::{Base, Mesh, Vertex};
use crate::{DEPTH_FORMAT, Frame, Targets, View, baked, contact_plane, hud, scene, wheel_pose};
use glam::{Mat4, Vec3};
use simulation::{Pilot, Simulation};
use std::{fs, path::Path};
use wgpu::util::DeviceExt;

const W: u32 = 1280;
const H: u32 = 720;
const ASPECT: f32 = W as f32 / H as f32;
const FORMAT: wgpu::TextureFormat = wgpu::TextureFormat::Rgba8UnormSrgb;
const STUDIO: [&str; 6] = ["front", "rear", "side", "top", "lock", "brake"];
const ROAD: [&str; 6] = ["chase", "hood", "map", "high", "orbit", "bumper"];

fn pipeline(
    device: &wgpu::Device,
    layout: &wgpu::BindGroupLayout,
    count: u32,
) -> wgpu::RenderPipeline {
    let shader = device.create_shader_module(wgpu::include_wgsl!("../scene.wgsl"));
    let layout = device.create_pipeline_layout(&wgpu::PipelineLayoutDescriptor {
        bind_group_layouts: &[Some(layout)],
        ..Default::default()
    });
    device.create_render_pipeline(&wgpu::RenderPipelineDescriptor {
        label: Some("Vehicle review"),
        layout: Some(&layout),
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
            depth_write_enabled: Some(true),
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
            entry_point: Some("fs"),
            compilation_options: Default::default(),
            targets: &[Some(FORMAT.into())],
        }),
        multiview_mask: None,
        cache: None,
    })
}

fn studio(sim: &Simulation, name: &str) -> (Mat4, Vec3, Mesh) {
    let mut marks = Mesh {
        layer: 1,
        ..Default::default()
    };
    let (eye, up, target) = if name == "top" {
        // Reference overlay for the pilot baseline. Mirror the private
        // simulation::collision::bounds for unmodified factory profiles.
        let half = (sim.car.hub_offset(1)[0] + 0.14).max(0.89);
        for s in [-1., 1.] {
            marks.slab(1.75 * s - 0.06, 0., 5., 0.12, 10., 0xf6ecd6);
            marks.slab(half * s - 0.011, 2.5, 2.1, 0.022, 4.2, 0xff4734);
            marks.slab(-half, 2.5, 2.1 * s + 0.011, 2. * half, 0.022, 0xff4734);
        }
        for i in 0..4 {
            let [x, f] = sim.car.hub_offset(i);
            marks.slab(x - 0.10, 2.6, -f + 0.017, 0.20, 0.034, 0x04ecff);
            marks.slab(x - 0.017, 2.6, -f + 0.10, 0.034, 0.20, 0x04ecff);
        }
        (Vec3::Y * 10., Vec3::X, Vec3::ZERO)
    } else {
        let target = Vec3::Y * 0.88;
        let direction = match name {
            "front" | "lock" => Vec3::new(-7., 2.7, -8.),
            "rear" | "brake" => Vec3::new(-7., 2.7, 8.),
            "side" => Vec3::new(-10., 0., 0.),
            _ => unreachable!(),
        };
        (target + direction, Vec3::Y, target)
    };
    marks.layer = 5;
    hud::label(
        &mut marks,
        sim.setup().base.label(),
        [34., 64., 0.],
        6.,
        1.,
        0xffffff,
    );
    let vp = Mat4::orthographic_rh(-3.5, 3.5, -3.5 / ASPECT, 3.5 / ASPECT, 24., 0.1)
        * Mat4::look_at_rh(eye, target, up);
    (vp, eye, marks)
}

fn save(path: &Path, w: u32, h: u32, rgba: &[u8]) {
    let mut encoder = png::Encoder::new(fs::File::create(path).unwrap(), w, h);
    encoder.set_color(png::ColorType::Rgba);
    encoder.set_compression(png::Compression::Fast);
    encoder
        .write_header()
        .unwrap()
        .write_image_data(rgba)
        .unwrap();
}

fn matches_filter(key: &str, value: &str) -> bool {
    std::env::var(key)
        .ok()
        .is_none_or(|s| s.split(',').any(|x| x == value))
}

#[test]
#[ignore = "Writes PNGs and requires a graphics adapter, with no window or game session"]
fn vehicle_frames() {
    let out = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../output/vehicle-frames");
    fs::create_dir_all(&out).unwrap();
    let adapter =
        pollster::block_on(wgpu::Instance::default().request_adapter(&Default::default())).unwrap();
    let info = adapter.get_info();
    let samples = if crate::supports_msaa(
        adapter.get_texture_format_features(FORMAT).flags,
        adapter.get_texture_format_features(DEPTH_FORMAT).flags,
    ) {
        4
    } else {
        1
    };
    eprintln!("{:?} / {} / {samples} samples", info.backend, info.name);
    let (device, queue) = pollster::block_on(adapter.request_device(&Default::default())).unwrap();
    let uniform = device.create_buffer(&wgpu::BufferDescriptor {
        label: Some("Frame"),
        size: size_of::<Frame>() as u64,
        usage: wgpu::BufferUsages::UNIFORM | wgpu::BufferUsages::COPY_DST,
        mapped_at_creation: false,
    });
    let art = baked();
    let layout = scene::Materials::layout(&device);
    let materials = scene::Materials::new(&art, &device, &queue, &layout, &uniform, false);
    let pipeline = pipeline(&device, &layout, samples);
    let mut sim = Simulation::with_pilot(Pilot::HarunaB);
    let scene = scene::Prepared::new(&sim.track, &art).upload(&device);
    let config = wgpu::SurfaceConfiguration {
        width: W,
        height: H,
        format: FORMAT,
        usage: wgpu::TextureUsages::RENDER_ATTACHMENT | wgpu::TextureUsages::COPY_SRC,
        color_space: Default::default(),
        present_mode: Default::default(),
        desired_maximum_frame_latency: 2,
        alpha_mode: Default::default(),
        view_formats: vec![],
    };
    let targets = Targets::new(&device, &config, samples);
    let texture = device.create_texture(&wgpu::TextureDescriptor {
        label: Some("Vehicle preview"),
        size: wgpu::Extent3d {
            width: W,
            height: H,
            depth_or_array_layers: 1,
        },
        mip_level_count: 1,
        sample_count: 1,
        dimension: wgpu::TextureDimension::D2,
        format: FORMAT,
        usage: config.usage,
        view_formats: &[],
    });
    let resolve = texture.create_view(&Default::default());
    let staging = device.create_buffer(&wgpu::BufferDescriptor {
        label: Some("Frame readback"),
        size: u64::from(W * H * 4),
        usage: wgpu::BufferUsages::COPY_DST | wgpu::BufferUsages::MAP_READ,
        mapped_at_creation: false,
    });
    let mut count = 0;
    for (group, views) in [("studio", STUDIO), ("road", ROAD)] {
        let cols = views.len() as u32;
        let rows = Base::PLAYABLE.len() as u32;
        let mut sheet = vec![0u8; (cols * rows * W * H) as usize];
        let mut total = 0;
        for (row, base) in Base::PLAYABLE.into_iter().enumerate() {
            if !matches_filter("JH_VEHICLE", base.id()) {
                continue;
            }
            sim.select_vehicle(base);
            let range = scene.vehicles.range(base);
            for (col, name) in views.into_iter().enumerate() {
                if !matches_filter("JH_VIEW", name) {
                    continue;
                }
                let road = group == "road";
                sim.car.steering = if name == "lock" {
                    -0.57 * sim.setup().steering
                } else {
                    0.
                };
                let (vp, car, eye, deck, marks) = if road {
                    let deck = contact_plane(&sim);
                    let view = View {
                        camera: col as u8,
                        eye: deck.transform_point3(Vec3::new(-2.8, 1.6, -4.8)).to_array(),
                        target: deck.transform_point3(Vec3::Y * 0.76).to_array(),
                        ..Default::default()
                    };
                    let (vp, car, eye) = view.matrices(&sim, ASPECT);
                    (vp, car, eye, deck, Mesh::default())
                } else {
                    let (vp, eye, marks) = studio(&sim, name);
                    (vp, Mat4::IDENTITY, eye, Mat4::IDENTITY, marks)
                };
                let frame = Frame {
                    vp: vp.to_cols_array(),
                    car: car.to_cols_array(),
                    screen: [W as f32, H as f32, 1., f32::from(name == "brake")],
                    eye: eye.extend(if name == "map" { 0. } else { 0.72 }).to_array(),
                    deck: deck.to_cols_array(),
                    wheels: std::array::from_fn(|i| wheel_pose(&sim.car, deck, i).to_cols_array()),
                };
                queue.write_buffer(&uniform, 0, bytemuck::bytes_of(&frame));
                let mut enc = device.create_command_encoder(&Default::default());
                {
                    let mut pass = enc.begin_render_pass(&wgpu::RenderPassDescriptor {
                        color_attachments: &[Some(wgpu::RenderPassColorAttachment {
                            view: targets.color.as_ref().unwrap_or(&resolve),
                            resolve_target: targets.color.as_ref().map(|_| &resolve),
                            depth_slice: None,
                            ops: wgpu::Operations {
                                load: wgpu::LoadOp::Clear(wgpu::Color {
                                    r: 0.14,
                                    g: 0.18,
                                    b: 0.23,
                                    a: 1.,
                                }),
                                store: if samples == 4 {
                                    wgpu::StoreOp::Discard
                                } else {
                                    wgpu::StoreOp::Store
                                },
                            },
                        })],
                        depth_stencil_attachment: Some(wgpu::RenderPassDepthStencilAttachment {
                            view: &targets.depth,
                            depth_ops: Some(wgpu::Operations {
                                load: wgpu::LoadOp::Clear(0.),
                                store: wgpu::StoreOp::Discard,
                            }),
                            stencil_ops: None,
                        }),
                        ..Default::default()
                    });
                    pass.set_pipeline(&pipeline);
                    pass.set_bind_group(0, materials.binding(1), &[]);
                    pass.set_vertex_buffer(0, scene.vertices.slice(..));
                    if road {
                        for span in scene.visibility.visible(vp, eye) {
                            pass.draw(span, 0..1);
                        }
                    }
                    if name != "bumper" {
                        pass.draw(range.clone(), 0..1);
                    }
                    if !marks.verts.is_empty() {
                        let lines = device.create_buffer_init(&wgpu::util::BufferInitDescriptor {
                            label: Some("Reference marks"),
                            contents: bytemuck::cast_slice(&marks.verts),
                            usage: wgpu::BufferUsages::VERTEX,
                        });
                        pass.set_vertex_buffer(0, lines.slice(..));
                        pass.draw(0..marks.verts.len() as u32, 0..1);
                    }
                }
                enc.copy_texture_to_buffer(
                    texture.as_image_copy(),
                    wgpu::TexelCopyBufferInfo {
                        buffer: &staging,
                        layout: wgpu::TexelCopyBufferLayout {
                            offset: 0,
                            bytes_per_row: Some(W * 4),
                            rows_per_image: None,
                        },
                    },
                    texture.size(),
                );
                queue.submit([enc.finish()]);
                staging.map_async(wgpu::MapMode::Read, .., |result| result.unwrap());
                device.poll(wgpu::PollType::wait_indefinitely()).unwrap();
                {
                    let rgba = staging.get_mapped_range(..).unwrap();
                    save(&out.join(format!("{}-{name}.png", base.id())), W, H, &rgba);
                    // Put the five cars on the same sheet at half resolution.
                    for y in 0..H as usize / 2 {
                        let src = y * W as usize * 8;
                        let dst =
                            ((row * H as usize / 2 + y) * cols as usize + col) * W as usize * 2;
                        for x in 0..W as usize / 2 {
                            for c in 0..4 {
                                let k = src + x * 8 + c;
                                let j = k + W as usize * 4;
                                sheet[dst + x * 4 + c] = ((rgba[k] as u16
                                    + rgba[k + 4] as u16
                                    + rgba[j] as u16
                                    + rgba[j + 4] as u16)
                                    / 4)
                                    as u8;
                            }
                        }
                    }
                }
                staging.unmap();
                total += 1;
            }
        }
        if total == rows * cols {
            save(
                &out.join(format!("{group}.png")),
                cols * W / 2,
                rows * H / 2,
                &sheet,
            );
        }
        count += total;
    }
    assert!(count > 0, "No matching views or profiles");
}
