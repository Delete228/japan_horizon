//! Fixed-step contact with solid plots and breakaway roadside bollards.
use super::{
    Car, District,
    collision::{self, CONTACT_MARGIN, Contact},
};
use std::f32::consts::FRAC_PI_2;

#[derive(Clone, Copy, Default, Debug)]
pub struct PostState {
    /// World X/Z direction of the leaning post.
    pub fall: [f32; 2],
    /// Radians from vertical, clamped at the ground.
    pub angle: f32,
    angular_speed: f32,
    broken: bool,
}

// All contact calculations below use [forward, right] in the car frame.
type V = [f32; 2];

fn dot(a: V, b: V) -> f32 {
    a[0] * b[0] + a[1] * b[1]
}

fn move_by(p: V, d: V, t: f32) -> V {
    [p[0] + d[0] * t, p[1] + d[1] * t]
}

#[derive(Clone, Copy)]
struct Hull {
    centre: V,
    axes: [V; 2],
    half: V,
}

impl Hull {
    fn radius(self, axis: V) -> f32 {
        self.half[0] * dot(self.axes[0], axis).abs() + self.half[1] * dot(self.axes[1], axis).abs()
    }

    // Return the separating gap and append at most two contacts. A broadside
    // hit needs both ends of the touching edge to avoid artificial rotation.
    fn against(self, wall: Self, car: &Car, contacts: &mut [Contact], count: &mut usize) -> f32 {
        let delta = move_by(wall.centre, self.centre, -1.);
        let mut gap = f32::NEG_INFINITY;
        let mut normal = [0.; 2];
        let mut on_car = false;
        let mut face = 0;
        for (hull, is_car) in [(wall, false), (self, true)] {
            for (i, axis) in hull.axes.into_iter().enumerate() {
                let distance = dot(delta, axis);
                let separation = distance.abs() - wall.radius(axis) - self.radius(axis);
                if separation > gap {
                    gap = separation;
                    normal = axis.map(|x| x * distance.signum());
                    on_car = is_car;
                    face = i;
                }
            }
        }
        if gap > CONTACT_MARGIN {
            return gap;
        }

        // Clip the incident edge against the two ends of the reference face.
        // Choose its direction so that the projected slope is always positive.
        let (reference, incident, outward) = if on_car {
            (self, wall, normal)
        } else {
            (wall, self, normal.map(|x| -x))
        };
        let tangent = reference.axes[1 - face];
        let width = reference.half[1 - face];
        let [a, b] = incident.axes.map(|axis| dot(axis, outward));
        let i = usize::from(b.abs() > a.abs());
        let edge = move_by(
            incident.centre,
            incident.axes[i],
            -[a, b][i].signum() * incident.half[i],
        );
        let mut direction = incident.axes[1 - i];
        let slope = dot(direction, tangent);
        direction = direction.map(|x| x * slope.signum());
        let centre = dot(move_by(edge, reference.centre, -1.), tangent);
        let lo = ((-width - centre) / slope.abs()).max(-incident.half[1 - i]);
        let hi = ((width - centre) / slope.abs()).min(incident.half[1 - i]);
        for t in [lo, hi] {
            if lo > hi || *count == contacts.len() {
                break;
            }
            let point = move_by(edge, direction, t);
            let depth = reference.half[face] - dot(move_by(point, reference.centre, -1.), outward);
            if depth >= -CONTACT_MARGIN {
                let [along, across] = if on_car {
                    move_by(point, normal, depth)
                } else {
                    point
                };
                contacts[*count] = Contact::new(car, along, across, normal[0], normal[1], depth);
                *count += 1;
            }
            if hi - lo < 0.001 {
                break;
            }
        }
        gap
    }
}

struct Wall {
    center: V,
    /// World direction and half-size along this axis and the perpendicular.
    facing: V,
    half: V,
}

