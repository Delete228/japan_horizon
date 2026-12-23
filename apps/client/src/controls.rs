//! Map device axes once, before combining them with digital and touch controls.
//! Bots and telemetry clients already supply normalized model commands.
use super::{Client, MenuButton};
use model::Input;
use simulation::Simulation;

pub fn skidpad(sim: &mut Simulation) {
    if sim.track.pilot.is_some() {
        sim.reset();
    } else {
        sim.teleport(sim.track.skidpad_distance(), 0.);
    }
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

/// Digital and analog reports of the same D-pad travel together. Positive Y
/// means down here (Android hat convention, opposite to gilrs).
#[derive(Default, Copy, Clone)]
pub struct Pad {
    pub left: bool,
    pub right: bool,
    pub up: bool,
    pub down: bool,
    pub x: f32,
    pub y: f32,
    pub start: bool,
    pub back: bool,
    pub accept: bool,
    pub stick_click: bool,
    pub map: bool,
    pub pan: [f32; 2],
    pub zoom_in: bool,
    pub zoom_out: bool,
    pub jump: bool,
    pub clear: bool,
}

impl Pad {
    pub fn sticks(&mut self, left: [f32; 2], right: [f32; 2]) {
        self.pan = if left[0].hypot(left[1]) >= right[0].hypot(right[1]) {
            left
        } else {
            right
        };
    }
}

#[derive(Default)]
pub struct MenuEdges {
    horizontal: VehicleSelector,
    vertical: VehicleSelector,
    previous: Pad,
}

impl MenuEdges {
    fn sample(&mut self, pad: Pad) -> Option<MenuButton> {
        let previous = std::mem::replace(&mut self.previous, pad);
        let dx = self.horizontal.edge(pad.left, pad.right, pad.x);
        let dy = self.vertical.edge(pad.up, pad.down, pad.y);
        match () {
            _ if pad.start && !previous.start => Some(MenuButton::Start),
            _ if pad.back && !previous.back => Some(MenuButton::Back),
            _ if pad.accept && !previous.accept => Some(MenuButton::Accept),
            _ if dy < 0 => Some(MenuButton::Up),
            _ if dy > 0 => Some(MenuButton::Down),
            _ if dx < 0 => Some(MenuButton::Left),
            _ if dx > 0 => Some(MenuButton::Right),
            _ => None,
        }
    }

    pub fn route(&mut self, game: &mut Client, pad: Pad, active: bool) {
        let previous = self.previous;
        let stick_click = pad.stick_click && !previous.stick_click;
        let action = self.sample(pad);
        let switch = matches!(action, Some(MenuButton::Left | MenuButton::Right));
        let local = active && !game.stats.agent_control;
        let paused = game.paused();
        if local && (game.sim.atlas.open || (pad.map && !previous.map && !paused)) {
            game.map_input(pad, previous, action);
            game.selector.edge(pad.left, pad.right, pad.x);
            return;
        }
        if local
            && let Some(button) = action
            && (paused || matches!(button, MenuButton::Start))
        {
            game.menu_button(button);
        }
        if local && !paused && stick_click {
            game.toggle_stick_response();
        }
        if local && !paused && switch {
            game.vehicle_buttons(pad.left, pad.right, pad.x);
        } else {
            // A direction held through resume is not a fresh vehicle switch.
            game.selector.edge(pad.left, pad.right, pad.x);
        }
    }
}

/// A held menu button can double as a pedal or handbrake. Rearm each
/// continuous control independently when it returns to neutral.
#[derive(Default)]
pub struct DriveGate {
    epoch: u32,
    blocked: [bool; 5],
}

impl DriveGate {
    #[cfg(target_os = "android")]
    pub fn fresh(epoch: u32) -> Self {
        Self {
            epoch,
            ..Default::default()
        }
    }

    #[cfg(not(target_os = "android"))]
    pub fn disarm(&mut self) {
        self.blocked.fill(true);
    }

    pub fn apply(&mut self, game: &mut Client, mut input: Input, look: (f32, f32)) {
        let active = !game.paused() && !game.stats.agent_control;
        if !active || self.epoch != game.input_epoch() {
            self.epoch = game.input_epoch();
            self.blocked.fill(true);
        }
        for (blocked, value) in self.blocked.iter_mut().zip([
            &mut input.steer,
            &mut input.gas,
            &mut input.brake,
            &mut input.handbrake,
        ]) {
            *blocked &= *value != 0.;
            if *blocked {
                *value = 0.;
            }
        }
        self.blocked[4] &= look.0.hypot(look.1) > 0.1;
        if active {
            let (x, y) = if self.blocked[4] { (0., 0.) } else { look };
            game.camera.stick(x, y);
            game.set_input(input);
        } else {
            game.set_input(Input::default());
        }
    }
}

#[cfg(any(target_os = "android", test))]
pub mod mobile {
    use super::*;
    use model::StickResponse;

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
            self.seen_axis |= value.is_finite() && value > 0.;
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
        pub pad: Pad,
        #[cfg(target_os = "android")]
        pub menu: MenuEdges,
        #[cfg(target_os = "android")]
        pub gate: DriveGate,
        #[cfg(target_os = "android")]
        pub look: (f32, f32),
        #[cfg(target_os = "android")]
        pub menu_touch: bool,
        pub touch: Input,
    }

    #[derive(PartialEq, Debug)]
    pub enum Zone {
        Pause,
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
            Zone::Pause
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
        pub fn input(&self, response: StickResponse) -> Input {
            let mut input =
                response.gamepad(self.x, self.gas.read(), self.brake.read(), self.handbrake);
            if self.touch.steer.abs() > input.steer.abs() {
                input.steer = self.touch.steer;
            }
            input.gas = input.gas.max(self.touch.gas).max(self.pad.up as u8 as f32);
            input.brake = input
                .brake
                .max(self.touch.brake)
                .max(self.pad.down as u8 as f32);
            input.handbrake = input.handbrake.max(self.touch.handbrake);
            input
        }
    }
}

