use glam::{Mat4, Vec3};
use model::STEP;
use simulation::{Base, Car, Simulation};
use std::f32::consts::PI;

// Build reversed Z directly. Computing 1 - depth after projection would
// already have rounded distant window panes to the depth of their walls.
pub(super) fn reversed_perspective(fov: f32, aspect: f32) -> Mat4 {
    const NEAR: f32 = 0.16;
    const FAR: f32 = 1600.;
    Mat4::perspective_rh(fov, aspect, FAR, NEAR)
}

// Camera input stays in presentation time. Releasing the stick recentres the view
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
            // Blend small deflections towards straight ahead. Maintain a continuous
            // direction across the +/- pi boundary when looking back.
            let yaw = angle - (1. - strength) * angle.sin();
            [yaw, forward.clamp(0., 1.) * strength * 0.11]
        } else {
            [0.; 2]
        };
    }

    pub fn update(&mut self, view: &mut View, dt: f32) {
        let alpha = 1. - (-15. * dt.clamp(0., 0.1)).exp();
        let wrap = |angle: f32| (angle + PI).rem_euclid(2. * PI) - PI;
        self.look[0] = wrap(self.look[0] + alpha * wrap(self.target[0] - self.look[0]));
        self.look[1] += alpha * (self.target[1] - self.look[1]);
        view.camera = self.mode;
        view.look = self.look;
    }
}

#[derive(Default, Clone, Copy)]
pub struct View {
    pub camera: u8,
    /// View yaw to the right and pitch down in radians.
    pub look: [f32; 2],
    pub overlay: bool,
    pub eye: [f32; 3],
    pub target: [f32; 3],
}

fn chase_angle(c: &Car) -> f32 {
    // The centre moves sideways even in a clean turn. Follow rear-axle slip,
    // fading it out at walking speed where a small bump can dominate heading.
    let speed = c.speed.abs();
    let rear_side = c.side_speed + c.yaw_rate * c.hub_offset(2)[1];
    let drift = rear_side.atan2(speed.max(6.)) * ((speed - 1.) / 5.).clamp(0., 1.);
    let trail = 0.08 * c.yaw_rate * (speed / 4.).min(1.);
    (trail - drift * 0.52).clamp(-0.286, 0.286)
}

#[derive(Clone, Copy, Default, PartialEq, Debug)]
pub(super) struct ChasePose {
    angle: f32,
    pace: f32,
    pull: f32,
    braking: f32,
}

impl ChasePose {
    fn at_speed(car: &Car, speed: f32) -> Self {
        Self {
            angle: chase_angle(car),
            // Reach the widest lens at 216 km/h, independently of engine RPM.
            pace: (speed / 60.).clamp(0., 1.),
            pull: 0.,
            braking: 0.,
        }
    }
}

/// Follow simulation time so a pause freezes the lens and boom while the
/// driver can still orbit the car or switch views.
#[derive(Default)]
pub(super) struct Chase {
    previous: Option<(u64, Vec3, f32)>,
    pose: ChasePose,
}