fn solids(c: &mut Car, walls: impl Iterator<Item = Wall>, touching: &mut bool) -> bool {
    let [rear, front, width] = collision::bounds(c);
    let (sin, cos) = c.yaw.sin_cos();
    let to_local = |[x, z]: V| [x * sin - z * cos, x * cos + z * sin];
    let car = Hull {
        centre: [(front + rear) * 0.5, 0.],
        axes: [[1., 0.], [0., 1.]],
        half: [(front - rear) * 0.5, width],
    };
    let mut contacts = [Contact::default(); 8];
    let mut count = 0;
    let mut gap = f32::INFINITY;
    for plot in walls {
        let delta = move_by(plot.center, [c.x, c.z], -1.);
        let [f, r] = to_local(plot.facing);
        let wall = Hull {
            centre: to_local(delta),
            axes: [[f, r], [-r, f]],
            half: plot.half,
        };
        gap = gap.min(car.against(wall, c, &mut contacts, &mut count));
    }
    collision::apply(c, &mut contacts[..count], gap, touching)
}

pub(super) fn resolve_blocks<'a>(
    c: &mut Car,
    blocks: impl Iterator<Item = &'a super::Block>,
    touching: &mut bool,
) -> bool {
    let y = c.y;
    let walls = blocks.filter_map(|block| {
        let [x, base, z] = block.center;
        let [w, h, d] = block.half;
        // Allow the car to pass under a raised floor or above a short pier.
        if base - h > y + 1.8 || base + h < y + 0.1 {
            return None;
        }
        let (s, k) = block.yaw.sin_cos();
        Some(Wall {
            center: [x, z],
            facing: [k, s],
            half: [w, d],
        })
    });
    solids(c, walls, touching)
}

pub(super) fn resolve(
    c: &mut Car,
    district: &District,
    posts: &mut [PostState],
    touching: &mut bool,
) -> bool {
    let [rear, front, width] = collision::bounds(c);
    let radius = front.max(-rear).hypot(width);
    let center = [c.x, c.z];
    let nearby = district.index.near_plots(c.x, c.z);
    let plots = (0..nearby.map_or(district.plots.len(), <[usize]>::len)).filter_map(|i| {
        let plot = &district.plots[nearby.map_or(i, |indices| indices[i])];
        let delta = move_by(plot.centre, center, -1.);
        let reach = radius + plot.radius() + 0.08;
        (dot(delta, delta) <= reach * reach).then_some(Wall {
            center: plot.centre,
            facing: plot.facing,
            half: [plot.depth() * 0.5, plot.width * 0.5],
        })
    });
    let fixtures = district.fixtures.iter().filter_map(|&[x, z, w, d]| {
        ((center[0] - x).abs() <= w + radius && (center[1] - z).abs() <= d + radius).then_some(
            Wall {
                center: [x, z],
                facing: [1., 0.],
                half: [w, d],
            },
        )
    });
    let impact = solids(c, plots.chain(fixtures), touching);
    for (&position, post) in district.posts.iter().zip(posts) {
        post.update(c, position, radius);
    }
    impact
}

impl PostState {
    /// True from the first breakaway impulse until the next run.
    pub fn is_broken(&self) -> bool {
        self.broken
    }

