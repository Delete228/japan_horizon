//! Runtime chunks for a local free-roam map. The compact simulation data is
//! always resident. Only the presentation uploads or evicts vertex buffers.
mod transport;

use super::{Mesh, Vertex};
use crate::visibility::Visibility;
use glam::{Mat4, Vec2, Vec3};
use simulation::{BakedMap, Block, Span, Terrain, Track};
use std::{collections::BTreeMap, sync::Arc};
use wgpu::util::DeviceExt;

const CELL: f32 = 96.;
const UPDATE: f32 = 32.;
const DETAIL: f32 = 150.;
const HORIZON: f32 = 530.;
const MAX_CHUNK: usize = (16 << 20) / size_of::<Vertex>();
const MAX_RESIDENT: usize = (128 << 20) / size_of::<Vertex>();

#[derive(Clone, Copy)]
enum Item {
    Ground { index: usize, wet: u8 },
    Link(usize),
    Face(usize),
    Solid(usize),
}

struct Uploaded {
    detailed: bool,
    count: usize,
    buffer: wgpu::Buffer,
    visibility: Visibility,
}

#[derive(Default)]
struct Chunk {
    center: Vec2,
    radius: f32,
    items: Vec<Item>,
    // The fixed mesh has an exact vertex count, so a page always fits as a
    // unit. Zero selects the legacy distance-dependent span builder.
    fixed_vertices: usize,
    fine: bool,
    occluders: Vec<u32>,
    upload: Option<Uploaded>,
}

pub(crate) struct City {
    map: Arc<BakedMap>,
    chunks: Vec<Chunk>,
    scratch: Mesh,
    anchor: Option<Vec2>,
    buildings: Option<super::buildings::Buildings>,
}

impl City {
    pub fn new(track: &Track) -> Option<Self> {
        let map = track.map.as_ref()?;
        let mut chunks = BTreeMap::new();
        // Own each complete shape once. Enlarge the range for long viaducts
        // and large stations so neither end disappears before the other.
        let t = &map.terrain;
        let legacy = map.triangles.is_empty();
        let mut add = |x: f32, z: f32, extent: f32, item| {
            let pos = Vec2::new(x, z);
            let key = (pos / CELL).floor();
            let (vertices, fine) = match item {
                _ if legacy => (0, false),
                Item::Face(i) => (3, transport::fine(map.triangles[i].kind)),
                Item::Solid(_) => (36, false), // JHMAP003 only permits support boxes.
                Item::Ground { index, wet } => {
                    let (row, col) = (index / t.cols, index % t.cols);
                    let sides = [row == 0, row + 2 == t.rows, col == 0, col + 2 == t.cols];
                    let top = (2 - wet.count_ones() as usize) * 3;
                    let vertices = top + sides.into_iter().filter(|b| *b).count() * 6;
                    if vertices == 0 {
                        return;
                    }
                    (vertices, false)
                }
                Item::Link(_) => unreachable!("legacy span in solved mesh"),
            };
            let pages = chunks
                .entry((fine, key.as_ivec2().to_array()))
                .or_insert_with(Vec::<Chunk>::new);
            if pages
                .last()
                .is_none_or(|page| page.fixed_vertices + vertices > MAX_CHUNK)
            {
                pages.push(Chunk {
                    center: (key + Vec2::splat(0.5)) * CELL,
                    fine,
                    ..Chunk::default()
                });
            }
            let chunk = pages.last_mut().unwrap();
            chunk.radius = chunk.radius.max(chunk.center.distance(pos) + extent);
            chunk.fixed_vertices += vertices;
            if let Item::Face(i) = item
                && transport::occluder(map.triangles[i].kind)
            {
                chunk.occluders.push(i as u32);
            }
            chunk.items.push(item);
        };
        let water = (!legacy).then(|| transport::water_mask(t, &map.triangles));
        for j in 0..t.rows - 1 {
            for i in 0..t.cols - 1 {
                let index = j * t.cols + i;
                let wet = water.as_ref().map_or(0, |mask| mask[index]);
                add(
                    t.x + (i as f32 + 0.5) * t.step,
                    t.z + (j as f32 + 0.5) * t.step,
                    t.step,
                    Item::Ground { index, wet },
                );
            }
        }
        if legacy {
            for (i, s) in map.spans.iter().enumerate() {
                let a = Vec3::from(s.a);
                let b = Vec3::from(s.b);
                let mid = (a + b) * 0.5;
                add(
                    mid.x,
                    mid.z,
                    (a.x - b.x).hypot(a.z - b.z) * 0.5 + s.half_width,
                    Item::Link(i),
                );
            }
        } else {
            // Spans in a solved map are only for the minimap and lower display.
            for (i, face) in map.triangles.iter().enumerate() {
                let (center, extent) = transport::bounds(face);
                add(center.x, center.y, extent, Item::Face(i));
            }
        }
        for (i, b) in map.blocks.iter().enumerate() {
            add(
                b.center[0],
                b.center[2],
                b.half[0].hypot(b.half[2]),
                Item::Solid(i),
            );
        }
        Some(Self {
            map: Arc::clone(map),
            chunks: chunks.into_values().flatten().collect(),
            scratch: Mesh {
                layer: 1,
                ..Mesh::default()
            },
            anchor: None,
            buildings: None,
        })
    }

