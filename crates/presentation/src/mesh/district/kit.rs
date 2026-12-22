//! Building Studio shells for the fictional practice map. The same footprints
//! drive collision and rendering. Local +Z always points toward the street.
use super::{Mesh, Pack, RoadKind, Vec3};
use crate::{Vertex, mesh::color};
use simulation::Plot;
use std::ops::Range;

struct Shape {
    size: [f32; 3],
    walls: [f32; 2],
    floors: usize,
    batches: &'static [(Range<usize>, u32, u32)],
}

include!("../../../../../art/world/practice/models.rs");
const GEOMETRY: &[u8] = include_bytes!("../../../../../art/world/practice/geometry.bin");

fn model(plot: &Plot) -> &'static Shape {
    let id = plot.id;
    match plot.kind {
        RoadKind::Arcade => match id % 6 {
            0 if plot.width >= 8. => &SHOP_STACK_4,
            1 | 2 => &SHOP_STACK_6,
            _ => &SHOP_STACK_9,
        },
        RoadKind::Temple if plot.is_landmark() => [&SHRINE_HALL, &TEMPLE_HALL][id % 2],
        RoadKind::Temple => [&TIMBER_SHOP, &TILE_HOUSE, &TIMBER_SHOP][id % 3],
        RoadKind::Fields => [&SIDING_HOUSE, &FARMHOUSE][(id / 13) % 2],
        RoadKind::Harbor => [&GLASS_OFFICE, &HOTEL_GRID, &RESIDENTIAL_TOWER][id % 3],
        _ => unreachable!("unknown practice model"),
    }
}

