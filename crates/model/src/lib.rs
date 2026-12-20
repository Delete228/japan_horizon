//! Platform-independent driving commands. All axes are independent.
pub const STEP: f64 = 1.0 / 120.0;

/// Edge-triggered actions shared by local adapters and the opt-in test driver.
#[derive(Debug, Copy, Clone, PartialEq, Eq)]
pub enum MenuButton {
    Start,
    Back,
    Up,
    Down,
    Left,
    Right,
    Accept,
}

#[derive(Clone, Copy, Default, Debug, PartialEq)]
pub struct Input {
    /// Right is positive.
    pub steer: f32,
    pub gas: f32,
    pub brake: f32,
    pub handbrake: f32,
}

/// The gamepad's steering response, independent of the car's steering rack.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum StickResponse {
    #[default]
    Progressive,
    Linear,
}

impl StickResponse {
    // Raw stick magnitude and steering command. The shallow first segment
    // keeps small corrections above the dead zone continuous.
    const CURVE: [(f32, f32); 15] = [
        (0.10, 0.),
        (0.25, 0.010),
        (0.30, 0.025),
        (0.35, 0.055),
        (0.40, 0.10),
        (0.45, 0.145),
        (0.50, 0.20),
        (0.55, 0.29),
        (0.60, 0.39),
        (0.65, 0.49),
        (0.70, 0.58),
        (0.75, 0.68),
        (0.80, 0.79),
        (0.85, 0.89),
        (0.90, 1.),
    ];

    fn progressive(x: f32) -> f32 {
        if !x.is_finite() || x <= Self::CURVE[0].0 {
            return 0.;
        }
        let i = Self::CURVE.partition_point(|&(raw, _)| raw <= x);
        let (left, low) = Self::CURVE[i - 1];
        match Self::CURVE.get(i) {
            Some(&(right, high)) => low + (high - low) * ((x - left) / (right - left)),
            None => low,
        }
    }

    /// Map the right-positive stick and independent triggers before combining
    /// them with digital controls. Only the stick depends on the response.
    pub fn gamepad(self, x: f32, gas: f32, brake: f32, handbrake: bool) -> Input {
        fn axis(v: f32, start: f32, end: f32) -> f32 {
            if v.is_finite() {
                ((v - start) / (end - start)).clamp(0., 1.)
            } else {
                0.
            }
        }
        let magnitude = match self {
            Self::Progressive => Self::progressive(x.abs()),
            Self::Linear => axis(x.abs(), 0.10, 0.90),
        };
        Input {
            steer: magnitude.copysign(x),
            gas: axis(gas, 0.15, 0.90),
            brake: axis(brake, 0.15, 0.95),
            handbrake: handbrake as u8 as f32,
        }
    }
}

impl Input {
    /// Preserve the linear steering response for existing gamepad replays.
    pub fn from_gamepad(x: f32, gas: f32, brake: f32, handbrake: bool) -> Self {
        StickResponse::Linear.gamepad(x, gas, brake, handbrake)
    }

    pub fn normalized(self) -> Self {
        let clean = |v: f32| if v.is_finite() { v.clamp(-1., 1.) } else { 0. };
        let s = clean(self.steer);
        Self {
            steer: s,
            gas: clean(self.gas).max(0.),
            brake: clean(self.brake).max(0.),
            handbrake: clean(self.handbrake).max(0.),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn progressive_stick_is_symmetric_monotone_and_preserves_small_corrections() {
        let steer = |x| StickResponse::default().gamepad(x, 0., 0., false).steer;
        assert_eq!(StickResponse::default(), StickResponse::Progressive);
        for (x, expected) in StickResponse::CURVE {
            assert_eq!(steer(x), expected);
            assert_eq!(steer(-x), -expected);
        }
        assert_eq!(steer(0.05), 0.);
        assert!((steer(0.175) - 0.005).abs() < 1e-6);
        assert_eq!(steer(0.5), 0.2);
        assert!((steer(0.625) - 0.44).abs() < 1e-6);
        assert_eq!(steer(1.1), 1.);
        for i in 0..1100 {
            let x = i as f32 / 1000.;
            assert!(steer(x) <= steer(x + 0.001));
            assert_eq!(steer(x), -steer(-x));
        }
    }

    #[test]
    fn both_stick_responses_preserve_pedals_and_handle_invalid_axes() {
        for v in [
            0.,
            0.15,
            0.5,
            0.9,
            0.95,
            1.1,
            f32::NAN,
            f32::INFINITY,
            f32::NEG_INFINITY,
        ] {
            for lever in [false, true] {
                let linear = Input::from_gamepad(v, v, v, lever);
                let curve = StickResponse::Progressive.gamepad(v, v, v, lever);
                assert_eq!(
                    linear,
                    Input {
                        steer: linear.steer,
                        ..curve
                    }
                );
                if !v.is_finite() {
                    assert_eq!(
                        curve,
                        Input {
                            handbrake: lever as u8 as f32,
                            ..Input::default()
                        }
                    );
                }
            }
        }
    }
    #[test]
    fn triggers_are_independent() {
        let input = Input {
            steer: 0.04,
            gas: 0.4,
            brake: 1.2,
            handbrake: -1.,
        }
        .normalized();
        assert_eq!(
            input,
            Input {
                steer: 0.04,
                gas: 0.4,
                brake: 1.,
                ..Default::default()
            }
        );
        assert_eq!(
            Input {
                steer: f32::NAN,
                gas: f32::INFINITY,
                ..Default::default()
            }
            .normalized(),
            Input::default()
        );
    }
}
