use super::{Stats, mesh::Mesh};
use model::{Input, Probe};

// 3x5 pixel lettering shared by the telemetry overlay and the number plate.
fn glyph(c: char) -> u16 {
    match c {
        '0' => 0o75557,
        '1' => 0o26227,
        '2' => 0o71747,
        '3' => 0o71717,
        '4' => 0o55711,
        '5' => 0o74717,
        '6' => 0o74757,
        '7' => 0o71111,
        '8' => 0o75757,
        '9' => 0o75717,
        'A' => 0o25755,
        'B' => 0o65656,
        'C' => 0o74447,
        'D' => 0o65556,
        'E' => 0o74747,
        'F' => 0o74744,
        'G' => 0o74557,
        'H' => 0o55755,
        'I' => 0o72227,
        'J' => 0o11157,
        'K' => 0o55655,
        'L' => 0o44447,
        'M' => 0o57755,
        'N' => 0o57775,
        'O' => 0o75557,
        'P' => 0o75744,
        'R' => 0o75765,
        'S' => 0o74717,
        'T' => 0o72222,
        'U' => 0o55557,
        'V' => 0o55552,
        'W' => 0o55775,
        'Z' => 0o71247,
        '/' => 0o11244,
        '-' => 0o00700,
        '.' => 0o00002,
        _ => 0,
    }
}
pub(super) fn label(m: &mut Mesh, text: &str, at: [f32; 3], unit: f32, dir: f32, tint: u32) {
    for (i, ch) in text.chars().enumerate() {
        let bits = glyph(ch);
        for j in 0..15 {
            if bits & (1 << (14 - j)) != 0 {
                m.panel(
                    at[0] + (i * 4 + j % 3) as f32 * unit,
                    at[1] + (j / 3) as f32 * unit * dir,
                    at[2],
                    unit,
                    dir * unit,
                    tint,
                );
            }
        }
    }
}
pub fn draw(m: &mut Mesh, w: f32, h: f32, p: Probe, input: Input, stats: &Stats) {
    m.layer = 5;
    m.verts.clear();
    let s = (w / 1280.).min(h / 720.);
    let ink = 0x111d31;
    let light = 0xfff2d8;
    let mint = 0x63edc8;
    let r = w / s - 24.;
    let b = h / s - 24.;
    let mut bar = |x: f32, y: f32, w: f32, h: f32, t| m.panel(x * s, y * s, 0., w * s, h * s, t);
    bar(24., 24., 235., 40., ink);
    bar(24., 24., 6., 40., 0xff4c36);
    bar(r - 337., 24., 337., 40., ink);
    bar(r - 196., b - 70., 196., 70., ink);
    bar(24., b - 70., 244., 70., ink);
    for (i, value, color) in [(0., input.brake, 0xff533e), (1., input.gas, mint)] {
        let x = 39. + i * 112.;
        bar(x, b - 30., 100., 12., 0x41516b);
        bar(x, b - 30., 100. * value.clamp(0., 1.), 12., color);
    }
    let unit = 3.;
    let mut text = |x: f32, y: f32, t: &str, scale: f32, tint| {
        label(m, t, [x * s, y * s, 0.], scale * s, 1., tint)
    };
    text(44., 36., "JAPAN HORIZON", unit, light);
    text(211., 36., "0.0", unit, mint);
    text(39., b - 54., "LT BRAKE", unit, light);
    text(151., b - 54., "RT GAS", unit, light);
    text(
        r - 180.,
        b - 55.,
        &format!("{:03}", (p.speed * 3.6).round() as u32),
        8.,
        light,
    );
    text(r - 75., b - 33., "KM/H", unit, mint);
    let delay = stats
        .input_ms
        .map_or("--".to_string(), |n| format!("{:02.0}", n.min(99.)));
    text(
        r - 322.,
        36.,
        &format!(
            "{:3.0} FPS {:4.1} MS  IN {} MS",
            stats.fps.min(999.),
            stats.frame_ms.min(99.9),
            delay
        ),
        unit,
        light,
    );
}