    pub fn attach(&mut self, archive: Arc<crate::StudioMap>) {
        if let Some(buildings) = super::buildings::Buildings::start(archive, &self.map) {
            for chunk in &mut self.chunks {
                chunk.items.retain(
                    |item| !matches!(item, Item::Solid(i) if self.map.blocks[*i].kind == 0),
                );
                chunk.upload = None;
            }
            self.anchor = None;
            self.buildings = Some(buildings);
        }
    }

    pub fn update(&mut self, device: &wgpu::Device, eye: Vec3, vp: Mat4) {
        if let Some(buildings) = &mut self.buildings {
            buildings.update(device, &self.map, eye, vp);
        }
        let pos = (Vec2::new(eye.x, eye.z) / UPDATE).round() * UPDATE;
        if self.anchor == Some(pos) {
            return;
        }
        self.anchor = Some(pos);
        let distance = |c: &Chunk| c.center.distance(pos) - c.radius;
        // Reserve the nearest complete surface and structural bodies first.
        // Decorative line work can only use the remaining vertex budget.
        self.chunks.sort_unstable_by(|a, b| {
            a.fine
                .cmp(&b.fine)
                .then_with(|| distance(a).total_cmp(&distance(b)))
        });
        for chunk in &mut self.chunks {
            let d = distance(chunk);
            if !chunk.in_range(d)
                || chunk
                    .upload
                    .as_ref()
                    .is_some_and(|u| u.detailed != chunk.detailed(d))
            {
                chunk.upload = None;
            }
        }
        let mut free = MAX_RESIDENT;
        for chunk in &mut self.chunks {
            let d = distance(chunk);
            if !chunk.in_range(d) {
                continue;
            }
            if chunk.fixed_vertices > free {
                chunk.upload = None;
                free = 0;
                continue;
            }
            if let Some(upload) = &chunk.upload {
                if upload.count <= free {
                    free -= upload.count;
                } else {
                    chunk.upload = None;
                }
                continue;
            }
            if chunk.fixed_vertices == 0 && free < 256 {
                continue;
            }
            let near = chunk.detailed(d);
            let mesh = &mut self.scratch;
            chunk.build(mesh, &self.map, near, free.min(MAX_CHUNK));
            if mesh.verts.is_empty() {
                continue;
            }
            let count = mesh.verts.len();
            free -= count;
            chunk.upload = Some(Uploaded {
                detailed: near,
                count,
                visibility: Visibility::new(&mesh.verts),
                buffer: device.create_buffer_init(&wgpu::util::BufferInitDescriptor {
                    label: Some("District chunk"),
                    contents: bytemuck::cast_slice(&mesh.verts),
                    usage: wgpu::BufferUsages::VERTEX,
                }),
            });
        }
    }

    pub fn draw(&self, pass: &mut wgpu::RenderPass<'_>, vp: Mat4, eye: Vec3) -> (u32, u32) {
        let mut draws = 0;
        let mut vertices = 0;
        for upload in self.chunks.iter().filter_map(|c| c.upload.as_ref()) {
            let mut ranges = upload.visibility.visible(vp, eye).peekable();
            if ranges.peek().is_some() {
                pass.set_vertex_buffer(0, upload.buffer.slice(..));
                for range in ranges {
                    draws += 1;
                    vertices += range.end - range.start;
                    pass.draw(range, 0..1);
                }
            }
        }
        if let Some(buildings) = &self.buildings {
            let (d, v) = buildings.draw(pass);
            draws += d;
            vertices += v;
        }
        (draws, vertices)
    }
}

