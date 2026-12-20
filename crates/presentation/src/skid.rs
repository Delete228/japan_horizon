//! Tire contact ribbons in world space. Sampling and decay use simulation time.
use super::Vertex;
use glam::{Mat4, Vec3};
use simulation::{Car, Simulation};
use std::collections::VecDeque;

const CAPACITY: usize = 2048;
pub(super) const MAX_VERTICES: usize = CAPACITY * 6;
const LIFETIME: u64 = (60. / model::STEP) as u64;

#[derive(Clone, Copy)]
struct Edge {
    center: Vec3,
    half: Vec3,
    strength: f32,
}

struct Segment {
    a: Edge,
    b: Edge,
    tick: u64,
}

pub(super) struct Skids {
    segments: VecDeque<Segment>,
    previous: [Option<Edge>; 4],
    last: Option<(u64, Vec3)>,
}

impl Default for Skids {
    fn default() -> Self {
        Self {
            segments: VecDeque::with_capacity(CAPACITY),
            previous: [None; 4],
            last: None,
        }
    }
}

fn ramp(x: f32, start: f32, end: f32) -> f32 {
    let t = ((x - start) / (end - start)).clamp(0., 1.);
    t * t * (3. - 2. * t)
}

fn contact(c: &Car, deck: Mat4, i: usize, loose: f32) -> Option<Edge> {
    let wheel = &c.wheels[i];
    let [right, forward] = c.hub_offset(i);
    let u = c.speed - c.yaw_rate * right;
    let v = c.side_speed + c.yaw_rate * forward;
    let speed = u.hypot(v);
    if wheel.load <= 0. || loose >= 1. || speed < 0.75 {
        return None;
    }
    // Keep ordinary cornering and rolling quiet. Either lateral scrub or
    // wheelspin and lockup can leave rubber, even with no driver input.
    let lateral = ramp(wheel.slip.abs(), 0.12, 0.32) * ramp(speed, 2., 8.);
    let longitudinal = ramp(wheel.longitudinal_slip.abs(), 0.18, 0.7) * ramp(speed, 0.75, 4.);
    let strength = lateral.max(longitudinal) * ramp(wheel.load, 0., 1800.) * (1. - loose);
    Some(Edge {
        // Clear the baked asphalt on the deck tangent shared by the wheels.
        center: deck.transform_point3(Vec3::new(right, 0.032, -forward)),
        // Across the patch velocity, so broadside slides keep their width.
        half: deck.transform_vector3(Vec3::new(u, 0., v)) * (0.115 / speed),
        strength,
    })
}

impl Skids {
    fn sample(&mut self, sim: &Simulation, deck: Mat4) {
        let tick = sim.ticks;
        let position = deck.w_axis.truncate();
        if let Some((last, p)) = self.last {
            if tick < last || (tick == last && position != p) {
                self.segments.clear();
                self.previous.fill(None);
            } else if tick - last < 4 {
                return;
            } else if tick - last > 12 || position.distance_squared(p) > 25. {
                self.previous.fill(None);
            }
        }
        self.last = Some((tick, position));
        let loose = sim.track.district.wheel_surfaces(&sim.car);
        for (i, coverage) in loose.into_iter().enumerate() {
            let next = contact(&sim.car, deck, i, coverage);
            let prev = std::mem::replace(&mut self.previous[i], next);
            let (Some(a), Some(b)) = (prev, next) else {
                continue;
            };
            if a.strength.max(b.strength) < 0.01
                || a.half.dot(b.half) <= 0.
                || a.center.distance_squared(b.center) < 0.0004
            {
                continue;
            }
            if self.segments.len() == CAPACITY {
                self.segments.pop_front();
            }
            self.segments.push_back(Segment { a, b, tick });
        }
    }