pub(super) fn building(m: &mut Mesh, plot: &Plot, art: &Pack) {
    use RoadKind::*;
    let id = plot.id;
    let w = plot.width;
    let depth = plot.depth();
    if plot.is_infill() {
        infill(m, plot);
        return;
    }
    if plot.id == 40006 && plot.kind == Temple {
        pagoda(m, w);
        return;
    }
    let shape = model(plot);
    let hall = plot.kind == Temple && plot.is_landmark();
    let style = &art.styles[match plot.kind {
        Fields => 2,
        Temple => 1,
        _ => 0,
    }];
    let wall = if plot.kind == Arcade {
        [0xe2e3e4, 0xf4ecde, 0x93a9c4, 0xc7cad3, 0xc85742, 0xffdf83][(id / 7) % 6]
    } else {
        style.walls[(id / 7) % 6]
    };
    let accent = style.accents[(id / 23) % 5];
    // Leave room on the lot for the awning, blade or shrine approach.
    let setback = if hall {
        6.
    } else if plot.kind == Arcade {
        4.6
    } else {
        2.6
    };
    // Push deep retail shells toward the service wall, leaving the entire
    // blade on the street side and just a small flashing at each party wall.
    let shift = if plot.kind == Arcade { 0.94 } else { 0. };
    let seam = if plot.kind == Arcade { 0.24 } else { 0.45 };
    let scale = Vec3::new(
        (w - seam) / shape.size[0],
        if hall && id == 40001 {
            2.85
        } else if hall {
            (w / 18.).clamp(1., 1.6)
        } else if plot.kind == Arcade {
            1.02 + 0.032 * ((id / 5) % 9) as f32
        } else {
            0.94 + 0.025 * ((id / 5) % 8) as f32
        },
        (depth - setback + 2. * shift) / shape.size[2],
    );
    m.tiled_block(
        [0., -0.02, 0.],
        [w, 0.4, depth],
        0xb9b2a4,
        jh_art::CONCRETE,
        2.,
    );
    let start = m.verts.len();
    for (range, material, tint) in shape.batches {
        let tint = match *material {
            jh_art::ELECTRIC_WALL | jh_art::RURAL_WALL | jh_art::OLD_WALL if !hall => wall,
            jh_art::ROOF if hall => 0x424656,
            jh_art::ROOF if !matches!(plot.kind, Harbor | Arcade) => {
                [0x58667c, 0x73625b, 0x48455b][(id / 31) % 3]
            }
            0 if !hall => accent,
            _ => *tint,
        };
        for bytes in GEOMETRY[range.clone()].as_chunks::<60>().0 {
            let face = bytemuck::pod_read_unaligned::<[[f32; 5]; 3]>(bytes);
            let points = face.map(|[x, y, z, ..]| Vec3::new(x, y, z) * scale);
            let [a, b, c] = points;
            // Static side shading keeps the eaves and brackets legible.
            let normal = (b - a).cross(c - a).normalize_or_zero();
            let light = 1. - 0.24 * normal.x.abs() - 0.15 * (-normal.y).max(0.);
            let color = color(tint).map(|v| v * light);
            for (p, [_, _, _, u, v]) in points.into_iter().zip(face) {
                m.verts.push(Vertex {
                    p: p.to_array(),
                    color,
                    uv: [u, v],
                    material: *material,
                    layer: m.layer,
                });
            }
        }
    }
    // Use the exposed outer faces of the generated shell as decal anchors.
    let x = shape.walls[0] * 0.5 * scale.x;
    let z = shape.walls[1] * 0.5 * scale.z;
    let h = shape.size[1] * scale.y;
    if hall {
        if id == 40001 {
            main_hall(m, h);
        } else if id.is_multiple_of(2) {
            torii(m, w * 0.5 - 1.);
        }
    } else {
        let urban = matches!(plot.kind, Harbor | Arcade);
        let floors = shape.floors as f32;
        let eave = h - scale.y * if urban { 0.4 } else { 1.8 };
        let floor = eave / floors;
        let shop = plot.kind == Arcade || plot.kind == Temple && id % 3 != 1;
        // Integer repeats keep the glazing aligned to the stories, even on
        // the tall waterfront towers. Keep the first story for entrances.
        for (i, n) in [Vec3::Z, Vec3::X, Vec3::NEG_Z, Vec3::NEG_X]
            .into_iter()
            .enumerate()
        {
            let (r, d) = if i.is_multiple_of(2) { (x, z) } else { (z, x) };
            let base = if i == 0 || shop && i == 1 { floor } else { 0. };
            if base >= eave {
                continue;
            }
            let hi = eave - 0.32;
            let lo = base + if urban { 0.35 } else { 0.8 };
            let rows = floors - (base / floor).round();
            let at = n * (d + 0.08);
            let span = Vec3::Y.cross(n) * (r - 0.45);
            if urban {
                // A continuous glazed wall on party lines keeps adjoining
                // storefronts cheap while retaining the front window rhythm.
                let rhythm = if plot.kind == Arcade && i != 0 {
                    0
                } else {
                    id / 19 % 4
                };
                glazing(m, at, span, lo..hi, rows, id / 11 + i, rhythm);
            } else {
                let shade = [0xb7c3da, 0xc49577, 0xfffafa, 0xb7afaa][(id + i) % 4];
                let cols = (r / 1.3).round().max(1.);
                windows(m, at, span, lo..hi, [cols, rows], style.window, shade);
            }
        }
        let door = Vec3::new(0., 1.15, z + 0.09);
        m.decal(
            door,
            Vec3::X * 0.65,
            Vec3::Y * 1.15,
            jh_art::DOOR_01,
            0xffffff,
        );
        if shop || plot.kind == Harbor {
            let glass = match plot.kind {
                Arcade => jh_art::SHOP_01,
                Temple => jh_art::SHOP_02,
                _ => jh_art::WINDOW_03,
            };
            for side in [-1., 1.] {
                m.decal(
                    door + Vec3::X * side * (x + 0.45) * 0.5,
                    Vec3::X * (x - 1.) * 0.5,
                    Vec3::Y * 1.15,
                    glass,
                    0xffffff,
                );
            }
            if shop {
                // Wrap the display around the glazed side of the generated store.
                let a = Vec3::new(x + 0.09, 1.18, 0.);
                let right = -Vec3::Z * (z - 0.25);
                let up = Vec3::Y * 1.1;
                let cols = (z / 1.45).round();
                m.uv_quad(
                    [
                        a - right - up,
                        a + right - up,
                        a + right + up,
                        a - right + up,
                    ]
                    .map(|p| p.to_array()),
                    [[0., 1.], [cols, 1.], [cols, 0.], [0., 0.]],
                    glass,
                    0xacbfd3,
                );
            }
            m.block([0., 2.52, z + 0.5], [2. * x, 0.34, 1.], accent);
        } else {
            for side in [-1., 1.] {
                m.decal(
                    door + Vec3::X * side * (x + 0.45) * 0.5,
                    Vec3::X * (x - 1.2) * 0.5,
                    Vec3::Y * 0.76,
                    style.window,
                    0xffffff,
                );
            }
        }
        if matches!(plot.kind, Temple | Fields) {
            lane(m, id, x, z, shop, accent);
        }
        match plot.kind {
            Arcade => {
                signs(m, id, x, z, h);
                let [cx, cz] = plot.centre;
                if (cx + 610.).abs() < 32. && (-1090. ..-310.).contains(&cz) && (id / 7) % 4 >= 2 {
                    street_condenser(m, id, x, z, h);
                }
            }
            Temple if shop => {
                let sign = if id.is_multiple_of(2) {
                    jh_art::AD_H08
                } else {
                    style.sign
                };
                m.block([0., 2.82, z + 0.82], [4.34, 1.1, 0.4], 0x543229);
                m.decal(
                    Vec3::new(0., 2.82, z + 1.10),
                    Vec3::X * 2.1,
                    Vec3::Y * 0.52,
                    sign,
                    0xffffff,
                );
            }
            Harbor => {
                m.block([0., h + 1.65, 0.], [x * 1.13, 3.3, z * 1.2], wall);
                let side = if id.is_multiple_of(2) { -1. } else { 1. };
                m.block(
                    [x * 0.74 * side, h * 0.5, z + 0.13],
                    [0.67, h, 0.46],
                    0xcfd3d9,
                );
                if id.is_multiple_of(3) {
                    m.block([0., h + 7., 0.], [0.4, 8., 0.4], 0xeae9e0);
                    m.block([0., h + 11., 0.], [0.5, 0.8, 0.5], 0xff3a2e);
                }
            }
            _ => {}
        }
    }
    for vertex in &mut m.verts[start..] {
        vertex.p[1] += 0.18;
        vertex.p[2] -= shift;
    }
}

