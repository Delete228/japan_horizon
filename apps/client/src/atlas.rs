//! Local map controls use wall time while the vehicle and its clock are paused.
use super::{Client, MenuButton, controls::Pad};
use presentation::MapHit;

#[derive(Default)]
pub(super) struct Pan {
    axis: [f32; 2],
    held: f32,
}

impl Pan {
    fn read(&mut self, pad: Pad) {
        let axis = |lo: bool, hi: bool, hat: f32, stick: f32| {
            let digital = (hi || hat > 0.5) as i8 - (lo || hat < -0.5) as i8;
            if digital != 0 {
                return digital as f32;
            }
            if !stick.is_finite() {
                return 0.;
            }
            let travel = ((stick.abs() - 0.16) / 0.84).clamp(0., 1.);
            travel * travel * stick.signum()
        };
        let next = [
            axis(pad.left, pad.right, pad.x, pad.pan[0]),
            axis(pad.up, pad.down, pad.y, pad.pan[1]),
        ];
        if next[0] * self.axis[0] + next[1] * self.axis[1] <= 0. {
            self.held = 0.;
        }
        self.axis = next;
    }

    pub(super) fn advance(&mut self, sim: &mut simulation::Simulation, dt: f32) {
        let length = self.axis[0].hypot(self.axis[1]);
        if length > 0. {
            // Short D-pad presses make small adjustments. Holding a direction
            // crosses a screen in about two seconds at any zoom level.
            self.held = (self.held + dt).min(0.35);
            // Use the short edge for taps on a tall map, then ease up to full speed.
            let [width, height] = sim.atlas.frame().0;
            let tap = width.min(height);
            let ramp = ((self.held - 0.1) / 0.25).clamp(0., 1.);
            let relative_size = (tap + (height - tap) * ramp) / 7000.;
            let step =
                dt * relative_size * (380. + self.held * 8600.) / (sim.atlas.zoom * length.max(1.));
            let pos = std::array::from_fn(|i| sim.atlas.centre[i] + step * self.axis[i]);
            sim.atlas.centre = sim.atlas.bounded(pos);
        }
    }
}

impl Client {
    pub(super) fn map_input(&mut self, pad: Pad, prev: Pad, button: Option<MenuButton>) {
        if !self.local_menu_allowed() || self.menu.open {
            return;
        }
        if button == Some(MenuButton::Start) {
            self.menu_button(MenuButton::Start);
        } else if (pad.map && !prev.map) || button == Some(MenuButton::Back) {
            self.map_action(MapHit::Toggle);
        } else if self.sim.atlas.open {
            self.pan.read(pad);
            if button == Some(MenuButton::Accept) {
                self.map_action(MapHit::Route);
            } else if pad.jump && !prev.jump {
                self.map_action(MapHit::Jump);
            } else if pad.clear && !prev.clear {
                self.map_action(MapHit::Clear);
            } else if pad.zoom_in && !prev.zoom_in {
                self.map_action(MapHit::ZoomIn);
            } else if pad.zoom_out && !prev.zoom_out {
                self.map_action(MapHit::ZoomOut);
            }
        }
    }

