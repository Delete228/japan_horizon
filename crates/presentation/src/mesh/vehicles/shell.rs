use super::*;

// Z, half width at the doors, shoulder height, hood/deck height, sill height.
// The upper contour is continuous across the wells. The side skin ends at
// the flare and turns into a dark liner, leaving a real hole for the tire.
pub(super) struct Shell {
    pub sections: &'static [[i32; 5]],
    pub paint: u32,
    pub lip: u32,
    pub rocker: u32,
}

impl Shell {
    pub(super) fn shadow(&self, m: &mut Mesh) {
        let mut prev: Option<[Mm; 2]> = None;
        for &[z, w, ..] in self.sections {
            let next = [[-w + 32, 20, z], [w - 32, 20, z]];
            if let Some([a, b]) = prev {
                quad(m, [a, b, next[1], next[0]], 0x282634);
            }
            prev = Some(next);
        }
    }

    fn section(&self, z: i32) -> [i32; 5] {
        let idx = self.sections.partition_point(|p| p[0] < z).max(1);
        let a = self.sections[idx - 1];
        let b = self.sections[idx];
        std::array::from_fn(|i| a[i] + (b[i] - a[i]) * (z - a[0]) / (b[0] - a[0]))
    }

    // Stripes and ducts follow the actual crowned deck through section
    // changes. Short strips keep a thin overlay clear at the fender creases.
    pub(super) fn stripe(&self, m: &mut Mesh, s: i32, start: Mm, end: Mm, offset: i32, tint: u32) {
        let [z0, l0, r0] = start;
        let [z1, l1, r1] = end;
        let n = (z1 - z0) / 55 + 1;
        let row = |i: i32| {
            let z = z0 + (z1 - z0) * i / n;
            let [_, w, h, y, _] = self.section(z);
            let sample = |x: i32| {
                let height = if x <= w - 173 {
                    y + 3 * (h - y) * x / (4 * (w - 173))
                } else if x <= w - 68 {
                    h + (y - h) * (w - 68 - x) / 420
                } else if x <= w - 20 {
                    h - 13 * (x - w + 68) / 48
                } else {
                    h - 13 - 41 * (x - w + 20) / 20
                };
                [s * x, height + offset, z]
            };
            [
                sample(l0 + (l1 - l0) * i / n),
                sample(r0 + (r1 - r0) * i / n),
            ]
        };
        for i in 0..n {
            let [a, b] = row(i);
            let [c, d] = row(i + 1);
            quad(m, [a, b, d, c], tint);
        }
    }