// Deep lots carry apartments, offices and roof plant above the shopping
// streets. The street-facing lots keep the more detailed Studio storefronts.
fn infill(m: &mut Mesh, plot: &Plot) {
    let id = plot.id;
    let w = plot.width;
    let old = plot.kind == RoadKind::Temple;
    let floors = if old {
        2 + (id / 23) % 4
    } else if id.is_multiple_of(11) {
        13 + (id / 7) % 7
    } else {
        5 + (id / 13) % 7
    };
    let h = 3.25 * floors as f32 + 0.65;
    let wall = if old {
        [0xddd5b7, 0xad8d79, 0xffebda, 0xbfae99]
    } else {
        [0xdbe4e7, 0x87929a, 0xbfbac3, 0xeddacc]
    }[id % 4];
    m.tiled_block(
        [0., h * 0.5 - 0.1, 0.],
        [w, h + 0.2, w],
        wall,
        jh_art::CONCRETE,
        2.,
    );
    for (i, n) in [Vec3::X, Vec3::NEG_X, Vec3::Z, Vec3::NEG_Z]
        .into_iter()
        .enumerate()
    {
        let span = Vec3::Y.cross(n) * (w * 0.5 - 0.68);
        let at = n * (w * 0.5 + 0.07);
        if old && id.is_multiple_of(3) {
            windows(
                m,
                at,
                span,
                1.1..h - 0.75,
                [4., floors as f32],
                jh_art::OLD_WINDOW,
                0xd6bad3,
            );
        } else {
            glazing(
                m,
                at,
                span,
                0.82..h - 0.7,
                floors as f32,
                id / 5 + i,
                id / 17 % 4,
            );
        }
    }
    if old && id.is_multiple_of(3) {
        // A shallow pitched tile roof with a short ridge.
        let r = w * 0.5;
        let edge = |s: f32, t: f32| [r * s, h, r * t];
        let ridge = |s: f32| [r * 0.6 * s, h + 2.1, 0.];
        for side in [-1., 1.] {
            m.quad(
                [edge(-1., side), edge(1., side), ridge(1.), ridge(-1.)],
                0x455367,
            );
            m.tri(edge(side, -1.), edge(side, 1.), ridge(side), 0x373e4d);
        }
    } else {
        let s = if id.is_multiple_of(2) { -1. } else { 1. };
        m.block(
            [w * 0.17 * s, h + 1.35, 0.],
            [w * 0.43, 2.7, w * 0.54],
            wall,
        );
        if !old && (id / 29).is_multiple_of(3) {
            m.block(
                [-w * 0.3 * s, h + 0.87, 0.],
                [w * 0.18, 1.74, w * 0.65],
                0x596470,
            );
        }
    }
}

fn windows(
    m: &mut Mesh,
    at: Vec3,
    span: Vec3,
    height: Range<f32>,
    [cols, rows]: [f32; 2],
    material: u32,
    tint: u32,
) {
    let a = at + Vec3::Y * height.start;
    let b = at + Vec3::Y * height.end;
    m.uv_quad(
        [a - span, a + span, b + span, b - span].map(|p| p.to_array()),
        [[0., rows], [cols, rows], [cols, 0.], [0., 0.]],
        material,
        tint,
    );
}

