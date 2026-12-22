//! Breakaway scenery lives in the open areas. The permanent fences protect
//! the water, rail decks and the outer edge of the simulated terrain.
use super::{Car, District, Rail, RoadKind, collision};

#[derive(Clone, Copy, Debug)]
pub struct Prop {
    pub centre: [f32; 2],
    /// Vector from the middle of a guardrail panel to its end. Zero for trees.
    pub half: [f32; 2],
}

#[derive(Clone, Copy, Debug, Default)]
pub struct Impact {
    pub tick: Option<u64>,
    pub direction: [f32; 2],
}

impl District {
    // Fixed street obstacles in meters, given as center X/Z and half extents.
    pub const METRO: [f32; 4] = [-594., -546., 2.15, 5.4];
    pub const PLAZA: [f32; 4] = [-634., -816., 3.4, 3.4];

    pub fn rail_piers(&self) -> impl Iterator<Item = f32> + '_ {
        (0..48)
            .map(|i| -362. - 24. * i as f32)
            .filter(|&z| self.clearance(Self::RAIL_X, z) > 3.)
    }

    pub(super) fn scenery(&mut self) {
        self.fixtures.extend([Self::METRO, Self::PLAZA]);
        let piers: Vec<_> = self
            .rail_piers()
            .map(|z| [Self::RAIL_X, z, 1.3, 1.6])
            .collect();
        self.fixtures.extend(piers);
        // Properties in the commercial blocks have solid footprints. Connect
        // their back streets to the original town through its north edge.
        self.fences
            .retain(|f| !(f.a[1] == super::NORTH && f.b[1] == super::NORTH));
        self.perimeter(&[
            [-980., -295.],
            [-980., -690.],
            [-1660., -690.],
            [-1660., -1490.],
            [-322., -1490.],
            [-322., -295.],
        ]);
        self.perimeter(&[
            [-3490., -1840.],
            [-2700., -1840.],
            [-2700., -120.],
            [-3490., -120.],
            [-3490., -1840.],
        ]);
        // Orchard windbreaks and three small groves behind the tide line.
        for (x, z, dx, dz, n) in [
            (-3457., -1750., 640., 86., 38),
            (-3450., -970., 715., 52., 60),
            (-3420., -350., 640., 95., 52),
            (-3322., -1460., 64., 940., 70),
            (-2960., -1700., 50., 1450., 103),
            (-2810., -1220., 120., 1020., 74),
            (-2420., -3270., 360., 100., 52),
            (-1530., -3270., 210., 100., 31),
            (-780., -3270., 290., 100., 36),
        ] {
            for i in 0..n {
                let u = x + dx * ((i * 53 + 17) % 107) as f32 / 107.;
                let v = z + dz * ((i * 83 + 31) % 113) as f32 / 113.;
                if self.clearance(u, v) > 10.
                    && !self
                        .plots
                        .iter()
                        .any(|p| (p.centre[0] - u).hypot(p.centre[1] - v) < p.width * 0.72 + 3.)
                {
                    self.props.push(Prop {
                        centre: [u, v],
                        half: [0.; 2],
                    });
                }
            }
        }
        // Short panels can fall individually, leaving room to turn back
        // onto the same lane. Keep the loose shortcuts entirely open.
        for rail in &self.rails {
            if rail.kind != RoadKind::Fields {
                continue;
            }
            let [x, z] = rail.a;
            let (dx, dz) = (rail.b[0] - x, rail.b[1] - z);
            let len = dx.hypot(dz);
            if len < 3. {
                continue;
            }
            let n = (len / 6.).ceil();
            for i in 0..n as usize {
                let t = (i as f32 + 0.5) / n;
                let centre = [x + t * dx, z + t * dz];
                if Self::loose_bounds(centre[0], centre[1]).0 < -6. {
                    self.props.push(Prop {
                        centre,
                        half: [dx * 0.5 / n, dz * 0.5 / n],
                    });
                }
            }
        }
    }

    fn perimeter(&mut self, corners: &[[f32; 2]]) {
        for pair in corners.windows(2) {
            let [x, z] = pair[0];
            let [u, v] = pair[1];
            let count = (x - u).hypot(z - v) as usize;
            let at = |i: usize| {
                let t = i as f32 / count as f32;
                [x + (u - x) * t, z + (v - z) * t]
            };
            let mut start = 0;
            for i in 0..=count {
                let [cx, cz] = at(i);
                // Only gaps within a meter matter for a fence opening.
                let blocked = self
                    .index
                    .near(cx, cz)
                    .iter()
                    .any(|&j| self.roads[j].gap(cx, cz) < 1.);
                if blocked || i == count || i - start == 15 {
                    let end = if blocked { i.saturating_sub(1) } else { i };
                    if end > start {
                        self.fences.push(Rail {
                            a: at(start),
                            b: at(end),
                            kind: RoadKind::Fields,
                            flyover: false,
                        });
                    }
                    start = i;
                }
            }
        }
    }

    pub(crate) fn break_away(&self, c: &mut Car, tick: u64, states: &mut [Impact]) {
        let (sin, cos) = c.yaw.sin_cos();
        let [rear, front, width] = collision::bounds(c);
        let mid = (rear + front) * 0.5;
        let half = (front - rear) * 0.5;
        for (prop, state) in self.props.iter().zip(states) {
            let dx = prop.centre[0] - c.x;
            let dz = prop.centre[1] - c.z;
            let d2 = dx * dx + dz * dz;
            if state.tick.is_some() {
                if d2 > 240. * 240. {
                    *state = Impact::default();
                }
                continue;
            }
            if d2 > 49. {
                continue;
            }
            let (f, r) = (dx * sin - dz * cos - mid, dx * cos + dz * sin);
            let [hx, hz] = prop.half;
            let (a, b) = (hx * sin - hz * cos, hx * cos + hz * sin);
            // Separating axes of the car and a short thickened segment.
            let radius = if prop.half == [0.; 2] { 0.26 } else { 0.12 };
            if f.abs() > half + a.abs() + radius
                || r.abs() > width + b.abs() + radius
                || (f * b - r * a).abs() > half * b.abs() + width * a.abs() + radius * a.hypot(b)
            {
                continue;
            }
            let speed = c.speed.hypot(c.side_speed);
            if speed < 0.3 {
                continue;
            }
            state.tick = Some(tick);
            state.direction = [
                (c.speed * sin + c.side_speed * cos) / speed,
                (c.side_speed * sin - c.speed * cos) / speed,
            ];
            let keep = if prop.half == [0.; 2] { 0.94 } else { 0.974 };
            c.speed *= keep;
            c.side_speed *= keep;
        }
    }
}

