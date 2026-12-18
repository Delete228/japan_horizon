//! Temporary input/graphics probe for milestone 0.0. No vehicle physics here.
pub const BLOCK: f32 = 96.0;
pub const STEP: f64 = 1.0 / 120.0;

#[derive(Clone, Copy, Default, Debug, PartialEq)]
pub struct Input {
    pub steer: f32,
    pub gas: f32,
    pub brake: f32,
}

impl Input {
    pub fn normalized(self) -> Self {
        let clean = |v: f32| if v.is_finite() { v.clamp(-1., 1.) } else { 0. };
        let s = clean(self.steer);
        Self {
            steer: s.signum() * ((s.abs() - 0.08) / 0.92).max(0.),
            gas: clean(self.gas).max(0.),
            brake: clean(self.brake).max(0.),
        }
    }
}

#[derive(Default, Clone, Copy, Debug)]
pub struct Probe {
    pub x: f32,
    pub distance: f32,
    pub speed: f32,
    pub steering: f32,
}

impl Probe {
    pub fn tick(&mut self, input: Input) {
        let dt = STEP as f32;
        let input = input.normalized();
        self.steering += (input.steer - self.steering) * dt * 10.;
        self.speed = (self.speed + (input.gas * 12. - input.brake * 25. - 1.8) * dt).clamp(0., 50.);
        self.x = (self.x + self.steering * dt * (1.5 + self.speed * 0.18)).clamp(-3.65, 3.65);
        self.distance = (self.distance + self.speed * dt).rem_euclid(BLOCK);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn triggers_are_independent() {
        let input = Input {
            steer: 0.04,
            gas: 0.4,
            brake: 1.2,
        }
        .normalized();
        assert_eq!(
            input,
            Input {
                steer: 0.,
                gas: 0.4,
                brake: 1.
            }
        );
        assert_eq!(
            Input {
                steer: f32::NAN,
                ..Default::default()
            }
            .normalized(),
            Input::default()
        );
    }
    #[test]
    fn lap_wrap_and_stop() {
        let mut p = Probe::default();
        for _ in 0..2400 {
            p.tick(Input {
                gas: 1.,
                steer: -1.,
                brake: 0.,
            });
            assert!((0.0..BLOCK).contains(&p.distance));
        }
        assert_eq!(p.speed, 50.);
        assert!(p.x >= -3.65);
        for _ in 0..240 {
            p.tick(Input {
                brake: 1.,
                ..Default::default()
            });
        }
        assert_eq!(p.speed, 0.);
    }
}