// Curtain wall, alternating ribbon windows, twin bays or a narrow stairwell
// beside a glazed facade. Align every repeat with a story on the shell.
fn glazing(
    m: &mut Mesh,
    at: Vec3,
    span: Vec3,
    y: Range<f32>,
    rows: f32,
    seed: usize,
    pattern: usize,
) {
    use jh_art::{ELECTRIC_WINDOW, LIT_03, WINDOW_03};
    let color = [0xbcd0ee, 0xfffafa, 0x99d5d7, 0xd2bcca, 0x8497ae][seed % 5];
    let glass = if seed.is_multiple_of(8) {
        LIT_03
    } else if seed.is_multiple_of(3) {
        ELECTRIC_WINDOW
    } else {
        WINDOW_03
    };
    let cols = (span.length() / (0.84 + (seed % 4) as f32 * 0.21))
        .round()
        .max(1.);
    match pattern {
        1 if rows <= 12. => {
            let rise = (y.end - y.start) / rows;
            for i in 0..rows as usize {
                let lo = y.start + i as f32 * rise;
                let (material, tint) = if (i + seed).is_multiple_of(5) {
                    (LIT_03, 0xffdda7)
                } else {
                    (glass, color)
                };
                windows(
                    m,
                    at,
                    span,
                    lo..lo + 0.73 * rise,
                    [cols, 1.],
                    material,
                    tint,
                );
            }
        }
        2 => {
            for s in [-1., 1.] {
                windows(
                    m,
                    at + s * 0.55 * span,
                    span * 0.45,
                    y.clone(),
                    [(cols * 0.5).ceil(), rows],
                    glass,
                    color,
                );
            }
        }
        3 => {
            windows(
                m,
                at - 0.23 * span,
                span * 0.77,
                y.clone(),
                [(cols * 0.75).ceil(), rows],
                glass,
                color,
            );
            windows(
                m,
                at + 0.86 * span,
                span * 0.14,
                y,
                [1., rows],
                LIT_03,
                0xffe7bc,
            );
        }
        _ => windows(m, at, span, y, [cols, rows], glass, color),
    }
}

// A split cloth curtain and a hanging paper lantern distinguish food stalls
// from the houses next door. Keep every fitting on the raised entry step.
fn lane(m: &mut Mesh, id: usize, x: f32, z: f32, shop: bool, accent: u32) {
    let side = if id.is_multiple_of(2) { -1. } else { 1. };
    if shop {
        for i in -1..=1 {
            m.panel(i as f32 * 0.51 - 0.235, 1.72, z + 0.72, 0.47, 0.6, accent);
        }
        if (id / 7).is_multiple_of(2) {
            let cx = (x - 0.52) * side;
            let ring = |i, y| {
                let (s, c) = (std::f32::consts::TAU * i as f32 / 4.).sin_cos();
                [cx + s * 0.31, y, z + 0.59 + c * 0.31]
            };
            for i in 0..4 {
                for (lo, hi, tint) in [
                    (1.34, 1.48, 0x282030),
                    (1.48, 2.22, 0xff5c33),
                    (2.22, 2.35, 0x282030),
                ] {
                    m.quad(
                        [ring(i, lo), ring(i + 1, lo), ring(i + 1, hi), ring(i, hi)],
                        tint,
                    );
                }
            }
        }
    } else {
        let p = Vec3::new(0., 2.54, z + 0.54);
        super::quad(
            m,
            p,
            Vec3::X * (x - 0.05),
            Vec3::Z * 0.55 - Vec3::Y * 0.22,
            0x45404b,
        );
        m.panel(-x, 2.19, z + 1.09, x * 2., 0.14, 0x644532);
    }
    if (id / 13).is_multiple_of(3) {
        let at = Vec3::new((x - 0.49) * -side, 0.54, z + 0.69);
        let edge = |i| {
            let (s, c) = (std::f32::consts::TAU * i as f32 / 5.).sin_cos();
            at + Vec3::new(s * 0.46, 0., c * 0.46)
        };
        let start = m.verts.len();
        for i in 0..5 {
            let a = edge(i).to_array();
            let b = edge(i + 1).to_array();
            m.tri(a, b, (at - Vec3::Y * 0.55).to_array(), 0x385749);
            m.tri(a, b, (at + Vec3::Y * 0.73).to_array(), 0x63924b);
        }
        m.tile(start, jh_art::FOLIAGE, 1.);
    }
}

