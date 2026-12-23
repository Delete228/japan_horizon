//! Inelastic contact against the actual curved and tapered road boundaries.
use super::{Car, Point, Track};

pub(super) const CONTACT_MARGIN: f32 = 0.002;
const IMPACT_SPEED: f32 = 0.5; // m/s into the rail
const IMPACT_YAW_LIMIT: f32 = 1.05; // rad/s (about 60°/s)
// Sliding bodywork on a rail. Dimensionless Coulomb coefficient.
const SLIDE_FRICTION: f32 = 0.45;

pub(super) fn bounds(c: &Car) -> [f32; 3] {
    c.body_bounds()
}

#[derive(Default, Clone, Copy)]
pub(super) struct Contact {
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
    /// Outward unit normal and lever coordinates are forward/right in car space.
    pub(super) fn new(c: &Car, along: f32, across: f32, f: f32, r: f32, depth: f32) -> Self {
        let tangent_arm = along * f + across * r;
        let speed = -r * c.speed + f * c.side_speed + tangent_arm * c.yaw_rate;
        // Leave parking maneuvers free of static friction against the rail.
        let mu = SLIDE_FRICTION * (speed / 15.).powi(2).min(1.);
        Self {
            f,
            r,
            depth,
            mu,
            tangent_arm,
            arm: along * r - across * f,
            ..Self::default()
        }
    }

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
    // Even at the tight inside taper only the outer five meters of
    // the road can contain a body corner with its center on this side.
    if point.half_width - offset.abs() > 5. {
        c.rail_load_mps2 = 0.;
        *touching = false;
        return (point, false);
    }
    let (sin, cos) = c.yaw.sin_cos();
    let mut contacts = [Contact::default(); 6];
    let mut count = 0;
    let mut gap = f32::INFINITY;

    // Include the middle of each sill for convex inner guardrails.
    let [rear, front, half_width] = bounds(c);
    for along in [rear, 0., front] {
        for across in [-half_width, half_width] {
            let x = c.x + along * sin + across * cos;
            let z = c.z - along * cos + across * sin;
            let (p, d) = track.project(x, z, point.distance);
            let depth = d.abs() - track.edge_width(p, d);
            // In the overlap keep whichever surface extends farther. A
            // glancing entry then meets the side of the road, not the pad's
            // curved end behind it. Both solvers use this same normal at JOIN.
            let side = z.abs() - super::district::WIDTH;
            if track.pilot.is_none() && x < -244. && side < depth {
                gap = gap.min(-side);
                if side >= -CONTACT_MARGIN {
                    contacts[count] =
                        Contact::new(c, along, across, -z.signum() * cos, z.signum() * sin, side);
                    count += 1;
                }
                continue;
            }
            gap = gap.min(-depth);
            if depth < -CONTACT_MARGIN {
                continue;
            }
            // Gradient of |offset| - half_width. One meter of centerline
            // spans a different distance at the inside and outside rails.
            let slope = if matches!(
                track.pilot,
                Some(super::Pilot::HarunaB2 | super::Pilot::HarunaB2Wide)
            ) {
                track.b2_edge_slope(p, d)
            } else if track.pilot.is_some() {
                0. // The two comparison passes have constant width.
            } else {
                track.width_slope(p.distance) / (1. - track.curvature(p.distance) * d)
            };
            let scale = (1. + slope * slope).sqrt().recip();
            let (s, t) = p.yaw.sin_cos();
            let nx = (d.signum() * t - slope * s) * scale;
            let nz = (d.signum() * s + slope * t) * scale;
            let f = nx * sin - nz * cos;
            let r = nx * cos + nz * sin;
            contacts[count] = Contact::new(c, along, across, f, r, depth * scale);
            count += 1;
        }
    }
    let impact = apply(c, &mut contacts[..count], gap, touching);
    rail_rub(c, &contacts[..count], gap);
    if count == 0 {
        return (point, false);
    }
    (track.project(c.x, c.z, point.distance).0, impact)
}

