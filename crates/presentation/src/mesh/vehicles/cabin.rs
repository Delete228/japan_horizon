use super::*;

// The outer edges of the left/right windscreen, roof and hatch. Window
// divisions pair independent positions along the sill and the roof so that
// raked pillars do not turn into vertical slats.
pub(super) struct Cabin {
    pub front: Mm,
    pub rear: Mm,
    pub roof: &'static [Mm],
    pub pillars: &'static [[i32; 2]],
    pub frame: u32,
    pub roof_color: u32,
    pub race: bool,
}

fn reflect([x, y, z]: Mm, s: i32) -> Mm {
    [x * s, y, z]
}

fn mix(a: Mm, b: Mm, t: i32) -> Mm {
    std::array::from_fn(|i| a[i] + (b[i] - a[i]) * t / 1000)
}

impl Cabin {
    pub(super) fn build(&self, m: &mut Mesh) {
        let head = self.roof[0];
        let tail = *self.roof.last().unwrap();
        for s in SIDES {
            let mut prev = [self.front, head];
            for (i, [low, high]) in self.pillars.iter().enumerate() {
                let base = mix(self.front, self.rear, *low);
                let tip = mix(head, tail, *high);
                let points = [prev[0], base, tip, prev[1]].map(|p| reflect(p, s));
                let last = i + 1 == self.pillars.len();
                if i % 2 == 0 {
                    quad(m, points, if i == 0 || last { self.frame } else { TRIM });
                } else {
                    window(m, points, [s, 0, 0], i == 1, self.race);
                }
                prev = [base, tip];
            }
            for edge in self.roof.windows(2) {
                let eave = |p: Mm| {
                    let [x, y, z] = reflect(p, s);
                    let base = mix(head, tail, (z - head[2]) * 1000 / (tail[2] - head[2]));
                    [
                        [s * base[0], base[1] - 2, z],
                        [x, y + 12, z],
                        [x - s * 61, y + 29, z],
                        [0, y + 35, z],
                    ]
                };
                let a = eave(edge[0]);
                let b = eave(edge[1]);
                for (j, f) in [0.72, 0.93, 1.04].into_iter().enumerate() {
                    quad(
                        m,
                        [a[j], b[j], b[j + 1], a[j + 1]],
                        shade(self.roof_color, f),
                    );
                }
            }
        }
        for (bottom, top, dir) in [(self.front, head, -1), (self.rear, tail, 1)] {
            let points = [reflect(bottom, -1), bottom, top, reflect(top, -1)];
            window(m, points, [0, 1, dir], true, self.race);
            // Close the space between the flat glass header and crowned roof.
            for s in SIDES {
                let [x, y, z] = reflect(top, s);
                let p = [x, y, z];
                let edge = [
                    [x, y + 12, z],
                    [x - s * 61, y + 29, z],
                    [0, y + 35, z],
                    [0, y, z],
                ];
                for pair in edge.windows(2) {
                    m.tri(metres(p), metres(pair[0]), metres(pair[1]), self.roof_color);
                }
            }
            for s in SIDES {
                bar(m, reflect(bottom, s), reflect(top, s), 30, 36, self.frame);
            }
        }
    }
}

// Opaque, layered tint for a single-pass renderer. Bake the visible cabin
// silhouettes directly in each pane. The dark dashboard, buckets, harness
// bar, rear-view mirror and wipers read through the sky reflection.
fn window(m: &mut Mesh, p: [Mm; 4], normal: Mm, seats: bool, race: bool) {
    let [a, b, c, d] = p;
    let [sx, _, sz] = normal;
    let point = |u, v, t: i32| {
        let q = mix(mix(a, b, u), mix(d, c, u), v);
        std::array::from_fn(|i| q[i] + normal[i] * t)
    };
    let patch = |m: &mut Mesh, [u, v, r, t]: [i32; 4], offset, c| {
        quad(
            m,
            [
                point(u, v, offset),
                point(r, v, offset),
                point(r, t, offset),
                point(u, t, offset),
            ],
            c,
        );
    };
    quad(m, p, INK);
    let ll = if sx == 0 { 34 } else { 47 };
    let top = if race { 0x384e66 } else { 0x516880 };
    let low = if sx == 0 { 0x2d4254 } else { 0x203144 };
    gradient(
        m,
        [
            point(ll, 53, 5),
            point(1000 - ll, 53, 5),
            point(1000 - ll, 939, 5),
            point(ll, 939, 5),
        ],
        [low, low, top, top],
    );
    if seats {
        let positions = if sx == 0 { &[266, 734][..] } else { &[770][..] };
        let width = if sx == 0 { 84 } else { 76 };
        for &x in positions {
            let top = if sz == 1 { 451 } else { 625 };
            let left = x - width;
            let right = x + width;
            quad(
                m,
                [
                    point(left - 51, 98, 8),
                    point(right + 48, 98, 8),
                    point(right, top - 202, 8),
                    point(left, top - 202, 8),
                ],
                0x26384b,
            );
            patch(m, [left, top - 202, right, top - 57], 9, 0x273849);
            quad(
                m,
                [
                    point(left, top - 58, 9),
                    point(right, top - 58, 9),
                    point(right - 20, top, 9),
                    point(left + 20, top, 9),
                ],
                0x253348,
            );
            patch(
                m,
                [left + 24, top - 59, right - 24, top - 29],
                10,
                if race { 0x995048 } else { 0x374961 },
            );
        }
    }
    if race && sz == 1 {
        for (u, r) in [(102, 860), (860, 102)] {
            quad(
                m,
                [
                    point(u, 95, 11),
                    point(u + 33, 95, 11),
                    point(r + 33, 890, 11),
                    point(r, 890, 11),
                ],
                0x617286,
            );
        }
    }
    if sz == 1 && !race {
        for y in [219, 365, 511, 657] {
            patch(m, [65, y, 935, y + 5], 12, 0x394859);
        }
        quad(
            m,
            [
                point(400, 90, 14),
                point(890, 155, 14),
                point(890, 177, 14),
                point(400, 113, 14),
            ],
            INK,
        );
    }
    if sz == -1 {
        patch(m, [58, 54, 942, 138], 10, 0x1c2838);
        // Upper rim and spokes of the wheel just above the dash.
        let wheel = |i: i32, r: i32| {
            let a = i as f32 * TAU / 24.;
            point(
                731 + (r as f32 * a.cos()).round() as i32,
                136 + (r as f32 * 2.1 * a.sin()).round() as i32,
                11,
            )
        };
        for i in 0..12 {
            quad(
                m,
                [
                    wheel(i, 99),
                    wheel(i + 1, 99),
                    wheel(i + 1, 85),
                    wheel(i, 85),
                ],
                0x152032,
            );
        }
        patch(m, [637, 150, 821, 181], 11, 0x152032);
        patch(m, [429, 753, 571, 837], 12, TRIM);
        patch(m, [492, 835, 508, 935], 12, TRIM);
        for x in [91, 504] {
            quad(
                m,
                [
                    point(x, 81, 13),
                    point(x + 381, 152, 13),
                    point(x + 381, 170, 13),
                    point(x, 102, 13),
                ],
                INK,
            );
        }
    }
    let glint = if sx == 0 { 0x637d94 } else { 0x50697f };
    quad(
        m,
        [
            point(92, 930, 15),
            point(251, 930, 15),
            point(477, 715, 15),
            point(389, 715, 15),
        ],
        glint,
    );
    quad(
        m,
        [
            point(61, 703, 15),
            point(63, 752, 15),
            point(935, 892, 15),
            point(935, 866, 15),
        ],
        shade(glint, 0.88),
    );
}