impl Chunk {
    fn in_range(&self, distance: f32) -> bool {
        distance <= if self.fine { DETAIL } else { HORIZON }
    }

    fn detailed(&self, distance: f32) -> bool {
        self.fixed_vertices == 0 && distance <= DETAIL
    }

    fn build(&self, mesh: &mut Mesh, map: &BakedMap, near: bool, limit: usize) {
        mesh.verts.clear();
        if self.fixed_vertices > limit {
            return;
        }
        for &item in &self.items {
            let start = mesh.verts.len();
            match item {
                Item::Ground { index, wet } => ground(mesh, &map.terrain, index, wet),
                Item::Link(i) => link(mesh, &map.terrain, &map.spans[i], near),
                Item::Solid(i) => solid(mesh, &map.blocks[i], near),
                Item::Face(i) => transport::draw(mesh, &map.triangles[i]),
            }
            // Even an extremely dense third-party file cannot cause a
            // single oversized allocation or a partial triangle on upload.
            if mesh.verts.len() > limit {
                mesh.verts.truncate(start);
                break;
            }
        }
        debug_assert!(self.fixed_vertices == 0 || mesh.verts.len() == self.fixed_vertices);
    }
}

fn ground(m: &mut Mesh, t: &Terrain, i: usize, wet: u8) {
    let pt = |k: usize| {
        [
            t.x + (k % t.cols) as f32 * t.step,
            t.heights[k],
            t.z + (k / t.cols) as f32 * t.step,
        ]
    };
    // NE to SW diagonal, identical to Terrain::height.
    // Keep the rim even where the baker supplies the entire river surface.
    let start = m.verts.len();
    if wet & 1 == 0 {
        m.tri(pt(i + 1), pt(i), pt(i + t.cols), 0xb4ac9f);
    }
    if wet & 2 == 0 {
        m.tri(pt(i + 1), pt(i + t.cols), pt(i + t.cols + 1), 0xb4ac9f);
    }
    m.tile(start, jh_art::SIDEWALK, 4.);
    let column = i % t.cols;
    let row = i / t.cols;
    for (end, a, b) in [
        (row == 0, i, i + 1),
        (row + 2 == t.rows, i + t.cols, i + t.cols + 1),
        (column == 0, i, i + t.cols),
        (column + 2 == t.cols, i + 1, i + t.cols + 1),
    ] {
        if end {
            let a = Vec3::from(pt(a));
            let b = Vec3::from(pt(b));
            let up = Vec3::Y * 0.75;
            m.tiled_quad(
                [a, b, b + up, a + up].map(|v| v.to_array()),
                0xf58b47,
                jh_art::CONCRETE,
                2.,
            );
        }
    }
}

