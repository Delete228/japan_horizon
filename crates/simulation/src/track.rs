//! Two unequal outside arcs joined by their internal tangents.
//! The continuous track coordinate identifies the deck even at the crossing.
use std::f32::consts::{FRAC_PI_3, PI, TAU};
use std::sync::Arc;

const A: f32 = FRAC_PI_3;
const RIGHT: f32 = 89.;
const LEFT: f32 = 70.5;
const SWEEP: f32 = TAU - 2. * A;
const BRIDGE: f32 = 120.;
const PAD_EXTENSION: f32 = 38.;

#[derive(Clone, Copy, Debug)]
pub struct Point {
    pub x: f32,
    pub y: f32,
    pub z: f32,
    pub yaw: f32,
    pub pitch: f32,
    pub distance: f32,
    pub half_width: f32,
}

#[derive(Clone, Debug)]
pub struct Track {
    /// An installed free-roam district has no practice circuit or practice obstacles.
    pub map: Option<Arc<super::BakedMap>>,
    pub district: super::District,
    pub points: Vec<Point>,
    pub length: f32,
}

impl Default for Track {
    fn default() -> Self {
        let length = (LEFT + RIGHT) * (2. * A.tan() + SWEEP);
        let mut track = Self {
            map: None,
            district: super::District::new(),
            length,
            points: Vec::new(),
        };
        let n = (length / 1.4).ceil() as usize;
        track.points = (0..n)
            .map(|i| track.sample(length * i as f32 / n as f32))
            .collect();
        track
    }
}

impl Track {
    pub(crate) fn from_map(map: Arc<super::BakedMap>) -> Self {
        Self {
            map: Some(map),
            district: super::District::default(),
            points: Vec::new(),
            length: 0.,
        }
    }

    /// The west exit crosses the outer edge of the skidpad.
    pub fn exit_open(&self, x: f32, z: f32) -> bool {
        self.map.is_none() && x < -236. && z.abs() <= super::district::WIDTH
    }

    /// Center of the broad, paved practice area on the left turn.
    pub fn skidpad_distance(&self) -> f32 {
        if self.map.is_some() {
            return 0.;
        }
        self.length + BRIDGE - LEFT * (A.tan() + SWEEP * 0.5)
    }

    /// Horizontal arc length, in meters. x is east, -z is north, yaw increases clockwise.
    pub fn sample(&self, distance: f32) -> Point {
        if let Some(map) = &self.map {
            return map.spawn;
        }
        let d = distance.rem_euclid(self.length);
        let s = d - BRIDGE;
        let r = RIGHT * A.tan();
        let l = LEFT * A.tan();
        let lower = s - 2. * r - SWEEP * RIGHT;
        let (x, z, yaw, extra) = if s < r {
            (s * A.sin(), -s * A.cos(), A, 0.)
        } else if lower < -r {
            let yaw = A + (s - r) / RIGHT;
            (RIGHT * (2. - yaw.cos()), -RIGHT * yaw.sin(), yaw, 0.)
        } else if lower < l {
            (-lower * A.sin(), -lower * A.cos(), -A, 0.)
        } else if lower < l + SWEEP * LEFT {
            let t = (lower - l) / LEFT;
            let yaw = -A - t;
            let taper = (PI * t / SWEEP).sin().powi(4);
            (
                LEFT * (yaw.cos() - 2.),
                LEFT * yaw.sin(),
                yaw,
                PAD_EXTENSION * taper,
            )
        } else {
            let delta = s - self.length;
            (delta * A.sin(), -delta * A.cos(), A, 0.)
        };
        let phase = PI * ((s.abs() - 12.) / 104.).clamp(0., 1.);
        let y = 3.75 * (1. + phase.cos());
        let grade = -s.signum() * 3.75 * PI / 104. * phase.sin();
        Point {
            x,
            y,
            z,
            yaw: wrap(yaw),
            pitch: grade.atan(),
            distance: d,
            half_width: 8. + extra,
        }
    }

    pub(crate) fn curvature(&self, d: f32) -> f32 {
        let right_start = BRIDGE + RIGHT * A.tan();
        if (right_start..right_start + RIGHT * SWEEP).contains(&d) {
            1. / RIGHT
        } else if (d - self.skidpad_distance()).abs() < LEFT * SWEEP * 0.5 {
            -1. / LEFT
        } else {
            0.
        }
    }

    // Derivative of half_width per meter along the centerline. The sin^4
    // taper in sample is cos^4 when measured from the middle of the pad.
    pub(crate) fn width_slope(&self, d: f32) -> f32 {
        let u = (d - self.skidpad_distance()) / (SWEEP * LEFT);
        if u.abs() >= 0.5 {
            return 0.;
        }
        let (s, c) = (PI * u).sin_cos();
        -4. * PAD_EXTENSION * PI * s * c.powi(3) / (SWEEP * LEFT)
    }

    // Local orthogonal projection prevents snapping to the other deck. With a 120 Hz
    // timestep the initial guess is within one meter. Compensate for curvature
    // because the skidpad extends more than halfway to the center of the arc.
    pub(crate) fn project(&self, x: f32, z: f32, previous: f32) -> (Point, f32) {
        let mut p = self.sample(previous);
        for _ in 0..4 {
            let (s, c) = p.yaw.sin_cos();
            let advance = (x - p.x) * s - (z - p.z) * c;
            if advance.abs() < 0.0001 {
                break;
            }
            let offset = (x - p.x) * c + (z - p.z) * s;
            let factor = 1. - self.curvature(p.distance) * offset;
            p = self.sample(p.distance + advance / factor.max(0.25));
        }
        let offset = (x - p.x) * p.yaw.cos() + (z - p.z) * p.yaw.sin();
        (p, offset)
    }
}

pub(crate) fn wrap(angle: f32) -> f32 {
    (angle + PI).rem_euclid(TAU) - PI
}
