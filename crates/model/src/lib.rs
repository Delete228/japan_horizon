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

impl Input {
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
