/// Actual sampling factors, with 1 meaning disabled.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Graphics {
    pub msaa: u8,
    pub af: u8,
}

impl Default for Graphics {
    fn default() -> Self {
        Self { msaa: 1, af: 1 }
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct PauseView {
    pub row: u8,
    pub graphics: Graphics,
    pub msaa_supported: bool,
    pub af_supported: bool,
    pub sound: bool,
    pub fps_limit: u16,
    pub fov_percent: u16,
    pub chase_percent: u16,
    pub confirming: bool,
    pub pilot_actions: bool,
}

impl PauseView {
    pub const ROWS: u8 = 8;
    pub const RESET_ROW: u8 = Self::ROWS - 1;
    pub const CHANGE_ROUTE_ROW: u8 = Self::ROWS;
    pub const EXIT_ROW: u8 = Self::ROWS + 1;
    pub const PILOT_ROWS: u8 = Self::ROWS + 2;

    pub fn rows(pilot_actions: bool) -> u8 {
        if pilot_actions {
            Self::PILOT_ROWS
        } else {
            Self::ROWS
        }
    }

    pub(super) fn row_bounds(row: u8, pilot_actions: bool) -> (f32, f32) {
        let pitch = 0.56 / f32::from(Self::rows(pilot_actions));
        (0.24 + pitch * f32::from(row), pitch * 0.9)
    }

    /// Normalized upper-screen hit target for the single-display fallback.
    pub fn hit(x: f32, y: f32, pilot_actions: bool) -> Option<(u8, i8)> {
        if !(0.23..=0.77).contains(&x) {
            return None;
        }
        let row = (0..Self::rows(pilot_actions)).find(|&row| {
            let (top, height) = Self::row_bounds(row, pilot_actions);
            (top..top + height).contains(&y)
        })?;
        let delta = if !(1..Self::RESET_ROW).contains(&row) {
            0
        } else if (0.56..=0.63).contains(&x) {
            -1
        } else {
            i8::from(x >= 0.70)
        };
        Some((row, delta))
    }
}

/// Desktop and standard APK retain the original eight entries.
pub fn pause_hit(x: f32, y: f32) -> Option<(u8, i8)> {
    PauseView::hit(x, y, false)
}