#[cfg(test)]
mod tests {
    use super::{mobile::*, *};
    use model::StickResponse;

    #[test]
    fn menu_hat_and_digital_buttons_share_edges_and_rearm_on_neutral() {
        use MenuButton::*;
        let mut edges = MenuEdges::default();
        let mut pad = Pad {
            start: true,
            ..Pad::default()
        };
        assert_eq!(edges.sample(pad), Some(Start));
        assert_eq!(edges.sample(pad), None);
        pad.start = false;
        pad.y = -1.;
        assert_eq!(edges.sample(pad), Some(Up));
        pad.up = true;
        assert_eq!(edges.sample(pad), None);
        pad.y = 0.;
        assert_eq!(edges.sample(pad), None);
        pad.up = false;
        assert_eq!(edges.sample(pad), None);
        pad.down = true;
        assert_eq!(edges.sample(pad), Some(Down));
        pad.y = 1.;
        assert_eq!(edges.sample(pad), None);
        pad.accept = true;
        assert_eq!(edges.sample(pad), Some(Accept));
        assert_eq!(edges.sample(pad), None);
    }

    #[test]
    fn menu_resume_does_not_switch_car_or_apply_a_held_handbrake() {
        let mut client = Client::default();
        let mut edges = MenuEdges::default();
        let mut gate = DriveGate::default();
        let mut pad = Pad {
            start: true,
            ..Default::default()
        };
        let vehicle = client.sim.setup().base;
        edges.route(&mut client, pad, true);
        assert!(client.paused());
        pad.start = false;
        pad.x = -1.;
        edges.route(&mut client, pad, true);
        pad.accept = true;
        edges.route(&mut client, pad, true);
        assert!(!client.paused());
        edges.route(&mut client, pad, true);
        assert_eq!(client.sim.setup().base, vehicle);
        let held = Input {
            handbrake: 1.,
            gas: 1.,
            ..Default::default()
        };
        gate.apply(&mut client, held, (0., 0.));
        assert_eq!(client.input, Input::default());
        gate.apply(&mut client, Input { brake: 1., ..held }, (0., 0.));
        assert_eq!(
            client.input,
            Input {
                brake: 1.,
                ..Default::default()
            }
        );
        gate.apply(&mut client, Input::default(), (0., 0.));
        gate.apply(&mut client, held, (0., 0.));
        assert_eq!(client.input, held);
    }

    #[test]
    fn agent_and_background_ignore_start_until_a_fresh_press() {
        let mut client = Client::default();
        let mut edges = MenuEdges::default();
        let held = Pad {
            start: true,
            ..Default::default()
        };
        edges.route(&mut client, held, false);
        edges.route(&mut client, held, true);
        assert!(!client.paused());
        edges.route(&mut client, Pad::default(), true);
        client.stats.agent_control = true;
        edges.route(&mut client, held, true);
        client.stats.agent_control = false;
        edges.route(&mut client, held, true);
        assert!(!client.paused());
    }

