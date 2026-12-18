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
    pub confirm_reset: bool,
}

/// Normalized upper-screen hit target, only for the single-display fallback.
pub fn pause_hit(x: f32, y: f32) -> Option<(u8, i8)> {
    if !(0.23..=0.77).contains(&x) {
        return None;
    }
    let row = (0..5).find(|&row| {
        let top = 0.25 + 0.105 * row as f32;
        (top..top + 0.095).contains(&y)
    })?;
    let delta = if !(1..=3).contains(&row) {
        0
    } else if (0.56..=0.63).contains(&x) {
        -1
    } else {
        i8::from(x >= 0.70)
    };
    Some((row, delta))
}
