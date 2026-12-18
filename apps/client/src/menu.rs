//! The client owns pause. User preferences outlive a surface, the menu outlives focus loss.
use super::{Client, MenuButton};
use presentation::{Graphics, PauseView};
use std::{fs, path::PathBuf};

#[derive(Debug, Copy, Clone, Eq, PartialEq)]
pub(super) struct Preferences {
    pub graphics: Graphics,
    pub sound: bool,
}

impl Default for Preferences {
    fn default() -> Self {
        Self {
            graphics: Graphics::default(),
            sound: true,
        }
    }
}

impl Preferences {
    fn decode(bytes: &[u8]) -> Option<Self> {
        // Versioned, fixed length. Reject partial writes and unknown factors.
        let &[1, msaa @ (1 | 4), af @ (1 | 2 | 4), sound @ (0 | 1)] = bytes else {
            return None;
        };
        Some(Self {
            graphics: Graphics { msaa, af },
            sound: sound == 1,
        })
    }
}

#[cfg(not(target_os = "android"))]
pub(super) fn settings_folder() -> Option<PathBuf> {
    use std::env::var_os;
    #[cfg(target_os = "macos")]
    let root = PathBuf::from(var_os("HOME")?).join("Library/Application Support");
    #[cfg(target_os = "windows")]
    let root = PathBuf::from(var_os("LOCALAPPDATA")?);
    #[cfg(not(any(target_os = "macos", target_os = "windows")))]
    let root = var_os("XDG_CONFIG_HOME")
        .map(PathBuf::from)
        .or_else(|| var_os("HOME").map(|v| PathBuf::from(v).join(".config")))?;
    root.is_absolute().then(|| root.join("JapanHorizon"))
}

#[derive(Default)]
pub(super) struct Menu {
    pub open: bool,
    row: u8,
    confirm_reset: bool,
    epoch: u32,
    pub file: Option<PathBuf>,
    pub prefs: Preferences,
    #[cfg(feature = "debug-api")]
    agent_backup: Option<Preferences>,
}

impl Menu {
    pub fn cancel_confirmation(&mut self) {
        self.confirm_reset = false;
    }

    #[cfg(feature = "debug-api")]
    pub fn debug_state(&self, lower_panel: bool) -> debug_api::MenuState {
        debug_api::MenuState {
            row: self.open.then_some(self.row),
            local: self.open && self.agent_backup.is_none(),
            confirming: self.confirm_reset,
            lower_panel,
            msaa: self.prefs.graphics.msaa,
            af: self.prefs.graphics.af,
            sound: self.prefs.sound,
        }
    }
    pub fn view(&self, msaa_supported: bool, af_supported: bool) -> Option<PauseView> {
        self.open.then_some(PauseView {
            row: self.row,
            graphics: self.prefs.graphics,
            msaa_supported,
            af_supported,
            sound: self.prefs.sound,
            confirm_reset: self.confirm_reset,
        })
    }

    fn save(&self) -> std::io::Result<()> {
        let Some(path) = &self.file else {
            return Ok(());
        };
        let Some(dir) = path.parent() else {
            return Ok(());
        };
        fs::create_dir_all(dir)?;
        let temp = path.with_extension(format!("{}.tmp", std::process::id()));
        let Graphics { msaa, af } = self.prefs.graphics;
        fs::write(&temp, [1, msaa, af, u8::from(self.prefs.sound)])?;
        fs::rename(temp, path)
    }
}

impl Client {
    pub(super) fn load_settings(&mut self, folder: PathBuf) {
        let path = folder.join("display-v1.bin");
        if let Ok(bytes) = fs::read(&path)
            && let Some(prefs) = Preferences::decode(&bytes)
        {
            self.menu.prefs = prefs;
        }
        self.menu.file = Some(path);
    }

    pub(super) fn paused(&self) -> bool {
        self.menu.open
    }
    pub(super) fn input_epoch(&self) -> u32 {
        self.menu.epoch
    }

    fn set_pause(&mut self, paused: bool) {
        self.menu.open = paused;
        self.menu.row = 0;
        self.menu.confirm_reset = false;
        self.menu.epoch = self.menu.epoch.wrapping_add(1);
        self.input = Default::default();
        self.selector = Default::default();
        self.pending = None;
        self.previous = None;
        self.accumulator = 0.;
        self.physics = Default::default();
        self.stats.physics_hz = 0.;
        self.stats.step_ms = None;
        self.stats.input_ms = None;
    }

    fn local_menu_allowed(&self) -> bool {
        #[cfg(feature = "debug-api")]
        if self.debug.agent_active() {
            return false;
        }
        !self.stats.agent_control
    }

    pub(super) fn menu_tap(&mut self, row: u8, delta: i8) {
        if !self.local_menu_allowed() || !self.paused() || row > 4 {
            return;
        }
        if row != self.menu.row {
            self.menu.confirm_reset = false;
        }
        self.menu.row = row;
        self.menu_button(match delta {
            -1 => MenuButton::Left,
            1 => MenuButton::Right,
            _ => MenuButton::Accept,
        });
    }

    pub(super) fn menu_button(&mut self, button: MenuButton) {
        if !self.local_menu_allowed() {
            return;
        }
        let old = self.menu.prefs;
        self.apply_menu(button);
        if old != self.menu.prefs
            && let Err(e) = self.menu.save()
        {
            eprintln!("Japan Horizon | Cannot save preferences: {e}");
        }
    }

