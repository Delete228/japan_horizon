// SPDX-License-Identifier: GPL-3.0-only
//! Use the space behind existing, protected rails.
//! Never put a free-standing trunk on an open, driveable sidewalk.
use super::{Mesh, Plan, Section, bounds, cuboid, extent, quad, surface};
use simulation::akiba::{BOLLARD_HALF, PIER_HALF};
use std::f32::consts::TAU;

const CROWN: f32 = 1.35;
const BED: f32 = 1.6;

fn clear(plan: &Plan, [x, n]: [f32; 2]) -> bool {
    let away = |[a, b, u, v]: [f32; 4]| {
        let dx = (x - x.clamp(a, u)).abs();
        let dy = (n - n.clamp(b, v)).abs();
        dx.max(dy) > BED + 0.15
    };
    plan.roads
        .iter()
        .flat_map(Section::pieces)
        .all(|axis| !axis.near([x, n], BED + 0.15))
        && plan
            .junctions
            .iter()
            .all(|&[a, b, r]| (x - a).hypot(n - b) > r + 9.)
        && away(bounds(&plan.loading_bay))
        && plan
            .buildings
            .iter()
            .chain(&plan.rail)
            .chain(&plan.upper)
            .all(|b| away(bounds(&b.footprint)))
        && [(&plan.piers, PIER_HALF), (&plan.bollards, BOLLARD_HALF)]
            .iter()
            .all(|(posts, half)| {
                posts
                    .iter()
                    .all(|&[a, b]| (x - a).abs().max((n - b).abs()) > BED + half)
            })
}

fn sites(plan: &Plan, mut emit: impl FnMut(Section, f32, f32, f32)) {
    let [w, _, e, north] = extent(plan);
    for &[x, y, u, v] in &plan.barriers {
        if y.min(v) <= 0. || y.max(v) >= north || x.min(u) <= w || x.max(u) >= e {
            continue;
        }
        let a = [x, y];
        let b = [u, v];
        for road in &plan.roads {
            if !matches!(road.kind, "arterial" | "local") || road.id == "east" {
                continue; // The station side is reserved for the taxi shelter.
            }
            let axis = Section::new(road);
            if road.points.iter().any(|p| p[axis.across] != axis.center)
                || a[axis.across] != b[axis.across]
            {
                continue;
            }
            let offset = a[axis.across] - axis.center;
            if !(0.15..=7.).contains(&(offset.abs() - axis.half)) {
                continue;
            }
            let [s, t] = [a[axis.along], b[axis.along]];
            let start = s.min(t).max(axis.start);
            let end = s.max(t).min(axis.end);
            let count = ((end - start) / 12.).ceil() as i32;
            for i in 0..count {
                let at = start + (i as f32 + 0.5) * (end - start) / count as f32;
                if at < start + BED + 0.5 || at > end - BED - 0.5 {
                    continue;
                }
                let center = offset + offset.signum() * 0.65;
                if clear(plan, axis.point(at, center)) {
                    emit(axis, at, center, (i % 3) as f32);
                }
            }
        }
    }
}

pub(super) fn build(m: &mut Mesh, plan: &Plan) {
    sites(plan, |axis, s, t, variation| {
        let [x, n] = axis.point(s, t);
        let [a, b, u, v] = axis.rect(s - BED, s + BED, t - 0.48, t + 0.48);
        surface(m, [a, b, u, v], -0.003, 0x82755a);
        let hedge = m.verts.len();
        for sign in [-1., 1.] {
            let h = s + sign * 0.9;
            let [a, b, u, v] = axis.rect(h - 0.62, h + 0.62, t - 0.4, t + 0.4);
            cuboid(m, [a, b, 0.], [u, v, 0.54 + 0.05 * variation], 0x709c53);
        }
        m.tile(hedge, jh_art::FOLIAGE, 1.2);
        // Keep both Radio Center signs visible around the market corner.
        // Only the low hedge belongs in front of the signed shop bays.
        if plan.buildings.iter().any(|b| {
            let [west, south] = b.footprint[0];
            b.id == "radio_center" && (x - west).abs() < 21. && (n - south).abs() < 10.
        }) {
            return;
        }
        tree(m, x, n, variation);
    });
}

fn tree(m: &mut Mesh, x: f32, n: f32, variation: f32) {
    let trunk = m.verts.len();
    cuboid(
        m,
        [x - 0.095, n - 0.095, -0.04],
        [x + 0.095, n + 0.095, 3.6],
        0x997258,
    );
    m.tile(trunk, jh_art::BARK, 1.4);

    // A raised crown keeps the shop windows legible below the leaves.
    let leaves = m.verts.len();
    let ring = |i: usize, r: f32, h: f32| {
        let (sin, cos) = (TAU * i as f32 / 7. + variation).sin_cos();
        [x + cos * r, n + sin * r, h + 0.18 * variation]
    };
    for i in 0..7 {
        let lo = ring(i, CROWN, 3.58);
        let hi = ring(i + 1, CROWN, 3.58);
        let sky = ring(i, 0.84, 5.12);
        let tip = ring(i + 1, 0.84, 5.12);
        m.tri(
            super::super::world([x, n, 2.68]),
            super::super::world(hi),
            super::super::world(lo),
            0x537b47,
        );
        quad(m, [lo, hi, tip, sky], [0x699459, 0x87ad5a, 0x79a152][i % 3]);
        m.tri(
            super::super::world(sky),
            super::super::world(tip),
            super::super::world([x, n, 5.82 + 0.2 * variation]),
            0x9dc06a,
        );
    }
    m.tile(leaves, jh_art::FOLIAGE, 2.2);
}
