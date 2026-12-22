//! The client owns pause. User preferences outlive a surface, the menu outlives focus loss.
use super::{Client, MenuButton};
use presentation::{Graphics, PauseView};
use std::{fs, path::PathBuf};

const FPS_LIMITS: [u16; 5] = [0, 30, 60, 90, 120];
const PERCENTAGES: [u16; 5] = [0, 50, 100, 150, 200];

fn cycle(value: &mut u16, options: &[u16], previous: bool) {
    let index = options.iter().position(|v| v == value).unwrap_or(0);
    let step = if previous { options.len() - 1 } else { 1 };
    *value = options[(index + step) % options.len()];
}

#[derive(Debug, Copy, Clone, Eq, PartialEq)]
pub(super) struct Preferences {
    pub graphics: Graphics,
    pub sound: bool,
    pub fps_limit: u16,
    pub fov_percent: u16,
    pub chase_percent: u16,
}

impl Default for Preferences {
    fn default() -> Self {
        Self {
            graphics: Graphics::default(),
            sound: true,
            fps_limit: 0,
            fov_percent: presentation::View::default().fov_percent,
            chase_percent: presentation::View::default().chase_percent,
        }
    }
}

impl Preferences {
    fn decode(bytes: &[u8]) -> Option<Self> {
        // Versioned, fixed length. Reject partial writes and unknown factors.
        let &[
            version,
            msaa @ (1 | 4),
            af @ (1 | 2 | 4),
            sound @ (0 | 1),
            ref extra @ ..,
        ] = bytes
        else {
            return None;
        };
        let mut prefs = Self {
            graphics: Graphics { msaa, af },
            sound: sound == 1,
            ..Self::default()
        };
        match (version, extra) {
            (1, []) => {}
            (2, &[fps, fov]) | (3, &[fps, fov, _]) => {
                if let Some(&chase) = extra.get(2) {
                    prefs.chase_percent = chase.into();
                }
                prefs.fps_limit = u16::from(fps);
                prefs.fov_percent = u16::from(fov);
                if !FPS_LIMITS.contains(&prefs.fps_limit)
                    || !PERCENTAGES.contains(&prefs.fov_percent)
                    || !PERCENTAGES.contains(&prefs.chase_percent)
                {
                    return None;
                }
            }
            _ => return None,
        }
        Some(prefs)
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
    pub(super) map_root: Option<PathBuf>,
    pub prefs: Preferences,
    world: Option<&'static str>,
    #[cfg(feature = "debug-api")]
    agent_backup: Option<Preferences>,
}

impl Menu {
    fn rows(&self) -> u8 {
        PauseView::ROWS + u8::from(self.world.is_some())
    }

