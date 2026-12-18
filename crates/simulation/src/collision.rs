//! Inelastic contact against the actual curved and tapered road boundaries.
use super::{Car, Point, Track};

const HALF_LENGTH: f32 = 2.1;
const HALF_WIDTH: f32 = 0.89;
const IMPACT_SPEED: f32 = 0.5; // m/s into the rail
const IMPACT_YAW_LIMIT: f32 = 1.05; // rad/s (about 60°/s)
// Sliding bodywork on a rail. Dimensionless Coulomb coefficient.
const SLIDE_FRICTION: f32 = 0.45;

#[derive(Default, Clone, Copy)]
struct Contact {
    // Outward unit normal in the car's forward/right frame.
    f: f32,
    r: f32,
    arm: f32,
    impulse: f32,
    tangent_arm: f32,
    friction: f32,
    mu: f32,
    depth: f32,
}

impl Contact {
    fn closing(&self, c: &Car) -> f32 {
        self.f * c.speed + self.r * c.side_speed + self.arm * c.yaw_rate
    }
}

fn solve(car: &mut Car, contacts: &mut [Contact]) {
    // A padded rail dissipates the extreme angular kick of a rigid
    // point impact. A car already spinning faster retains its own limit.
    let ratio = car.mass_to_inertia();
    let limit = car.yaw_rate.abs().max(IMPACT_YAW_LIMIT);
    // Accumulate unilateral impulses so both corners of a flat bumper
    // can share the load without adding bounce or yaw. Impulse / mass is m/s.
    for _ in 0..12 {
        let mut change = 0f32;
        for p in contacts.iter_mut() {
            let delta = (p.closing(car) / (1. + ratio * p.arm * p.arm)).max(-p.impulse);
            p.impulse += delta;
            car.speed -= delta * p.f;
            car.side_speed -= delta * p.r;
            car.yaw_rate -= delta * ratio * p.arm;
            // The rail also opposes motion along its surface. Constrain
            // the total friction impulse by the normal impulse, using
            // the actual velocity of the point (including chassis yaw).
            let sliding = -p.r * car.speed + p.f * car.side_speed + p.tangent_arm * car.yaw_rate;
            let max = p.mu * p.impulse;
            let demand = sliding / (1. + ratio * p.tangent_arm * p.tangent_arm);
            let friction = (p.friction + demand).clamp(-max, max) - p.friction;
            p.friction += friction;
            car.speed += friction * p.r;
            car.side_speed -= friction * p.f;
            car.yaw_rate -= friction * ratio * p.tangent_arm;
            change = change.max(delta.abs()).max(friction.abs());
        }
        if change < 0.00001 {
            break;
        }
    }
    // After limiting rotation, remove any remaining outward motion.
    // Only reduce the linear normal component to avoid adding energy.
    if car.yaw_rate.abs() > limit {
        car.yaw_rate = car.yaw_rate.clamp(-limit, limit);
        for p in contacts {
            let linear = car.speed * p.f + car.side_speed * p.r;
            let delta = p.closing(car).min(linear).max(0.);
            car.speed -= delta * p.f;
            car.side_speed -= delta * p.r;
        }
    }
}