// Double-sided signs face traffic from both directions. The canopy and
// projecting blade carry the same tenant. Vary the upstairs campaign separately.
fn signs(m: &mut Mesh, id: usize, x: f32, z: f32, h: f32) {
    use jh_art::*;
    let brand = (id / 17) % 4;
    let horizontal = [AD_H01, AD_H02, AD_H03, AD_H04];
    let vertical = [AD_V01, AD_V02, AD_V03, AD_V04];
    let side = if id.is_multiple_of(2) { -1. } else { 1. };
    let band = x * 0.79;
    m.decal(
        Vec3::new(0., 2.48 + band * 0.24, z + 1.055),
        Vec3::X * band,
        Vec3::Y * band * 0.24,
        horizontal[brand],
        0xffffff,
    );

    // One projecting light box per shop, with up to three independent
    // upstairs tenants. The end cap carries the ground-floor brand color.
    let count = ((h - 2.5) / 7.7).floor().clamp(1., 3.) as usize;
    let rise = ((h - 3.) / count as f32).min(8.7);
    let base = Vec3::new((x - 0.48) * side, 3.18, z + 1.12);
    // The tenant faces close the sides. Only the top and bottom plates
    // need separate geometry against the building.
    for y in [0., rise * count as f32] {
        super::quad(
            m,
            base + Vec3::Y * y,
            Vec3::X * 0.24,
            Vec3::Z * 1.12,
            0x28344b,
        );
    }
    for i in 0..count {
        let at = base + Vec3::Y * rise * (i as f32 + 0.5);
        let tenant = (brand + i) % 4;
        for d in [-1., 1.] {
            m.decal(
                at + Vec3::X * d * 0.24,
                Vec3::NEG_Z * d * 1.12,
                Vec3::Y * (rise * 0.5),
                vertical[tenant],
                0xffffff,
            );
        }
        super::quad(
            m,
            at + Vec3::Z * 1.12,
            Vec3::X * 0.24,
            Vec3::Y * (rise * 0.5),
            [0xf23c45, 0x4872fd, 0xffe230, 0xeb2573][tenant],
        );
    }

    // Vary full-height banners, poster walls and stacked store directories.
    let other = (brand + 3) % 4;
    let poster = [AD_P01, AD_P02, AD_P04][(id / 13) % 3];
    let half = ((h - 5.7) * 0.5).min(x * 1.92);
    let cx = -side * x * 0.31;
    match id / 7 % 4 {
        0 | 1 => {
            m.decal(
                Vec3::new(-side * (x - half * 0.25 - 0.2), 5. + half, z + 0.23),
                Vec3::X * (half * 0.25),
                Vec3::Y * half,
                vertical[other],
                0xffffff,
            );
            let w = x - half * 0.25 - 0.67;
            m.decal(
                Vec3::new(side * half * 0.25, 5. + w * 1.32, z + 0.21),
                Vec3::X * w,
                Vec3::Y * w * 1.32,
                poster,
                0xffffff,
            );
        }
        2 => {
            for i in 0..3 {
                m.decal(
                    Vec3::new(cx, 5.8 + i as f32 * 2.45, z + 0.21),
                    Vec3::X * x * 0.66,
                    Vec3::Y * 1.,
                    horizontal[(other + i) % 4],
                    0xffffff,
                );
            }
        }
        _ => {
            let y = if h > 17. && (id / 11).is_multiple_of(2) {
                h - 5.5
            } else {
                8.4
            };
            m.decal(
                Vec3::new(cx, y, z + 0.21),
                Vec3::X * (x * 0.65).min(2.8),
                Vec3::Y * (x * 0.87).min(3.75),
                poster,
                0xffffff,
            );
        }
    }
    // A wraparound panel is visible before the shopfront on corner lots.
    if id.is_multiple_of(3) {
        m.decal(
            Vec3::new((x + 0.10) * side, 7., 0.),
            -Vec3::Z * side * (z - 0.42),
            Vec3::Y * (z - 0.42) * 0.25,
            horizontal[brand],
            0xffffff,
        );
    }
    if h > 17. && !(id / 31).is_multiple_of(3) {
        let at = Vec3::new(0., h + 0.32, z - 0.22);
        m.block(at.to_array(), [x * 1.74, x * 0.45, 0.55], 0x343b4c);
        m.decal(
            at + Vec3::Z * 0.37,
            Vec3::X * x * 0.83,
            Vec3::Y * x * 0.21,
            horizontal[(brand + 1) % 4],
            0xffffff,
        );
    }
}