    pub(super) fn map_action(&mut self, action: MapHit) {
        if !self.local_menu_allowed() || self.menu.open {
            return;
        }
        let atlas = &mut self.sim.atlas;
        if !atlas.open && action != MapHit::Toggle {
            return;
        }
        let point = atlas.centre;
        match action {
            MapHit::Toggle => {
                let open = !atlas.open;
                self.set_pause(false);
                self.sim.atlas.open = open;
                if open {
                    self.sim.atlas.centre =
                        self.sim.atlas.bounded([self.sim.car.x, self.sim.car.z]);
                    self.sim.atlas.zoom = 1.;
                }
            }
            MapHit::Cursor(p) => atlas.centre = atlas.bounded(p),
            MapHit::ZoomIn => atlas.zoom = (atlas.zoom * 2.).min(32.),
            MapHit::ZoomOut => atlas.zoom = (atlas.zoom / 2.).max(1.),
            MapHit::Clear => self.sim.navigate(None),
            MapHit::Route => self.sim.navigate(Some(point)),
            MapHit::Jump => {
                self.sim.jump_to(point);
                self.camera.center();
                self.set_pause(false);
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::controls::{DriveGate, MenuEdges};
    use model::Input;

    #[test]
    fn short_press_in_the_station_map_moves_a_few_meters() {
        let mut sim = simulation::Simulation::with_pilot(simulation::Pilot::Akihabara);
        let mut pan = Pan {
            axis: [1., 0.],
            held: 0.,
        };
        pan.advance(&mut sim, 0.1);
        assert!((2.0..10.0).contains(&sim.atlas.centre[0]));
    }

    #[test]
    fn holding_a_direction_reaches_full_speed_on_the_long_city_map() {
        let mut sim = simulation::Simulation::with_pilot(simulation::Pilot::Akihabara);
        let (extent, center) = sim.atlas.frame();
        for zoom in [1., 4., 16.] {
            sim.atlas.centre = center;
            sim.atlas.zoom = zoom;
            let mut pan = Pan {
                axis: [0., -1.],
                held: 0.,
            };
            for _ in 0..60 {
                pan.advance(&mut sim, 1. / 60.);
            }
            let fraction = (center[1] - sim.atlas.centre[1]) * zoom / extent[1];
            assert!((0.35..0.5).contains(&fraction));
        }
    }

    #[test]
    fn map_uses_fresh_button_edges_and_respects_local_ownership() {
        let mut game = Client::default();
        let mut edges = MenuEdges::default();
        let idle = Pad::default();
        let select = Pad { map: true, ..idle };
        edges.route(&mut game, select, false);
        edges.route(&mut game, select, true);
        assert!(!game.paused());
        edges.route(&mut game, idle, true);
        game.stats.agent_control = true;
        edges.route(&mut game, select, true);
        game.map_action(MapHit::Toggle);
        assert!(!game.paused());
        game.stats.agent_control = false;
        edges.route(&mut game, select, true);
        assert!(!game.paused());
        edges.route(&mut game, idle, true);
        edges.route(&mut game, select, true);
        assert!(game.sim.atlas.open && !game.menu.open);
        let position = game.sim.atlas.centre;
        let mut pan = Pad {
            zoom_in: true,
            ..idle
        };
        pan.sticks([0., 0.], [-0.75, 0.05]);
        for _ in 0..12 {
            edges.route(&mut game, pan, true);
            game.pan.advance(&mut game.sim, 1. / 60.);
        }
        assert_eq!(game.sim.atlas.zoom, 2.);
        assert!(game.sim.atlas.centre[0] < position[0]);
        assert_eq!(game.sim.atlas.centre[1], position[1]);
        game.suspend();
        let frozen = game.sim.atlas.centre;
        game.pan.advance(&mut game.sim, 0.1);
        assert_eq!(game.sim.atlas.centre, frozen);
        game.stats.agent_control = true;
        game.map_action(MapHit::Jump);
        assert!(game.sim.atlas.open);
        game.stats.agent_control = false;
        edges.route(
            &mut game,
            Pad {
                start: true,
                ..idle
            },
            true,
        );
        assert!(game.menu.open && !game.sim.atlas.open);
        edges.route(&mut game, idle, true);
        edges.route(&mut game, Pad { back: true, ..idle }, true);
        assert!(!game.paused());
    }

    #[test]
    fn leaving_the_map_does_not_transfer_a_held_stick_hat_or_pedals_to_the_car() {
        let mut game = Client::default();
        let mut gate = DriveGate::default();
        let mut edges = MenuEdges::default();
        let mut view = presentation::View::default();
        let car = game.sim.setup().base;
        let idle = Pad::default();
        let held = Input {
            steer: -0.7,
            gas: 1.,
            brake: 0.6,
            handbrake: 1.,
        };
        edges.route(&mut game, Pad { map: true, ..idle }, true);
        let mut pad = Pad {
            right: true,
            x: 1.,
            up: true,
            zoom_in: true,
            ..idle
        };
        pad.sticks([-0.7, 0.], [0.9, 0.]);
        let centre = game.sim.atlas.centre;
        for _ in 0..8 {
            edges.route(&mut game, pad, true);
            game.pan.advance(&mut game.sim, 1. / 60.);
            gate.apply(&mut game, held, (0.9, 0.));
        }
        assert!(game.sim.atlas.centre[0] > centre[0] && game.sim.atlas.centre[1] < centre[1]);
        assert_eq!(game.sim.atlas.zoom, 2.);
        for sample in [Pad { back: true, ..pad }, pad] {
            edges.route(&mut game, sample, true);
            gate.apply(&mut game, held, (0.9, 0.));
            game.camera.update(&mut view, 0.1);
            assert!(!game.paused());
            assert_eq!(game.sim.setup().base, car);
            assert_eq!(game.input, Input::default());
            assert_eq!(view.look, [0.; 2]);
        }
        edges.route(&mut game, idle, true);
        gate.apply(&mut game, Input::default(), (0., 0.));
        edges.route(&mut game, Pad { up: false, ..pad }, true);
        gate.apply(&mut game, held, (0.9, 0.));
        game.camera.update(&mut view, 0.1);
        assert_ne!(game.sim.setup().base, car);
        assert_eq!(game.input, held);
        assert!(view.look[0] > 0.);
    }

    #[test]
    fn point_selection_and_test_jump_do_not_apply_held_drive_controls() {
        let mut game = Client::default();
        let mut edges = MenuEdges::default();
        let mut gate = DriveGate::default();
        let idle = Pad::default();
        let original = game.sim.setup().base;
        game.map_action(MapHit::Toggle);
        game.map_action(MapHit::Cursor([-1120., -3380.]));
        edges.route(
            &mut game,
            Pad {
                accept: true,
                ..idle
            },
            true,
        );
        assert!(game.sim.atlas.open && game.sim.atlas.distance > 2500.);
        edges.route(
            &mut game,
            Pad {
                clear: true,
                ..idle
            },
            true,
        );
        assert_eq!(game.sim.atlas.target, None);
        assert!(game.sim.atlas.route.is_empty());
        edges.route(
            &mut game,
            Pad {
                jump: true,
                left: true,
                ..idle
            },
            true,
        );
        assert!(!game.paused());
        assert_eq!(game.sim.setup().base, original);
        assert!((game.sim.car.z + 3380.).abs() < 3.);
        let held = Input {
            handbrake: 1.,
            gas: 1.,
            ..Input::default()
        };
        gate.apply(&mut game, held, (0., 0.));
        assert_eq!(game.input, Input::default());
        gate.apply(&mut game, Input::default(), (0., 0.));
        gate.apply(&mut game, held, (0., 0.));
        assert_eq!(game.input, held);
    }
}
