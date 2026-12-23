// SPDX-License-Identifier: GPL-3.0-only
//! Lane stripes and sidewalk edges in the local frame of a straight pilot street.
use super::{Mesh, PAINT, Plan, Street, ground, quad, surface};

const EDGE_INSET: f32 = 0.20;
const PAINT_WIDTH: f32 = 0.15;
const LINE: u32 = 0xdad8ce;

#[derive(Clone, Copy)]
pub(super) struct Section {
    /// Coordinate indices along and across the axis. Streets run east or north.
    pub along: usize,
    pub across: usize,
    pub center: f32,
    pub start: f32,
    pub end: f32,
    pub half: f32,
}

impl Section {
    pub fn new(r: &Street) -> Self {
        let a = r.points[0];
        let b = *r.points.last().unwrap();
        let along = usize::from(a[0] == b[0]);
        Self {
            along,
            across: 1 - along,
            center: a[1 - along],
            start: a[along].min(b[along]),
            end: a[along].max(b[along]),
            half: r.width * 0.5,
        }
    }

    pub fn point(self, s: f32, offset: f32) -> [f32; 2] {
        if self.along == 1 {
            [self.center + offset, s]
        } else {
            [s, self.center + offset]
        }
    }

    pub fn rect(self, a: f32, b: f32, lo: f32, hi: f32) -> [f32; 4] {
        let [x, y] = self.point(a, lo);
        let [u, v] = self.point(b, hi);
        [x, y, u, v]
    }

    pub fn pavement(self) -> [f32; 4] {
        self.rect(self.start, self.end, -self.half, self.half)
    }

    // Paint one uninterrupted sequence through collinear sections.
    // A zebra or stop bar may fall in the section preceding its junction.
    fn corridor(mut self, r: &Street, plan: &Plan) -> Self {
        loop {
            let before = [self.start, self.end];
            for other in &plan.roads {
                let piece = Section::new(other);
                if other.kind == r.kind && self.along == piece.along && self.center == piece.center
                {
                    if piece.end == self.start {
                        self.start = piece.start;
                    }
                    if piece.start == self.end {
                        self.end = piece.end;
                    }
                }
            }
            if before == [self.start, self.end] {
                return self;
            }
        }
    }

    // Cut both sides back to the apron. Collinear width changes have a
    // common node too, but neither a side street nor a pedestrian crossing.
    fn blocks(self, plan: &Plan, walk: Option<f32>, mut emit: impl FnMut(f32, f32, bool, bool)) {
        let mut cuts = Vec::new();
        if let Some(s) = walk {
            cuts.push((s, 2., false));
        }
        for j in &plan.junctions {
            let s = j[self.along];
            if j[self.across] != self.center || !(self.start..=self.end).contains(&s) {
                continue;
            }
            let at = [j[0], j[1]];
            let mut pad = 0_f32;
            let mut crossing = false;
            for other in &plan.roads {
                if other.points.contains(&at) && Section::new(other).along != self.along {
                    pad = pad.max(j[2]).max(other.width * 0.5);
                    crossing |= matches!(other.kind, "arterial" | "local");
                }
            }
            if pad > 0. {
                cuts.push((s, pad + 0.5, crossing));
            }
        }
        cuts.sort_by(|a, b| a.0.total_cmp(&b.0));
        let mut start = self.start;
        let mut left = false;
        for (s, pad, crossing) in cuts {
            if start < s - pad {
                emit(start, s - pad, left, crossing);
            }
            if s + pad > start {
                start = s + pad;
                left = crossing;
            }
        }
        if start < self.end {
            emit(start, self.end, left, false);
        }
    }

    // Exact Street widths determine the asphalt, even where two strips of
    // different widths meet. Ease the stripes *inside* the wider strip.
    fn transitions(self, r: &Street, plan: &Plan) -> [f32; 2] {
        let mut shrink = [0.; 2];
        for next in &plan.roads {
            if next.kind != r.kind || next.width >= r.width {
                continue;
            }
            let other = Section::new(next);
            if other.along == self.along && other.center == self.center {
                if other.end == self.start {
                    shrink[0] = self.half - other.half;
                }
                if other.start == self.end {
                    shrink[1] = self.half - other.half;
                }
            }
        }
        shrink
    }