    pub fn draw(&mut self, out: &mut Vec<Vertex>, sim: &Simulation, deck: Mat4) {
        self.sample(sim, deck);
        while self
            .segments
            .front()
            .is_some_and(|s| sim.ticks - s.tick >= LIFETIME)
        {
            self.segments.pop_front();
        }
        let position = deck.w_axis.truncate();
        for (index, s) in self.segments.iter().rev().enumerate() {
            let d2 = position.distance_squared(s.b.center);
            if d2 >= 80. * 80. {
                continue;
            }
            // Soften eviction even during long sessions on the same skidpad.
            let age = (sim.ticks - s.tick) as f32 / LIFETIME as f32;
            let strength = (1. - ramp(age, 0., 1.))
                * (1. - ramp(index as f32 / CAPACITY as f32, 0.75, 1.))
                * (1. - ramp(d2, 45. * 45., 80. * 80.));
            let vertices = |edge: Edge| {
                [-1., 1.].map(|side| Vertex {
                    p: (edge.center + side * edge.half).to_array(),
                    color: [0.08, 0.075, 0.12],
                    layer: 1,
                    uv: [side, strength * edge.strength],
                    material: 0,
                })
            };
            let [a, b] = vertices(s.a);
            let [c, d] = vertices(s.b);
            out.extend([a, b, d, a, d, c]);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::contact_plane;
    use model::Input;
    use simulation::{District, RoadKind};

    #[test]
    fn a_real_rear_lock_leaves_paired_tracks_on_the_bridge_ramp() {
        let mut sim = Simulation::default();
        sim.teleport(48., 24.);
        let mut marks = Skids::default();
        for _ in 0..36 {
            sim.tick(Input::default());
            marks.sample(&sim, contact_plane(&sim));
        }
        assert!(marks.segments.is_empty());
        for _ in 0..48 {
            sim.tick(Input {
                handbrake: 1.,
                ..Default::default()
            });
            marks.sample(&sim, contact_plane(&sim));
        }
        assert!(marks.segments.len() >= 4);
        let local = contact_plane(&sim).inverse();
        for (segment, wheel) in marks.segments.iter().rev().zip([3, 2]) {
            let [right, forward] = sim.car.hub_offset(wheel);
            let p = local.transform_point3(segment.b.center);
            assert!((p.x - right).abs() < 0.03 && (p.z + forward).abs() < 0.8);
            assert!((p.y - 0.032).abs() < 0.01 && segment.b.strength > 0.1);
        }
    }

    #[test]
    fn broadside_contact_requires_pavement_and_load() {
        let mut sim = Simulation::default();
        sim.travel(RoadKind::Hill, 0.);
        let deck = contact_plane(&sim);
        sim.car.side_speed = 13.;
        sim.car.wheels[0].slip = -1.2;
        let edge = contact(&sim.car, deck, 0, 0.).unwrap();
        let p = edge.center;
        assert!((p.y - District::height(p.x, p.z) - 0.032).abs() < 0.01);
        assert!(edge.strength > 0.5);
        assert!(edge.half.dot(deck.x_axis.truncate()).abs() < 1e-5);
        assert!(contact(&sim.car, deck, 0, 1.).is_none());
        sim.car.wheels[0].load = 0.;
        assert!(contact(&sim.car, deck, 0, 0.).is_none());
    }

    #[test]
    fn no_bridge_across_gaps_or_resets_and_no_aging_while_paused() {
        let mut sim = Simulation::default();
        sim.travel(RoadKind::Mile, 15.);
        sim.car.wheels[2].longitudinal_slip = -1.;
        let mut marks = Skids::default();
        let mut out = Vec::new();
        let mut draw = |sim: &Simulation| {
            out.clear();
            marks.draw(&mut out, sim, contact_plane(sim));
            (out.len(), out.first().map_or(0., |v| v.uv[1]))
        };
        assert_eq!(draw(&sim).0, 0);
        sim.ticks += 4;
        sim.car.x -= 0.5;
        let fresh = draw(&sim);
        assert_eq!(fresh.0, 6);
        assert_eq!(draw(&sim), fresh);
        sim.ticks += 4;
        sim.car.x -= 8.;
        assert_eq!(draw(&sim).0, 6);
        sim.ticks += LIFETIME / 2 - 4;
        sim.car.x -= 1.;
        let faded = draw(&sim);
        assert_eq!(faded.0, 6);
        assert!((faded.1 - fresh.1 * 0.5).abs() < 0.001);
        sim.ticks += LIFETIME / 2;
        assert_eq!(draw(&sim).0, 0);
        sim.ticks += 4;
        sim.car.x -= 0.5;
        assert_eq!(draw(&sim).0, 6);
        sim.reset();
        assert_eq!(draw(&sim).0, 0);
    }

    #[test]
    fn sustained_sliding_softens_old_rubber_before_reusing_storage() {
        let mut sim = Simulation::default();
        sim.travel(RoadKind::Mile, 3.);
        for wheel in &mut sim.car.wheels {
            wheel.longitudinal_slip = 1.;
        }
        let mut marks = Skids::default();
        let capacity = marks.segments.capacity();
        for _ in 0..CAPACITY / 4 + 20 {
            sim.ticks += 4;
            sim.car.x -= 0.08;
            marks.sample(&sim, contact_plane(&sim));
        }
        let mut out = Vec::new();
        marks.draw(&mut out, &sim, contact_plane(&sim));
        assert_eq!(marks.segments.capacity(), capacity);
        assert_eq!(out.len(), MAX_VERTICES);
        assert!(out[0].uv[1] > 0.1 && out[MAX_VERTICES - 1].uv[1] < 0.01);
    }
}
