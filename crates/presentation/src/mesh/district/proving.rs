//! Painted exercises on two matching level pads. The markings never affect contact.
use super::{CREAM, Mesh, Vec3, quad};
use std::f32::consts::{PI, TAU};

const MINT: u32 = 0x74e1c3;
const AMBER: u32 = 0xffb54b;

// Read from the east, facing west down the measured lane.
fn label(m: &mut Mesh, at: Vec3, text: &str, unit: f32, tint: u32) {
    let start = m.verts.len();
    crate::hud::label(m, text, [0.; 3], unit, 1., tint);
    let half = (4 * text.len() - 1) as f32 * unit * 0.5;
    for v in &mut m.verts[start..] {
        let [x, y, _] = v.p;
        v.p = (at + Vec3::new(y - 2.5 * unit, 0., half - x)).to_array();
    }
}

pub(super) fn link(m: &mut Mesh, a: Vec3, b: Vec3) {
    if a.z == 0. {
        // The two southbound exits are on the left during a westbound mile.
        label(m, a + Vec3::new(28., 0.01, 9.), "< TEST", 0.21, MINT);
    }
    let length = (b - a).length();
    let along = (b - a) / length;
    let count = (length / 9.).ceil() as usize;
    let step = length / count as f32;
    for i in 0..count {
        let at = a + along * ((i as f32 + 0.5) * step);
        if at.z > 17. {
            quad(
                m,
                at + Vec3::Y * 0.01,
                along * (step * 0.27),
                along.cross(Vec3::Y) * 0.15,
                AMBER,
            );
        }
    }
}

/// Draw both edges and a dashed centerline of a twelve-meter practice lane.
fn lane(m: &mut Mesh, steps: usize, at: impl Fn(f32, f32) -> Vec3, accent: u32) {
    for i in 0..steps {
        let start = i as f32 / steps as f32;
        let end = (i + 1) as f32 / steps as f32;
        for (offset, tint) in [(-6., CREAM), (6., CREAM), (0., accent)] {
            let limit = if offset == 0. {
                start + (end - start) * 0.56
            } else {
                end
            };
            let left = offset - 0.2;
            let right = offset + 0.2;
            m.quad(
                [
                    at(start, left),
                    at(start, right),
                    at(limit, right),
                    at(limit, left),
                ]
                .map(|v| v.to_array()),
                tint,
            );
        }
    }
}

fn arc(m: &mut Mesh, center: Vec3, radius: f32, start: f32, sweep: f32, tint: u32) {
    let steps = (radius * sweep.abs() / 4.).ceil() as usize;
    lane(
        m,
        steps,
        |t, side| {
            let (sin, cos) = (start + t * sweep).sin_cos();
            center + Vec3::new(cos, 0., sin) * (radius + side)
        },
        tint,
    );
}

fn eight(m: &mut Mesh, center: Vec3, tint: u32) {
    // Cross the two internal tangents between equal circles. Break the paint
    // at their intersection so the crossing is clear from either direction.
    let (radius, half_span) = (50_f32, 90_f32);
    let angle = (radius / half_span).acos();
    for sign in [-1., 1.] {
        let c = center + Vec3::X * (sign * half_span);
        let start = if sign < 0. { angle } else { PI + angle };
        arc(m, c, radius, start, TAU - 2. * angle, tint);
        for side in [-1., 1.] {
            let corner = c + Vec3::new(-sign * angle.cos(), 0., side * angle.sin()) * radius;
            let inward = (center - corner).normalize();
            let normal = inward.cross(Vec3::Y);
            let end = center - inward * 9.;
            lane(
                m,
                16,
                |t, offset| corner.lerp(end, t) + normal * offset,
                tint,
            );
        }
    }
}

pub(super) fn pad(m: &mut Mesh, a: Vec3, b: Vec3, half_width: f32, loose: bool, color: u32) {
    let (material, scale, accent) = if loose {
        (jh_art::GRAVEL, 3., 0x84452f)
    } else {
        (jh_art::ASPHALT, 5., MINT)
    };
    // Keep fog interpolation and visibility tiles local even on a flat pad.
    let across = Vec3::X * (half_width / 25.);
    let along = (b - a) / 50.;
    let start = m.verts.len();
    for i in -12..=12 {
        for j in 0..25 {
            let tile = a + across * (2 * i) as f32 + along * (2 * j + 1) as f32;
            quad(m, tile, across, along, color);
        }
    }
    m.tile(start, material, scale);
    let center = (a + b) * 0.5 + Vec3::Y * 0.01;
    eight(m, center - Vec3::Z * 120., accent);
    arc(m, center + Vec3::Z * 120., 80., 0., TAU, accent);
    label(
        m,
        center + Vec3::new(160., 0., -120.),
        "FIG 8",
        0.72,
        accent,
    );
    label(m, center + Vec3::new(108., 0., 120.), "R 80", 0.72, accent);

    // Four hundred meters between the end bars. Alternate the short ticks
    // every 25 m to give the driver a slalom without physical obstacles.
    label(
        m,
        center + Vec3::X * 205.,
        if loose { "GRAVEL" } else { "ASPHALT" },
        0.54,
        accent,
    );
    for i in 0..=16 {
        let at = center + Vec3::X * (200. - (i * 25) as f32);
        if i % 4 == 0 {
            let name = ["START", "100", "200", "300", "400"][i / 4];
            label(m, at + Vec3::Z * 16., name, 0.56, accent);
            quad(m, at, Vec3::X * 0.28, Vec3::Z * 9., CREAM);
        } else {
            let z = if i % 2 == 0 { -3. } else { 3. };
            quad(m, at + Vec3::Z * z, Vec3::X * 0.5, Vec3::Z * 1.2, accent);
        }
    }
}

#[test]
fn both_exercises_use_the_physical_pad_bounds_and_surface() {
    let district = simulation::Track::default().district;
    let mut mesh = Mesh::default();
    super::roads(&mut mesh, &district);
    let mut materials = Vec::new();
    for pad in district.roads.iter().filter(|road| road.is_pad()) {
        let center = (super::point(pad.a) + super::point(pad.b)) * 0.5;
        let (material, lift) = if pad.is_loose() {
            (jh_art::GRAVEL, 0.)
        } else {
            (jh_art::ASPHALT, 0.016)
        };
        materials.push(material);
        // Check both exercise centers and the four corners, away from the links.
        for [x, z] in [
            [0., -120.],
            [0., 120.],
            [-250., -250.],
            [250., -250.],
            [-250., 250.],
            [250., 250.],
        ] {
            assert!(mesh.verts.iter().any(|v| {
                let p = Vec3::from(v.p) - center;
                v.material == material
                    && (p.y - lift).abs() < 0.001
                    && (p.x - x).abs() <= 10.
                    && (p.z - z).abs() <= 10.
            }));
        }
        // Both inner and outer edges of the 80 m circle sit below the tire shadow.
        for x in [86., 74.] {
            assert!(mesh.verts.iter().any(|v| {
                let p = Vec3::from(v.p) - center;
                v.material == 0
                    && p.y > lift
                    && p.y < 0.032
                    && (p.x - x).abs() < 0.21
                    && (p.z - 120.).abs() < 0.01
            }));
        }
    }
    assert_eq!(materials, [jh_art::ASPHALT, jh_art::GRAVEL]);
}