#[cfg(test)]
mod tests {
    use crate::{RoadKind, Simulation};
    use model::Input;
    #[test]
    fn crossing_a_field_fells_both_kinds_and_reentry_restores_them() {
        let mut s = Simulation::default();
        let track = s.track.clone();
        for tree in [true, false] {
            let (id, p) = track
                .district
                .props
                .iter()
                .enumerate()
                .find(|(_, p)| (p.half == [0.; 2]) == tree)
                .unwrap();
            let [x, z] = p.centre;
            let yaw = if tree { 0. } else { p.half[1].atan2(p.half[0]) };
            s.restart_at(
                track.district_point(x - 6. * yaw.sin(), z + 6. * yaw.cos(), yaw),
                22.,
            );
            for _ in 0..44 {
                s.tick(Input::default());
            }
            assert!(s.impacts[id].tick.is_some());
            assert!(s.car.speed > 12.);
            if tree {
                assert_eq!(s.track.district.wheel_surfaces(&s.car), [1.; 4]);
            }
            s.car.x -= 290.;
            track.district.break_away(&mut s.car, 45, &mut s.impacts);
            assert_eq!(s.impacts[id].tick, None);
        }
        s.travel(RoadKind::Arcade, 0.);
        assert!(s.impacts.iter().all(|i| i.tick.is_none()));
    }
}
