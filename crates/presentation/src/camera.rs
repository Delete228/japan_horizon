use glam::{Mat4, Vec2, Vec3};
use model::STEP;
use simulation::{Base, Car, Pilot, Simulation, akiba};
use std::f32::consts::PI;

fn wrap(angle: f32) -> f32 {
    (angle + PI).rem_euclid(2. * PI) - PI
}

// Build reversed Z directly. Computing 1 - depth after projection would
// already have rounded distant window panes to the depth of their walls.
pub(super) fn reversed_perspective(fov: f32, aspect: f32) -> Mat4 {
    const NEAR: f32 = 0.16;
    const FAR: f32 = 9600.;
    Mat4::perspective_rh(fov, aspect, FAR, NEAR)
}

// Camera input stays in presentation time. Releasing the stick recenters the view
// without touching steering or waiting for another physics step.
#[derive(Default)]
pub struct DriverCamera {
    mode: u8,
    target: [f32; 2],
    look: [f32; 2],
}

impl DriverCamera {
    pub fn cycle(&mut self) {
        self.mode = match self.mode {
            0 => 3,
            3 => 1,
            1 => 5,
            _ => 0,
        };
    }

    pub fn center(&mut self) {
        self.target = [0.; 2];
        self.look = [0.; 2];
    }

    /// The stick points where the driver wants to look. Up is forward, down is behind.
    pub fn stick(&mut self, right: f32, forward: f32) {
        let radius = right.hypot(forward);
        self.target = if radius.is_finite() && radius > 0.16 {
            let strength = ((radius - 0.16) / 0.65).min(1.);
            let angle = right.atan2(forward);
            // Blend small deflections toward straight ahead. Maintain a continuous
            // direction across the +/- pi boundary when looking back.
            let yaw = angle - (1. - strength) * angle.sin();
            [yaw, forward.clamp(0., 1.) * strength * 0.11]
        } else {
            [0.; 2]
        };
    }

    pub fn update(&mut self, view: &mut View, dt: f32) {
        let alpha = 1. - (-15. * dt.clamp(0., 0.1)).exp();
        self.look[0] = wrap(self.look[0] + alpha * wrap(self.target[0] - self.look[0]));
        self.look[1] += alpha * (self.target[1] - self.look[1]);
        view.camera = self.mode;
        view.look = self.look;
    }
}

#[derive(Clone, Copy)]
pub struct View {
    pub camera: u8,
    /// Percentage of the speed and acceleration widening in driving views.
    pub fov_percent: u16,
    /// Chase inertia. Zero selects the original body-relative camera.
    pub chase_percent: u16,
    /// View yaw to the right and pitch down in radians.
    pub look: [f32; 2],
    pub overlay: bool,
    pub eye: [f32; 3],
    pub target: [f32; 3],
}

impl Default for View {
    fn default() -> Self {
        Self {
            camera: 0,
            fov_percent: 150,
            chase_percent: 100,
            look: [0.; 2],
            overlay: false,
            eye: [0.; 3],
            target: [0.; 3],
        }
    }
}

fn chase_angle(c: &Car, softness: f32) -> f32 {
    // The center moves sideways even in a clean turn. Follow rear-axle slip,
    // fading it out at walking speed where a small bump can dominate heading.
    let speed = c.speed.abs();
    let rear_side = c.side_speed + c.yaw_rate * c.hub_offset(2)[1];
    if softness == 0. {
        let trail = 0.08 * c.yaw_rate * (speed / 4.).min(1.);
        let drift = rear_side.atan2(speed.max(6.)) * ((speed - 1.) / 5.).clamp(0., 1.);
        return (trail - drift * 0.52).clamp(-0.286, 0.286);
    }
    // Blend toward the direction the rear axle travels. Use total speed for
    // the fade so a sideways slide still shows the flank. Keeping a positive
    // longitudinal reference avoids flipping the boom when backing up.
    let fade = ((speed.hypot(c.side_speed) - 1.) / 5.).clamp(0., 1.);
    let slip = rear_side.atan2(speed.hypot(4.));
    -slip * fade * (0.61 + 0.14 * softness)
}

#[derive(Clone, Copy, Default, PartialEq, Debug)]
pub(super) struct ChasePose {
    angle: f32,
    pace: f32,
    fast: f32,
    pull: f32,
    braking: f32,
}

impl ChasePose {
    fn initial(car: &Car, softness: f32) -> Self {
        // Seed the turn lag for a view with no history. During play it comes
        // from the motion of the boom itself.
        let trail = if softness > 0. {
            0.08 * car.yaw_rate * (car.speed.abs() / 4.).min(1.)
        } else {
            0.
        };
        Self::at_speed(
            car.speed.hypot(car.side_speed),
            chase_angle(car, softness) + trail,
        )
    }

    fn at_speed(speed: f32, angle: f32) -> Self {
        Self {
            angle,
            // The boom settles at 216 km/h. Widen the lens more gently
            // between 216 and 360 km/h, independently of engine RPM.
            pace: (speed / 60.).clamp(0., 1.),
            fast: ((speed - 60.) / 40.).clamp(0., 1.),
            pull: 0.,
            braking: 0.,
        }
    }
}

#[derive(Default)]
struct ChaseHeading {
    yaw: f32,
    rate: f32,
    goal: f32,
}

