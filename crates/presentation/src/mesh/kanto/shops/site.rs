// SPDX-License-Identifier: GPL-3.0-only
//! Fit a wall to the straight streets and convex lots in the pilot plan.
use super::{Front, Mesh};
use glam::Vec3;
use simulation::akiba::{self, Building, Plan, Street};

const EPS: f32 = 0.001;
pub(super) const FOOT: f32 = -0.07;

pub(super) enum Exposure {
    Street(&'static Street),
    Open,
    // A narrow gap still needs a surface when viewed end-on. Don't put a
    // second shop in it. Upper levels can show above the neighboring roof.
    Gap(f32),
}

impl Front {
    pub(super) fn edge(b: &Building, i: usize) -> Self {
        let ring = &b.footprint;
        let [x, y] = ring[i];
        let [u, v] = ring[(i + 1) % ring.len()];
        let delta = Vec3::new(u - x, 0., y - v);
        Self {
            centre: Vec3::new((x + u) * 0.5, b.base, -(y + v) * 0.5),
            right: delta.normalize(),
            half: delta.length() * 0.5,
        }
    }

    pub(super) fn section(&self, left: f32, right: f32) -> Self {
        Self {
            centre: self.at((left + right) * 0.5, 0., 0.),
            half: (right - left) * 0.5,
            right: self.right,
        }
    }

    fn local(&self, [x, y]: [f32; 2]) -> [f32; 2] {
        let p = Vec3::new(x, 0., -y) - self.centre;
        [p.dot(self.right), p.dot(self.right.cross(Vec3::Y))]
    }

    // Match a facing street by span and setback, including plots of different
    // depths on the same block. Never extend a road past its last junction.
    fn street(&self, plan: &'static Plan) -> Option<&'static Street> {
        plan.roads
            .iter()
            .filter_map(|road| {
                let [a, d] = self.local(*road.points.first()?);
                let [b, e] = self.local(*road.points.last()?);
                let margin = d - road.width * 0.5;
                ((d - e).abs() < EPS
                    && (1.5..=9.01).contains(&margin)
                    && a.min(b) <= -self.half + EPS
                    && a.max(b) >= self.half - EPS)
                    .then_some((margin, road))
            })
            .min_by(|a, b| a.0.total_cmp(&b.0))
            .map(|(_, road)| road)
    }

    // The pilot has ground-based neighbors. Clip shared runs up to their
    // roofline. Gaps get a single skin even below the neighboring roof.
    pub(super) fn exposed(&self, b: &Building, mut emit: impl FnMut(&Front, f32, Exposure)) {
        let plan = akiba::plan();
        let mut joins = Vec::new();
        for other in &plan.buildings {
            if b.id == other.id {
                continue;
            }
            let top = other.base + other.height - b.base;
            let mut prev = self.local(*other.footprint.last().unwrap());
            for &p in &other.footprint {
                let [x, d] = prev;
                prev = self.local(p);
                let [u, e] = prev;
                let (l, r) = (u.max(-self.half), x.min(self.half));
                if (-EPS..=2.01).contains(&d) && (d - e).abs() < EPS && r - l > EPS {
                    joins.push((l, r, top, d < EPS));
                }
            }
        }
        if joins.is_empty() {
            let role = self.street(plan).map_or(Exposure::Open, Exposure::Street);
            emit(self, FOOT, role);
            return;
        }

        // Neighbor edges do not overlap along a row. Work from their
        // projected ends so a shorter neighbor exposes its own bay.
        joins.sort_by(|a, b| a.0.total_cmp(&b.0));
        let mut span = |left: f32, right: f32, bottom: f32, reveal: f32| {
            if right - left > EPS && b.height - bottom > EPS {
                let patch = self.section(left, right);
                emit(&patch, bottom, Exposure::Gap(reveal));
            }
        };
        let mut cursor = -self.half;
        for (left, right, top, touching) in joins {
            span(cursor, left, FOOT, 0.);
            span(left, right, if touching { top } else { FOOT }, top);
            cursor = right;
        }
        span(cursor, self.half, FOOT, 0.);
    }
}

pub(super) fn roof(m: &mut Mesh, b: &Building) {
    let start = m.verts.len();
    for pair in b.footprint[1..].windows(2) {
        let [a, c, d] = [b.footprint[0], pair[0], pair[1]].map(|[x, y]| [x, b.base + b.height, -y]);
        m.tri(a, c, d, 0x909897);
    }
    m.tile(start, jh_art::ROOF, 3.);
}