// A small split unit with a grille and insulated supply pipe. Keep it on
// the clear edge of the commercial facade above the first floor canopy.
fn street_condenser(m: &mut Mesh, id: usize, x: f32, z: f32, h: f32) {
    let side = if id.is_multiple_of(2) { -1. } else { 1. };
    let at = Vec3::new(side * (x - 1.62), 5.38, z + 0.46);
    let count = if h > 18. { 2 } else { 1 };
    for i in 0..count {
        let centre = at + Vec3::Y * i as f32 * 3.33;
        m.block(centre.to_array(), [1.41, 0.98, 0.67], 0xd6d4cc);
        let fan = centre + Vec3::Z * 0.37 - Vec3::X * 0.13;
        let rim = |k: usize| {
            let (a, b) = (k as f32 * std::f32::consts::TAU / 12.).sin_cos();
            (fan + Vec3::new(a * 0.39, b * 0.39, 0.)).to_array()
        };
        for k in 0..12 {
            m.tri(fan.to_array(), rim(k), rim(k + 1), 0x384352);
        }
        for k in -2..=2 {
            super::quad(
                m,
                fan + Vec3::new(0., k as f32 * 0.11, 0.03),
                Vec3::X * 0.35,
                Vec3::Y * 0.02,
                0x9b9fa5,
            );
        }
        m.block(
            (centre - Vec3::Y * 0.55).to_array(),
            [1.54, 0.14, 0.84],
            0x43485a,
        );
    }
    m.block(
        [at.x + side * 0.69, (h + 5.4) * 0.5, z + 0.33],
        [0.16, h - 5.4, 0.16],
        0xb6b6bc,
    );
}

fn main_hall(m: &mut Mesh, h: f32) {
    // The Studio hall keeps its timber joinery. Add a gilded ridge and
    // a ribbed lantern hanging under the forward beam above the stairs.
    m.block([0., h + 0.27, 0.], [21.5, 0.68, 0.88], 0x393442);
    m.block([0., h + 0.65, 0.], [22.2, 0.16, 0.66], 0xe4aa44);
    for side in [-1., 1.] {
        m.block([10.63 * side, h + 0.88, 0.], [0.74, 1.28, 0.74], 0xd7982f);
        for i in 0..3 {
            let x = side * (3.5 + i as f32 * 5.15);
            m.tiled_block(
                [x, 6.12, 12.04],
                [0.72, 10.9, 0.72],
                0xe23e25,
                jh_art::WOOD,
                2.,
            );
            m.block([x, 0.79, 12.04], [0.96, 1.57, 0.96], 0x4a464b);
            for y in [2.03, 9.9, 10.6] {
                m.block([x, y, 12.04], [0.87, 0.22, 0.87], 0xebae39);
            }
        }
    }
    m.block([0., 11.16, 12.89], [31.5, 0.79, 1.2], 0xcd3926);
    m.block([0., 10.47, 14.04], [0.4, 2.4, 0.4], 0x3b3035);
    let rim = |k: usize, y, r| {
        let (s, c) = (k as f32 * std::f32::consts::TAU / 24.).sin_cos();
        [r * s, y, 14.04 + r * c]
    };
    let rings = [
        (3.1, 0.01),
        (3.1, 1.34),
        (3.79, 1.34),
        (4.52, 2.1),
        (8.81, 2.1),
        (9.54, 1.34),
        (10.21, 1.34),
        (10.21, 0.01),
    ];
    for k in 0..24 {
        for (i, pair) in rings.windows(2).enumerate() {
            let (y, r) = pair[0];
            let (y2, r2) = pair[1];
            let tint = if !(2..=4).contains(&i) {
                0x342632
            } else if k % 2 == 0 {
                0xf0442d
            } else {
                0xe3352a
            };
            m.quad(
                [
                    rim(k, y, r),
                    rim(k + 1, y, r),
                    rim(k + 1, y2, r2),
                    rim(k, y2, r2),
                ],
                tint,
            );
        }
        for j in 0..14 {
            let y = 4.58 + j as f32 * 0.31;
            m.quad(
                [
                    rim(k, y, 2.12),
                    rim(k + 1, y, 2.12),
                    rim(k + 1, y + 0.04, 2.12),
                    rim(k, y + 0.04, 2.12),
                ],
                0xae2321,
            );
        }
    }
    // Hand-drawn 山門 on the lantern.
    for (i, rows) in [[8, 8, 73, 73, 73, 73, 127], [119, 85, 119, 65, 65, 65, 67]]
        .iter()
        .enumerate()
    {
        for (j, bits) in rows.iter().enumerate() {
            for k in 0..7 {
                if bits & (64 >> k) != 0 {
                    let u = k as f32 * 0.27 - 0.81;
                    let v = 8.58 - i as f32 * 2.12 - j as f32 * 0.27;
                    let z = 14.04 + (2.23_f32.powi(2) - u * u).sqrt();
                    m.panel(u - 0.14, v - 0.14, z, 0.28, 0.28, 0x231a2a);
                }
            }
        }
    }
}

