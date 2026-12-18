//! Map device axes once, before combining them with digital and touch controls.
//! Bots and telemetry clients already supply normalized model commands.
use model::Input;
use simulation::Simulation;

pub fn gamepad(x: f32, gas: f32, brake: f32, handbrake: f32) -> Input {
    fn axis(v: f32, start: f32, end: f32) -> f32 {
        ((v - start) / (end - start)).clamp(0., 1.)
    }
    Input {
        steer: x.signum() * axis(x.abs(), 0.06, 0.88),
        gas: axis(gas, 0.15, 0.90),
        brake: axis(brake, 0.04, 0.86),
        handbrake,
    }
    .normalized()
}

pub fn skidpad(sim: &mut Simulation) {
    sim.teleport(sim.track.skidpad_distance(), 0.);
}

pub fn compare_steering(sim: &mut Simulation) {
    sim.tune.smooth_steering = !sim.tune.smooth_steering;
}

/// D-pad buttons and the horizontal hat may both report the same press.
/// Re-arm only after all sources return to neutral, even during an MCP lease.
#[derive(Default)]
pub struct VehicleSelector {
    held: bool,
}

impl VehicleSelector {
    pub fn edge(&mut self, left: bool, right: bool, hat: f32) -> i8 {
        let hat = if hat.is_finite() { hat } else { 0. };
        if self.held {
            self.held = left || right || hat.abs() > 0.25;
            return 0;
        }
        let left = left || hat <= -0.5;
        let right = right || hat >= 0.5;
        self.held = left || right;
        right as i8 - left as i8
    }
}

#[cfg(any(target_os = "android", test))]
pub mod mobile {
    use super::*;

    // Android can deliver an axis AND digital L2/R2 for the same trigger.
    // Once an axis is observed, ignore both digital edges for this device.
    #[derive(Default)]
    pub struct Trigger {
        seen_axis: bool,
        raw: f32,
        pub down: bool,
    }

    impl Trigger {
        pub fn motion(&mut self, value: f32) {
            self.seen_axis |= value > 0.;
            self.raw = value;
        }
        fn read(&self) -> f32 {
            if self.seen_axis {
                self.raw
            } else {
                self.down as u8 as f32
            }
        }
    }

    #[derive(Default)]
    pub struct Controls {
        pub x: f32,
        pub gas: Trigger,
        pub brake: Trigger,
        pub handbrake: bool,
        pub vehicle_left: bool,
        pub vehicle_right: bool,
        pub hat_x: f32,
        pub up: bool,
        pub down: bool,
        pub touch: Input,
    }

    #[derive(PartialEq, Debug)]
    pub enum Zone {
        Reset,
        Camera,
        Skidpad,
        Travel,
        Compare,
        Steer(f32),
        Handbrake,
        Gas,
        Brake,
    }

    pub fn zone(x: f32, y: f32) -> Zone {
        if y < 0.16 && x < 0.18 {
            Zone::Reset
        } else if y < 0.16 && x > 0.82 {
            Zone::Skidpad
        } else if y < 0.16 && x > 0.62 {
            Zone::Travel
        } else if y < 0.16 && x < 0.38 {
            Zone::Compare
        } else if y < 0.16 && (0.38..=0.62).contains(&x) {
            Zone::Camera
        } else if x < 0.5 {
            Zone::Steer(((x - 0.25) * 4.).clamp(-1., 1.))
        } else if x < 0.65 {
            Zone::Handbrake
        } else if y < 0.5 {
            Zone::Brake
        } else {
            Zone::Gas
        }
    }

    impl Controls {
        pub fn input(&self) -> Input {
            let mut input = gamepad(
                self.x,
                self.gas.read(),
                self.brake.read(),
                self.handbrake as u8 as f32,
            );
            if self.touch.steer.abs() > input.steer.abs() {
                input.steer = self.touch.steer;
            }
            input.gas = input.gas.max(self.touch.gas).max(self.up as u8 as f32);
            input.brake = input
                .brake
                .max(self.touch.brake)
                .max(self.down as u8 as f32);
            input.handbrake = input.handbrake.max(self.touch.handbrake);
            input
        }
    }
}

#[cfg(test)]
mod tests {
    use super::{mobile::*, *};

    #[test]
    fn vehicle_button_and_hat_share_one_press_in_either_order() {
        let mut selector = VehicleSelector::default();
        for (left, right, hat, expected) in [
            (true, false, 0., -1),
            (true, false, -1., 0),
            (false, false, -1., 0),
            (false, false, 0., 0),
            (false, false, 1., 1),
            (false, true, 1., 0),
            (false, true, 0., 0),
            (false, true, 0., 0),
            (false, false, 0., 0),
            (false, false, -1., -1),
            (false, false, 0.3, 0),
            (false, false, 1., 0),
            (false, false, 0., 0),
            (true, true, 0., 0),
            (true, false, 0., 0),
            (false, false, 0., 0),
            (false, true, 0., 1),
        ] {
            assert_eq!(selector.edge(left, right, hat), expected);
        }
    }

    #[test]
    fn vehicle_buttons_leave_mobile_steering_to_the_stick() {
        let state = Controls {
            vehicle_left: true,
            vehicle_right: false,
            hat_x: -1.,
            x: 0.5,
            ..Controls::default()
        };
        let mut selector = VehicleSelector::default();
        assert_eq!(
            selector.edge(state.vehicle_left, state.vehicle_right, state.hat_x),
            -1
        );
        assert!((state.input().steer - 0.44 / 0.82).abs() < 1e-5);
    }

    #[test]
    fn linear_dead_zones_are_independent() {
        assert_eq!(gamepad(-0.06, 0.15, 0.04, 0.), Input::default());
        assert!(gamepad(0., 0., 0.15, 0.).brake > 0.13);
        let p = gamepad(-0.47, 0.525, 0.45, 1.);
        for v in [-p.steer, p.gas, p.brake] {
            assert!((v - 0.5).abs() < 1e-5);
        }
        assert_eq!(
            gamepad(0.9, 0.9, 0.95, 1.),
            Input {
                gas: 1.,
                brake: 1.,
                steer: 1.,
                handbrake: 1.
            }
        );
    }

    #[test]
    fn digital_mirrors_and_touch_do_not_cancel_analog_controls() {
        let mut state = Controls::default();
        state.gas.down = true;
        assert_eq!(state.input().gas, 1.);
        state.gas.motion(0.45);
        state.handbrake = true;
        state.touch.brake = 1.;
        let held = state.input();
        assert!((held.gas - 0.4).abs() < 1e-5 && held.brake == 1. && held.handbrake == 1.);
        state.gas.down = false;
        assert_eq!(state.input(), held);
        state.gas.down = true;
        state.gas.motion(0.);
        state.handbrake = false;
        state.touch = Input::default();
        assert_eq!(state.input(), Input::default());
    }

    #[test]
    fn corner_taps_are_separate_from_pedals() {
        assert_eq!(zone(0.5, 0.08), Zone::Camera);
        assert_eq!(zone(0.1, 0.06), Zone::Reset);
        assert_eq!(zone(0.85, 0.06), Zone::Skidpad);
        assert_eq!(zone(0.72, 0.06), Zone::Travel);
        assert_eq!(zone(0.28, 0.06), Zone::Compare);
        assert_eq!(zone(0.85, 0.25), Zone::Brake);
        assert_eq!(zone(0.85, 0.75), Zone::Gas);
        assert_eq!(zone(0.57, 0.75), Zone::Handbrake);
        assert_eq!(zone(0.25, 0.75), Zone::Steer(0.));
    }
}