    fn edge(self, s: f32, shrink: [f32; 2]) -> f32 {
        let taper = |d: f32, change: f32| {
            if change == 0. {
                return 0.;
            }
            let span = self.end - self.start;
            let length = (12. * change).max(6.).min(
                span * if shrink[0] > 0. && shrink[1] > 0. {
                    0.5
                } else {
                    1.
                },
            );
            if d >= length {
                return 0.;
            }
            let t = 1. - d / length;
            if span <= 6. {
                change * t
            } else {
                change * t * t * (3. - 2. * t)
            }
        };
        self.half - EDGE_INSET - taper(s - self.start, shrink[0]) - taper(self.end - s, shrink[1])
    }

    fn ribbon(
        self,
        m: &mut Mesh,
        range: [f32; 2],
        lo: [f32; 2],
        hi: [f32; 2],
        lift: f32,
        tint: u32,
    ) {
        let [a, b] = range;
        if lo == hi {
            surface(m, self.rect(a, b, lo[0], lo[1]), lift, tint);
            return;
        }
        let p = |s, t| {
            let [x, n] = self.point(s, t);
            [x, n, ground(n) + lift]
        };
        quad(
            m,
            [p(a, lo[0]), p(a, lo[1]), p(b, hi[1]), p(b, hi[0])],
            tint,
        );
    }

    pub fn detail(self, m: &mut Mesh, r: &Street, plan: &Plan) {
        let wide = r.kind == "arterial";
        let taper = self.transitions(r, plan);
        let walk = if self.along != 1 {
            None
        } else if let Some(t) = super::terminal(plan) {
            ([t.west.center, t.east.center].contains(&self.center)
                && (self.start..self.end).contains(&t.crossing)
                && t.open(plan))
            .then_some(t.crossing)
        } else {
            super::store_crossing(plan)
                .filter(|&(x, n)| {
                    r.kind == "local" && self.center == x && (self.start..self.end).contains(&n)
                })
                .map(|(_, n)| n)
        };
        if let Some(n) = walk {
            self.zebra(m, n);
        }
        self.corridor(r, plan).blocks(plan, walk, |a, b, from, to| {
            if a >= self.end || b <= self.start {
                return;
            }
            // A flush drainage strip ends before each mouth. It is a
            // material change only. Hard edges all come from Plan.
            for side in [-1., 1.] {
                let edge = side * (self.half + 0.11);
                surface(
                    m,
                    self.rect(a.max(self.start), b.min(self.end), edge - 0.10, edge + 0.10),
                    -0.011,
                    0x98968e,
                );
            }
            if !matches!(r.kind, "local" | "arterial") || b - a < 2. {
                return;
            }
            let mut begin = a;
            let mut end = b;
            if b - a >= 16. {
                if from {
                    self.approach(m, a, 1., taper);
                    begin += 4.6;
                }
                if to {
                    self.approach(m, b, -1., taper);
                    end -= 4.6;
                }
            }
            let mut stripe = |s: f32, stop: f32, fraction: f32, tint| {
                let mut s = s.max(self.start);
                let stop = stop.min(self.end);
                let limits = |s| {
                    let offset = fraction * self.edge(s, taper);
                    [offset - PAINT_WIDTH * 0.5, offset + PAINT_WIDTH * 0.5]
                };
                while s < stop {
                    let next = if fraction == 0.
                        || (taper == [0.; 2]
                            || s - self.start >= (12. * taper[0]).max(6.)
                                && self.end - stop >= (12. * taper[1]).max(6.))
                    {
                        stop
                    } else {
                        (s + 2.).min(stop)
                    };
                    self.ribbon(m, [s, next], limits(s), limits(next), 0.015, tint);
                    s = next;
                }
            };
            for side in [-1., 1.] {
                stripe(begin, end, side, LINE);
            }
            if wide {
                stripe(begin, end, 0., 0xf5ae42);
            }
            let mut s = begin;
            while s < end {
                if wide {
                    for side in [-0.5, 0.5] {
                        stripe(s, (s + 3.).min(end), side, PAINT);
                    }
                } else {
                    stripe(s, (s + 2.).min(end), 0., LINE);
                }
                s += if wide { 6. } else { 5. };
            }
        });
    }