fn pagoda(m: &mut Mesh, width: f32) {
    m.tiled_block(
        [0., 0.26, 0.],
        [width, 0.94, width],
        0xada18f,
        jh_art::CONCRETE,
        2.,
    );
    // Five shrinking galleries have upturned corners and bracketed eaves.
    for level in 0..5 {
        let base = 0.72 + level as f32 * 6.7;
        let r = 6.9 - level as f32 * 0.62;
        let edge = r * 1.72;
        m.tiled_block(
            [0., base + 2.6, 0.],
            [r * 2., 5.2, r * 2.],
            0xc63723,
            jh_art::WOOD,
            1.4,
        );
        m.block([0., base + 0.23, 0.], [r * 2.5, 0.44, r * 2.5], 0x8f2c24);
        for n in [Vec3::X, Vec3::NEG_X, Vec3::Z, Vec3::NEG_Z] {
            let u = Vec3::Y.cross(n);
            let panel = n * (r + 0.09);
            windows(
                m,
                panel,
                u * r * 0.96,
                base + 1.3..base + 4.1,
                [4., 1.],
                jh_art::OLD_WINDOW,
                0xffead7,
            );
            for j in -4..=4 {
                let post = n * (r + 0.16) + u * (r * j as f32 * 0.25);
                if j % 2 == 0 {
                    super::quad(
                        m,
                        post + Vec3::Y * (base + 2.5),
                        u * 0.27,
                        Vec3::Y * 2.5,
                        0xdb4826,
                    );
                }
                let rail = n * (r * 1.24) + u * (r * j as f32 * 0.31);
                super::quad(
                    m,
                    rail + Vec3::Y * (base + 1.),
                    u * 0.11,
                    Vec3::Y * 0.75,
                    0xe64829,
                );
                let bracket = post + Vec3::Y * (base + 4.3) + n * 0.8;
                m.block(
                    bracket.to_array(),
                    (n.abs() * 1.5 + Vec3::splat(0.43)).to_array(),
                    0xe64829,
                );
            }
            for (y, tint) in [(1.42, 0xe7492a), (1.66, 0x292633), (4.76, 0xe39d45)] {
                super::quad(
                    m,
                    n * (r * 1.244) + Vec3::Y * (base + y),
                    u * r * 1.26,
                    Vec3::Y * 0.11,
                    tint,
                );
            }
            // The roof rolls up at both corners and steepens toward the core.
            let roof = |i: usize, k: usize| {
                let along = i as f32 / 6. - 1.;
                let t = k as f32 / 4.;
                let tip = if level == 4 { 0.48 } else { r - 0.88 };
                let radius = edge + (tip - edge) * t;
                let y = base + 4.85 + 0.92 * along.powi(4) * (1. - t) + 2.2 * t * t;
                (n + u * along) * radius + Vec3::Y * y
            };
            for i in 0..12 {
                for k in 0..4 {
                    let points = [
                        roof(i, k),
                        roof(i + 1, k),
                        roof(i + 1, k + 1),
                        roof(i, k + 1),
                    ];
                    m.tiled_quad(
                        points.map(|p| p.to_array()),
                        if n.x == 0. { 0x475674 } else { 0x394457 },
                        jh_art::ROOF,
                        1.4,
                    );
                }
                let a = roof(i, 0);
                let b = roof(i + 1, 0);
                let dy = Vec3::Y * 0.43;
                m.quad([a, b, b - dy, a - dy].map(|p| p.to_array()), 0x212639);
                let inner =
                    |k: usize| (n + u * (k as f32 / 6. - 1.)) * (r - 0.1) + Vec3::Y * (base + 4.5);
                m.quad(
                    [a - dy, b - dy, inner(i + 1), inner(i)].map(|p| p.to_array()),
                    0xb13626,
                );
            }
        }
    }
    m.block([0., 33.9, 0.], [1.44, 0.28, 1.44], 0x292633);
    m.block([0., 38.23, 0.], [0.74, 9.16, 0.74], 0xb68334);
    for i in 0..9 {
        let diameter = 2.98 - i as f32 * 0.24;
        m.block(
            [0., 34.45 + i as f32 * 0.72, 0.],
            [diameter, 0.24, diameter],
            0xf5be4b,
        );
    }
}

