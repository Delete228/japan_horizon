use glam::{Mat4, Vec3};
use simulation::Simulation;

#[derive(Default, Clone, Copy)]
pub struct View {
    pub camera: u8,
    pub overlay: bool,
    pub eye: [f32; 3],
    pub target: [f32; 3],
}

impl View {
    pub fn matrices(&self, sim: &Simulation, aspect: f32) -> (Mat4, Mat4, Vec3) {
        let c = sim.car;
        let origin = Vec3::new(c.x, c.y, c.z);
        let chassis = Mat4::from_rotation_y(-c.yaw) * Mat4::from_rotation_x(c.pitch);
        let car = Mat4::from_translation(origin) * chassis * Mat4::from_rotation_z(-c.roll);
        let perspective = Mat4::perspective_rh(0.96, aspect, 0.16, 1600.);
        if self.camera == 2 {
            let eye = Vec3::new(28., 500., 0.);
            let v = (286. / aspect).max(147.);
            let h = v * aspect;
            let vp = Mat4::orthographic_rh(-h, h, -v, v, 1., 800.)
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
        let (offset, dip) = match self.camera {
            1 => (Vec3::new(0., 1.22, -1.28), 0.10),
            3 => (Vec3::new(0., 4.25, 10.7), 0.21),
            _ => (Vec3::new(0., 2.65, 6.95), 0.14),
        };
        // Aim partly into the direction of travel while sliding.
        let drift = c.side_speed.atan2(c.speed.abs().max(6.)).clamp(-0.55, 0.55);
        let follow = chassis * Mat4::from_rotation_y(-drift * 0.52);
        let eye = origin + follow.transform_vector3(offset);
        let dir = follow.transform_vector3(Vec3::new(0., -dip, -1.));
        (perspective * Mat4::look_to_rh(eye, dir, Vec3::Y), car, eye)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn overhead_frames_both_edges_on_desktop_and_mobile() {
        let sim = Simulation::default();
        let view = View {
            camera: 2,
            ..View::default()
        };
        for aspect in [1., 16. / 9., 20. / 9.] {
            let (vp, _, _) = view.matrices(&sim, aspect);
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