    fn zebra(self, m: &mut Mesh, center: f32) {
        let count = ((2. * self.half - 0.4) / 0.9).floor() as usize;
        for i in 0..count {
            let t = (i as f32 - (count as f32 - 1.) * 0.5) * 0.9;
            surface(
                m,
                self.rect(center - 1.5, center + 1.5, t - 0.225, t + 0.225),
                0.02,
                PAINT,
            );
        }
    }

    fn approach(self, m: &mut Mesh, at: f32, direction: f32, taper: [f32; 2]) {
        let center = at + direction * 1.5;
        if (self.start..self.end).contains(&center) {
            self.zebra(m, center);
        }
        // Only the approaching half stops. Traffic drives on the left.
        let side = if self.along == 1 {
            direction
        } else {
            -direction
        };
        let s = at + direction * 4.;
        if !(self.start..self.end).contains(&s) {
            return;
        }
        let edge = side * self.edge(s, taper);
        surface(
            m,
            self.rect(s - 0.2, s + 0.2, edge.min(0.), edge.max(0.)),
            0.02,
            PAINT,
        );
    }

    fn walk_width(self, s: f32, r: &Street, plan: &Plan) -> f32 {
        if r.id == "chuo" && s <= 0. {
            return 1.56; // Meet the Manseibashi parapet.
        }
        let (basic, corner) = match (r.id, r.kind) {
            ("station_lane", _) => return 2.,
            ("loading", _) => return 3.5,
            (_, "arterial") => (3.5, 5.),
            (_, "local") => (2., 3.5),
            (_, "access") => return 2.,
            _ => (1.5, 2.),
        };
        // Give people room to wait on a corner. Between corners leave
        // space for the shop forecourts and fit each side independently.
        let distance = plan
            .junctions
            .iter()
            .filter(|j| j[self.across] == self.center)
            .map(|j| (j[self.along] - s).abs() - j[2])
            .fold(f32::INFINITY, f32::min);
        let t = ((12. - distance) / 10.).clamp(0., 1.);
        basic + (corner - basic) * t * t * (3. - 2. * t)
    }

    pub fn walks(self, m: &mut Mesh, r: &Street, plan: &Plan) {
        let taper = self.transitions(r, plan);
        for side in [-1., 1.] {
            let mut neighbors = Vec::new();
            for site in &plan.buildings {
                let [x, n, u, v] = super::bounds(&site.footprint);
                let [a, b] = [[x, n], [u, v]];
                let face = if side < 0. { b } else { a };
                let clear = (face[self.across] - self.center) * side - self.half;
                if (0. ..5.).contains(&clear) {
                    neighbors.push((a[self.along] - 3. ..=b[self.along] + 3., clear));
                }
            }
            let limits = |s| {
                let edge = self.half * side;
                let width = neighbors
                    .iter()
                    .filter(|(span, _)| span.contains(&s))
                    .fold(self.walk_width(s, r, plan), |w, (_, distance)| {
                        w.min(*distance)
                    });
                let back = side * (self.edge(s, taper) + EDGE_INSET + width);
                [edge.min(back), edge.max(back)]
            };
            let mut a = self.start;
            let mut lo = limits(a);
            while a < self.end {
                let b = (a + 3.).min(self.end);
                let hi = limits(b);
                self.ribbon(m, [a, b], lo, hi, -0.022, super::PAVING);
                a = b;
                lo = hi;
            }
        }
    }
}