fn torii(m: &mut Mesh, z: f32) {
    let red = 0xd84428;
    for x in [-2.4, 2.4] {
        m.block([x, 2.9, z], [0.45, 5.8, 0.45], red);
        m.block([x, 0.58, z], [0.58, 1.16, 0.58], 0x393332);
    }
    m.block([0., 4.48, z], [7., 0.27, 0.25], red);
    m.block([0., 5.7, z], [8.2, 0.49, 0.54], red);
    m.block([0., 5., z], [0.85, 1.32, 0.42], 0xcfa153);
    m.block([0., 5., z + 0.23], [0.71, 1.18, 0.08], 0x222436);
    for side in [-1., 1.] {
        for i in 0..4 {
            let edge = |k: f32| [side * k * 1.2, 5.84 + 0.027 * k * k, z];
            let (a, b) = (Vec3::from(edge(i as f32)), Vec3::from(edge((i + 1) as f32)));
            for u in [-0.41, 0.41] {
                let p = Vec3::Z * u;
                m.quad(
                    [a + p, b + p, b + p + Vec3::Y * 0.22, a + p + Vec3::Y * 0.22]
                        .map(|p| p.to_array()),
                    0x2a2c38,
                );
            }
            for y in [0., 0.22] {
                let p = Vec3::Y * y;
                let u = Vec3::Z * 0.41;
                m.quad(
                    [a + p - u, b + p - u, b + p + u, a + p + u].map(|p| p.to_array()),
                    0x35313a,
                );
            }
        }
    }
}

#[test]
fn studio_models_fit_their_lots_and_keep_signs_clear_of_the_road() {
    use RoadKind::*;
    let mut mesh = Mesh {
        layer: 1,
        ..Default::default()
    };
    let art = crate::baked();
    let mut ordinary = 0;
    let mut triangles = 0;
    for (kind, width) in [
        (Arcade, 11.),
        (Temple, 9.),
        (Harbor, 17.),
        (Fields, 9.),
        (Temple, 22.),
    ] {
        for id in 0..12 {
            let plot = Plot {
                id: id * 17,
                kind,
                width,
                centre: [0.; 2],
                facing: [0., 1.],
            };
            mesh.verts.clear();
            building(&mut mesh, &plot, &art);
            for (range, material, _) in model(&plot).batches {
                assert!(range.len().is_multiple_of(60) && range.end <= GEOMETRY.len());
                assert!(*material < jh_art::LAYERS);
            }
            for v in &mesh.verts {
                let [x, y, z] = v.p;
                assert!(
                    x.abs().max(z.abs()) <= width * 0.5 && y.is_finite(),
                    "{plot:?} {:?}",
                    v.p
                );
            }
            if width < 18. {
                ordinary += 1;
                triangles += mesh.verts.len() / 3;
            }
            if kind == Arcade {
                let panels: Vec<_> = mesh
                    .verts
                    .iter()
                    .filter(|v| v.material == (jh_art::AD_V01 + (id % 4) as u32) | crate::CLAMP)
                    .collect();
                assert_eq!(panels.len(), 12);
                for side in panels.as_chunks::<6>().0 {
                    assert!(side.iter().all(|v| v.p[2] > 0.));
                    assert!(side[2].p[1] > side[1].p[1]);
                }
                assert!((panels[0].p[2] - panels[1].p[2]) * (panels[6].p[2] - panels[7].p[2]) < 0.);
            }
        }
    }
    assert!(
        triangles < ordinary * 150,
        "{triangles} for {ordinary} buildings"
    );
}

#[test]
fn practice_buildings_fit_the_detailed_mesh_budget() {
    use RoadKind::*;
    let track = simulation::Track::default();
    let art = crate::baked();
    let mut m = Mesh {
        layer: 1,
        ..Default::default()
    };
    let mut triangles = 0;
    let mut kit = 0;
    for plot in &track.district.plots {
        m.verts.clear();
        super::building(&mut m, plot, &art);
        triangles += m.verts.len() / 3;
        if matches!(plot.kind, Arcade | Temple | Harbor | Fields) {
            kit += m.verts.len() / 3;
        }
    }
    println!(
        "{} lots, {triangles} detailed triangles, {kit} in the practice kit",
        track.district.plots.len()
    );
    assert!(kit < 540_000);
}