impl ChaseHeading {
    fn reset(&mut self, yaw: f32, angle: f32, target: f32) {
        self.yaw = yaw - angle;
        self.goal = yaw - target;
        self.rate = 0.;
    }

    fn advance(&mut self, goal: f32, ticks: u64, softness: f32) {
        // Work in world space. A sudden reversal of the car must not drag
        // the camera through the same angular step. Interpolate the target
        // between rendered samples and integrate at the simulation cadence.
        let arc = wrap(goal - self.goal);
        let dt = STEP as f32;
        let lag = 0.04 + 0.075 * softness;
        let acceleration = 28. - 6. * softness; // rad/s²
        let response = 1. - (-4. * dt / lag).exp();
        let max_step = acceleration * dt;
        for tick in 0..ticks {
            let target = self.goal + arc * ((tick as f32 + 0.5) / ticks as f32);
            let error = wrap(target - self.yaw);
            // Keep enough braking distance for a soft stop after a long spin.
            let limit = (acceleration * error.abs()).sqrt().min(4. - 0.7 * softness);
            let desired = (error / lag).clamp(-limit, limit);
            let change = ((desired - self.rate) * response).clamp(-max_step, max_step);
            self.yaw = wrap(self.yaw + (self.rate + 0.5 * change) * dt);
            self.rate += change;
        }
        self.goal = goal;
    }
}

/// Follow simulation time so a pause freezes the lens and boom while the
/// driver can still orbit the car or switch views.
#[derive(Default)]
pub(super) struct Chase {
    previous: Option<(u64, Vec3, f32)>,
    pose: ChasePose,
    heading: ChaseHeading,
}

impl Chase {
    pub(super) fn update(&mut self, sim: &Simulation, chase_percent: u16) -> ChasePose {
        let softness = chase_percent.min(200) as f32 / 100.;
        let speed = sim.car.speed.hypot(sim.car.side_speed);
        let target = ChasePose::at_speed(speed, chase_angle(&sim.car, softness));
        let position = Vec3::new(sim.car.x, sim.car.y, sim.car.z);
        let previous = self.previous.replace((sim.ticks, position, speed));
        if let Some((tick, origin, previous_speed)) = previous
            && sim.ticks > 0
            && let Some(ticks) = sim.ticks.checked_sub(tick)
            && ticks as f64 * STEP <= 0.25
            && position.distance_squared(origin) < 15. * 15.
        {
            let dt = ticks as f32 * STEP as f32;
            if dt == 0. {
                return self.pose;
            }
            if softness == 0. {
                let change = (target.angle - self.pose.angle) * (1. - (-24. * dt).exp());
                let limit = 1.2 * dt;
                self.pose.angle += change.clamp(-limit, limit);
                self.heading
                    .reset(sim.car.yaw, self.pose.angle, target.angle);
            } else {
                let goal = sim.car.yaw - target.angle;
                self.heading.advance(goal, ticks, softness);
                self.pose.angle = wrap(sim.car.yaw - self.heading.yaw);
            }
            let response = 1. - (-5. * dt).exp();
            self.pose.pace += (target.pace - self.pose.pace) * response;
            self.pose.fast += (target.fast - self.pose.fast) * response;
            // Let the car surge ahead of the camera under acceleration. Use
            // ground speed so shifting, wheelspin and yaw cannot shake the view.
            let acceleration = (speed - previous_speed) / dt;
            // Follow longitudinal tire deceleration. Contact impulses never
            // enter forward_accel, so hitting a wall cannot kick the lens.
            let braking = if sim.car.speed > 0.5 {
                ((-sim.car.forward_accel - 3.) / 10.).clamp(0., 1.)
            } else {
                0.
            };
            let stiffness = if braking > self.pose.braking { 13. } else { 5. };
            self.pose.braking += (braking - self.pose.braking) * (1. - (-stiffness * dt).exp());
            let pull = ((acceleration - 1.) / 10.).clamp(0., 1.);
            let rate = if pull > self.pose.pull { 9. } else { 3.5 };
            self.pose.pull += (pull - self.pose.pull) * (1. - (-rate * dt).exp());
        } else {
            self.pose = ChasePose::initial(&sim.car, softness);
            self.heading
                .reset(sim.car.yaw, self.pose.angle, target.angle);
        }
        self.pose
    }
}

// Intersect the whole chase boom with each nearby oriented footprint.
// A sidewalk or courtyard does not by itself shorten the camera.
fn boom_clearance(plots: &[simulation::Plot], origin: Vec3, offset: Vec3) -> f32 {
    let mut reach = 1_f32;
    for plot in plots {
        let [x, z] = plot.centre;
        let delta = Vec3::new(origin.x - x, 0., origin.z - z);
        if delta.length_squared() > (plot.radius() + offset.length() + 1.).powi(2) {
            continue;
        }
        let n = Vec3::new(plot.facing[0], 0., plot.facing[1]);

        let mut near = 0_f32;
        let mut far = reach;
        for (axis, size) in [(n, plot.depth()), (n.cross(Vec3::Y), plot.width)] {
            let extent = size * 0.5 + 0.55;
            let start = delta.dot(axis);
            let move_by = offset.dot(axis);
            if move_by.abs() < 1e-6 {
                if start.abs() > extent {
                    far = -1.;
                    break;
                }
            } else {
                let a = (-extent - start) / move_by;
                let b = (extent - start) / move_by;
                near = near.max(a.min(b));
                far = far.min(a.max(b));
            }
        }
        if near <= far {
            reach = near;
        }
    }
    reach
}