// A sliding rail may carry most of the cornering load. Successive panels
// can hit the body several ticks apart. Filter the solver's side impulse
// over a short contact window so load, not the number of hits, sets drag.
pub(super) fn rail_rub(c: &mut Car, contacts: &[Contact], gap: f32) {
    const DT: f32 = model::STEP as f32;
    const RESPONSE_S: f32 = 0.09;
    let speed = c.speed.abs();
    if gap > 0.08 || speed <= 10. {
        c.rail_load_mps2 = 0.;
        return;
    }
    let impulse = contacts
        .iter()
        .map(|p| p.impulse * ((p.r.abs() - 0.8) * 5.).clamp(0., 1.))
        .sum::<f32>();
    c.rail_load_mps2 += (impulse - c.rail_load_mps2 * DT) / RESPONSE_S;
    let sliding = ((speed - 10.) / 3.).min(1.);
    let loss = (c.rail_load_mps2 * 3.5).min(21.) * sliding * DT;
    c.speed -= c.speed.signum() * loss;
}

pub(super) fn apply(c: &mut Car, active: &mut [Contact], gap: f32, touching: &mut bool) -> bool {
    // Re-arm only after eight centimeters of clearance. Crossing a few
    // millimeters of contact tolerance during a scrape is still one impact.
    if gap > 0.08 {
        *touching = false;
    }
    if active.is_empty() {
        return false;
    }
    let (sin, cos) = c.yaw.sin_cos();
    let hard = active.iter().any(|p| p.closing(c) > IMPACT_SPEED);
    let impact = !*touching && hard;
    *touching |= hard;
    let yaw_rate = c.yaw_rate;
    solve(c, active);
    // On an outside bend the rail can supply most of the centripetal
    // force. Under power the car then keeps accelerating along the wall.
    // Assist only an active attempt to steer away from a loaded side.
    // Fade in over 2 degrees of lock and 0.15 m/s² of contact pressure.
    // Reduce forward speed alone, leaving yaw and wheel steering to the tires.
    const DT: f32 = model::STEP as f32;
    if !hard && c.speed > 7. {
        let strength = active
            .iter()
            .map(|p| {
                let away = (-p.r * c.steering / 2f32.to_radians()).clamp(0., 1.);
                away * (p.impulse / (0.15 * DT)).min(1.)
            })
            .fold(0f32, f32::max);
        let scrub = ((c.speed - 7.) * 1.6).min(18.);
        c.speed -= strength * scrub * DT;
    }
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
    // With two converging facades the second projection can re-enter the
    // first wall. Revisit active constraints until clear to 0.01 mm.
    for _ in 0..8 {
        let mut change = 0f32;
        for p in active.iter() {
            let push = (p.depth + rotation * p.arm - u * p.f - v * p.r).max(0.);
            u += p.f * push;
            v += p.r * push;
            change = change.max(push);
        }
        if active.len() == 1 || change < 0.00001 {
            break;
        }
    }
    c.x -= sin * u + cos * v;
    c.z -= -cos * u + sin * v;
    impact
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{Setup, Simulation};
    use model::Input;

    #[test]
    fn rubbing_depends_on_side_load_and_lets_go_without_dragging_the_car() {
        let press = |speed: f32, load: f32, ticks: usize| {
            let mut car = Car::default();
            car.speed = speed;
            let contact = Contact {
                r: 1.,
                impulse: load * model::STEP as f32,
                ..Contact::default()
            };
            for _ in 0..ticks {
                rail_rub(&mut car, &[contact], 0.);
            }
            car
        };
        for dir in [-1., 1.] {
            let speed = dir * 25.;
            let mut tap = press(speed, 3., 1);
            let skim = press(speed, 0.5, 60);
            let mut rub = press(speed, 3., 60);
            assert!((tap.speed - speed).abs() < 0.01);
            // Even if the driver stays close, a brush must not turn into
            // sustained drag in the absence of further contact impulses.
            for _ in 0..120 {
                rail_rub(&mut tap, &[], 0.03);
            }
            assert!((tap.speed - speed).abs() < 0.1);
            assert!(tap.rail_load_mps2 < 0.00001);
            assert!(skim.speed.abs() < speed.abs());
            assert!(rub.speed.abs() + 1. < skim.speed.abs());
            assert!(rub.speed * speed > 0.);
            let exit = rub.speed;
            rail_rub(&mut rub, &[], 0.1);
            assert_eq!(rub.rail_load_mps2, 0.);
            assert_eq!(rub.speed, exit);
        }
        assert_eq!(press(3., 10., 60).speed, 3.);
    }

    #[test]
    fn contact_bounds_cover_the_wheels_and_leave_free_driving_alone() {
        use crate::{Base, FlatRun, Tune};
        for base in Base::PLAYABLE {
            let setup = base.setup();
            let mut larger = setup;
            larger.body_width_m += 0.1;
            larger.nose_m += 0.1;
            larger.tail_m += 0.1;
            let run = |setup| FlatRun::new(setup, Tune::default(), 20., [0.; 4]).unwrap();
            let (mut a, mut b) = (run(setup), run(larger));
            let [rear, front, half] = a.car().body_bounds();
            assert!(half >= (setup.track_m + setup.tire_width_m) * 0.5);
            assert!(front >= a.car().hub_offset(0)[1] + setup.tire_radius(0));
            assert!(rear <= a.car().hub_offset(2)[1] - setup.wheel_radius_m);
            assert_ne!(a.car().body_bounds(), b.car().body_bounds());
            for _ in 0..360 {
                let cmd = Input {
                    steer: 0.12,
                    gas: 0.38,
                    ..Input::default()
                };
                a.tick(cmd);
                b.tick(cmd);
            }
            let (a, b) = (a.car(), b.car());
            assert_eq!((a.x, a.z, a.speed, a.yaw), (b.x, b.z, b.speed, b.yaw));
            assert_eq!(a.wheels, b.wheels);
        }
    }

    #[test]
    fn b600_can_leave_a_curved_rail_after_a_broadside_hit() {
        for (side, speed, gas, brake, lock, limit) in [
            // At 35 m/s the outer rail requires more lateral force
            // than the tires alone can supply. Scrubbing must slow us.
            (-1., 112. / 3.6, 1., 0., 1., 2.5),
            (-1., 112. / 3.6, 1., 0., 0.5, 3.),
            (-1., 112. / 3.6, 1., 0., 0.3, 4.5),
            (-1., 112. / 3.6, 0.5, 0., 1., 2.),
            (-1., 35., 0., 0., 1., 5.5),
            (-1., 35., 0., 1., 1., 2.5),
            (-1., 16., 1., 0., 1., 1.5),
            (1., 35., 0., 0., 1., 1.),
            (1., 35., 0., 1., 1., 1.),
            (1., 35., 1., 0., 1., 1.),
        ] {
            let mut sim = Simulation::with_setup(Setup::b600()).unwrap();
            sim.teleport(310., speed);
            let p = sim.track.sample(310.);
            let [rear, front, half] = sim.car.body_bounds();
            let offset = side * (p.half_width - half - 0.03);
            sim.car.x += offset * p.yaw.cos();
            sim.car.z += offset * p.yaw.sin();
            sim.car.side_speed = side * 3.;
            let mut free = false;
            for _ in 0..(limit / model::STEP) as usize {
                sim.tick(Input {
                    steer: -side * lock,
                    gas,
                    brake,
                    ..Input::default()
                });
                let car = &sim.car;
                let (at, offset) = sim.track.project(car.x, car.z, car.distance);
                let (s, c) = (car.yaw - at.yaw).sin_cos();
                let extent = (rear * side * s).max(front * side * s) + half * c.abs();
                if at.half_width - offset * side - extent > 0.5 {
                    free = true;
                    break;
                }
            }
            assert!(
                free,
                "side {side}, speed {speed}, gas {gas}, brake {brake}, lock {lock}"
            );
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
                let half = c.body_bounds()[2];
                c.x += side * (p.half_width - half) * p.yaw.cos();
                c.z += side * (p.half_width - half) * p.yaw.sin();
                c.side_speed = side * 5.;
                let (_, impact) = resolve(&mut c, &track, p.distance, &mut false);
                assert!(impact);
                assert!(c.speed * speed > 0. && c.speed.abs() < speed.abs());
                assert!(c.side_speed.abs() < 0.001 && c.yaw_rate.abs() < 0.001);
            }
        }
    }
}
