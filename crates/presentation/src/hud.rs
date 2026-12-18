use super::{Stats, mesh::Mesh};
use model::Input;
use simulation::Simulation;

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
        'Y' => 0o55222,
        'Z' => 0o71247,
        '/' => 0o11244,
        '-' => 0o00700,
        '<' => 0o12421,
        '>' => 0o42124,
        '.' => 0o00002,
        _ => 0,
    }
}

fn physics_line(stats: &Stats) -> String {
    let hz = stats.physics_hz.clamp(0., 999.);
    match stats.step_ms {
        Some(ms) if ms < 1. => format!("PHYS {hz:3.0} HZ {ms:6.4} MS/STEP"),
        Some(ms) => format!("PHYS {hz:3.0} HZ {:6.2} MS/STEP", ms.min(999.99)),
        None => format!("PHYS {hz:3.0} HZ     -- MS/STEP"),
    }
}

fn rev_fraction(car: &simulation::Car) -> f32 {
    (car.rpm / car.redline_rpm()).clamp(0., 1.)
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
pub fn draw(
    m: &mut Mesh,
    w: f32,
    h: f32,
    sim: &Simulation,
    input: Input,
    stats: &Stats,
    overlay: bool,
) {
    let p = &sim.car;
    m.layer = 5;
    m.verts.clear();
    let s = (w / 1280.).min(h / 720.);
    let ink = 0x111d31;
    let light = 0xfff2d8;
    let mint = 0x63edc8;
    let r = w / s - 24.;
    let b = h / s - 24.;
    let mut bar = |x: f32, y: f32, w: f32, h: f32, t| m.panel(x * s, y * s, 0., w * s, h * s, t);
    bar(24., 24., 258., 40., ink);
    bar(24., 24., 6., 40., 0xff4c36);
    if !stats.lower_panel {
        bar(r - 337., 24., 337., 64., ink);
        bar(24., b - 100., 244., 100., ink);
    }
    // Keep both pedal traces with the speedometer on every display layout.
    bar(r - 254., b - 44., 254., 44., ink);
    for (row, value, tint) in [(0., input.gas, mint), (1., input.brake, 0xff533e)] {
        let y = b - 37. + row * 19.;
        bar(r - 170., y, 158., 9., 0x41516b);
        bar(r - 170., y, 158. * value.clamp(0., 1.), 9., tint);
    }
    let b = b - 44.;
    bar(r - 254., b - 70., 254., 70., ink);
    bar(r - 244., b - 60., 49., 49., mint);
    bar(r - 254., b - 80., 254., 7., ink);
    let revs = rev_fraction(p);
    bar(
        r - 254.,
        b - 80.,
        254. * revs,
        7.,
        if revs >= 0.90 { 0xff493c } else { mint },
    );
    bar(24., 64., 258., 36., ink);
    if overlay {
        bar(24., 105., 315., 144., ink);
    }
    let unit = 3.;
    let mut text = |x: f32, y: f32, t: &str, scale: f32, tint| {
        label(m, t, [x * s, y * s, 0.], scale * s, 1., tint)
    };
    text(44., 36., "JAPAN HORIZON", unit, light);
    text(211., 36., env!("CARGO_PKG_VERSION"), unit, mint);
    text(
        r - 234.,
        b - 52.,
        &if p.gear < 0 {
            "R".to_string()
        } else {
            p.gear.to_string()
        },
        7.,
        ink,
    );
    let lap = format!("LAP {:02}", sim.laps + 1);
    text(45., 73., &lap, unit, mint);
    let name = sim.setup().base.label();
    text(126., 73., "<", unit, mint);
    text(200. - (name.len() * 6) as f32, 73., name, unit, light);
    text(264., 73., ">", unit, mint);
    if overlay {
        text(
            42.,
            116.,
            &format!("STEER {:5.2}   M {:04.0}", p.steering, p.distance),
            unit,
            light,
        );
        text(42., 138., "TIRE   LOAD N  SLIP DEG", unit, mint);
        for (i, t) in p.wheels.iter().enumerate() {
            text(
                42.,
                160. + 20. * i as f32,
                &format!(
                    "{}     {:6.0}  {:8.2}",
                    ["FL", "FR", "RL", "RR"][i],
                    t.load,
                    t.slip.to_degrees()
                ),
                unit,
                light,
            );
        }
    }
    text(r - 244., b + 6., "RT GAS", 2.2, mint);
    text(r - 244., b + 25., "LT BRAKE", 2.2, 0xff7058);
    text(
        r - 180.,
        b - 55.,
        &format!("{:03}", (p.speed.hypot(p.side_speed) * 3.6).round() as u32),
        8.,
        light,
    );
    text(r - 75., b - 33., "KM/H", unit, mint);
    if stats.lower_panel {
        return;
    }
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

    text(r - 322., 60., &physics_line(stats), unit, mint);

    let map = |x: f32, z: f32| [(135. + x * 0.434) * s, (b - 6. + z * 0.434) * s, 0.];
    for (i, t) in sim.track.points.iter().enumerate().step_by(4) {
        let next = sim.track.points.get(i + 4).unwrap_or(&sim.track.points[0]);
        let east = t.yaw.cos() * 4.8;
        let south = t.yaw.sin() * 4.8;
        m.quad(
            [
                map(t.x - east, t.z - south),
                map(t.x + east, t.z + south),
                map(next.x + east, next.z + south),
                map(next.x - east, next.z - south),
            ],
            if t.y < 4. { 0xabb8d1 } else { mint },
        );
    }
    let tip = |yaw: f32, d: f32| map(p.x + d * (p.yaw + yaw).sin(), p.z - d * (p.yaw + yaw).cos());
    for (d, tint) in [(33., ink), (24., 0xff553e)] {
        m.tri(tip(0., d), tip(2.5, d * 0.85), tip(-2.5, d * 0.85), tint);
    }
}

// Keep the takeover warning legible and independent from camera/diagnostic modes.
pub fn agent_banner(m: &mut Mesh, w: f32, h: f32) {
    const NOTICE: &str = "УПРАВЛЯЕТ ИИ-АГЕНТ";
    let scale = (w / 1280.).min(h / 720.);
    let unit = 4.5 * scale;
    let ink = 0x10172b;
    let width = unit * (NOTICE.chars().count() * 6 - 1) as f32;
    let left = (w - width) * 0.5;
    let top = 32. * scale;
    m.panel(
        left - 5. * unit,
        top - 3. * unit,
        0.,
        width + 10. * unit,
        13. * unit,
        ink,
    );
    m.panel(
        left - 4. * unit,
        top - 2. * unit,
        0.,
        width + 8. * unit,
        11. * unit,
        0xffc31a,
    );
    for (i, ch) in NOTICE.chars().enumerate() {
        let rows: [u8; 7] = match ch {
            'У' => [17, 17, 17, 15, 1, 2, 28],
            'П' => [31, 17, 17, 17, 17, 17, 17],
            'Р' => [30, 17, 17, 30, 16, 16, 16],
            'А' => [14, 17, 17, 31, 17, 17, 17],
            'В' => [30, 17, 17, 30, 17, 17, 30],
            'Л' => [15, 9, 9, 9, 9, 9, 17],
            'Я' => [15, 17, 17, 15, 5, 9, 17],
            'Е' => [31, 16, 16, 30, 16, 16, 31],
            'Т' => [31, 4, 4, 4, 4, 4, 4],
            'И' => [17, 17, 19, 21, 25, 17, 17],
            'Г' => [31, 16, 16, 16, 16, 16, 16],
            'Н' => [17, 17, 17, 31, 17, 17, 17],
            '-' => [0, 0, 0, 31, 0, 0, 0],
            _ => [0; 7],
        };
        for (y, row) in rows.iter().enumerate() {
            for x in 0..5 {
                if row & (16 >> x) != 0 {
                    m.panel(
                        left + (i * 6 + x) as f32 * unit,
                        top + y as f32 * unit,
                        0.,
                        unit,
                        unit,
                        ink,
                    );
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn car_names_fit_between_the_arrows() {
        for base in simulation::Base::PLAYABLE {
            assert!(base.label().len() <= 10);
            assert!(base.label().chars().all(|ch| ch == ' ' || glyph(ch) != 0));
        }
    }

    #[test]
    fn rev_bar_tracks_each_engine_limit() {
        for setup in [simulation::Setup::stock(), simulation::Setup::b600()] {
            let mut sim = Simulation::with_setup(setup).unwrap();
            sim.car.rpm = setup.redline_rpm * 0.5;
            assert_eq!(rev_fraction(&sim.car), 0.5);
            sim.car.rpm = setup.redline_rpm + 100.;
            assert_eq!(rev_fraction(&sim.car), 1.);
        }
    }

    #[test]
    fn physics_readout_fits_the_fps_panel_and_keeps_the_unit_visible() {
        let mut stats = Stats {
            physics_hz: 120.,
            ..Stats::default()
        };
        assert_eq!(physics_line(&stats), "PHYS 120 HZ     -- MS/STEP");
        stats.step_ms = Some(0.0012);
        assert_eq!(physics_line(&stats), "PHYS 120 HZ 0.0012 MS/STEP");
        stats.physics_hz = 1234.;
        for ms in [None, Some(0.8888), Some(1.), Some(999.999)] {
            stats.step_ms = ms;
            let line = physics_line(&stats);
            assert!(line.chars().all(|c| c == ' ' || glyph(c) != 0));
            assert!((line.len() * 4 - 1) * 3 < 322);
        }
    }
}