fn link(m: &mut Mesh, t: &Terrain, s: &Span, near: bool) {
    let (a, b) = (Vec3::from(s.a), Vec3::from(s.b));
    let side = (b - a).cross(Vec3::Y).normalize_or_zero();
    let r = s.half_width;
    let wide = side * r;
    let (color, material) = match s.kind {
        2 => (0x826d66, jh_art::GRAVEL),
        3 => (0xd2b490, jh_art::GRAVEL),
        4 => (0x63a3b5, jh_art::GLASS),
        _ => (0x585d71, jh_art::ASPHALT),
    };
    // Water strips are fixed-width scans of a shoreline. Sample both
    // banks against the same terrain, including intermediate height changes.
    if s.kind == 4 {
        let divisions = ((a.x - b.x).hypot(a.z - b.z) / 2.).ceil() as usize;
        let at = |i: usize, j: f32| {
            let p = a.lerp(b, i as f32 / divisions as f32) + wide * j;
            [p.x, t.height(p.x, p.z) + 0.12, p.z]
        };
        for i in 0..divisions {
            for j in [-1., 0.] {
                m.tiled_quad(
                    [at(i, j), at(i, j + 1.), at(i + 1, j + 1.), at(i + 1, j)],
                    color,
                    material,
                    5.,
                );
            }
        }
        return;
    }
    // Preserve the physical center profile. Shoulders can climb a local
    // cross slope so the pavement does not disappear under the sidewalk.
    let lift = |p: Vec3| Vec3::new(p.x, p.y.max(t.height(p.x, p.z) + 0.045), p.z);
    let first = m.verts.len();
    for offset in [-wide, wide] {
        m.quad(
            [a, lift(a + offset), lift(b + offset), b].map(|v| v.to_array()),
            color,
        );
    }
    // Rounded ends share the same projected UVs as adjoining strips.
    let along = Vec3::Y.cross(wide);
    for (p, out) in [(a, -along), (b, along)] {
        let k = std::f32::consts::FRAC_1_SQRT_2;
        let corners =
            [-wide, (out - wide) * k, out, (out + wide) * k, wide].map(|v| lift(p + v).to_array());
        for pair in corners.windows(2) {
            m.tri(p.to_array(), pair[0], pair[1], color);
        }
    }
    m.tile(first, material, 4.);
    let high = s.kind == 1
        || (s.kind == 2 && (a.y - t.height(a.x, a.z)).max(b.y - t.height(b.x, b.z)) > 1.5);
    if high {
        let drop = Vec3::Y * if s.kind == 2 { 1.05 } else { 0.73 };
        let from = a - Vec3::Y.cross(side) * 0.2;
        let to = b + Vec3::Y.cross(side) * 0.2;
        let start = m.verts.len();
        m.quad(
            [
                from - wide - drop,
                from + wide - drop,
                to + wide - drop,
                to - wide - drop,
            ]
            .map(|v| v.to_array()),
            0x55556a,
        );
        for offset in [wide, -wide] {
            m.quad(
                [
                    from + offset,
                    to + offset,
                    to + offset - drop,
                    from + offset - drop,
                ]
                .map(|v| v.to_array()),
                0xb0acaa,
            );
        }
        m.tile(start, jh_art::CONCRETE, 3.);
    }
    if !near || s.kind == 3 {
        return;
    }
    let mut stripe = |offset: f32, half: f32, lift: f32, tint| {
        let at = |p: Vec3, distance: f32| {
            let edge = p + wide * distance.signum();
            let y =
                p.y + (t.height(edge.x, edge.z) + 0.045 - p.y).max(0.) * distance.abs() / r + lift;
            [p.x + side.x * distance, y, p.z + side.z * distance]
        };
        m.quad(
            [
                at(a, offset - half),
                at(a, offset + half),
                at(b, offset + half),
                at(b, offset - half),
            ],
            tint,
        );
    };
    if s.kind == 2 {
        for offset in [-0.6, 0.6] {
            stripe(offset, 0.09, 0.06, 0x3b3843);
            stripe(offset, 0.055, 0.07, 0xc2bfc4);
        }
    } else if r >= 2.4 {
        for sign in [-1., 1.] {
            stripe(sign * (r - 0.32), 0.065, 0.016, 0xe2e3d9);
        }
        if r >= 4.1 {
            stripe(0., 0.065, 0.018, 0xe2e3d9);
        }
    }
}

