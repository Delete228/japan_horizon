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
    pub confirm_reset: bool,
    /// Extra row when a local district is available.
    pub world: Option<&'static str>,
}

impl PauseView {
    pub const ROWS: u8 = 8;
    pub const RESET_ROW: u8 = Self::ROWS - 1;
    pub const WORLD_ROW: u8 = Self::ROWS;
    pub(super) const ROW_HEIGHT: f32 = 0.063;

    pub(super) fn row_top(row: u8) -> f32 {
        0.24 + 0.07 * f32::from(row)
    }
}

/// Normalized upper-screen hit target, only for the single-display fallback.
pub fn pause_hit(x: f32, y: f32) -> Option<(u8, i8)> {
    if !(0.23..=0.77).contains(&x) {
        return None;
    }
    // The client rejects taps on the optional row when no district is installed.
    let row = (0..=PauseView::WORLD_ROW).find(|&row| {
        let top = PauseView::row_top(row);
        (top..top + PauseView::ROW_HEIGHT).contains(&y)
    })?;
    let delta = if row == 0 || row == PauseView::RESET_ROW {
        0
    } else if (0.56..=0.63).contains(&x) {
        -1
    } else {
        i8::from(x >= 0.70)
    };
    Some((row, delta))
}