// Clip the camera arm against the actual chamfered corners in east/north.
// The street-level shells and piers matter here, the decks pass overhead.
fn station_clearance(origin: Vec3, offset: Vec3) -> f32 {
    let start = Vec2::new(origin.x, -origin.z);
    let delta = Vec2::new(offset.x, -offset.z);
    let mut reach = 1_f32;
    let mut clip = |ring: &[[f32; 2]]| {
        let mut near = 0_f32;
        let mut far = reach;
        let mut a = Vec2::from(*ring.last().unwrap());
        for &vertex in ring {
            let b = Vec2::from(vertex);
            // Inside each counterclockwise edge is left. Allow for storefront
            // trim and the width of the near plane beyond the camera center.
            let edge = b - a;
            let side = edge.perp_dot(start - a) + 0.70 * edge.length();
            let movement = edge.perp_dot(delta);
            if side < 0. {
                if movement <= 0. {
                    return;
                }
                near = near.max(-side / movement);
            } else if movement < 0. {
                far = far.min(-side / movement);
            }
            if near > far {
                return;
            }
            a = b;
        }
        reach = near;
    };
    let plan = akiba::plan();
    for building in &plan.buildings {
        clip(&building.footprint);
    }
    let r = akiba::PIER_HALF;
    for &[x, n] in &plan.piers {
        clip(&[
            [x - r, n - r],
            [x + r, n - r],
            [x + r, n + r],
            [x - r, n + r],
        ]);
    }
    reach
}

impl View {
    pub fn matrices(&self, sim: &Simulation, aspect: f32) -> (Mat4, Mat4, Vec3) {
        self.matrices_with_chase(
            sim,
            aspect,
            ChasePose::initial(&sim.car, self.chase_percent.min(200) as f32 / 100.),
        )
    }