    #[test]
    fn stick_click_requires_a_fresh_local_press_while_driving() {
        let mut game = Client::default();
        let mut edges = MenuEdges::default();
        let click = Pad {
            stick_click: true,
            ..Default::default()
        };
        edges.route(&mut game, click, false);
        edges.route(&mut game, click, true);
        assert_eq!(game.stick_response, StickResponse::Progressive);
        edges.route(&mut game, Pad::default(), true);
        game.stats.agent_control = true;
        edges.route(&mut game, click, true);
        game.stats.agent_control = false;
        edges.route(&mut game, click, true);
        assert_eq!(game.stick_response, StickResponse::Progressive);
        edges.route(&mut game, Pad::default(), true);
        game.menu_button(MenuButton::Start);
        edges.route(&mut game, click, true);
        game.menu_button(MenuButton::Start);
        edges.route(&mut game, click, true);
        assert_eq!(game.stick_response, StickResponse::Progressive);
        edges.route(&mut game, Pad::default(), true);
        edges.route(&mut game, click, true);
        edges.route(&mut game, click, true);
        assert_eq!(game.stick_response, StickResponse::Linear);
        edges.route(&mut game, Pad::default(), true);
        edges.route(&mut game, click, true);
        assert_eq!(game.stick_response, StickResponse::Progressive);
    }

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
            pad: Pad {
                left: true,
                x: -1.,
                ..Default::default()
            },
            x: 0.5,
            ..Controls::default()
        };
        let mut selector = VehicleSelector::default();
        assert_eq!(
            selector.edge(state.pad.left, state.pad.right, state.pad.x),
            -1
        );
        assert_eq!(state.input(StickResponse::Progressive).steer, 0.2);
        assert!((state.input(StickResponse::Linear).steer - 0.5).abs() < 1e-5);
    }

    #[test]
    fn linear_dead_zones_are_independent() {
        for sign in [-1., 1.] {
            assert_eq!(
                Input::from_gamepad(sign * 0.10, 0.15, 0.15, false),
                Input::default()
            );
            let p = Input::from_gamepad(sign * 0.50, 0.50, 0.50, false);
            assert!((p.steer - sign * 0.50).abs() < 1e-5);
            assert!((p.gas - 0.35 / 0.75).abs() < 1e-5);
            assert!((p.brake - 0.4375).abs() < 1e-5);
            let full = Input {
                steer: sign,
                gas: 1.,
                brake: 1.,
                handbrake: 1.,
            };
            assert_eq!(Input::from_gamepad(sign * 0.90, 0.90, 0.95, true), full);
            assert_eq!(Input::from_gamepad(sign * 1.1, 1.1, 1.1, true), full);
        }
        for invalid in [f32::NAN, f32::INFINITY, f32::NEG_INFINITY] {
            assert_eq!(
                Input::from_gamepad(invalid, invalid, invalid, false),
                Input::default()
            );
        }
    }

    #[cfg(not(target_os = "android"))]
    #[test]
    fn after_focus_loss_each_axis_rearms_inside_its_own_dead_zone() {
        let mut client = Client::default();
        let mut gate = DriveGate::default();
        let held = Input::from_gamepad(-0.3, 0.9, 0.5, true);
        gate.apply(&mut client, held, (0., 0.));
        assert_eq!(client.input, held);
        gate.disarm();
        client.suspend();
        gate.apply(&mut client, held, (0., 0.));
        assert_eq!(client.input, Input::default());
        gate.apply(
            &mut client,
            Input::from_gamepad(-0.1, 0.9, 0.15, true),
            (0., 0.),
        );
        gate.apply(&mut client, held, (0., 0.));
        assert_eq!(
            client.input,
            Input {
                gas: 0.,
                handbrake: 0.,
                ..held
            }
        );
        gate.apply(
            &mut client,
            Input::from_gamepad(0., 0.15, 0., false),
            (0., 0.),
        );
        gate.apply(&mut client, held, (0., 0.));
        assert_eq!(client.input, held);
    }

    #[test]
    fn digital_mirrors_and_touch_do_not_cancel_analog_controls() {
        let mut state = Controls::default();
        state.gas.motion(f32::INFINITY);
        state.gas.down = true;
        assert_eq!(state.input(StickResponse::Progressive).gas, 1.);
        state.gas.motion(0.45);
        state.brake.down = true;
        state.brake.motion(0.5);
        state.touch.steer = 0.07;
        assert_eq!(state.input(StickResponse::Progressive).steer, 0.07);
        assert!((state.input(StickResponse::Progressive).brake - 0.4375).abs() < 1e-5);
        state.brake.motion(0.1);
        assert_eq!(state.input(StickResponse::Progressive).brake, 0.);
        state.handbrake = true;
        state.touch.brake = 1.;
        let held = state.input(StickResponse::Progressive);
        assert!((held.gas - 0.4).abs() < 1e-5 && held.brake == 1. && held.handbrake == 1.);
        state.gas.down = false;
        assert_eq!(state.input(StickResponse::Progressive), held);
        state.gas.down = true;
        state.gas.motion(0.);
        state.handbrake = false;
        state.touch = Input::default();
        assert_eq!(state.input(StickResponse::Progressive), Input::default());
    }

    #[test]
    fn corner_taps_are_separate_from_pedals() {
        assert_eq!(zone(0.5, 0.08), Zone::Camera);
        assert_eq!(zone(0.1, 0.06), Zone::Pause);
        assert_eq!(zone(0.85, 0.06), Zone::Skidpad);
        assert_eq!(zone(0.72, 0.06), Zone::Travel);
        assert_eq!(zone(0.28, 0.06), Zone::Compare);
        assert_eq!(zone(0.85, 0.25), Zone::Brake);
        assert_eq!(zone(0.85, 0.75), Zone::Gas);
        assert_eq!(zone(0.57, 0.75), Zone::Handbrake);
        assert_eq!(zone(0.25, 0.75), Zone::Steer(0.));
    }
}
