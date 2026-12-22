// SPDX-License-Identifier: GPL-3.0-only
//! Building Studio presentation. Disk reads, inflation and clearance clipping
//! run off the render thread. A previous level stays visible until replaced.
use super::{Mesh, Vertex, clearance};
use crate::studio::{Building, StudioMap};
use glam::{Mat4, Vec2, Vec3, Vec4};
use simulation::BakedMap;
use std::sync::{
    Arc,
    mpsc::{self, Receiver, SyncSender},
};
use wgpu::util::DeviceExt;

const NEAR: f32 = 55.;
const MID: f32 = 140.;
const FAR: f32 = 465.;
const CAP: usize = (128 << 20) / size_of::<Vertex>();
const UPLOAD: usize = (3 << 20) / size_of::<Vertex>();
const PROXIES: usize = (8 << 20) / size_of::<Vertex>();
const OFF: usize = 3;

struct Resident {
    level: usize,
    count: usize,
    buffer: Option<wgpu::Buffer>,
}

struct Slot {
    resident: Option<Resident>,
    loading: bool,
    failed: u8,
    target: usize,
}

type Request = (usize, usize);
type Reply = (Request, Result<Vec<Vertex>, &'static str>);

pub(super) struct Buildings {
    source: Arc<StudioMap>,
    slots: Vec<Slot>,
    requests: SyncSender<Request>,
    results: Receiver<Reply>,
    anchor: Option<Vec2>,
    nearby: Vec<(usize, f32)>,
    visible: Vec<usize>,
    resident: usize,
    scratch: Mesh,
    proxy: Option<wgpu::Buffer>,
}

// Clip-space box test with reversed depth and a conservative height margin.
fn planes(vp: Mat4) -> [(Vec4, Vec4); 6] {
    let [x, y, z, w] = vp.transpose().to_cols_array_2d().map(Vec4::from);
    [w + x, w - x, w + y, w - y, z, w - z].map(|p| (p, p.abs()))
}

fn visible(b: &Building, planes: &[(Vec4, Vec4); 6]) -> bool {
    let [x, y, z] = b.center;
    let half = (b.top - y) * 0.5;
    let center = Vec4::new(x, y + half, z, 1.);
    let extent = Vec4::new(b.radius, half + 12., b.radius, 0.);
    planes
        .iter()
        .all(|(p, a)| p.dot(center) + a.dot(extent) >= -0.001)
}

fn target(
    distance: f32,
    former: usize,
    failed: u8,
    vertices: [usize; 3],
    remaining: usize,
) -> usize {
    // Hysteresis avoids churning uploads when driving along a threshold.
    let first = if distance <= NEAR + if former == 0 { 8. } else { 0. } {
        0
    } else if distance <= MID + if former <= 1 { 12. } else { 0. } {
        1
    } else {
        2
    };
    (first..3)
        .find(|&i| failed & (1 << i) == 0 && vertices[i] <= remaining)
        .unwrap_or(OFF)
}

impl Buildings {
    pub(super) fn start(source: Arc<StudioMap>, map: &BakedMap) -> Option<Self> {
        if source
            .models
            .iter()
            .any(|b| b.first + b.count > map.blocks.len())
        {
            return None;
        }
        let (requests, work) = mpsc::sync_channel::<Request>(48);
        let (send, results) = mpsc::sync_channel::<Reply>(5);
        let input = source.clone();
        std::thread::Builder::new()
            .name("studio".into())
            .spawn(move || {
                for (id, lod) in work {
                    let vertices = input
                        .decode(id, lod)
                        .and_then(|v| clearance::apply(v, &input.models[id].cuts));
                    if send.send(((id, lod), vertices)).is_err() {
                        break;
                    }
                }
            })
            .ok()?;
        Some(Self {
            slots: source
                .models
                .iter()
                .map(|_| Slot {
                    resident: None,
                    loading: false,
                    failed: 0,
                    target: OFF,
                })
                .collect(),
            source,
            requests,
            results,
            anchor: None,
            nearby: Vec::new(),
            visible: Vec::new(),
            resident: 0,
            scratch: Mesh {
                layer: 1,
                ..Mesh::default()
            },
            proxy: None,
        })
    }

    fn evict(&mut self, id: usize) {
        if let Some(old) = self.slots[id].resident.take() {
            self.resident -= old.count;
        }
    }

    fn plan(&mut self, pos: Vec2) {
        if self.anchor.is_some_and(|p| p.distance_squared(pos) < 64.) {
            return;
        }
        self.anchor = Some(pos);
        self.nearby.clear();
        for id in 0..self.slots.len() {
            let model = &self.source.models[id];
            let [x, _, z] = model.center;
            let d = pos.distance(Vec2::new(x, z)) - model.radius;
            if d <= FAR {
                self.nearby.push((id, d));
            } else {
                self.slots[id].target = OFF;
                self.evict(id);
            }
        }
        self.nearby
            .sort_unstable_by(|a, b| a.1.total_cmp(&b.1).then(a.0.cmp(&b.0)));
        let mut free = CAP * 9 / 10;
        for &(id, d) in &self.nearby {
            let slot = &mut self.slots[id];
            let verts = self.source.models[id].vertices;
            slot.target = target(d, slot.target, slot.failed, verts, free);
            if slot.target != OFF {
                free -= verts[slot.target];
            }
        }
    }

    fn receive(&mut self, device: &wgpu::Device) {
        let mut uploaded = 0;
        for _ in 0..64 {
            let Ok(((id, level), result)) = self.results.try_recv() else {
                break;
            };
            self.slots[id].loading = false;
            if self.slots[id].target != level {
                continue;
            }
            let vertices = match result {
                Ok(vertices) if vertices.len() <= CAP => vertices,
                other => {
                    eprintln!(
                        "Japan Horizon | Studio level {level} unavailable: {}",
                        other.err().unwrap_or("too large")
                    );
                    self.slots[id].failed |= 1 << level;
                    self.anchor = None;
                    continue;
                }
            };
            let count = vertices.len();
            if self.resident + count > CAP {
                // Drop distant, superseded geometry first. The compact core
                // supplies the visible fallback until the next upload.
                for j in (0..self.nearby.len()).rev() {
                    let (other, _) = self.nearby[j];
                    let slot = &self.slots[other];
                    if slot
                        .resident
                        .as_ref()
                        .is_some_and(|r| r.level != slot.target)
                    {
                        self.evict(other);
                        if self.resident + count <= CAP {
                            break;
                        }
                    }
                }
            }
            if self.resident + count > CAP {
                self.slots[id].failed |= 1 << level;
                self.anchor = None;
                continue;
            }
            let buffer = (!vertices.is_empty()).then(|| {
                device.create_buffer_init(&wgpu::util::BufferInitDescriptor {
                    label: Some("Studio building"),
                    contents: bytemuck::cast_slice(&vertices),
                    usage: wgpu::BufferUsages::VERTEX,
                })
            });
            self.evict(id);
            self.slots[id].resident = Some(Resident {
                level,
                count,
                buffer,
            });
            self.resident += count;
            uploaded += count;
            if uploaded >= UPLOAD {
                break;
            }
        }
    }

    fn request(&mut self, id: usize) -> bool {
        let slot = &mut self.slots[id];
        if slot.target != OFF
            && !slot.loading
            && slot
                .resident
                .as_ref()
                .is_none_or(|r| r.level != slot.target)
        {
            if self.requests.try_send((id, slot.target)).is_err() {
                return false;
            }
            slot.loading = true;
        }
        true
    }

    pub(super) fn update(&mut self, device: &wgpu::Device, map: &BakedMap, eye: Vec3, vp: Mat4) {
        self.plan(Vec2::new(eye.x, eye.z));
        self.receive(device);
        let planes = planes(vp);
        self.visible.clear();
        self.scratch.verts.clear();
        let mut space = true;
        for i in 0..self.nearby.len() {
            let id = self.nearby[i].0;
            let b = &self.source.models[id];
            if !visible(b, &planes) {
                continue;
            }
            if self.slots[id].resident.is_some() {
                self.visible.push(id);
            } else {
                for block in &map.blocks[b.first..b.first + b.count] {
                    if self.scratch.verts.len() + 36 > PROXIES {
                        break;
                    }
                    let start = self.scratch.verts.len();
                    self.scratch
                        .block([0.; 3], block.half.map(|h| h * 2.), block.color);
                    let (s, c) = block.yaw.sin_cos();
                    for v in &mut self.scratch.verts[start..] {
                        let [x, y, z] = v.p;
                        v.p = (Vec3::new(c * x - s * z, y, s * x + c * z)
                            + Vec3::from(block.center))
                        .to_array();
                    }
                }
            }
            if space {
                space = self.request(id)
            }
        }
        // Prefetch around the car for side views, without queuing distant
        // streets behind the driver ahead of visible facades.
        if space {
            for i in 0..self.nearby.len() {
                let (id, d) = self.nearby[i];
                if d > MID || !self.request(id) {
                    break;
                }
            }
        }
        self.proxy = (!self.scratch.verts.is_empty()).then(|| {
            device.create_buffer_init(&wgpu::util::BufferInitDescriptor {
                label: Some("Loading building silhouettes"),
                contents: bytemuck::cast_slice(&self.scratch.verts),
                usage: wgpu::BufferUsages::VERTEX,
            })
        });
    }

    pub(super) fn draw(&self, pass: &mut wgpu::RenderPass<'_>) -> (u32, u32) {
        let mut draws = 0;
        let mut count = 0;
        let mut draw = |buffer: &wgpu::Buffer, vertices: usize| {
            pass.set_vertex_buffer(0, buffer.slice(..));
            pass.draw(0..vertices as u32, 0..1);
            draws += 1;
            count += vertices as u32;
        };
        if let Some(buffer) = &self.proxy {
            draw(buffer, self.scratch.verts.len());
        }
        for &id in &self.visible {
            if let Some(r) = &self.slots[id].resident
                && let Some(buffer) = &r.buffer
            {
                draw(buffer, r.count);
            }
        }
        (draws, count)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    #[ignore = "requires a private Studio district"]
    fn verify_installed_studio_geometry() {
        let path = std::env::var_os("JH_TEST_MAP").unwrap();
        let (_, source) = StudioMap::open(std::path::Path::new(&path)).unwrap();
        let source = source.unwrap();
        let mut totals = [0_u64; 3];
        for (id, model) in source.models.iter().enumerate() {
            for (level, count) in totals.iter_mut().enumerate() {
                let mesh = source.decode(id, level).unwrap();
                assert_eq!(mesh.len(), model.vertices[level]);
                let result = clearance::apply(mesh, &model.cuts).unwrap();
                assert!(result.len().is_multiple_of(3));
                *count += (result.len() / 3) as u64;
            }
        }
        println!(
            "{} buildings. Near, middle and far triangle counts after cuts {totals:?}",
            source.models.len()
        );
    }
    #[test]
    fn level_transitions_respect_distance_budget_and_failed_payloads() {
        let want = |d, l, bad, n| target(d, l, bad, [900, 300, 30], n);
        assert_eq!(want(5., OFF, 0, 900), 0);
        assert_eq!(want(60., 0, 0, 900), 0);
        assert_eq!(want(65., 0, 0, 900), 1);
        assert_eq!(want(3., 0, 1, 900), 1);
        assert_eq!(want(3., 0, 0, 100), 2);
        assert_eq!(want(200., 1, 0, 900), 2);
        assert_eq!(want(5., 0, 7, 900), OFF);
        assert_eq!(want(5., 0, 0, 20), OFF);
    }
}