    pub(super) fn matrices_with_chase(
        &self,
        sim: &Simulation,
        aspect: f32,
        chase: ChasePose,
    ) -> (Mat4, Mat4, Vec3) {
        let c = &sim.car;
        let origin = Vec3::new(c.x, c.y, c.z);
        let chassis = Mat4::from_rotation_y(-c.yaw) * Mat4::from_rotation_x(c.pitch);
        let ride = super::contact_plane(sim).transform_vector3(Vec3::Y) * c.heave_m;
        let car = Mat4::from_translation(origin + ride) * chassis * Mat4::from_rotation_z(-c.roll);
        let fixed = self.overlay || matches!(self.camera, 2 | 4);
        // Keep the chase boom independent of the driver's lens preference.
        let strength = if fixed {
            0.
        } else {
            match sim.setup().base {
                Base::Supercar => 1.,
                Base::Suv => 0.,
                _ => 0.7,
            }
        };
        let pace = strength * chase.pace;
        let pull = strength * chase.pull;
        let brake = if self.overlay { 0. } else { chase.braking };
        // All driving cameras share a 55-degree vertical lens at rest.
        // Only the widening scales, so 0% is a fixed lens on every car.
        let widening = 0.145 * chase.pace + 0.025 * chase.pull + 0.052 * chase.fast;
        let fov = if fixed {
            0.96
        } else {
            0.96 + widening * (self.fov_percent.min(200) as f32 / 100.)
        };
        let perspective = reversed_perspective(fov, aspect);
        if self.camera == 2 {
            let eye = if sim.track.pilot.is_some() {
                origin + Vec3::Y * 500.
            } else if sim.road_kind().is_some() {
                Vec3::new(c.x, 500., c.z)
            } else {
                Vec3::new(28., 500., 0.)
            };
            let v = (286. / aspect).max(147.);
            let h = v * aspect;
            let vp = Mat4::orthographic_rh(-h, h, -v, v, 800., 1.)
                * Mat4::look_to_rh(eye, -Vec3::Y, -Vec3::Z);
            return (vp, car, eye);
        }
        if self.camera == 4 {
            let eye = Vec3::from(self.eye);
            let dir = (Vec3::from(self.target) - eye)
                .try_normalize()
                .unwrap_or(-Vec3::Z);
            let up = if dir.y.abs() > 0.99 {
                -Vec3::Z
            } else {
                Vec3::Y
            };
            return (perspective * Mat4::look_to_rh(eye, dir, up), car, eye);
        }
        let [yaw, down] = self.look;
        let orbit = chassis * Mat4::from_rotation_y(-yaw);
        let (eye, dir) = if matches!(self.camera, 1 | 5) {
            // Hood and bumper sightlines stay attached to the front of the car.
            let (offset, dip) = if self.camera == 1 {
                let height = match sim.setup().base {
                    Base::Suv => 1.60,
                    Base::Supercar => 1.05,
                    Base::Rally => 1.32,
                    _ => 1.25,
                };
                (Vec3::new(0., height, -c.hub_offset(0)[1]), 0.095)
            } else {
                (
                    Vec3::new(0., 2. * c.tire_radius(0), 0.03 - c.body_bounds()[1]),
                    0.045,
                )
            };
            let aim = orbit * Mat4::from_rotation_x(-dip - down);
            let mut eye_offset = ride + chassis.transform_vector3(offset);
            if self.camera == 5 && sim.track.pilot == Some(Pilot::Akihabara) {
                let reach = station_clearance(origin, eye_offset);
                eye_offset.x *= reach;
                eye_offset.z *= reach;
            }
            (origin + eye_offset, aim.transform_vector3(-Vec3::Z))
        } else {
            let (height, distance, dip) = if self.camera == 3 {
                (
                    4.25 - 0.3 * pace,
                    10.7 - 0.4 * pace + 0.5 * pull - 0.48 * brake,
                    0.21 - 0.035 * pace,
                )
            } else {
                (
                    2.65 - 0.28 * pace,
                    6.95 - 0.35 * pace + 0.4 * pull - 0.36 * brake,
                    0.14 - 0.045 * pace,
                )
            };
            let follow = orbit * Mat4::from_rotation_y(chase.angle);
            let offset = Vec3::new(0., (height + down * distance).clamp(1.6, 5.65), distance);
            let mut eye_offset = follow.transform_vector3(offset);
            let reach = match sim.track.pilot {
                Some(Pilot::Akihabara) => station_clearance(origin, eye_offset),
                Some(Pilot::HarunaA | Pilot::HarunaB | Pilot::HarunaB2 | Pilot::HarunaB2Wide) => {
                    // Keep a sideways look inside the shoulder where the
                    // terrain starts rising into the rock cut.
                    let p = sim.track.sample(c.distance);
                    let right = Vec3::new(p.yaw.cos(), 0., p.yaw.sin());
                    let lateral = right.dot(origin - Vec3::new(p.x, p.y, p.z));
                    let across = right.dot(eye_offset);
                    let reach = sim.track.edge_width(p, lateral + across) + 1.;
                    if (lateral + across).abs() > reach {
                        (reach - lateral * across.signum()) / across.abs()
                    } else {
                        1.
                    }
                }
                None if c.x < -310. => {
                    boom_clearance(&sim.track.district.plots, origin, eye_offset)
                }
                None => 1.,
            };
            eye_offset.x *= reach;
            eye_offset.z *= reach;
            // Use the same uphill axis as the eye so a crest doesn't move the car
            // in the frame. look_to_rh takes a unit forward vector, not a displacement.
            let target_offset = chassis.transform_vector3(Vec3::Y * (height - dip * distance));
            let forward = (target_offset - eye_offset).normalize();
            (origin + eye_offset, forward)
        };
        (perspective * Mat4::look_to_rh(eye, dir, Vec3::Y), car, eye)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn pilot_views_follow_the_road_above_sea_level() {
        for pilot in [
            Pilot::Akihabara,
            Pilot::HarunaA,
            Pilot::HarunaB,
            Pilot::HarunaB2,
            Pilot::HarunaB2Wide,
        ] {
            let mut sim = Simulation::with_pilot(pilot);
            for d in [0., 46., sim.track.length * 0.5, sim.track.length] {
                sim.teleport(d, 10.);
                for camera in [0, 1, 2, 3, 5] {
                    let view = View {
                        camera,
                        ..View::default()
                    };
                    let (vp, body, eye) = view.matrices(&sim, 1.78);
                    assert!(vp.is_finite() && eye.y > sim.car.y + 0.3);
                    if camera == 2 {
                        let center = (vp * body).project_point3(Vec3::ZERO);
                        assert!(center.truncate().length() < 0.001);
                        assert!((0.0..1.0).contains(&center.z));
                    }
                    if camera == 3 && pilot != Pilot::Akihabara {
                        let side = View {
                            look: [PI * 0.5, 0.],
                            ..view
                        };
                        let eye = side.matrices(&sim, 1.78).2;
                        let p = sim.track.sample(d);
                        let lateral = (eye.x - p.x) * p.yaw.cos() + (eye.z - p.z) * p.yaw.sin();
                        assert!((lateral.abs() - (p.half_width + 1.)).abs() < 0.002);
                    }
                }
            }
        }
    }

    #[test]
    fn chase_orbits_inside_the_station_lane_and_under_the_railway() {
        let mut sim = Simulation::with_pilot(Pilot::Akihabara);
        sim.car.x = 129.5;
        sim.car.z = -76.;
        for camera in [0, 3] {
            for yaw in [-PI * 0.5, PI * 0.5] {
                let view = View {
                    camera,
                    look: [yaw, 0.],
                    ..View::default()
                };
                let (vp, _, eye) = view.matrices(&sim, 1.78);
                assert!(vp.is_finite());
                assert!(((eye.x - 129.5).abs() - 3.8).abs() < 0.001);
            }
        }
        let under_tracks = Vec3::new(150., 0., -42.);
        assert_eq!(station_clearance(under_tracks, Vec3::X * 10.), 1.);
        let at_pier = Vec3::new(137., 0., -41.2);
        assert!((0.6..0.63).contains(&station_clearance(at_pier, Vec3::Z * 10.)));
    }

    #[test]
    fn reversed_depth_separates_distant_windows_and_preserves_the_clip_range() {
        let view = Mat4::look_to_rh(
            Vec3::new(-672., 2.6, -147.),
            Vec3::new(-0.93, -0.12, 0.35).normalize(),
            Vec3::Y,
        );
        let projection = reversed_perspective(0.96, 16. / 9.);
        let vp = projection * view;
        let world = view.inverse();
        let depth = |d: f32| {
            vp.project_point3(world.transform_point3(Vec3::new(0., 0., -d)))
                .z
        };
        assert!(depth(0.15) > 1. && depth(0.17) < 1.);
        assert!(depth(9599.) > 0. && depth(9601.) < 0.);
        // Stress the 13 mm glass-to-frame gap from the original shop.
        for distance in [35., 100., 230., 335.] {
            assert!(depth(distance - 0.013) > depth(distance));
        }
    }

    #[test]
    fn chase_does_not_cross_a_storefront_when_looking_sideways() {
        let mut sim = Simulation::default();
        sim.travel(simulation::RoadKind::Electric, 0.);
        let plot = sim
            .track
            .district
            .plots
            .iter()
            .find(|p| p.kind == simulation::RoadKind::Electric)
            .unwrap();
        let [a, b] = plot.facing;
        let r = plot.width * 0.5 + 5.;
        sim.car.x = plot.centre[0] + r * a;
        sim.car.z = plot.centre[1] + r * b;
        sim.car.yaw = a.atan2(-b);
        sim.car.pitch = 0.;
        let view = View {
            camera: 3,
            ..View::default()
        };
        let eye = view.matrices(&sim, 1.78).2;
        let len = (eye.x - sim.car.x).hypot(eye.z - sim.car.z);
        assert!((4.44..4.46).contains(&len), "{len}");
        let from = Vec3::new(sim.car.x, sim.car.y, sim.car.z);
        assert_eq!(
            boom_clearance(&[*plot], from, Vec3::new(a, 0., b) * 10.),
            1.
        );
    }

    #[test]
    fn hard_braking_pulls_in_the_chase_boom_without_a_collision_snap() {
        let mut sim = Simulation::default();
        sim.teleport(720., 26.);
        let mut chase = Chase::default();
        let start = chase.update(&sim, 100);
        for _ in 0..18 {
            sim.tick(model::Input {
                brake: 1.,
                ..Default::default()
            });
            chase.update(&sim, 100);
        }
        assert!(chase.pose.braking > 0.4);
        let eye = |pose| View::default().matrices_with_chase(&sim, 1.78, pose).2;
        assert!(eye(start).distance(eye(chase.pose)) > 0.1);
        sim.teleport(720., 26.);
        assert_eq!(chase.update(&sim, 100).braking, 0.);
    }

    #[test]
    fn launch_pull_is_bounded_and_resets_on_teleport() {
        for stride in [1, 2, 4] {
            let mut sim = Simulation::with_setup(simulation::Setup::supercar()).unwrap();
            let mut chase = Chase::default();
            let rest = chase.update(&sim, 100);
            for tick in (stride..=36).step_by(stride) {
                sim.ticks = tick as u64;
                sim.car.speed = tick as f32 * 0.1; // 12 m/s²
                chase.update(&sim, 100);
            }
            let launch = chase.pose;
            assert!((0.92..0.95).contains(&launch.pull));
            assert_eq!(launch, chase.update(&sim, 100));
            let view = View::default();
            let eye_at = |pose| view.matrices_with_chase(&sim, 1.78, pose).2;
            assert!((0.30..0.41).contains(&eye_at(launch).distance(eye_at(rest))));
            sim.ticks += 2;
            sim.car.speed = 0.; // collision
            let after = chase.update(&sim, 100);
            assert!(after.pull < launch.pull && after.pull > 0.85);
            sim.teleport(720., 0.);
            assert_eq!(chase.update(&sim, 100), rest);
        }
    }

    #[test]
    fn speed_widens_the_lens_without_changing_fixed_views_or_vehicle_pose() {
        let mut sim = Simulation::with_setup(simulation::Setup::supercar()).unwrap();
        let idle = ChasePose::default();
        let fast = ChasePose {
            pace: 1.,
            pull: 1.,
            ..idle
        };
        for camera in [0, 1, 2, 3, 4, 5] {
            let view = View {
                camera,
                fov_percent: 100,
                ..View::default()
            };
            let (base, body, _) = view.matrices_with_chase(&sim, 1.78, idle);
            let (wide, moving, _) = view.matrices_with_chase(&sim, 1.78, fast);
            assert_eq!(body, moving);
            if matches!(camera, 2 | 4) {
                assert_eq!(base, wide);
            } else {
                // Compare the original 100% lens and the 150% default.
                let ratio = wide.row(0).truncate().length() / base.row(0).truncate().length();
                assert!((0.80..0.84).contains(&ratio));
                let default = View {
                    camera,
                    ..View::default()
                };
                let wider = default.matrices_with_chase(&sim, 1.78, fast).0;
                let ratio = wider.row(0).truncate().length() / base.row(0).truncate().length();
                let expected = (0.96_f32 / 2.).tan() / (1.215_f32 / 2.).tan();
                assert!((ratio - expected).abs() < 1e-5);
            }
            let debug = View {
                overlay: true,
                ..view
            };
            assert_eq!(debug.matrices_with_chase(&sim, 1.78, fast).0, base);
        }
        sim.select_vehicle(Base::Suv);
        let view = View {
            fov_percent: 0,
            ..View::default()
        };
        assert_eq!(
            view.matrices_with_chase(&sim, 1.78, idle),
            view.matrices_with_chase(&sim, 1.78, fast)
        );
    }

    #[test]
    fn speed_fov_scales_only_the_lens_on_every_driving_camera() {
        // The length of the second row is cot(vertical field of view / 2).
        let lens = |vp: Mat4| 2. * vp.row(1).truncate().length().recip().atan();
        let mut sim = Simulation::default();
        assert_eq!(View::default().fov_percent, 150);
        for car in Base::PLAYABLE {
            sim.select_vehicle(car);
            for (speed, widening) in [(0., 0.), (30., 0.0725), (60., 0.145), (105., 0.197)] {
                sim.car.speed = speed;
                for camera in [0, 1, 3, 5] {
                    let mut view = View {
                        camera,
                        ..View::default()
                    };
                    let (_, body, eye) = view.matrices(&sim, 1.78);
                    for percent in [0, 50, 100, 150, 200, u16::MAX] {
                        view.fov_percent = percent;
                        let (vp, car, position) = view.matrices(&sim, 1.78);
                        assert_eq!((car, position), (body, eye));
                        let expected = 0.96 + widening * percent.min(200) as f32 / 100.;
                        assert!((lens(vp) - expected).abs() < 1e-5);
                    }
                }
            }
        }
    }

    #[test]
    fn fast_lens_closes_on_simulation_time_and_resets_on_teleport() {
        for ticks_per_frame in [1, 2, 4] {
            let mut sim = Simulation::default();
            let mut chase = Chase::default();
            sim.car.speed = 100.;
            assert_eq!(chase.update(&sim, 100).fast, 1.);
            sim.car.speed = 60.;
            while sim.ticks < 24 {
                sim.ticks += ticks_per_frame;
                let pose = chase.update(&sim, 100);
                assert_eq!(pose, chase.update(&sim, 100));
            }
            assert!((chase.pose.fast - (-1_f32).exp()).abs() < 1e-5);
            sim.teleport(0., 30.);
            assert_eq!(chase.update(&sim, 100).fast, 0.);
        }
    }

    #[test]
    fn impact_cannot_snap_chase_and_history_does_not_survive_a_reset() {
        let mut sim = Simulation::default();
        sim.teleport(0., 14.);
        let mut chase = Chase::default();
        sim.ticks = 40;
        sim.car.side_speed = -10.;
        sim.car.yaw_rate = 1.;
        let before = chase.update(&sim, 100);
        sim.ticks += 2;
        sim.car.side_speed = 10.;
        sim.car.yaw_rate = -1.;
        assert!(before.angle - chase_angle(&sim.car, 1.) > 0.5);
        let after = chase.update(&sim, 100);
        assert!((0.0..0.021).contains(&(before.angle - after.angle)));
        assert_eq!(chase.update(&sim, 100), after); // paused
        sim.reset();
        assert_eq!(chase.update(&sim, 100).angle, 0.);
        sim.car.speed = 0.3;
        sim.car.side_speed = 5.;
        assert_eq!(chase_angle(&sim.car, 0.), 0.);
        sim.car.side_speed = 0.4;
        assert_eq!(chase_angle(&sim.car, 1.), 0.);
    }

    #[test]
    fn original_clean_turn_settles_quickly_at_different_frame_rates() {
        for ticks_per_frame in [1, 2, 4] {
            let mut sim = Simulation::default();
            sim.teleport(0., 12.);
            let mut chase = Chase::default();
            chase.update(&sim, 0);
            sim.car.yaw_rate = 0.5;
            sim.car.side_speed = -sim.car.yaw_rate * sim.car.hub_offset(2)[1];
            let target = chase_angle(&sim.car, 0.);
            while sim.ticks < 12 {
                sim.ticks += ticks_per_frame;
                let angle = chase.update(&sim, 0).angle;
                assert!(angle > 0. && angle < target);
            }
            assert!(chase.pose.angle > 0.9 * target); // within 100 ms
            sim.teleport(130., 18.);
            sim.ticks = 14; // even a jump forward must discard old camera history
            assert_eq!(chase.update(&sim, 0).angle, 0.);
        }
    }

    #[test]
    fn inertial_chase_tracks_a_clean_turn_across_the_yaw_wrap_then_resets() {
        for stride in [1, 2, 4] {
            let mut sim = Simulation::default();
            for sign in [-1., 1.] {
                sim.teleport(0., 20.);
                let mut chase = Chase::default();
                let car = &mut sim.car;
                car.yaw = sign * (PI - 0.2);
                car.yaw_rate = 0.5 * sign;
                car.side_speed = -car.yaw_rate * car.hub_offset(2)[1];
                chase.update(&sim, 100);
                while sim.ticks < 120 {
                    sim.ticks += stride;
                    sim.car.yaw =
                        wrap(sim.car.yaw + sim.car.yaw_rate * stride as f32 * STEP as f32);
                    let pose = chase.update(&sim, 100);
                    assert!((0.03..0.08).contains(&(pose.angle * sign)));
                    assert_eq!(pose, chase.update(&sim, 100));
                }
                let lag = chase.pose.angle / sim.car.yaw_rate;
                assert!((0.105..0.120).contains(&lag), "turn lag {lag} s");
                sim.teleport(130., 18.);
                sim.ticks = 122;
                assert_eq!(chase.update(&sim, 100).angle, 0.);
                assert_eq!(chase.heading.rate, 0.);
            }
        }
    }

    #[test]
    fn both_chases_hold_a_side_view_and_smooth_a_reversal_and_full_spin() {
        let mut sim = Simulation::default();
        sim.teleport(0., 20.);
        sim.car.pitch = 0.;
        for camera in [0, 3] {
            for stride in [1, 2, 4] {
                let mut previous_exposure = 0.;
                for chase_percent in [0, 50, 100, 150, 200] {
                    let view = View {
                        camera,
                        chase_percent,
                        ..View::default()
                    };
                    let mut chase = Chase::default();
                    let dt = stride as f32 * STEP as f32;
                    let mut last = 0.;
                    let mut rate = 0.;
                    let mut peak_accel = 0_f32;
                    // Keep traveling straight while the body swings both ways,
                    // spins once, then holds steady for the camera to catch up.
                    for tick in (0..=840).step_by(stride) {
                        let t = tick as f32 * STEP as f32;
                        let (angle, spin) = if tick < 240 {
                            let phase = PI * t;
                            (phase.sin(), PI * phase.cos())
                        } else if tick < 480 {
                            (PI * (t - 2.), PI)
                        } else {
                            (0., 0.)
                        };
                        sim.ticks = tick;
                        sim.car.yaw = wrap(angle);
                        sim.car.yaw_rate = spin;
                        sim.car.speed = 20. * angle.cos();
                        sim.car.side_speed = -20. * angle.sin();
                        let pose = chase.update(&sim, chase_percent);
                        let (vp, body, _) = view.matrices_with_chase(&sim, 1.78, pose);
                        let axis = vp.row(3);
                        let yaw = axis.x.atan2(-axis.z);
                        let next_rate = wrap(yaw - last) / dt;
                        if tick >= 2 * stride as u64 {
                            peak_accel = peak_accel.max((next_rate - rate).abs() / dt);
                        }
                        if tick == 60 {
                            let exposure = wrap(angle - yaw);
                            assert!(exposure > previous_exposure);
                            previous_exposure = exposure;
                        }
                        if matches!(tick, 60 | 180) && chase_percent > 0 {
                            assert!(wrap(angle - yaw) * angle > 0.55);
                        }
                        let roof = (vp * body).project_point3(Vec3::Y * 1.4);
                        assert!(roof.x.abs() < 0.01 && roof.y.abs() < 0.5);
                        last = yaw;
                        rate = next_rate;
                    }
                    assert!(last.abs() < 0.002);
                    if chase_percent == 0 {
                        assert!(peak_accel > 30.);
                    } else {
                        assert!(peak_accel < 26.);
                    }
                }
            }
        }
    }

    #[test]
    fn stick_orbits_the_frozen_chase_and_switching_inertia_preserves_heading() {
        let mut sim = Simulation::default();
        sim.teleport(0., 12.);
        sim.ticks = 42;
        sim.car.pitch = 0.;
        sim.car.side_speed = -17.;
        let mut chase = Chase::default();
        let mut view = View::default();
        let mut driver = DriverCamera::default();
        let pose = chase.update(&sim, view.chase_percent);
        driver.stick(1., 0.);
        for _ in 0..30 {
            driver.update(&mut view, 1. / 60.);
            let axis = view.matrices_with_chase(&sim, 1.78, pose).0.row(3);
            let gaze = wrap(axis.x.atan2(-axis.z) - (sim.car.yaw - pose.angle));
            assert!((gaze - view.look[0]).abs() < 1e-5);
        }
        let mut last = pose;
        for setting in [0, 200, 50, 100] {
            assert_eq!(chase.update(&sim, setting), last);
            sim.ticks += 1;
            let next = chase.update(&sim, setting);
            assert!((next.angle - last.angle).abs() < 0.011);
            last = next;
        }
    }

    #[test]
    fn automatic_chase_does_not_affect_other_camera_modes() {
        let sim = Simulation::default();
        for camera in [1, 2, 4, 5] {
            let view = View {
                camera,
                look: [1.2, 0.05],
                ..View::default()
            };
            assert_eq!(
                view.matrices_with_chase(
                    &sim,
                    1.78,
                    ChasePose {
                        angle: 0.25,
                        ..ChasePose::default()
                    }
                ),
                view.matrices(&sim, 1.78)
            );
        }
    }

    #[test]
    fn chase_shows_the_nose_turning_into_a_clean_corner() {
        let mut setup = simulation::Setup::b600();
        setup.wheelbase_m += 0.02;
        let mut sim = Simulation::with_setup(setup).unwrap();
        sim.teleport(0., 10.);
        for yaw_rate in [-0.6, 0.6] {
            sim.car.yaw_rate = yaw_rate;
            sim.car.side_speed = -yaw_rate * sim.car.hub_offset(2)[1];
            // Pure rotation about the rear axle leaves only the normal turn lag.
            assert!((chase_angle(&sim.car, 0.) - yaw_rate * 0.08).abs() < 1e-6);
            for camera in [0, 3] {
                let view = View {
                    camera,
                    ..View::default()
                };
                let (vp, body, _) = view.matrices(&sim, 16. / 9.);
                let screen = vp * body;
                let nose = screen.project_point3(-Vec3::Z * 2.);
                let tail = screen.project_point3(Vec3::Z * 2.);
                assert!((nose.x - tail.x) * yaw_rate > 0.);
                assert!(nose.x.abs() < 0.04 && tail.x.abs() < 0.04);
            }
        }
    }

    #[test]
    fn perspective_projects_a_camera_facing_square_to_equal_pixel_sides() {
        let mut sim = Simulation::default();
        sim.teleport(64., 12.); // bridge incline
        for camera in [0, 1, 3, 5] {
            for yaw in [0., PI * 0.5, PI] {
                let view = View {
                    camera,
                    look: [yaw, 0.07],
                    ..View::default()
                };
                for (w, h) in [(1080., 1080.), (1920., 1080.), (2400., 1080.)] {
                    let (vp, _, eye) = view.matrices(&sim, w / h);
                    // The last row maps a world point to its forward depth.
                    let forward = vp.row(3).truncate().normalize();
                    let right = forward.cross(Vec3::Y).normalize();
                    let up = right.cross(forward);
                    let centre = eye + forward * 8.;
                    let ndc = vp.project_point3(centre);
                    let horizontal = vp.project_point3(centre + right) - ndc;
                    let vertical = vp.project_point3(centre + up) - ndc;
                    let pixels_x = horizontal.x * w * 0.5;
                    let pixels_y = vertical.y * h * 0.5;
                    assert!(pixels_x > 0. && (pixels_x - pixels_y).abs() < 0.02);
                }
            }
        }
    }

    #[test]
    fn chase_framing_tracks_road_pitch_in_both_directions() {
        let mut sim = Simulation::default();
        for camera in [0, 3] {
            let view = View {
                camera,
                ..View::default()
            };
            let roof_y = [0., 64., 176.].map(|distance| {
                sim.teleport(distance, 12.);
                let (vp, car, _) = view.matrices(&sim, 16. / 9.);
                (vp * car).project_point3(Vec3::Y * 1.4).y
            });
            assert!(roof_y.iter().all(|y| (y - roof_y[0]).abs() < 0.0001));
        }
    }

    #[test]
    fn stick_returns_to_center_and_crosses_rear_without_a_spin() {
        let mut camera = DriverCamera::default();
        let mut view = View::default();
        for (x, y, yaw) in [
            (1., 0., PI * 0.5),
            (0.01, -1., PI),
            (-0.01, -1., -PI),
            (-1., 0., -PI * 0.5),
            (0.05, 0., 0.),
        ] {
            camera.stick(x, y);
            for _ in 0..30 {
                camera.update(&mut view, 1. / 60.);
                if x < 0. && y < 0. {
                    assert!(view.look[0].abs() > 3.);
                }
            }
            assert!((view.look[0] - yaw).abs() < 0.02);
        }
        camera.stick(1., 0.);
        camera.update(&mut view, 0.1);
        camera.center();
        camera.update(&mut view, 0.);
        assert_eq!(view.look, [0.; 2]);
    }

    #[test]
    fn player_cameras_clear_the_lower_pass_and_skip_debug_modes() {
        let mut sim = Simulation::default();
        let lower = sim
            .track
            .points
            .iter()
            .filter(|p| p.y < 0.1)
            .min_by(|a, b| a.x.hypot(a.z).total_cmp(&b.x.hypot(b.z)))
            .unwrap();
        sim.teleport(lower.distance, 10.);
        let mut camera = DriverCamera::default();
        let mut view = View::default();
        for mode in [0, 3, 1, 5, 0] {
            for i in 0..32 {
                let a = i as f32 * PI / 16.;
                camera.stick(a.sin(), a.cos());
                camera.update(&mut view, 0.1);
                assert_eq!(view.camera, mode);
                let (vp, _, eye) = view.matrices(&sim, 1.78);
                assert!(vp.is_finite() && (0.35..6.4).contains(&eye.y));
            }
            camera.cycle();
        }
    }

    #[test]
    fn overhead_frames_both_edges_on_desktop_and_mobile() {
        let sim = Simulation::default();
        let view = View {
            camera: 2,
            ..View::default()
        };
        for aspect in [1., 16. / 9., 20. / 9.] {
            let (vp, _, _) = view.matrices(&sim, aspect);
            assert!(vp.project_point3(Vec3::Y).z > vp.project_point3(Vec3::ZERO).z);
            for p in &sim.track.points {
                for side in [-1., 1.] {
                    let edge = Vec3::new(
                        p.x + side * p.half_width * p.yaw.cos(),
                        p.y,
                        p.z + side * p.half_width * p.yaw.sin(),
                    );
                    let ndc = vp.project_point3(edge);
                    assert!(ndc.x.abs() < 1. && ndc.y.abs() < 1. && (0.0..1.0).contains(&ndc.z));
                }
            }
        }
    }

    #[test]
    fn chase_keeps_the_car_in_frame_across_both_decks() {
        let mut sim = Simulation::default();
        let view = View::default();
        for i in 0..100 {
            sim.teleport(sim.track.length * i as f32 / 100., 12.);
            let (vp, car, _) = view.matrices(&sim, 16. / 9.);
            for pt in [Vec3::new(0., 1.4, 0.), Vec3::new(0., 0., 2.08)] {
                let ndc = (vp * car).project_point3(pt);
                assert!(ndc.is_finite() && ndc.x.abs() < 1. && ndc.y.abs() < 1.);
            }
        }
    }
}