pub(super) fn resolve(
    c: &mut Car,
    track: &Track,
    previous: f32,
    touching: &mut bool,
) -> (Point, bool) {
    let (point, offset) = track.project(c.x, c.z, previous);
    // Even at the tight inside taper only the outer five metres of
    // the road can contain a body corner with its centre on this side.
    if point.half_width - offset.abs() > 5. {
        *touching = false;
        return (point, false);
    }
    let (sin, cos) = c.yaw.sin_cos();
    let mut contacts = [Contact::default(); 6];
    let mut count = 0;
    let mut gap = f32::INFINITY;

    // Include the middle of each sill for convex inner guardrails.
    // The stock body is the minimum envelope. Include wheels on
    // extended wheelbases and keep the weight-biased centre of mass.
    let [half_track, nose] = c.hub_offset(1);
    let tail = c.hub_offset(2)[1];
    let half_width = HALF_WIDTH.max(half_track + 0.14);
    let front = HALF_LENGTH.max(nose + c.radius_m());
    let rear = (-HALF_LENGTH).min(tail - c.radius_m());
    for along in [rear, 0., front] {
        for across in [-half_width, half_width] {
            let x = c.x + along * sin + across * cos;
            let z = c.z - along * cos + across * sin;
            let (p, d) = track.project(x, z, point.distance);
            let depth = d.abs() - p.half_width;
            gap = gap.min(-depth);
            if depth < -0.002 {
                continue;
            }
            // Gradient of |offset| - half_width. One metre of centreline
            // spans a different distance at the inside and outside rails.
            let k = track.curvature(p.distance);
            let slope = track.width_slope(p.distance) / (1. - k * d);
            let scale = (1. + slope * slope).sqrt().recip();
            let (s, t) = p.yaw.sin_cos();
            let nx = (d.signum() * t - slope * s) * scale;
            let nz = (d.signum() * s + slope * t) * scale;
            let f = nx * sin - nz * cos;
            let r = nx * cos + nz * sin;
            let arm = along * r - across * f;
            let tangent_arm = along * f + across * r;
            let speed = -r * c.speed + f * c.side_speed + tangent_arm * c.yaw_rate;
            // Model scraping without static sticking. At parking speeds
            // the corner must still be able to slide away from the rail.
            let mu = SLIDE_FRICTION * (speed / 15.).powi(2).min(1.);
            contacts[count] = Contact {
                f,
                r,
                arm,
                impulse: 0.,
                tangent_arm,
                mu,
                friction: 0.,
                depth: depth * scale,
            };
            count += 1;
        }
    }
    // Re-arm only after eight centimetres of clearance. Crossing a few
    // millimetres of contact tolerance during a scrape is still one impact.
    if gap > 0.08 {
        *touching = false;
    }
    if count == 0 {
        return (point, false);
    }
    let active = &mut contacts[..count];
    let hard = active.iter().any(|p| p.closing(c) > IMPACT_SPEED);
    let impact = !*touching && hard;
    *touching |= hard;
    let yaw_rate = c.yaw_rate;
    solve(c, active);
    // A strike happens at the end of free movement. For sustained pressure
    // the rail acted for the entire step. Undo the free angular increment
    // in that case or the corners alternate pushing into the wall.
    let rotation = if !hard {
        (c.yaw_rate - yaw_rate) * model::STEP as f32
    } else {
        0.
    };
    c.yaw = super::wrap(c.yaw + rotation);
    // Pure position projection. Never feed penetration depth back into speed.
    let (mut u, mut v) = (0., 0.);
    for p in active {
        let push = (p.depth + rotation * p.arm - u * p.f - v * p.r).max(0.);
        u += p.f * push;
        v += p.r * push;
    }
    c.x -= sin * u + cos * v;
    c.z -= -cos * u + sin * v;
    (track.project(c.x, c.z, point.distance).0, impact)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{Setup, Simulation};
    use model::Input;

    #[test]
    fn b600_can_leave_a_curved_rail_after_a_broadside_hit() {
        for (side, speed, gas, brake, limit) in [
            // At 35 m/s the outer rail requires more lateral force
            // than the tyres alone can supply. Scrubbing must slow us.
            (-1., 35., 0., 0., 5.5),
            (-1., 35., 0., 1., 2.5),
            (-1., 16., 1., 0., 1.5),
            (1., 35., 0., 0., 1.),
            (1., 35., 0., 1., 1.),
            (1., 35., 1., 0., 1.),
        ] {
            let mut sim = Simulation::with_setup(Setup::b600()).unwrap();
            sim.teleport(310., speed);
            let p = sim.track.sample(310.);
            let offset = side * (p.half_width - HALF_WIDTH - 0.03);
            sim.car.x += offset * p.yaw.cos();
            sim.car.z += offset * p.yaw.sin();
            sim.car.side_speed = side * 3.;
            let mut free = false;
            for _ in 0..(limit / model::STEP) as usize {
                sim.tick(Input {
                    steer: -side,
                    gas,
                    brake,
                    ..Input::default()
                });
                let car = &sim.car;
                let (at, offset) = sim.track.project(car.x, car.z, car.distance);
                let (s, c) = (car.yaw - at.yaw).sin_cos();
                let extent = HALF_LENGTH * s.abs() + HALF_WIDTH * c.abs();
                if at.half_width - offset * side - extent > 0.5 {
                    free = true;
                    break;
                }
            }
            assert!(free, "side {side}, speed {speed}, gas {gas}, brake {brake}");
            assert_eq!(sim.contacts, 1);
            assert!(sim.car.speed > 5.);
        }
    }

    #[test]
    fn scraping_is_dissipative_and_cannot_reverse_a_tangential_slide() {
        let track = Track::default();
        let p = track.sample(720.);
        for side in [-1., 1.] {
            for speed in [-30., -4., 4., 30.] {
                let mut c = Car::with_setup(p, speed, &Setup::b600());
                c.x += side * (p.half_width - HALF_WIDTH) * p.yaw.cos();
                c.z += side * (p.half_width - HALF_WIDTH) * p.yaw.sin();
                c.side_speed = side * 5.;
                let (_, impact) = resolve(&mut c, &track, p.distance, &mut false);
                assert!(impact);
                assert!(c.speed * speed > 0. && c.speed.abs() < speed.abs());
                assert!(c.side_speed.abs() < 0.001 && c.yaw_rate.abs() < 0.001);
            }
        }
    }
}