    fn district_path(&self) -> Option<PathBuf> {
        Some(self.map_root.as_ref()?.join("maps").join("tokyo.jhmap"))
    }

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
            fps_limit: self.prefs.fps_limit,
            fov_percent: self.prefs.fov_percent,
            chase_percent: self.prefs.chase_percent,
        }
    }
    pub fn view(&self, msaa_supported: bool, af_supported: bool) -> Option<PauseView> {
        self.open.then_some(PauseView {
            row: self.row,
            graphics: self.prefs.graphics,
            msaa_supported,
            af_supported,
            sound: self.prefs.sound,
            fps_limit: self.prefs.fps_limit,
            fov_percent: self.prefs.fov_percent,
            chase_percent: self.prefs.chase_percent,
            confirm_reset: self.confirm_reset,
            world: self.world,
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
        fs::write(
            &temp,
            [
                3,
                msaa,
                af,
                u8::from(self.prefs.sound),
                self.prefs.fps_limit as u8,
                self.prefs.fov_percent as u8,
                self.prefs.chase_percent as u8,
            ],
        )?;
        fs::rename(temp, path)
    }
}

impl Client {
    fn refresh_world(&mut self) {
        self.menu.world = if let Some(map) = &self.sim.track.map {
            Some(if map.tokyo() { "TOKYO" } else { "LOCAL MAP" })
        } else {
            self.menu
                .district_path()
                .filter(|path| path.is_file())
                .map(|_| "TOKYO BAY")
        };
        if self.menu.row >= self.menu.rows() {
            self.menu.row = 0;
        }
    }

    pub(super) fn sync_track(&mut self) {
        if let Some(renderer) = &mut self.renderer {
            renderer.set_track(&self.sim.track);
        }
        self.attach_buildings();
        self.camera.center();
        self.previous = None;
        self.pending = None;
        self.accumulator = 0.;
        self.refresh_world();
    }

    fn switch_world(&mut self) {
        let next = if self.sim.track.map.is_some() {
            None
        } else {
            let Some(path) = self.menu.district_path() else {
                return;
            };
            match presentation::StudioMap::open(&path) {
                Ok((map, studio)) => {
                    let map = std::sync::Arc::new(map);
                    if let Some(files) = studio {
                        self.archives.push((std::sync::Arc::downgrade(&map), files));
                    }
                    Some(map)
                }
                Err(error) => {
                    eprintln!("Japan Horizon | {error}");
                    self.menu.world = Some("INVALID MAP");
                    return;
                }
            }
        };
        self.sim.set_world(next);
        if self.sim.track.map.is_none() {
            self.sim.travel(simulation::RoadKind::Arcade, 0.);
        }
        self.sync_track();
    }

    pub(super) fn load_settings(&mut self, folder: PathBuf) {
        let path = folder.join("display-v1.bin");
        if let Ok(bytes) = fs::read(&path)
            && let Some(prefs) = Preferences::decode(&bytes)
        {
            self.menu.prefs = prefs;
        }
        self.menu.file = Some(path);
        #[cfg(not(target_os = "android"))]
        {
            self.menu.map_root = Some(folder);
        }
    }

    pub(super) fn paused(&self) -> bool {
        self.menu.open || self.sim.atlas.open
    }
    pub(super) fn input_epoch(&self) -> u32 {
        self.menu.epoch
    }

    pub(super) fn set_pause(&mut self, paused: bool) {
        self.sim.atlas.open = false;
        self.pan = Default::default();
        self.menu.open = paused;
        self.menu.row = 0;
        if paused {
            self.refresh_world();
        }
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

    pub(super) fn local_menu_allowed(&self) -> bool {
        #[cfg(feature = "debug-api")]
        if self.debug.agent_active() {
            return false;
        }
        !self.stats.agent_control
    }

    pub(super) fn menu_tap(&mut self, row: u8, delta: i8) {
        if !self.local_menu_allowed() || !self.menu.open || row >= self.menu.rows() {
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
        if !self.menu.open {
            if self.sim.atlas.open && button == Back {
                self.set_pause(false);
            }
            return;
        }
        match button {
            Back if self.menu.confirm_reset => self.menu.confirm_reset = false,
            Back => self.set_pause(false),
            Up | Down => {
                self.menu.confirm_reset = false;
                let rows = self.menu.rows();
                let step = if button == Up { rows - 1 } else { 1 };
                self.menu.row = (self.menu.row + step) % rows;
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
                4 => cycle(&mut self.menu.prefs.fps_limit, &FPS_LIMITS, button == Left),
                5 => cycle(
                    &mut self.menu.prefs.fov_percent,
                    &PERCENTAGES,
                    button == Left,
                ),
                6 => cycle(
                    &mut self.menu.prefs.chase_percent,
                    &PERCENTAGES,
                    button == Left,
                ),
                PauseView::RESET_ROW if button == Accept => {
                    if self.menu.confirm_reset {
                        self.sim.reset();
                        self.camera.center();
                        self.set_pause(false);
                    } else {
                        self.menu.confirm_reset = true;
                    }
                }
                PauseView::RESET_ROW => self.menu.confirm_reset = false,
                PauseView::WORLD_ROW if self.menu.world.is_some() => self.switch_world(),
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
        assert_eq!(game.menu.row, PauseView::RESET_ROW);
        game.menu_button(Accept);
        assert!(game.menu.confirm_reset);
        game.menu_button(Back);
        assert!(game.paused() && !game.menu.confirm_reset);
        assert_eq!(game.sim.car.speed, 18.);
        game.menu_tap(PauseView::RESET_ROW, 0);
        game.menu_tap(2, 1);
        assert!(!game.menu.confirm_reset);
        game.menu_tap(PauseView::RESET_ROW, 0);
        assert_eq!(game.sim.car.distance, 720.);
        game.menu_tap(PauseView::RESET_ROW, 0);
        assert!(!game.paused());
        assert_eq!(game.sim.car.speed, 0.);
        assert_ne!(game.sim.car.distance, 720.);
    }

    #[test]
    fn display_controls_wrap_without_changing_sound_or_resetting() {
        let mut game = Client::default();
        game.menu_button(Start);
        for _ in 0..4 {
            game.menu_button(Up);
        }
        assert_eq!(game.menu.row, 4);
        for limit in [120, 90, 60, 30, 0] {
            game.menu_button(Left);
            assert_eq!(game.menu.prefs.fps_limit, limit);
        }
        game.menu_button(Down);
        assert_eq!(game.menu.prefs.fov_percent, 150);
        for multiplier in [200, 0, 50, 100, 150] {
            game.menu_button(Accept);
            assert_eq!(game.menu.prefs.fov_percent, multiplier);
        }
        game.menu_button(Down);
        for multiplier in [50, 0, 200, 150, 100] {
            game.menu_button(Left);
            assert_eq!(game.menu.prefs.chase_percent, multiplier);
        }
        game.menu_tap(PauseView::ROWS, 0);
        assert_eq!(game.menu.row, 6);
        assert!(game.paused() && !game.menu.confirm_reset);
        assert_eq!(game.menu.prefs, Preferences::default());
    }

    #[test]
    fn district_folder_is_independent_of_private_settings() {
        let mut game = Client::default();
        let files = std::env::temp_dir().join(format!("jh-external-{}", std::process::id()));
        let internal = files.with_file_name(format!("jh-internal-{}", std::process::id()));
        game.load_settings(internal.clone());
        game.menu.map_root = Some(files.clone());
        assert_eq!(
            game.menu.district_path().unwrap(),
            files.join("maps/tokyo.jhmap")
        );
        assert_eq!(game.menu.file, Some(internal.join("display-v1.bin")));
        game.menu.map_root = None;
        assert!(game.menu.district_path().is_none());
    }

    #[cfg(not(target_os = "android"))]
    #[test]
    fn discovering_and_rejecting_a_bad_district_preserves_the_drive() {
        let dir = std::env::temp_dir().join(format!("jh-maps-{}", std::process::id()));
        let path = dir.join("maps/tokyo.jhmap");
        let mut game = Client::default();
        game.load_settings(dir.clone());
        game.sim.teleport(222., 27.);
        game.menu_button(Start);
        assert_eq!(game.menu.rows(), PauseView::ROWS);
        game.menu_tap(PauseView::WORLD_ROW, 1);
        assert_eq!(game.menu.row, 0);
        game.menu_button(Back);

        fs::create_dir_all(path.parent().unwrap()).unwrap();
        fs::write(&path, b"incomplete").unwrap();
        game.menu_button(Start);
        game.menu_button(Up);
        assert_eq!(game.menu.row, PauseView::WORLD_ROW);
        assert_eq!(game.menu.world, Some("TOKYO BAY"));
        game.menu_button(Accept);
        assert_eq!(game.menu.world, Some("INVALID MAP"));
        fs::File::create(&path)
            .unwrap()
            .set_len(simulation::BakedMap::MAX_BYTES as u64 + 1)
            .unwrap();
        assert!(presentation::StudioMap::open(&path).is_err());
        fs::remove_file(&path).unwrap();
        game.menu_button(Left);
        assert!(game.paused() && game.sim.track.map.is_none());
        assert_eq!((game.sim.car.distance, game.sim.car.speed), (222., 27.));
        fs::remove_dir(dir.join("maps")).unwrap();
        fs::remove_dir(dir).unwrap();
    }

    #[cfg(not(target_os = "android"))]
    #[test]
    fn world_selection_can_return_to_practice_without_an_installed_file() {
        use simulation::{BakedMap, Terrain};
        let mut game = Client::default();
        let spawn = game.sim.track.sample(0.);
        let terrain = Terrain {
            x: -250.,
            z: -250.,
            cols: 2,
            rows: 2,
            step: 500.,
            heights: vec![0.; 4],
        };
        let map = BakedMap::new(spawn, vec![], vec![], terrain);
        game.sim.set_world(Some(std::sync::Arc::new(map)));
        game.sync_track();
        game.map_action(presentation::MapHit::Toggle);
        assert!(!game.paused());
        game.menu_button(Start);
        assert_eq!(game.menu.view(true, true).unwrap().world, Some("LOCAL MAP"));
        let (row, delta) = presentation::pause_hit(0.735, 0.83).unwrap();
        assert_eq!((row, delta), (PauseView::WORLD_ROW, 1));
        game.menu_tap(row, delta);
        assert!(game.paused() && game.sim.track.map.is_none());
        assert!(game.menu.world.is_none());
        assert_eq!(game.sim.road_kind(), Some(simulation::RoadKind::Arcade));
        assert_eq!(game.menu.row, 0);
        assert_eq!(game.sim.car.speed, 0.);
        assert_eq!(game.sim.setup().base, simulation::Base::B600);
        game.menu_button(Accept);
        assert!(!game.paused());
        assert_eq!(game.input, Input::default());
    }

    #[cfg(not(target_os = "android"))]
    #[test]
    #[ignore = "set JH_TEST_MAP to a locally installed maps/tokyo.jhmap"]
    fn switch_installed_map_from_pause_and_return() {
        let path = PathBuf::from(std::env::var_os("JH_TEST_MAP").expect("JH_TEST_MAP"));
        let mut game = Client::default();
        game.load_settings(path.parent().unwrap().parent().unwrap().to_path_buf());
        assert_eq!(game.menu.district_path().unwrap(), path);
        game.menu_button(Start);
        assert_eq!(game.menu.world, Some("TOKYO BAY"));
        game.menu_button(Up);
        game.menu_button(Accept);
        assert!(game.paused() && game.sim.track.map.is_some());
        assert!(matches!(game.menu.world, Some("TOKYO" | "LOCAL MAP")));
        game.menu_button(Back);
        assert!(!game.paused());
        game.menu_button(Start);
        game.menu_button(Up);
        game.menu_button(Accept);
        game.menu_button(Back);
        assert!(!game.paused() && game.sim.track.map.is_none());
        assert_eq!(game.sim.road_kind(), Some(simulation::RoadKind::Arcade));
        game.map_action(presentation::MapHit::Toggle);
        assert!(game.sim.atlas.open);
        assert_eq!(game.sim.car.speed, 0.);
    }

    #[test]
    fn preferences_survive_restart_and_invalid_data_is_ignored() {
        let path = std::env::temp_dir().join(format!("jh-prefs-{}", std::process::id()));
        fs::create_dir_all(&path).unwrap();
        fs::write(path.join("display-v1.bin"), [1, 4, 4, 0]).unwrap();
        let mut game = Client::default();
        game.load_settings(path.clone());
        assert_eq!(
            game.menu.prefs,
            Preferences {
                graphics: Graphics { msaa: 4, af: 4 },
                sound: false,
                ..Preferences::default()
            }
        );
        game.menu_button(Start);
        game.menu_tap(1, 1);
        game.menu_tap(2, 1);
        game.menu_tap(3, 0);
        game.menu_tap(4, -1);
        game.menu_tap(5, -1);
        game.menu_tap(6, 1);
        assert_eq!(game.menu.prefs.chase_percent, 150);
        let prefs = game.menu.prefs;
        assert_eq!(prefs.graphics, Graphics { msaa: 1, af: 1 });
        assert!(prefs.sound);
        assert_eq!((prefs.fps_limit, prefs.fov_percent), (120, 100));
        let mut other = Client::default();
        other.load_settings(path.clone());
        assert_eq!(other.menu.prefs, prefs);
        fs::remove_file(path.join("display-v1.bin")).unwrap();
        fs::remove_dir(path).unwrap();
        let legacy = Preferences::decode(&[2, 4, 2, 0, 120, 50]).unwrap();
        assert_eq!(
            (legacy.fps_limit, legacy.fov_percent, legacy.chase_percent),
            (120, 50, 100)
        );
        assert!(!legacy.sound);
        for invalid in [
            &[3, 4, 4, 0, 120, 100][..],
            &[3, 4, 4, 0, 120, 100, 99][..],
            &[2, 4, 4, 0, 120, 100, 100][..],
            &[1, 4][..],
            &[1, 2, 1, 1],
            &[2, 4, 4, 0],
            &[1, 1, 3, 1],
            &[1, 4, 2, 8],
            &[1, 4, 4, 0, 60, 100],
            &[2, 4, 4, 0, 45, 100],
            &[2, 4, 4, 0, 90, 255],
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

    #[cfg(feature = "debug-api")]
    #[test]
    fn agent_release_restores_the_players_display_settings() {
        let mut game = Client::default();
        game.menu.prefs.fps_limit = 30;
        game.menu.prefs.fov_percent = 150;
        let original = game.menu.prefs;
        game.menu.agent_backup = Some(original);
        for button in [Start, Up, Up, Right, Up, Right, Up, Right] {
            game.apply_menu(button);
        }
        let preview = game.menu.debug_state(true);
        assert_eq!(preview.row, Some(4));
        assert_eq!(preview.chase_percent, 150);
        assert_eq!((preview.fps_limit, preview.fov_percent), (60, 200));
        assert!(!preview.local);
        game.debug.release();
        game.agent_menu();
        assert!(!game.paused());
        assert_eq!(game.menu.prefs, original);
    }
}