    pub(super) fn build(&self, m: &mut Mesh, base: Base, offset_mm: i32) {
        let setup = base.setup();
        let flare = (500. * setup.body_width_m).round() as i32;
        // Opposite wheels on one axle share a well profile. Staggered tires
        // need different hub heights, arch cuts and suspension clearance.
        let wells = [0, 2].map(|i| {
            let z = (-1000. * Car::setup_hub_offset(&setup, i)[1]).round() as i32 - offset_mm;
            let radius = (1000. * setup.tire_radius(i)).round() as i32;
            let gap = radius
                + match base {
                    Base::Suv => 136,
                    Base::Rally => 84,
                    Base::Supercar => 58,
                    _ => 72,
                };
            let outer = gap + if base == Base::Suv { 62 } else { 39 };
            (z, radius, gap, outer)
        });
        let first = self.sections[0][0];
        let last = self.sections.last().unwrap()[0];
        let mut cuts: Vec<_> = self.sections.iter().map(|s| s[0]).collect();
        for (hub, _, _, outer) in wells {
            for i in 0..=16 {
                let angle = i as f32 * TAU / 32.;
                cuts.push(hub + (angle.cos() * outer as f32).round() as i32);
            }
        }
        cuts.sort_unstable();
        cuts.dedup();
        for s in SIDES {
            let bonnet = |[z, w, h, y, _]: [i32; 5]| {
                [
                    [s * w, h - 54, z],
                    [s * (w - 20), h - 13, z],
                    [s * (w - 68), h, z],
                    [s * (w - 173), h + (y - h) / 4, z],
                    [0, y, z],
                ]
            };
            for pair in cuts.windows(2) {
                let a = self.section(pair[0]);
                let b = self.section(pair[1]);
                let p = bonnet(a);
                let q = bonnet(b);
                let start = m.verts.len();
                for (i, f) in [0.88, 1.08, 1.02, 0.98].into_iter().enumerate() {
                    quad(m, [p[i], q[i], q[i + 1], p[i + 1]], shade(self.paint, f));
                }
                m.tile(start, jh_art::PAINT, 1.8);
                let well = wells.into_iter().find(|&(z, _, _, outer)| {
                    (pair[0] - z).abs() <= outer && (pair[1] - z).abs() <= outer
                });
                if let Some((hub, radius, gap, outer)) = well {
                    let arch = |[z, w, _, _, _]: [i32; 5]| {
                        let delta = z - hub;
                        let rise = ((outer * outer - delta * delta) as f32).sqrt().round() as i32;
                        // Extra bump clearance at the crown keeps the combined
                        // braking and cornering stroke clear of the rally liner.
                        let height = gap + if base == Base::Rally { 18 } else { 0 };
                        let y = radius + rise * height / outer;
                        let u = hub + delta * gap / outer;
                        [
                            [s * w, radius + rise, z],
                            [
                                s * (flare - 6),
                                y + rise * 11 / outer,
                                u + delta * 11 / outer,
                            ],
                            [s * flare, y, u],
                            [s * 390, y, u],
                        ]
                    };
                    let l = arch(a);
                    let r = arch(b);
                    self.skin(m, [l[0], r[0], q[0], p[0]]);
                    let f = 0.79 + 0.25 * (l[0][1] - radius) as f32 / outer as f32;
                    for (i, tint) in [shade(self.lip, f), shade(self.lip, 0.61), 0x10111b]
                        .into_iter()
                        .enumerate()
                    {
                        quad(m, [l[i], r[i], r[i + 1], l[i + 1]], tint);
                    }
                    quad(
                        m,
                        [
                            l[3],
                            r[3],
                            [s * 390, radius - 68, r[3][2]],
                            [s * 390, radius - 68, l[3][2]],
                        ],
                        0x0c0f15,
                    );
                    for edge in [l, r] {
                        if (edge[0][2] - hub).abs() != outer {
                            continue;
                        }
                        let floor = self.section(edge[0][2])[4];
                        for (i, tint) in [shade(self.lip, 0.77), shade(self.lip, 0.6), INK]
                            .into_iter()
                            .enumerate()
                        {
                            let low = |[x, _, z]: Mm| [x, floor, z];
                            quad(
                                m,
                                [edge[i], edge[i + 1], low(edge[i + 1]), low(edge[i])],
                                tint,
                            );
                        }
                    }
                } else {
                    let lower = |[z, w, _, _, floor]: [i32; 5]| {
                        [
                            [s * w, floor + 67, z],
                            [s * (w - 24), floor, z],
                            [0, floor, z],
                        ]
                    };
                    let [u, v, w] = lower(a);
                    let [x, y, z] = lower(b);
                    self.skin(m, [u, x, q[0], p[0]]);
                    quad(m, [u, x, y, v], self.rocker);
                    quad(m, [v, y, z, w], INK);
                }
            }
            for end in [first, last] {
                let a = self.section(end);
                let top = bonnet(a);
                let mid = [0, a[4], end];
                let corner = [s * (a[1] - 24), a[4], end];
                let tint = shade(self.paint, if end < 0 { 0.88 } else { 0.8 });
                for pair in top.windows(2) {
                    m.tri(metres(mid), metres(pair[0]), metres(pair[1]), tint);
                }
                quad(m, [mid, corner, [s * a[1], a[4] + 67, end], top[0]], tint);
            }
        }
    }

    fn skin(&self, m: &mut Mesh, points: [Mm; 4]) {
        let low = shade(self.paint, 0.68);
        let high = shade(self.paint, 0.94);
        gradient(m, points, [low, low, high, high]);
    }
}