    fn update(&mut self, c: &mut Car, position: V, radius: f32) {
        const DT: f32 = model::STEP as f32;
        const POST_RADIUS: f32 = 0.1;
        if self.angle >= FRAC_PI_2 {
            return;
        }
        let mut target = 0.;
        if !self.broken {
            let [x, z] = move_by(position, [c.x, c.z], -1.);
            if x * x + z * z <= (radius + POST_RADIUS).powi(2) {
                let (s, k) = c.yaw.sin_cos();
                let [rear, front, width] = collision::bounds(c);
                let (f, r) = (x * s - z * k, x * k + z * s);
                let along = f.clamp(rear, front);
                let across = r.clamp(-width, width);
                let distance = (f - along).hypot(r - across);
                if distance < POST_RADIUS {
                    let vf = c.speed - c.yaw_rate * across;
                    let vr = c.side_speed + c.yaw_rate * along;
                    let speed = vf.hypot(vr);
                    // A stationary or receding bumper cannot knock a post down.
                    // Keep the initial bend direction as the bumper pulls away.
                    let closing = vf * (f - along) + vr * (r - across);
                    let pushing = speed > 0.001 && (distance == 0. || closing > 0.);
                    if pushing && self.angle == 0. {
                        self.fall = [(vf * s + vr * k) / speed, (-vf * k + vr * s) / speed];
                    }
                    let inset = (front - f).min(f - rear).min(width - r.abs()).max(0.);
                    let depth = POST_RADIUS - distance + inset;
                    if pushing || self.angle > 0. {
                        target = (depth * 3.).min(0.7);
                    }
                    if pushing && (speed > 1.5 || depth > 0.25) {
                        // A breakaway base fails once. Transfer only a small
                        // fraction of momentum, even at parking speed.
                        self.broken = true;
                        self.angular_speed = (speed * 0.5).clamp(2., 12.);
                        let keep = 1. - (0.25 / speed.max(1.)).min(0.015);
                        c.speed *= keep;
                        c.side_speed *= keep;
                        c.yaw_rate *= keep;
                    }
                }
            }
        }
        if self.broken {
            // Homogeneous 1 m rod pivoting about its foot under gravity.
            self.angular_speed += 1.5 * 9.81 * self.angle.sin() * DT;
        } else if self.angle > 0. || target > 0. {
            self.angular_speed += (400. * (target - self.angle) - 40. * self.angular_speed) * DT;
        } else {
            return;
        }
        self.angle = (self.angle + self.angular_speed * DT).clamp(0., FRAC_PI_2);
        if self.angle == FRAC_PI_2 || (target == 0. && !self.broken && self.angle < 0.0001) {
            self.angular_speed = 0.;
            if !self.broken {
                *self = Self::default();
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{Plot, RoadKind, Setup, Simulation};
    use model::Input;

    fn scene() -> (Car, District) {
        let mut c = Simulation::default().car;
        c.x = 0.;
        c.z = 0.;
        c.yaw = 0.;
        let district = District {
            index: Default::default(),
            roads: vec![],
            rails: vec![],
            fences: vec![],
            plots: vec![],
            posts: vec![],
            props: vec![],
            fixtures: vec![],
        };
        (c, district)
    }

    fn wall(centre: V, facing: V, width: f32) -> Plot {
        Plot {
            centre,
            facing,
            width,
            id: 0,
            kind: RoadKind::Electric,
        }
    }

    #[test]
    fn flat_rotated_facade_stops_a_fast_car_once_without_yaw_or_chatter() {
        for yaw in [0., -0.73, 0.51, FRAC_PI_2] {
            let (mut c, mut d) = scene();
            c.yaw = yaw;
            c.speed = 105.;
            let (s, k) = yaw.sin_cos();
            let depth = c.speed * model::STEP as f32;
            let distance = 8. + 2.1 - depth;
            d.plots
                .push(wall([distance * s, -distance * k], [-s, k], 16.));
            let mut touching = false;
            assert!(resolve(&mut c, &d, &mut [], &mut touching));
            for _ in 0..120 {
                assert!(!resolve(&mut c, &d, &mut [], &mut touching));
                assert!((c.x + s * depth).hypot(c.z - k * depth) < 0.0001);
                assert!(c.speed.hypot(c.side_speed) < 0.001 && c.yaw_rate.abs() < 0.001);
            }
            c.x -= s * 0.2;
            c.z += k * 0.2;
            assert!(!resolve(&mut c, &d, &mut [], &mut touching));
            assert!(!touching);
        }
    }

    #[test]
    fn protruding_building_corner_hits_the_bumper_even_between_car_corners() {
        let (mut c, mut d) = scene();
        let a = std::f32::consts::FRAC_1_SQRT_2;
        d.plots.push(wall([0., -8. * a - 2.], [a, a], 8.));
        c.speed = 25.;
        assert!(resolve(&mut c, &d, &mut [], &mut false));
        assert!((c.z - 0.1).abs() < 0.0001);
        assert!(c.speed.abs() < 0.001 && c.yaw_rate.abs() < 0.001);
    }

    #[test]
    fn two_angled_facades_project_both_bumper_corners_clear() {
        let (mut c, mut d) = scene();
        c.speed = 30.;
        let a = 3f32.sqrt() * 0.5;
        let distance = 2.1 * 0.5 + 0.89 * a - 0.1;
        for side in [-a, a] {
            let n = [side, -0.5];
            d.plots
                .push(wall(n.map(|x| x * (distance + 2.)), [-side, 0.5], 4.));
        }
        assert!(resolve(&mut c, &d, &mut [], &mut false));
        assert!(c.x.abs() < 0.001 && (c.z - 0.2).abs() < 0.001);
    }

    #[test]
    fn oblique_impact_projects_out_and_never_accelerates_the_car() {
        let (mut c, mut d) = scene();
        d.plots.push(wall([0., -12.], [0., 1.], 24.));
        for i in -85i32..=85 {
            c.yaw = (i as f32).to_radians();
            let (s, k) = c.yaw.sin_cos();
            let extent = 2.1 * k + 0.89 * s.abs();
            c.x = 0.;
            c.z = extent - 0.2;
            c.speed = 40.;
            c.side_speed = 0.;
            c.yaw_rate = 0.;
            assert!(resolve(&mut c, &d, &mut [], &mut false));
            assert!((c.z - extent).abs() < 0.0001);
            let energy =
                c.speed.powi(2) + c.side_speed.powi(2) + c.yaw_rate.powi(2) / c.mass_to_inertia();
            assert!(energy < 40f32.powi(2));
            if i.abs() >= 80 {
                assert!(c.speed > 30.);
            }
        }
    }

    #[test]
    fn side_scrape_keeps_forward_motion_and_allows_steering_away() {
        let (mut c, mut d) = scene();
        d.plots.push(wall([20., 0.], [-1., 0.], 40.));
        c.x = -0.88;
        c.speed = 35.;
        c.side_speed = 2.;
        let mut touching = false;
        assert!(resolve(&mut c, &d, &mut [], &mut touching));
        assert!(c.speed > 33.);
        assert!((c.x + 0.89).abs() < 0.0001);
        c.side_speed = -1.;
        c.yaw_rate = 0.;
        let before = c.speed;
        assert!(!resolve(&mut c, &d, &mut [], &mut touching));
        assert_eq!((c.speed, c.side_speed), (before, -1.));
    }

    #[test]
    fn bollards_bend_then_spring_back_at_walking_pace_and_break_once_at_speed() {
        let (mut c, mut d) = scene();
        d.posts.extend([[0., -2.14], [0., 2.]]);
        let mut posts = [PostState::default(); 2];
        c.speed = 0.3;
        for _ in 0..40 {
            resolve(&mut c, &d, &mut posts[..1], &mut false);
        }
        assert!((0.1..0.2).contains(&posts[0].angle));
        c.speed = -3.;
        for _ in 0..120 {
            assert!(!resolve(&mut c, &d, &mut posts, &mut false));
            c.z += 0.025;
        }
        assert_eq!(posts[0].angle, 0.);
        assert_eq!(posts[1].fall, [0., 1.]);
        assert_eq!(posts[1].angle, FRAC_PI_2);
        assert!((-3.0..-2.94).contains(&c.speed));
    }

    #[test]
    fn electric_street_bollard_falls_before_the_building_hit_and_resets_on_travel() {
        let mut sim = Simulation::with_setup(Setup::b600()).unwrap();
        sim.travel(RoadKind::Electric, 21.);
        let input = Input {
            steer: -1.,
            gas: 0.3,
            ..Default::default()
        };
        for _ in 0..180 {
            sim.tick(input);
        }
        assert_eq!(sim.contacts, 0);
        assert!(sim.posts.iter().any(|p| p.is_broken() && p.angle > 0.));
        for _ in 0..90 {
            sim.tick(input);
        }
        assert!(sim.touching_building);
        assert_eq!(sim.contacts, 1);
        assert!(sim.posts.iter().any(|p| p.angle == FRAC_PI_2));
        sim.travel(RoadKind::Electric, 0.);
        assert!(sim.posts.iter().all(|p| p.angle == 0. && !p.broken));
    }
}
