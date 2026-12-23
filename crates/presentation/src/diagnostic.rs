//! Diagnostic drawings are projected onto the HUD so they remain visible through bodywork.
use super::mesh::Mesh;
use glam::{Mat4, Vec2, Vec3};
use simulation::Simulation;
use std::collections::VecDeque;

#[derive(Default)]
pub struct Trail(VecDeque<(u64, Vec3)>);

impl Trail {
    pub fn sample(&mut self, tick: u64, position: Vec3) {
        if let Some(&(last, prev)) = self.0.back() {
            if tick < last || tick - last > 120 || prev.distance(position) > 15. {
                self.0.clear();
            } else if tick - last < 10 {
                return;
            }
        }
        while self.0.front().is_some_and(|(t, _)| tick - t >= 1200) {
            self.0.pop_front();
        }
        self.0.push_back((tick, position));
    }

    pub fn draw(&self, m: &mut Mesh, sim: &Simulation, vp: Mat4, deck: Mat4, w: f32, h: f32) {
        let screen = |p: Vec3| {
            let q = vp * p.extend(1.);
            (q.w > 0. && q.z >= 0. && q.z <= q.w)
                .then(|| Vec2::new(w * (1. + q.x / q.w), h * (1. - q.y / q.w)) * 0.5)
        };
        let mut line = |a, b, tint: u32, thickness: f32| {
            let (Some(a), Some(b)) = (screen(a), screen(b)) else {
                return;
            };
            let n = (b - a).normalize_or_zero().perp() * thickness * h / 720.;
            m.quad(
                [a - n, b - n, b + n, a + n].map(|p| p.extend(0.).to_array()),
                tint,
            );
        };
        let path = self.0.iter().map(|(_, p)| *p);
        for (a, b) in path.clone().zip(path.skip(1)) {
            line(a, b, 0x5eeaff, 1.5);
        }
        let local = |x, y, z| deck.transform_point3(Vec3::new(x, y, z));
        let [rear, front, half] = sim.car.body_bounds();
        for s in [-1., 1.] {
            line(
                local(s * half, 0.08, -front),
                local(s * half, 0.08, -rear),
                0xffcc77,
                1.,
            );
        }
        for end in [rear, front] {
            line(
                local(-half, 0.08, -end),
                local(half, 0.08, -end),
                0xffcc77,
                1.,
            );
        }
        for (i, wheel) in sim.car.wheels.iter().enumerate() {
            let [x, forward] = sim.car.hub_offset(i);
            let z = -forward;
            let a = local(x, 0.12, z);
            line(a, local(x, 0.12 + wheel.load / 4100., z), 0x69ffaf, 2.);
            line(
                a,
                local(
                    x + wheel.lateral_force / 2400.,
                    0.12,
                    z - wheel.longitudinal_force / 2400.,
                ),
                0xff6057,
                2.5,
            );
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn history_is_bounded_and_resets_on_restore() {
        let mut trail = Trail::default();
        for t in 0..10000 {
            trail.sample(t, Vec3::ZERO);
        }
        assert_eq!(trail.0.len(), 120);
        trail.sample(0, Vec3::ZERO);
        assert_eq!(trail.0.len(), 1);
    }
}