fn solid(m: &mut Mesh, block: &Block, near: bool) {
    let [w, h, d] = block.half;
    let c = Vec3::from(block.center);
    let seed = (c.x.mul_add(13., c.z * 37.).round() as i32).unsigned_abs() as usize;
    if block.kind == 2 {
        let trunk = c - Vec3::Y * h * 0.48;
        m.tiled_block(
            trunk.to_array(),
            [0.24, 1.04 * h, 0.24],
            0x836a56,
            jh_art::BARK,
            1.,
        );
        let foliage = m.verts.len();
        let shape = seed % 3;
        let sides = if near { 7 } else { 4 };
        let top = c + Vec3::Y * h;
        let lower = c - Vec3::Y * h * 0.18;
        let ring = |i: usize, level: f32, k: f32| {
            let angle = (i % sides) as f32 * std::f32::consts::TAU / sides as f32;
            let (a, b) = angle.sin_cos();
            (c + Vec3::new(a * w * k, h * level, b * d * k)).to_array()
        };
        for i in 0..sides {
            let low = |j| ring(j, [0.05, 0.14, 0.25][shape], 0.92);
            let high = |j| ring(j, [0.46, 0.62, 0.78][shape], [0.59, 0.95, 0.72][shape]);
            m.tri(
                low(i),
                low(i + 1),
                lower.to_array(),
                super::shade(block.color),
            );
            m.quad([low(i), low(i + 1), high(i + 1), high(i)], block.color);
            m.tri(high(i), high(i + 1), top.to_array(), 0x93b961);
        }
        m.tile(foliage, jh_art::FOLIAGE, 2.);
        return;
    }
    let (sin, cos) = block.yaw.sin_cos();
    let right = Vec3::new(cos, 0., sin);
    let front = Vec3::new(-sin, 0., cos);
    let x = right * w;
    let z = front * d;
    let y = Vec3::Y * h;
    let top = c + y;
    let face = |v: Vec3| v.to_array();
    m.tiled_quad(
        [top - x - z, top + x - z, top + x + z, top - x + z].map(face),
        0xbcb7b1,
        jh_art::ROOF,
        3.,
    );
    let base = c - y;
    m.quad(
        [base - x - z, base + x - z, base + x + z, base - x + z].map(face),
        0x55525c,
    );
    if near && block.kind == 0 && w.min(d) > 3. && h > 4. && seed % 3 == 1 {
        m.tiled_block(
            (top + Vec3::Y * 0.72).to_array(),
            [2.4, 1.44, 3.6],
            0xaba19a,
            jh_art::METAL,
            2.,
        );
    }
    let residential = h < 5. && !seed.is_multiple_of(3);
    let wall = if block.kind != 0 {
        jh_art::CONCRETE
    } else if residential {
        jh_art::OLD_WALL
    } else {
        jh_art::ELECTRIC_WALL
    };
    let pane = if residential {
        jh_art::OLD_WINDOW
    } else {
        jh_art::ELECTRIC_WINDOW
    };
    for (i, (out, across)) in [(z, x), (x, -z), (-z, -x), (-x, z)].into_iter().enumerate() {
        let at = c + out;
        let normal = out.normalize_or_zero();
        let light = (0.82 + 0.16 * normal.z - 0.08 * normal.x).min(1.);
        let tint = super::color(block.color).map(|v| (255. * v * light) as u32);
        let tint = (tint[0] << 16) | (tint[1] << 8) | tint[2];
        m.tiled_quad(
            [
                at - across - y,
                at + across - y,
                at + across + y,
                at - across + y,
            ]
            .map(face),
            tint,
            wall,
            3.,
        );
        if block.kind != 0 || h < 1.7 || across.length() < 1.6 {
            continue;
        }
        let stories = (h / 1.65).round().max(1.);
        let bays = (across.length() / 1.65).round().max(1.);
        let center = at + normal * 0.028;
        let bay_count = if near && seed % 4 != 1 {
            (bays as usize).clamp(1, 10)
        } else {
            1
        };
        let bay = across / bay_count as f32;
        let width = bay * [0.86, 0.96, 0.69, 0.78][seed % 4];
        let height = y * 0.91;
        let repeats = (bays / bay_count as f32).round().max(1.);
        for j in 0..bay_count {
            let at = center - across + bay * (1. + j as f32 * 2.);
            m.uv_quad(
                [
                    at - width - height,
                    at + width - height,
                    at + width + height,
                    at - width + height,
                ]
                .map(face),
                [[0., stories], [repeats, stories], [repeats, 0.], [0., 0.]],
                pane,
                [0xb3c3d6, 0xfff1d6, 0x98b2c4, 0xacc0bf, 0xd2d9eb, 0x8b89a2]
                    [(seed + i + j / 3) % 6],
            );
        }
        if !near {
            continue;
        }
        let foot = base + out + normal * 0.085;
        if residential {
            m.decal(
                foot + Vec3::Y * 1.25,
                across.normalize_or_zero() * 0.7,
                Vec3::Y * 1.25,
                jh_art::WOOD,
                0xb69485,
            );
        } else {
            let width = across * 0.96;
            let count = (across.length() / 1.35).round().max(1.);
            m.uv_quad(
                [
                    foot - width,
                    foot + width,
                    foot + width + Vec3::Y * 3.1,
                    foot - width + Vec3::Y * 3.1,
                ]
                .map(face),
                [[0., 1.], [count, 1.], [count, 0.], [0., 0.]],
                jh_art::ELECTRIC_WINDOW,
                0xd1d9e3,
            );
            if h > 2. {
                let palette = [
                    0xe6533a, 0x2d73a6, 0xffac38, 0x378977, 0xe7e5ce, 0xc41c32, 0xeff0e7,
                ];
                let color = palette[(seed + i) % 7];
                let line = foot + Vec3::Y * 3.43;
                let up = Vec3::Y * 0.45;
                m.quad(
                    [
                        line - across - up,
                        line + across - up,
                        line + across + up,
                        line - across + up,
                    ]
                    .map(face),
                    color,
                );
                let edge = line + up;
                m.quad(
                    [
                        edge - across,
                        edge + across,
                        edge + across + normal * 0.35,
                        edge - across + normal * 0.35,
                    ]
                    .map(face),
                    0xf8e7d1,
                );
                if (seed + i) % 4 == 1 {
                    m.decal(
                        line + normal * 0.035,
                        across.normalize_or_zero() * across.length().min(1.8),
                        up,
                        jh_art::ELECTRIC_SIGN,
                        0xffffff,
                    );
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use simulation::{Point, Simulation};

    fn pilot() -> BakedMap {
        BakedMap::new(
            Point {
                x: 0.,
                y: 0.,
                z: 0.,
                yaw: 0.,
                pitch: 0.,
                distance: 0.,
                half_width: 3.,
            },
            vec![
                Span {
                    a: [0., 0., -12.],
                    b: [0., 0., 12.],
                    kind: 0,
                    half_width: 3.,
                },
                Span {
                    a: [-8., 6., -4.],
                    b: [8., 6., -4.],
                    kind: 2,
                    half_width: 1.8,
                },
            ],
            vec![
                Block {
                    center: [0., 8., 5.],
                    half: [1., 8., 2.],
                    yaw: std::f32::consts::FRAC_PI_2,
                    color: 0xbbccdd,
                    kind: 0,
                },
                Block {
                    center: [-5., 3., -4.],
                    half: [0.5, 3., 0.5],
                    yaw: 0.,
                    color: 0xaa9999,
                    kind: 1,
                },
                Block {
                    center: [5., 2., 8.],
                    half: [1., 2., 1.],
                    yaw: 0.,
                    color: 0x92b570,
                    kind: 2,
                },
            ],
            Terrain {
                x: -12.,
                z: -12.,
                step: 12.,
                cols: 3,
                rows: 3,
                heights: vec![0.; 9],
            },
        )
    }

    #[test]
    fn map_skips_practice_and_keeps_each_crossing_once() {
        let mut sim = Simulation::default();
        assert!(City::new(&sim.track).is_none());
        sim.set_world(Some(Arc::new(pilot())));
        let (sky, split, _) = super::super::build(&sim.track);
        assert!(sky.verts[..split as usize].iter().all(|v| v.layer != 1));
        let mut city = City::new(&sim.track).unwrap();
        let mut count = 0;
        let mut near = 0;
        let mut far = 0;
        for chunk in &city.chunks {
            count += chunk.items.len();
            chunk.build(&mut city.scratch, &city.map, false, MAX_CHUNK);
            far += city.scratch.verts.len();
            chunk.build(&mut city.scratch, &city.map, true, MAX_CHUNK);
            near += city.scratch.verts.len();
            assert!(
                city.scratch
                    .verts
                    .iter()
                    .all(|v| v.layer == 1 && v.p.iter().all(|p| p.is_finite()))
            );
        }
        assert_eq!(count, 4 + 2 + 3);
        assert!(near > far && far > 0);
        let view = crate::View::default();
        let (vp, _, eye) = view.matrices(&sim, 16. / 9.);
        assert!(
            vp.is_finite() && eye.z > 0. && eye.z < 4.,
            "camera inside facade: {eye:?}"
        );
        let mut hud = Mesh::default();
        crate::hud::draw(
            &mut hud,
            1280.,
            720.,
            &sim,
            model::Input::default(),
            &crate::Stats::default(),
            false,
        );
        assert!(size_of_val(hud.verts.as_slice()) as u64 <= crate::HUD_BYTES);
        sim.set_world(None);
        assert!(City::new(&sim.track).is_none());
    }

    #[test]
    fn terrain_diagonal_and_raised_track_keep_their_heights() {
        let mut map = pilot();
        let mut mesh = Mesh::default();
        map.terrain.heights[0] = 1.;
        map.terrain.heights[1] = 3.;
        map.terrain.heights[3] = 2.;
        ground(&mut mesh, &map.terrain, 0, 0);
        for triangle in mesh.verts[..6].as_chunks::<3>().0 {
            let center = triangle.iter().map(|v| Vec3::from(v.p)).sum::<Vec3>() / 3.;
            assert!((center.y - map.terrain.height(center.x, center.z)).abs() < 0.001);
        }
        mesh.verts.clear();
        link(&mut mesh, &map.terrain, &map.spans[1], false);
        assert!(
            mesh.verts
                .iter()
                .any(|v| v.material == jh_art::CONCRETE && v.p[1] < 6.)
        );
        assert!(mesh.verts.iter().all(|v| v.p[1] >= 4.9));
        let chunk = Chunk {
            items: vec![Item::Link(0), Item::Link(1)],
            ..Default::default()
        };
        chunk.build(&mut mesh, &map, false, 37);
        assert_eq!(mesh.verts.len(), 36, "limit applies to whole items");
    }

    fn with_faces(faces: Vec<simulation::MapTriangle>) -> City {
        let mut sim = Simulation::default();
        let old = pilot();
        let map = BakedMap::with_triangles(
            old.spawn,
            old.spans,
            vec![old.blocks[1]],
            old.terrain,
            faces,
        );
        sim.set_world(Some(Arc::new(map)));
        City::new(&sim.track).unwrap()
    }

    #[test]
    fn water_replaces_only_the_compiled_terrain_half_and_keeps_the_map_rim() {
        let water = |points| simulation::MapTriangle {
            points,
            owner: 1,
            kind: 6,
        };
        // A corner of the first cell plus both halves of the next cell.
        let mut city = with_faces(vec![
            water([[-12., 0., -12.], [-12., 0., -6.], [-6., 0., -12.]]),
            water([[0., 0., -12.], [0., 0., 0.], [12., 0., -12.]]),
            water([[0., 0., 0.], [12., 0., -12.], [12., 0., 0.]]),
        ]);
        let mut terrain = Vec::new();
        let mut rim = 0;
        for chunk in &city.chunks {
            chunk.build(&mut city.scratch, &city.map, false, MAX_CHUNK);
            assert_eq!(city.scratch.verts.len(), chunk.fixed_vertices);
            for tri in city.scratch.verts.as_chunks::<3>().0 {
                if tri[0].material == jh_art::SIDEWALK {
                    terrain.push(tri.each_ref().map(|v| v.p));
                } else if tri[0].color == super::super::color(0xf58b47) {
                    rim += 1;
                }
            }
        }
        assert_eq!(terrain.len(), 5);
        assert!(terrain.contains(&[[0., 0., -12.], [-12., 0., 0.], [0., 0., 0.]]));
        assert_eq!(rim, 16);
    }

    #[test]
    fn pavement_spanning_a_chunk_edge_keeps_the_contact_plane_and_exact_vertices() {
        use simulation::MapTriangle;
        let points = [[92., -0.1, 0.], [100., 0.3, 0.], [92., 0.1, 8.]];
        let mut city = with_faces(vec![
            MapTriangle {
                points,
                owner: 1,
                kind: 0,
            },
            MapTriangle {
                points: points.map(|[x, y, z]| [x, y + 0.02, z]),
                owner: 1,
                kind: 11,
            },
        ]);
        let mut found = 0;
        let mut detail = 0;
        for chunk in &city.chunks {
            assert!(!chunk.items.iter().any(|item| matches!(item, Item::Link(_))));
            chunk.build(&mut city.scratch, &city.map, false, MAX_CHUNK);
            assert_eq!(city.scratch.verts.len(), chunk.fixed_vertices);
            for face in city.scratch.verts.as_chunks::<3>().0 {
                if face[0].material == jh_art::ASPHALT {
                    found += 1;
                    assert!(chunk.in_range(HORIZON));
                    assert_eq!(face.each_ref().map(|v| v.p), points);
                    let center = face.iter().map(|v| Vec3::from(v.p)).sum::<Vec3>() / 3.;
                    let (owner, y, _) = city
                        .map
                        .support_at(center.x, center.y, center.z, None)
                        .unwrap();
                    assert_eq!(owner, 1);
                    assert!((y - center.y).abs() < 1e-6);
                    for v in face {
                        assert_eq!(v.uv, [v.p[0] / 4., v.p[2] / 4.]);
                        assert!(Vec2::new(v.p[0], v.p[2]).distance(chunk.center) <= chunk.radius);
                    }
                }
            }
            if chunk.fine {
                detail += 1;
                assert!(!chunk.in_range(DETAIL + 1.));
                assert_eq!(city.scratch.verts.len(), 3);
                assert_eq!(city.scratch.verts[0].color, super::super::color(0xe2e3d9));
            }
            // A memory limit cannot tear a cell in the middle of a surface.
            chunk.build(
                &mut city.scratch,
                &city.map,
                false,
                chunk.fixed_vertices - 1,
            );
            assert!(city.scratch.verts.is_empty());
        }
        assert_eq!((found, detail), (1, 1));
    }

    #[test]
    fn boom_stops_below_a_deck_from_either_side_including_the_shared_edge() {
        use simulation::MapTriangle;
        let a = [-3., 3., 1.];
        let b = [3., 3., 1.];
        let c = [3., 3., 7.];
        let d = [-3., 3., 7.];
        let city = with_faces(vec![
            MapTriangle {
                points: [a, b, c],
                owner: 3,
                kind: 8,
            },
            MapTriangle {
                points: [a, d, c],
                owner: 3,
                kind: 8,
            },
        ]);
        let motion = Vec3::new(0., 4., 8.);
        for x in [-1., 0., 1.] {
            let pivot = Vec3::new(x, 1., 0.);
            let boom = city.camera_boom(pivot, motion);
            assert!((1. < boom.y) && (pivot + boom).y < 2.75);
            assert_eq!(boom.z, motion.z, "a low roof need not hide the car");
            let reverse = city.camera_boom(pivot + motion, -motion);
            assert!((pivot + motion + reverse).y > 3.);
            assert_eq!(city.camera_boom(pivot, Vec3::Z * 8.), Vec3::Z * 8.);
            assert_eq!(city.camera_boom(pivot + Vec3::X * 8., motion), motion);
        }
    }

    #[test]
    fn lowered_boom_checks_a_wall_hidden_behind_the_first_ceiling_hit() {
        use simulation::MapTriangle;
        let city = with_faces(vec![
            MapTriangle {
                points: [[-3., 3., 1.], [3., 3., 1.], [0., 3., 8.]],
                owner: 1,
                kind: 16,
            },
            MapTriangle {
                points: [[-3., 0., 6.], [3., 0., 6.], [0., 3., 6.]],
                owner: 1,
                kind: 16,
            },
        ]);
        let boom = city.camera_boom(Vec3::Y, Vec3::new(0., 4., 8.));
        assert!((5.5..6.).contains(&boom.z));
        assert!(boom.y < 1.75);
    }

    #[test]
    fn private_map_geometry_budget() {
        let Some(path) = std::env::var_os("JH_TEST_MAP") else {
            return;
        };
        let mut sim = Simulation::default();
        let (core, source) = crate::StudioMap::open(std::path::Path::new(&path)).unwrap();
        sim.set_world(Some(Arc::new(core)));
        let mut city = City::new(&sim.track).unwrap();
        if let Some(archive) = source {
            for m in &archive.models {
                assert!(m.first + m.count <= city.map.blocks.len());
            }
            city.attach(archive);
            assert!(city.buildings.is_some());
            assert!(city.chunks.iter().all(|c| {
                !c.items
                    .iter()
                    .any(|i| matches!(i, Item::Solid(n) if city.map.blocks[*n].kind == 0))
            }));
        }
        let (vp, _, eye) = crate::View::default().matrices(&sim, 16. / 9.);
        let origin = (Vec2::new(eye.x, eye.z) / UPDATE).round() * UPDATE;
        let mut total = 0;
        let mut visible = 0;
        let mut resident = 0;
        let mut hud = Mesh::default();
        crate::hud::draw(
            &mut hud,
            1280.,
            720.,
            &sim,
            model::Input::default(),
            &crate::Stats::default(),
            true,
        );
        crate::hud::agent_banner(&mut hud, 1280., 720.);
        assert!(size_of_val(hud.verts.as_slice()) as u64 <= crate::HUD_BYTES);
        for chunk in &city.chunks {
            let d = chunk.center.distance(origin) - chunk.radius;
            if !chunk.in_range(d) {
                continue;
            }
            chunk.build(
                &mut city.scratch,
                &city.map,
                chunk.detailed(d),
                MAX_CHUNK + 256,
            );
            assert!(city.scratch.verts.len() <= MAX_CHUNK);
            total += city.scratch.verts.len();
            resident += 1;
            visible += Visibility::new(&city.scratch.verts)
                .visible(vp, eye)
                .map(|r| r.len())
                .sum::<usize>();
        }
        println!(
            "Map at spawn: {resident}/{} chunks, {total} vertices, {visible} submitted, {} HUD",
            city.chunks.len(),
            hud.verts.len()
        );
        assert!(total <= MAX_RESIDENT && visible > 0);
    }
}