    fn apply_menu(&mut self, button: MenuButton) {
        use MenuButton::*;
        if button == Start {
            self.set_pause(!self.menu.open);
            return;
        }
        if !self.paused() {
            return;
        }
        match button {
            Back if self.menu.confirm_reset => self.menu.confirm_reset = false,
            Back => self.set_pause(false),
            Up | Down => {
                self.menu.confirm_reset = false;
                self.menu.row = (self.menu.row + if button == Up { 4 } else { 1 }) % 5;
            }
            Left | Right | Accept => match self.menu.row {
                0 if button == Accept => self.set_pause(false),
                1 if self.renderer.as_ref().is_none_or(|r| r.msaa_supported()) => {
                    let value = &mut self.menu.prefs.graphics.msaa;
                    *value = if *value == 1 { 4 } else { 1 };
                }
                2 if self.renderer.as_ref().is_none_or(|r| r.af_supported()) => {
                    let value = &mut self.menu.prefs.graphics.af;
                    *value = match (*value, button == Left) {
                        (1, true) | (2, false) => 4,
                        (4, true) | (1, false) => 2,
                        _ => 1,
                    };
                }
                3 => self.menu.prefs.sound = !self.menu.prefs.sound,
                4 if button == Accept => {
                    if self.menu.confirm_reset {
                        self.sim.reset();
                        self.camera.center();
                        self.set_pause(false);
                    } else {
                        self.menu.confirm_reset = true;
                    }
                }
                4 => self.menu.confirm_reset = false,
                _ => {}
            },
            Start => unreachable!(),
        }
    }

    #[cfg(feature = "debug-api")]
    pub(super) fn agent_menu(&mut self) {
        if !self.debug.agent_active() {
            if let Some(prefs) = self.menu.agent_backup.take() {
                self.menu.prefs = prefs;
                if self.paused() {
                    self.set_pause(false);
                }
            }
        } else if let Some(button) = self.debug.take_menu_button() {
            self.menu.agent_backup.get_or_insert(self.menu.prefs);
            self.apply_menu(button);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use MenuButton::*;
    use model::{Input, STEP};

    #[test]
    fn start_keeps_the_moving_car_and_discards_elapsed_pause_time() {
        let mut game = Client::default();
        game.sim.travel(simulation::RoadKind::Electric, 22.);
        let pose = |c: &Client| {
            (
                c.sim.ticks,
                c.sim.car.x,
                c.sim.car.z,
                c.sim.car.speed,
                c.sim.setup().base,
            )
        };
        let before = pose(&game);
        game.previous = Some(std::time::Instant::now());
        game.accumulator = STEP * 0.9;
        game.set_input(Input {
            gas: 1.,
            ..Input::default()
        });
        game.menu_button(Start);
        assert!(game.paused());
        assert_eq!(game.input, Input::default());
        game.set_input(Input {
            brake: 1.,
            ..Input::default()
        });
        game.vehicle_buttons(false, true, 0.);
        game.menu_button(Down);
        game.menu_button(Right);
        assert_eq!(game.menu.prefs.graphics.msaa, 4);
        game.suspend();
        assert!(game.paused());
        game.previous = Some(std::time::Instant::now());
        game.menu_button(Start);
        assert!(!game.paused());
        assert_eq!(game.input_epoch(), 2);
        assert_eq!(game.input, Input::default());
        assert!(game.previous.is_none() && game.pending.is_none());
        assert_eq!(game.accumulator, 0.);
        assert_eq!(pose(&game), before);
    }

    #[test]
    fn reset_is_explicit_and_cancellable() {
        let mut game = Client::default();
        game.sim.teleport(720., 18.);
        game.menu_button(Start);
        game.menu_button(Up);
        assert_eq!(game.menu.row, 4);
        game.menu_button(Accept);
        assert!(game.menu.confirm_reset);
        game.menu_button(Back);
        assert!(game.paused() && !game.menu.confirm_reset);
        assert_eq!(game.sim.car.speed, 18.);
        game.menu_tap(4, 0);
        game.menu_tap(2, 1);
        assert!(!game.menu.confirm_reset);
        game.menu_tap(4, 0);
        assert_eq!(game.sim.car.distance, 720.);
        game.menu_tap(4, 0);
        assert!(!game.paused());
        assert_eq!(game.sim.car.speed, 0.);
        assert_ne!(game.sim.car.distance, 720.);
    }

    #[test]
    fn preferences_survive_restart_and_invalid_data_is_ignored() {
        let path = std::env::temp_dir().join(format!("jh-prefs-{}", std::process::id()));
        let mut game = Client::default();
        game.load_settings(path.clone());
        game.menu.prefs = Preferences::default();
        game.menu_button(Start);
        game.menu_tap(1, 1);
        game.menu_tap(2, -1);
        game.menu_tap(3, 0);
        let prefs = game.menu.prefs;
        assert_eq!(prefs.graphics, Graphics { msaa: 4, af: 4 });
        assert!(!prefs.sound);
        let mut other = Client::default();
        other.load_settings(path.clone());
        assert_eq!(other.menu.prefs, prefs);
        fs::remove_file(path.join("display-v1.bin")).unwrap();
        fs::remove_dir(path).unwrap();
        for invalid in [
            &[1, 4][..],
            &[1, 2, 1, 1],
            &[2, 4, 4, 0],
            &[1, 1, 3, 1],
            &[1, 4, 2, 8],
        ] {
            assert!(Preferences::decode(invalid).is_none());
        }
    }

    #[test]
    fn agent_ownership_masks_local_pause_and_taps() {
        let mut game = Client::default();
        game.stats.agent_control = true;
        game.menu_button(Start);
        assert!(!game.paused());
        game.stats.agent_control = false;
        game.menu_button(Start);
        game.stats.agent_control = true;
        game.menu_tap(0, 0);
        assert!(game.paused());
    }
}
