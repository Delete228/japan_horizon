//! Dynamic roadside geometry shares the overlay upload, but uses world depth.
mod journey;
use super::mesh::Mesh;
use glam::Vec3;
use simulation::{District, PostState, Simulation};

fn bollard(mesh: &mut Mesh, [x, z]: [f32; 2], state: &PostState) {
    let base = Vec3::new(x, District::height(x, z) + 0.125, z);
    let forward = Vec3::new(state.fall[0], 0., state.fall[1])
        .try_normalize()
        .unwrap_or(Vec3::Z);
    let (sin, cos) = state.angle.sin_cos();
    let axis = Vec3::Y * cos + forward * sin;
    let side = Vec3::Y.cross(forward);
    let front = forward * cos - Vec3::Y * sin;
    let rim = |h: f32, r: f32| {
        [side + front, side - front, -side - front, -side + front]
            .map(|offset| (base + axis * h + offset * r).to_array())
    };
    for (lo, hi, r, tint, shade) in [
        (-0.11, 0.05, 0.13, 0x42435a, 0x262639),
        (0.05, 0.62, 0.08, 0xff571c, 0xb04325),
        (0.62, 0.75, 0.08, 0xfff5cf, 0xe7d8bc),
        (0.75, 0.88, 0.08, 0xff571c, 0xb04325),
    ] {
        let a = rim(lo, r);
        let b = rim(hi, r);
        for i in 0..4 {
            let j = (i + 1) % 4;
            mesh.quad(
                [a[i], b[i], b[j], a[j]],
                if i % 2 == 0 { tint } else { shade },
            );
        }
    }
    mesh.quad(rim(0.88, 0.08), 0xffbe78);
}

#[derive(Default, Clone, Copy)]
struct Stone {
    origin: Vec3,
    velocity: Vec3,
    tick: u64,
}

#[derive(Default)]
pub(super) struct Street {
    stones: [Stone; 32],
    next: usize,
    last: Option<(u64, Vec3)>,
}

impl Street {
    pub fn draw(&mut self, mesh: &mut Mesh, sim: &Simulation) {
        let previous = mesh.layer;
        mesh.layer = 1;
        let c = &sim.car;
        for (&[x, z], p) in sim.track.district.posts.iter().zip(&sim.posts) {
            if (x - c.x).powi(2) + (z - c.z).powi(2) < 95. * 95. {
                bollard(mesh, [x, z], p);
            }
        }
        if sim.track.map.is_none() {
            journey::guidance(mesh, sim);
            journey::trains(mesh, sim);
            journey::scenery(mesh, sim);
        }
        self.gravel(mesh, sim);
        mesh.layer = previous;
    }

    // Small chips come from actual rear contact positions, remain in world
    // space and age on the fixed clock, including when the camera is paused.
    fn gravel(&mut self, m: &mut Mesh, sim: &Simulation) {
        let ground = |x, z| {
            sim.track
                .map
                .as_ref()
                .map_or_else(|| District::height(x, z), |map| map.terrain.height(x, z))
        };
        let tick = sim.ticks;
        let c = &sim.car;
        let origin = Vec3::new(c.x, c.y, c.z);
        if self
            .last
            .is_some_and(|(t, p)| tick < t || tick - t > 60 || p.distance_squared(origin) > 225.)
        {
            *self = Self::default();
        }
        if self.last.is_none_or(|(t, _)| tick - t >= 4) {
            self.last = Some((tick, origin));
            let loose = sim.wheel_surfaces();
            let (s, k) = c.yaw.sin_cos();
            for i in [2, 3] {
                let energy = (c.speed.abs() * 0.04 + c.wheels[i].longitudinal_slip.abs()).min(1.);
                if loose[i] < 0.5 || energy < 0.24 {
                    continue;
                }
                let [right, f] = c.hub_offset(i);
                let x = c.x + right * k + f * s;
                let z = c.z + right * s - f * k;
                let jitter = ((tick % 173) as f32 + i as f32 * 4.9).sin();
                let back = -c.speed.signum() * (2.4 + jitter);
                self.stones[self.next] = Stone {
                    origin: Vec3::new(x, ground(x, z) + 0.06, z),
                    velocity: Vec3::new(
                        back * s + k * jitter,
                        2.2 + 0.5 * jitter,
                        -back * k + s * jitter,
                    ) * energy,
                    tick,
                };
                self.next = (self.next + 1) % self.stones.len();
            }
        }
        for rock in &self.stones {
            let age = (tick - rock.tick) as f32 * model::STEP as f32;
            if rock.tick == 0 || age > 0.55 {
                continue;
            }
            let p = rock.origin + rock.velocity * age - Vec3::Y * (4.905 * age * age);
            if p.y < ground(p.x, p.z) {
                continue;
            }
            let d = 0.045 - 0.05 * age;
            let tint = if rock.tick % 9 < 4 {
                0xc39d71
            } else {
                0x785c50
            };
            for axis in [Vec3::X, Vec3::Z] {
                m.tri(
                    (p - axis * d).to_array(),
                    (p + axis * d).to_array(),
                    (p + Vec3::Y * d * 1.6).to_array(),
                    tint,
                );
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use simulation::RoadKind;
    #[test]
    fn posts_and_debris_are_local_and_a_reset_clears_the_trail() {
        let mut street = Street::default();
        let mut sim = Simulation::default();
        let mut mesh = Mesh::default();
        sim.travel(RoadKind::Electric, 0.);
        street.draw(&mut mesh, &sim);
        assert!(!mesh.verts.is_empty());
        assert!(mesh.verts.len() < 12000);
        mesh.verts.clear();
        sim.travel(RoadKind::Gravel, 16.);
        sim.ticks = 8;
        street.draw(&mut mesh, &sim);
        assert!(street.next > 0);
        street.draw(&mut mesh, &sim);
        assert_eq!(street.next, 2);
        sim.reset();
        mesh.verts.clear();
        street.draw(&mut mesh, &sim);
        assert!(mesh.verts.is_empty());
        assert_eq!(street.next, 0);
    }
}
