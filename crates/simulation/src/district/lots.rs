//! The renderer and collision solver share these footprints and post locations.
use super::{District, EAST, NORTH, Plot, Rail, RoadKind, SOUTH, WEST};

impl District {
    pub(super) fn populate(&mut self) {
        let corners = [[WEST, NORTH], [EAST, NORTH], [EAST, SOUTH], [WEST, SOUTH]];
        for i in 0..4 {
            let [x, z] = corners[i];
            let [u, v] = corners[(i + 1) % 4];
            let n = ((x - u).abs() + (z - v).abs()) as usize * 4;
            let at = |k: f32| [x + (u - x) * k / n as f32, z + (v - z) * k / n as f32];
            let mut start = None;
            for k in 0..=n {
                let [mx, mz] = at(k as f32 + 0.5);
                let solid = k < n && self.clearance(mx, mz) > 0.;
                if let Some(a) = start
                    && (!solid || k - a >= 48)
                {
                    self.fences.push(Rail {
                        a: at(a as f32),
                        b: at(k as f32),
                        kind: RoadKind::OldTown,
                    });
                    start = None;
                }
                if solid && start.is_none() {
                    start = Some(k);
                }
            }
        }
        let mut seed = 21973u32;
        let mut roll = || {
            seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
            (seed >> 8) as usize
        };
        for road in &self.roads {
            if road.kind == RoadKind::Proving {
                continue;
            }
            let rural = matches!(
                road.kind,
                RoadKind::Rural | RoadKind::Gravel | RoadKind::Hill
            );
            let [x, z] = road.a;
            let (dx, dz) = (road.b[0] - x, road.b[1] - z);
            let len = dx.hypot(dz);
            let n = if rural {
                1
            } else {
                (len / 21.).round() as usize
            };
            for k in 0..n {
                let t = (k as f32 + 0.5) / n as f32;
                for side in [-1., 1.] {
                    let id = roll();
                    if rural && id % 5 != 0 {
                        continue;
                    }
                    let facing = [-side * dz / len, side * dx / len];
                    let width = if rural {
                        9. + (roll() % 6) as f32
                    } else if road.half_width < 5. {
                        9. + (roll() % 5) as f32
                    } else {
                        12. + (roll() % 8) as f32
                    };
                    let setback = if rural {
                        6. + (roll() % 38) as f32
                    } else {
                        4. + (roll() % 4) as f32
                    };
                    let dist = road.half_width + 0.5 * width + setback;
                    let cx = x + t * dx - facing[0] * dist;
                    let cz = z + t * dz - facing[1] * dist;
                    let radius = width * 0.71;
                    let edge = Self::town_boundary(cx, cz).0;
                    if (if rural {
                        edge < radius + 2.
                    } else {
                        edge > -radius - 3.
                    }) || self.clearance(cx, cz) < radius + 0.8
                        || self.plots.iter().any(|p| {
                            (p.centre[0] - cx).hypot(p.centre[1] - cz)
                                < 0.62 * (width + p.width) + 1.8
                        })
                    {
                        continue;
                    }
                    self.plots.push(Plot {
                        centre: [cx, cz],
                        facing,
                        width,
                        id,
                        kind: road.kind,
                    });
                }
            }
        }
        // Infill on deep blocks. A service lane fits behind every shop.
        // Align small houses with the nearest street, leaving room to turn.
        let mut remaining = 55;
        for _ in 0..850 {
            let x = WEST + 18. + (roll() % 622) as f32;
            let z = NORTH + 18. + (roll() % 444) as f32;
            let width = 8. + (roll() % 4) as f32;
            if self.clearance(x, z) < 20.
                || self.plots.iter().any(|p| {
                    (x - p.centre[0]).hypot(z - p.centre[1]) < (width + p.width) * 0.71 + 6.
                })
            {
                continue;
            }
            let (road, _) = self.nearest(x, z);
            let (dx, dz) = (road.b[0] - road.a[0], road.b[1] - road.a[1]);
            let normal = if (x - road.a[0]) * dz - (z - road.a[1]) * dx > 0. {
                -1.
            } else {
                1.
            };
            let length = dx.hypot(dz) * normal;
            self.plots.push(Plot {
                centre: [x, z],
                facing: [dz / length, -dx / length],
                width,
                id: roll(),
                kind: RoadKind::OldTown,
            });
            remaining -= 1;
            if remaining == 0 {
                break;
            }
        }
        for rail in &self.rails {
            let (dx, dz) = (rail.b[0] - rail.a[0], rail.b[1] - rail.a[1]);
            let len = dx.hypot(dz);
            if len < 6. {
                continue;
            }
            let x = (rail.b[0] + rail.a[0]) * 0.5;
            let z = (rail.b[1] + rail.a[1]) * 0.5;
            if Self::town_boundary(x, z).0 > -2. {
                continue;
            }
            for sign in [1., -1.] {
                let cx = x + dz * sign * 0.5 / len;
                let cz = z - dx * sign * 0.5 / len;
                if self.clearance(cx, cz) > 0.25
                    && self.posts.iter().all(|&[a, b]| (a - cx).hypot(b - cz) > 4.)
                {
                    self.posts.push([cx, cz]);
                    break;
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::Simulation;

    #[test]
    fn plots_posts_and_perimeter_leave_the_streets_clear() {
        let sim = Simulation::default();
        let map = &sim.track.district;
        for p in &map.plots {
            assert!(map.clearance(p.centre[0], p.centre[1]) > p.width * 0.7072);
            assert!((p.facing[0].hypot(p.facing[1]) - 1.).abs() < 1e-5);
        }
        for &[x, z] in &map.posts {
            assert!(District::in_town(x, z));
            assert!(map.clearance(x, z) > 0.2);
        }
        for fence in &map.fences {
            let [x, z] = fence.a;
            for k in 0..=10 {
                let t = k as f32 * 0.1;
                assert!(map.clearance(x + t * (fence.b[0] - x), z + t * (fence.b[1] - z)) >= -0.13);
            }
        }
    }
}