impl Chase {
    pub(super) fn update(&mut self, sim: &Simulation) -> ChasePose {
        let speed = sim.car.speed.hypot(sim.car.side_speed);
        let target = ChasePose::at_speed(&sim.car, speed);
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
            // A rail impact can flip slip and yaw rate in a single tick.
            let change = (target.angle - self.pose.angle) * (1. - (-24. * dt).exp());
            let limit = 1.2 * dt;
            self.pose.angle += change.clamp(-limit, limit);
            self.pose.pace += (target.pace - self.pose.pace) * (1. - (-5. * dt).exp());
            // Let the car surge ahead of the camera under acceleration. Use
            // ground speed so shifting, wheelspin and yaw cannot shake the view.
            let acceleration = (speed - previous_speed) / dt;
            // Follow longitudinal tyre deceleration. Contact impulses never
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
            self.pose = target;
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
        if delta.length_squared() > 30. * 30. {
            continue;
        }
        let n = Vec3::new(plot.facing[0], 0., plot.facing[1]);
        let extent = plot.width * 0.5 + 0.55;
        let mut near = 0_f32;
        let mut far = reach;
        for axis in [n, n.cross(Vec3::Y)] {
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

impl View {
    pub fn matrices(&self, sim: &Simulation, aspect: f32) -> (Mat4, Mat4, Vec3) {
        self.matrices_with_chase(
            sim,
            aspect,
            ChasePose::at_speed(&sim.car, sim.car.speed.hypot(sim.car.side_speed)),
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
        let car = Mat4::from_translation(origin) * chassis * Mat4::from_rotation_z(-c.roll);
        // Keep the SUV, telemetry overlay and survey cameras on their fixed lens.
        let strength = if self.overlay || matches!(self.camera, 2 | 4) {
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
        // Preserve the existing lens through 216 km/h. On the mile the
        // field of view opens another three degrees without pulsing on shifts.
        let fast = ((c.speed.hypot(c.side_speed) - 60.) / 40.).clamp(0., 1.);
        let fov = 0.96 + 0.145 * pace + 0.025 * pull + 0.052 * strength * fast;
        let perspective = reversed_perspective(fov, aspect);
        if self.camera == 2 {
            let eye = if sim.road_kind().is_some() {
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
                (Vec3::new(0., 1.25, -1.17), 0.095)
            } else {
                (Vec3::new(0., 0.60, -2.07), 0.045)
            };
            let aim = orbit * Mat4::from_rotation_x(-dip - down);
            (
                origin + chassis.transform_vector3(offset),
                aim.transform_vector3(-Vec3::Z),
            )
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
            if c.x < -310. {
                let reach = boom_clearance(&sim.track.district.plots, origin, eye_offset);
                eye_offset.x *= reach;
                eye_offset.z *= reach;
            }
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
        assert!(depth(1599.) > 0. && depth(1601.) < 0.);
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
        let start = chase.update(&sim);
        for _ in 0..18 {
            sim.tick(model::Input {
                brake: 1.,
                ..Default::default()
            });
            chase.update(&sim);
        }
        assert!(chase.pose.braking > 0.4);
        let eye = |pose| View::default().matrices_with_chase(&sim, 1.78, pose).2;
        assert!(eye(start).distance(eye(chase.pose)) > 0.1);
        sim.teleport(720., 26.);
        assert_eq!(chase.update(&sim).braking, 0.);
    }

    #[test]
    fn launch_pull_is_bounded_and_resets_on_teleport() {
        for stride in [1, 2, 4] {
            let mut sim = Simulation::with_setup(simulation::Setup::supercar()).unwrap();
            let mut chase = Chase::default();
            let rest = chase.update(&sim);
            for tick in (stride..=36).step_by(stride) {
                sim.ticks = tick as u64;
                sim.car.speed = tick as f32 * 0.1; // 12 m/s²
                chase.update(&sim);
            }
            let launch = chase.pose;
            assert!((0.92..0.95).contains(&launch.pull));
            assert_eq!(launch, chase.update(&sim));
            let view = View::default();
            let eye_at = |pose| view.matrices_with_chase(&sim, 1.78, pose).2;
            assert!((0.30..0.41).contains(&eye_at(launch).distance(eye_at(rest))));
            sim.ticks += 2;
            sim.car.speed = 0.; // collision
            let after = chase.update(&sim);
            assert!(after.pull < launch.pull && after.pull > 0.85);
            sim.teleport(720., 0.);
            assert_eq!(chase.update(&sim), rest);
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
                ..View::default()
            };
            let (base, body, _) = view.matrices_with_chase(&sim, 1.78, idle);
            let (wide, moving, _) = view.matrices_with_chase(&sim, 1.78, fast);
            assert_eq!(body, moving);
            if matches!(camera, 2 | 4) {
                assert_eq!(base, wide);
            } else {
                // Horizontal projection scale is cot(FOV/2) / aspect.
                let ratio = wide.row(0).truncate().length() / base.row(0).truncate().length();
                assert!((0.80..0.84).contains(&ratio));
            }
            let debug = View {
                overlay: true,
                ..view
            };
            assert_eq!(debug.matrices_with_chase(&sim, 1.78, fast).0, base);
        }
        sim.select_vehicle(Base::Suv);
        let view = View::default();
        assert_eq!(
            view.matrices_with_chase(&sim, 1.78, idle),
            view.matrices_with_chase(&sim, 1.78, fast)
        );
    }

    #[test]
    fn impact_cannot_snap_chase_and_history_does_not_survive_a_reset() {
        let mut sim = Simulation::default();
        sim.teleport(0., 14.);
        let mut chase = Chase::default();
        sim.ticks = 40;
        sim.car.side_speed = -10.;
        sim.car.yaw_rate = 1.;
        let before = chase.update(&sim);
        sim.ticks += 2;
        sim.car.side_speed = 10.;
        sim.car.yaw_rate = -1.;
        assert!(before.angle - chase_angle(&sim.car) > 0.5);
        let after = chase.update(&sim);
        assert!((0.0..0.021).contains(&(before.angle - after.angle)));
        assert_eq!(chase.update(&sim), after); // paused
        sim.reset();
        assert_eq!(chase.update(&sim).angle, 0.);
        sim.car.speed = 0.3;
        sim.car.side_speed = 5.;
        assert_eq!(chase_angle(&sim.car), 0.);
    }

    #[test]
    fn clean_turn_settles_quickly_at_different_frame_rates() {
        for ticks_per_frame in [1, 2, 4] {
            let mut sim = Simulation::default();
            sim.teleport(0., 12.);
            let mut chase = Chase::default();
            chase.update(&sim);
            sim.car.yaw_rate = 0.5;
            sim.car.side_speed = -sim.car.yaw_rate * sim.car.hub_offset(2)[1];
            let target = chase_angle(&sim.car);
            while sim.ticks < 12 {
                sim.ticks += ticks_per_frame;
                let angle = chase.update(&sim).angle;
                assert!(angle > 0. && angle < target);
            }
            assert!(chase.pose.angle > 0.9 * target); // within 100 ms
            sim.teleport(130., 18.);
            sim.ticks = 14; // even a jump forward must discard old camera history
            assert_eq!(chase.update(&sim).angle, 0.);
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
            assert!((chase_angle(&sim.car) - yaw_rate * 0.08).abs() < 1e-6);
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
