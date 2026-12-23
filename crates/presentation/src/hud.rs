pub(crate) mod atlas;
use super::{PauseView, Stats, mesh::Mesh};
use model::Input;
use simulation::{District, Pilot, RoadKind, Simulation, akiba};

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
        'X' => 0o55255,
        'Y' => 0o55222,
        'Z' => 0o71247,
        '/' => 0o11244,
        '%' => 0o51245,
        '-' => 0o00700,
        '+' => 0o02720,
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

// Six characters fit between the left margin and the vehicle selector.
fn area(kind: RoadKind) -> (&'static str, u32) {
    match kind {
        RoadKind::Mile => ("MILE", 0x63edc8),
        RoadKind::Electric => ("NEON", 0xff90aa),
        RoadKind::OldTown => ("TOWN", 0xbdabf7),
        RoadKind::Rural => ("FARMS", 0x87c995),
        RoadKind::Hill => ("HILL", 0xe695ed),
        RoadKind::Gravel => ("DIRT", 0xe7ae77),
        RoadKind::Proving => ("TEST", 0x66b9b6),
        RoadKind::Arcade => ("ARCADE", 0xff719d),
        RoadKind::Temple => ("TEMPLE", 0xffd46b),
        RoadKind::Harbor => ("HARBOR", 0x69dbff),
        RoadKind::Fields => ("FIELDS", 0xb9dd77),
        RoadKind::Trail => ("TRAIL", 0xe69259),
        RoadKind::Pass => ("PASS", 0xc2a2ff),
        RoadKind::Summit => ("SUMMIT", 0xcedfff),
        RoadKind::Beach => ("BEACH", 0xffcc83),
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
    if let Some(menu) = stats.menu {
        pause(m, w, h, s, menu, stats.lower_panel);
        return;
    }
    if sim.atlas.open {
        atlas::draw(m, w, h, s, sim);
        return;
    }
    let ink = 0x111d31;
    let light = 0xfff2d8;
    let mint = 0x63edc8;
    let r = w / s - 24.;
    let b = h / s - 24.;
    let mut bar = |x: f32, y: f32, w: f32, h: f32, t| m.panel(x * s, y * s, 0., w * s, h * s, t);
    bar(24., 24., 258., 40., ink);
    bar(24., 24., 6., 40., 0xff4c36);
    bar(292., 24., 154., 40., ink);
    if sim.atlas.target.is_some() {
        bar(292., 64., 154., 36., ink);
    }
    if !stats.lower_panel {
        bar(r - 337., 24., 337., 64., ink);
        bar(24., b - 148., 244., 148., ink);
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
    } else {
        bar(24., 100., 258., 28., ink);
    }
    if sim.atlas.target.is_some() {
        atlas::distance(m, sim.atlas.distance, 303., 73., s);
    }
    let unit = 3.;
    let mut text = |x: f32, y: f32, t: &str, scale: f32, tint| {
        label(m, t, [x * s, y * s, 0.], scale * s, 1., tint)
    };
    text(44., 36., "JAPAN HORIZON", unit, light);
    text(211., 36., env!("CARGO_PKG_VERSION"), unit, mint);
    text(303., 36., "VIEW/M  MAP", unit, mint);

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
    if let Some(pilot) = sim.track.pilot {
        let name = match pilot {
            Pilot::Akihabara => "AKIBA",
            Pilot::HarunaA => "PASS A",
            Pilot::HarunaB => "PASS B",
            Pilot::HarunaB2 => "PASS B2",
            Pilot::HarunaB2Wide => "B2 WIDE",
        };
        let scale = if name.len() > 6 { 2.75 } else { unit };
        text(45., 73., name, scale, mint);
    } else if let Some(kind) = sim.road_kind() {
        let (name, tint) = area(kind);
        text(45., 73., name, unit, tint);
    } else {
        text(45., 73., &format!("LAP {:02}", sim.laps + 1), unit, mint);
    }
    let name = sim.setup().base.label();
    text(126., 73., "<", unit, mint);
    text(200. - (name.len() * 6) as f32, 73., name, unit, light);
    text(264., 73., ">", unit, mint);
    if !overlay {
        text(
            45.,
            106.,
            if sim.tune.smooth_steering {
                "STEER B"
            } else {
                "STEER A"
            },
            2.5,
            if sim.tune.smooth_steering {
                0xffca62
            } else {
                mint
            },
        );
        let response = match stats.stick_response {
            model::StickResponse::Progressive => "CURVE",
            model::StickResponse::Linear => "LINEAR",
        };
        text(130., 106., response, 2.5, light);
        text(204., 106., "Y ROAD", 2.5, light);
    }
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

    navigator(m, sim, b + 44., s);
}

const PAUSE_TITLE: &str = "PAUSED";
const PAUSE_OPTIONS: [&str; PauseView::PILOT_ROWS as usize] = [
    "RESUME",
    "ANTI-ALIASING",
    "ANISOTROPY",
    "SOUND",
    "FPS LIMIT",
    "SPEED FOV",
    "CHASE LAG",
    "RETURN TO START",
    "CHANGE ROUTE",
    "EXIT GAME",
];
const CONFIRM_EXIT: &str = "CONFIRM EXIT";
const CONFIRM_RESET: &str = "CONFIRM RESET";
const AGENT_NOTICE: &str = "AI AGENT IN CONTROL";

fn pause_icon(m: &mut Mesh, x: f32, y: f32, s: f32) {
    m.panel(x, y, 0., 56. * s, 56. * s, 0x0b1423);
    for offset in [15., 32.] {
        m.panel(x + offset * s, y + 13. * s, 0., 9. * s, 30. * s, 0x63edc8);
    }
}

fn pause(m: &mut Mesh, w: f32, h: f32, s: f32, menu: PauseView, lower: bool) {
    if lower {
        pause_icon(m, 24. * s, 24. * s, s);
        return;
    }
    const NIGHT: u32 = 0x0b1423;
    const LIGHT: u32 = 0xf3f7fc;
    const MINT: u32 = 0x63edc8;
    const AMBER: u32 = 0xffca62;
    m.panel(0.22 * w, 0.125 * h, 0., 0.56 * w, 0.75 * h, NIGHT);
    pause_icon(m, 0.235 * w, 0.19 * h - 28. * s, s);
    lettering(m, PAUSE_TITLE, 0.29 * w, 0.19 * h - 17.5 * s, 5. * s, LIGHT);
    label(
        m,
        "JAPAN HORIZON",
        [0.615 * w, 0.19 * h - 8. * s, 0.],
        3.2 * s,
        1.,
        MINT,
    );
    for (i, &title) in PAUSE_OPTIONS[..usize::from(PauseView::rows(menu.pilot_actions))]
        .iter()
        .enumerate()
    {
        let (top, height) = PauseView::row_bounds(i as u8, menu.pilot_actions);
        let (top, height) = (top * h, height * h);
        let mid = top + 0.5 * height;
        let active = i == usize::from(menu.row);
        let title = match i as u8 {
            PauseView::RESET_ROW if active && menu.confirming => CONFIRM_RESET,
            PauseView::EXIT_ROW if active && menu.confirming => CONFIRM_EXIT,
            _ => title,
        };
        let destructive = matches!(i as u8, PauseView::RESET_ROW | PauseView::EXIT_ROW);
        let accent = if destructive { AMBER } else { MINT };
        let fg = if active {
            NIGHT
        } else if destructive {
            AMBER
        } else {
            LIGHT
        };
        let bg = if active { accent } else { 0x19283e };
        m.panel(0.23 * w, top, 0., 0.54 * w, height, bg);
        lettering(m, title, 0.255 * w, mid - 12.25 * s, 3.5 * s, fg);
        if i == 0 || i >= usize::from(PauseView::RESET_ROW) {
            label(
                m,
                ">",
                [0.735 * w - 6. * s, mid - 10. * s, 0.],
                4. * s,
                1.,
                fg,
            );
            continue;
        }
        let available = match i {
            1 => menu.msaa_supported,
            2 => menu.af_supported,
            _ => true,
        };
        let digits;
        let val = match i {
            1 if menu.graphics.msaa == 4 => "4X",
            2 if menu.graphics.af == 4 => "4X",
            2 if menu.graphics.af == 2 => "2X",
            3 if menu.sound => "ON",
            4 if menu.fps_limit == 0 => "AUTO",
            4 => {
                digits = menu.fps_limit.to_string();
                &digits
            }
            5 | 6 => {
                digits = format!(
                    "{}%",
                    if i == 5 {
                        menu.fov_percent
                    } else {
                        menu.chase_percent
                    }
                );
                &digits
            }
            _ => "OFF",
        };
        let val = if available { val } else { "N/A" };
        let tint = if active {
            NIGHT
        } else if available {
            MINT
        } else {
            0x98abc4
        };
        let y = mid - 10. * s;
        let left = 0.665 * w - (4 * val.len() - 1) as f32 * 2. * s;
        label(m, val, [left, y, 0.], 4. * s, 1., tint);
        if available {
            for (x, arrow) in [(0.595, "<"), (0.735, ">")] {
                label(m, arrow, [x * w - 6. * s, y, 0.], 4. * s, 1., fg);
            }
        }
    }
    label(
        m,
        "DPAD   A SELECT   B / START BACK",
        [w * 0.5 - 190.5 * s, 0.835 * h - 7.5 * s, 0.],
        3. * s,
        1.,
        0xa4b8cf,
    );
}

// Clip the road surface, including its varying width, to the instrument panel.
// A convex quad clipped by four planes has at most eight vertices.
fn map_patch(m: &mut Mesh, quad: [[f32; 2]; 4], origin: [f32; 2], scale: f32, tint: u32) {
    let mut poly = [[0.; 2]; 8];
    poly[..4].copy_from_slice(&quad);
    let mut count = 4;
    for (axis, sign, limit) in [(0, 1., 118.), (0, -1., 118.), (1, 1., 70.), (1, -1., 70.)] {
        let mut next = [[0.; 2]; 8];
        let mut n = 0;
        let mut prev = poly[count - 1];
        let dist = |v: [f32; 2]| v[axis] * sign - limit;
        for &p in &poly[..count] {
            let (a, b) = (dist(prev), dist(p));
            if (a > 0.) != (b > 0.) {
                let t = a / (a - b);
                next[n] = [
                    prev[0] + t * (p[0] - prev[0]),
                    prev[1] + t * (p[1] - prev[1]),
                ];
                n += 1;
            }
            if b <= 0. {
                next[n] = p;
                n += 1;
            }
            prev = p;
        }
        if n < 3 {
            return;
        }
        count = n;
        poly = next;
    }
    let at = |i: usize| {
        [
            (origin[0] + poly[i][0]) * scale,
            (origin[1] + poly[i][1]) * scale,
            0.,
        ]
    };
    for i in 2..count {
        m.tri(at(0), at(i - 1), at(i), tint);
    }
}

const WATER: u32 = 0x164461;
const OVERPASS: u32 = 0xf2f9ff;
const LANDMARK: u32 = 0xffdc88;
const SAND: u32 = 0x634f41;

fn navigator(m: &mut Mesh, sim: &Simulation, bottom: f32, s: f32) {
    let car = &sim.car;
    let (sin, cos) = car.yaw.sin_cos();
    let close = if sim.track.pilot == Some(Pilot::Akihabara) {
        1.38
    } else {
        0.67
    };
    let zoom = close / (1. + car.speed.hypot(car.side_speed) * 0.012);
    let origin = [146., bottom - 74.];
    let map = |x: f32, z: f32| {
        let (x, z) = (x - car.x, z - car.z);
        [(x * cos + z * sin) * zoom, (z * cos - x * sin) * zoom]
    };
    geography(sim, [car.x, car.z], zoom, 142. / zoom, map, |quad, tint| {
        map_patch(m, quad, origin, s, tint)
    });
    for (r, tint) in [(12., 0x10172b), (9., 0xff553e)] {
        let at = |x: f32, y: f32| [(origin[0] + r * x) * s, (origin[1] + r * y) * s, 0.];
        m.tri(at(0., -1.), at(0.77, 0.8), at(-0.77, 0.8), tint);
    }
}

const ROUTE: u32 = 0xccff3f;

fn bay_geography(
    sim: &Simulation,
    [cx, cz]: [f32; 2],
    zoom: f32,
    radius: f32,
    map: impl Fn(f32, f32) -> [f32; 2],
    mut patch: impl FnMut([[f32; 2]; 4], u32),
) {
    // The road layer crosses the bay and traces routes on the open sand.
    for (west, north, east, south, tint) in [
        (
            District::BAY_WEST,
            District::BAY_NORTH,
            16000.,
            District::BAY_SOUTH,
            WATER,
        ),
        (
            District::SEA_WEST,
            -16000.,
            16000.,
            District::BEACH_NORTH,
            WATER,
        ),
        (
            District::PACIFIC_WEST,
            District::BEACH_NORTH,
            16000.,
            District::PACIFIC_SOUTH,
            WATER,
        ),
        (
            District::BEACH_WEST,
            District::BEACH_NORTH,
            District::BEACH_EAST,
            District::BEACH_SOUTH,
            SAND,
        ),
    ] {
        patch(
            [
                map(west, north),
                map(east, north),
                map(east, south),
                map(west, south),
            ],
            tint,
        );
    }
    if zoom > 0.18 && (District::RAIL_X - cx).abs() <= radius {
        // The rail line crosses several surface streets on an elevated deck.
        for i in 0..48 {
            let z = -1502. + 24. * i as f32;
            let x = District::RAIL_X;
            let r = 1. / zoom;
            patch(
                [
                    map(x - r, z),
                    map(x + r, z),
                    map(x + r, z + 12.),
                    map(x - r, z + 12.),
                ],
                0x98abc4,
            );
        }
    }
    for p in &sim.track.district.plots {
        let [x, z] = p.centre;
        if zoom < 0.18 || (x - cx).abs().max((z - cz).abs()) > radius + p.radius() {
            continue;
        }
        let [dx, dz] = p.facing.map(|a| a * p.depth() * 0.5);
        let [wx, wz] = p.facing.map(|a| a * p.width * 0.5);
        patch(
            [
                map(x + dx - wz, z + dz + wx),
                map(x + dx + wz, z + dz - wx),
                map(x - dx + wz, z - dz - wx),
                map(x - dx - wz, z - dz + wx),
            ],
            0x454459,
        );
        if p.is_landmark() {
            let [cx, cy] = map(x, z);
            for (r, tint) in [(5., 0x10172b), (3.5, LANDMARK)] {
                patch(
                    [[cx, cy - r], [cx + r, cy], [cx, cy + r], [cx - r, cy]],
                    tint,
                );
            }
        }
    }
    let points = &sim.track.points;
    for i in (0..points.len()).step_by(4) {
        let a = points[i];
        if (a.x - cx).abs().max((a.z - cz).abs()) > radius + 55. {
            continue;
        }
        let b = points.get(i + 4).unwrap_or(&points[0]);
        let edge = |p: simulation::Point, d: f32| {
            map(
                p.x + p.yaw.cos() * p.half_width.max(1.1 / zoom) * d,
                p.z + p.yaw.sin() * p.half_width.max(1.1 / zoom) * d,
            )
        };
        patch(
            [edge(a, -1.), edge(a, 1.), edge(*b, 1.), edge(*b, -1.)],
            if a.y < 4. { 0xabb8d1 } else { 0x63edc8 },
        );
    }
}

const SUGGESTED: u32 = 0x72ecd5;
const CITY_STREET: u32 = 0x8396b0;
const SHOP: u32 = 0x42546b;

fn city_geography(map: impl Fn(f32, f32) -> [f32; 2], mut patch: impl FnMut([[f32; 2]; 4], u32)) {
    let city = akiba::plan();
    for pair in city.north_bank.windows(2) {
        let [x, n] = pair[0];
        let [u, v] = pair[1];
        patch([map(x, -n), map(u, -v), map(u, 42.), map(x, 42.)], WATER);
    }
    // The ground plan keeps occupied bays under the railway solid.
    // Convex footprints can have more than one clipped corner.
    for b in &city.buildings {
        let at = |i: usize| {
            let [x, n] = b.footprint[i];
            map(x, -n)
        };
        patch([at(0), at(1), at(2), at(3)], SHOP);
        for i in 4..b.footprint.len() {
            patch([at(0), at(i - 1), at(i), at(i)], SHOP);
        }
    }
    patch(city.loading_bay.map(|[x, n]| map(x, -n)), CITY_STREET);
    for &[x, n, r] in &city.junctions {
        let at = |i: i32| {
            let (sin, cos) = (i as f32 * std::f32::consts::PI / 8.).sin_cos();
            map(x + r * cos, -n + r * sin)
        };
        for i in (0..16).step_by(2) {
            patch([map(x, -n), at(i), at(i + 1), at(i + 2)], CITY_STREET);
        }
    }
}

fn map_surface(
    sim: &Simulation,
    [cx, cz]: [f32; 2],
    zoom: f32,
    radius: f32,
    map: impl Fn(f32, f32) -> [f32; 2],
    mut patch: impl FnMut([[f32; 2]; 4], u32),
) {
    let city = sim.track.pilot == Some(Pilot::Akihabara);
    if city {
        city_geography(&map, &mut patch);
    } else if sim.track.pilot.is_none() {
        bay_geography(sim, [cx, cz], zoom, radius, &map, &mut patch);
    } else {
        // Share the normal at each station. Trace each side independently
        // so a pullout adds space only on its own side of the pass.
        let widths = |p| [-1., 1.].map(|side| sim.track.edge_width(p, side).max(1.1 / zoom));
        let edges = |p: simulation::Point, [left, right]: [f32; 2]| {
            let (sin, cos) = p.yaw.sin_cos();
            [-left, right].map(|r| map(p.x + r * cos, p.z + r * sin))
        };
        for pair in sim.track.points.windows(2) {
            let (a, b) = (pair[0], pair[1]);
            let (wa, wb) = (widths(a), widths(b));
            let reach = radius + wa[0].max(wa[1]).max(wb[0]).max(wb[1]);
            if cx < a.x.min(b.x) - reach
                || cx > a.x.max(b.x) + reach
                || cz < a.z.min(b.z) - reach
                || cz > a.z.max(b.z) + reach
            {
                continue;
            }
            let [al, ar] = edges(a, wa);
            let [bl, br] = edges(b, wb);
            patch([al, ar, br, bl], area(RoadKind::Pass).1);
        }
        return;
    }

    for road in &sim.track.district.roads {
        let [x, z] = road.a;
        let [u, v] = road.b;
        let radius = radius + road.half_width;
        if cx < x.min(u) - radius
            || cx > x.max(u) + radius
            || cz < z.min(v) - radius
            || cz > z.max(v) + radius
        {
            continue;
        }
        let r = road.half_width.max(1.1 / zoom);
        let k = r / (u - x).hypot(v - z);
        let (dx, dz) = ((v - z) * k, (x - u) * k);
        let tint = if city {
            CITY_STREET
        } else if road.is_pad() && road.is_loose() {
            0xb4895e
        } else {
            area(road.kind).1
        };
        patch(
            [
                map(x + dx, z + dz),
                map(x - dx, z - dz),
                map(u - dx, v - dz),
                map(u + dx, v + dz),
            ],
            tint,
        );
        if road.is_flyover() {
            // Only the center crosses another street. Keep both ramp joins open.
            let north = District::CROSSING_Z - 90.;
            let south = District::CROSSING_Z + 90.;
            for (w, tint) in [(r + 2. / zoom, 0x111d31), (r, OVERPASS)] {
                patch(
                    [
                        map(x - w, north),
                        map(x + w, north),
                        map(x + w, south),
                        map(x - w, south),
                    ],
                    tint,
                );
            }
        }
        if road.half_width > 20. && !road.is_pad() {
            for [x, z] in [road.a, road.b] {
                for i in 0..8 {
                    let at = |j: i32| {
                        let (sin, cos) = (j as f32 * std::f32::consts::PI / 8.).sin_cos();
                        map(x + r * cos, z + r * sin)
                    };
                    patch([map(x, z), at(2 * i), at(2 * i + 1), at(2 * i + 2)], tint);
                }
            }
        }
    }
}

/// Map coordinates are logical HUD pixels. Only the instrument panel
/// needs CPU clipping. The north-up atlas can use the whole framebuffer.
fn geography(
    sim: &Simulation,
    [cx, cz]: [f32; 2],
    zoom: f32,
    radius: f32,
    map: impl Fn(f32, f32) -> [f32; 2],
    mut patch: impl FnMut([[f32; 2]; 4], u32),
) {
    map_surface(sim, [cx, cz], zoom, radius, &map, &mut patch);
    let Some([tx, tz]) = sim.atlas.target else {
        if sim.track.pilot == Some(Pilot::Akihabara) {
            // The two bridge lanes are separate ends of an optional drive.
            let edge = |p: simulation::Point, side: f32| {
                let (sin, cos) = p.yaw.sin_cos();
                let width = side * 1.25 / zoom;
                map(p.x + width * cos, p.z + width * sin)
            };
            for pair in sim.track.points.windows(2) {
                let (a, b) = (pair[0], pair[1]);
                if (a.x - cx).abs().max((a.z - cz).abs()) < radius + 4. {
                    patch(
                        [edge(a, -1.), edge(a, 1.), edge(b, 1.), edge(b, -1.)],
                        SUGGESTED,
                    );
                }
            }
        }
        return;
    };
    // Drop subpixel samples on long climbs. Extend each segment slightly
    // at both ends to keep the line continuous through tight hairpins.
    for (r, tint) in [(4., 0x0b1423), (2.3, ROUTE)] {
        let mut a = map(sim.car.x, sim.car.z);
        for (i, &[x, _, z]) in sim.atlas.route.iter().enumerate() {
            let b = map(x, z);
            let (dx, dy) = (b[0] - a[0], b[1] - a[1]);
            let length = dx.hypot(dy);
            if length < 0.01 || (length < 2.5 && i + 1 < sim.atlas.route.len()) {
                continue;
            }
            if (x - cx).abs().max((z - cz).abs()) < radius + (length + 5.) / zoom {
                let (u, v) = (dx / length, dy / length);
                let end = |p: [f32; 2], back: f32, side: f32| {
                    [p[0] + back * u - side * v, p[1] + back * v + side * u]
                };
                patch(
                    [end(a, -r, r), end(a, -r, -r), end(b, r, -r), end(b, r, r)],
                    tint,
                );
            }
            a = b;
        }
    }
    let [x, y] = map(tx, tz);
    for (r, tint) in [(10., 0x0b1423), (7.5, ROUTE), (3.5, 0x0b1423)] {
        patch([[x, y - r], [x + r, y], [x, y + r], [x - r, y]], tint);
    }
}

// Keep the takeover warning legible and independent from camera/diagnostic modes.
pub fn agent_banner(m: &mut Mesh, w: f32, h: f32) {
    let scale = (w / 1280.).min(h / 720.);
    let unit = 4.5 * scale;
    let ink = 0x10172b;
    let width = unit * (AGENT_NOTICE.chars().count() * 6 - 1) as f32;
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
    lettering(m, AGENT_NOTICE, left, top, unit, ink);
}

fn display_glyph(ch: char) -> [u8; 7] {
    match ch {
        'A' => [14, 17, 17, 31, 17, 17, 17],
        'C' => [14, 17, 16, 16, 16, 17, 14],
        'D' => [30, 17, 17, 17, 17, 17, 30],
        'E' => [31, 16, 16, 30, 16, 16, 31],
        'F' => [31, 16, 16, 30, 16, 16, 16],
        'G' => [14, 17, 16, 23, 17, 17, 14],
        'H' => [17, 17, 17, 31, 17, 17, 17],
        'I' => [14, 4, 4, 4, 4, 4, 14],
        'L' => [16, 16, 16, 16, 16, 16, 31],
        'M' => [17, 27, 21, 21, 17, 17, 17],
        'N' => [17, 25, 25, 21, 19, 19, 17],
        'O' => [14, 17, 17, 17, 17, 17, 14],
        'P' => [30, 17, 17, 30, 16, 16, 16],
        'R' => [30, 17, 17, 30, 20, 18, 17],
        'S' => [15, 16, 16, 14, 1, 1, 30],
        'T' => [31, 4, 4, 4, 4, 4, 4],
        'U' => [17, 17, 17, 17, 17, 17, 14],
        'V' => [17, 17, 17, 17, 17, 10, 4],
        'X' => [17, 17, 10, 4, 10, 17, 17],
        'Y' => [17, 17, 10, 4, 4, 4, 4],
        '-' => [0, 0, 0, 31, 0, 0, 0],
        _ => [0; 7],
    }
}

fn lettering(m: &mut Mesh, text: &str, left: f32, top: f32, unit: f32, ink: u32) {
    for (i, ch) in text.chars().enumerate() {
        let rows = display_glyph(ch);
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
    fn menu_and_takeover_notice_have_every_glyph() {
        for ch in "AUTO0123456789%".chars() {
            assert_ne!(glyph(ch), 0, "missing value glyph {ch}");
        }
        for text in PAUSE_OPTIONS.into_iter().chain([
            PAUSE_TITLE,
            CONFIRM_EXIT,
            CONFIRM_RESET,
            AGENT_NOTICE,
        ]) {
            for ch in text.chars().filter(|&ch| ch != ' ') {
                assert_ne!(display_glyph(ch), [0; 7], "missing {ch} in {text}");
            }
        }
    }

    #[test]
    fn pause_moves_to_secondary_display_and_falls_back_to_touch_rows() {
        let mut m = Mesh::default();
        let menu = crate::PauseView {
            row: PauseView::RESET_ROW,
            graphics: crate::Graphics { msaa: 4, af: 2 },
            msaa_supported: true,
            af_supported: true,
            sound: true,
            fps_limit: 0,
            fov_percent: 200,
            chase_percent: 150,
            confirming: true,
            pilot_actions: false,
        };
        let sim = Simulation::default();
        let mut stats = Stats {
            menu: Some(menu),
            lower_panel: true,
            ..Stats::default()
        };
        draw(&mut m, 1280., 720., &sim, Input::default(), &stats, false);
        assert_eq!(m.verts.len(), 3 * 6);
        stats.lower_panel = false;
        draw(&mut m, 1280., 720., &sim, Input::default(), &stats, false);
        let rows = m
            .verts
            .as_chunks::<6>()
            .0
            .iter()
            .filter(|v| (v[0].p[0] / 1280. - 0.23).abs() < 0.0001);
        assert_eq!(rows.clone().count(), usize::from(PauseView::ROWS));
        for (i, row) in rows.enumerate() {
            let y = (row[0].p[1] + row[2].p[1]) / 1440.;
            assert_eq!(crate::pause_hit(0.5, y), Some((i as u8, 0)));
            if (1..usize::from(PauseView::RESET_ROW)).contains(&i) {
                assert_eq!(crate::pause_hit(0.595, y), Some((i as u8, -1)));
                assert_eq!(crate::pause_hit(0.735, y), Some((i as u8, 1)));
            } else {
                assert_eq!(crate::pause_hit(0.735, y), Some((i as u8, 0)));
            }
            assert_eq!(crate::pause_hit(0.5, y + 0.035), None);
        }
        agent_banner(&mut m, 1280., 720.);
        assert!(size_of_val(m.verts.as_slice()) as u64 <= crate::HUD_BYTES);

        stats.menu = Some(PauseView {
            row: PauseView::EXIT_ROW,
            pilot_actions: true,
            ..menu
        });
        draw(&mut m, 1280., 720., &sim, Input::default(), &stats, false);
        let rows = m
            .verts
            .as_chunks::<6>()
            .0
            .iter()
            .filter(|v| (v[0].p[0] / 1280. - 0.23).abs() < 0.0001);
        assert_eq!(rows.clone().count(), usize::from(PauseView::PILOT_ROWS));
        for (i, row) in rows.enumerate() {
            let y = (row[0].p[1] + row[2].p[1]) / 1440.;
            assert_eq!(PauseView::hit(0.5, y, true), Some((i as u8, 0)));
            assert_eq!(PauseView::hit(0.5, y + 0.028, true), None);
            if i >= PauseView::RESET_ROW as usize {
                assert_eq!(PauseView::hit(0.735, y, true), Some((i as u8, 0)));
            }
        }
        assert!(size_of_val(m.verts.as_slice()) as u64 <= crate::HUD_BYTES);
    }

    #[test]
    fn every_destination_has_a_readable_label_and_room_for_the_map() {
        let mut sim = Simulation::default();
        let mut street = crate::street::Street::default();
        let mut mesh = Mesh::default();
        for kind in RoadKind::ALL {
            let (name, _) = area(kind);
            assert!(name.len() <= 6 && name.chars().all(|c| glyph(c) != 0));
            sim.travel(kind, 0.);
            for speed in [0., 85.] {
                sim.car.speed = speed;
                draw(
                    &mut mesh,
                    1280.,
                    720.,
                    &sim,
                    Input::default(),
                    &Stats::default(),
                    true,
                );
                agent_banner(&mut mesh, 1280., 720.);
                street.draw(&mut mesh, &sim);
                assert!(
                    size_of_val(mesh.verts.as_slice()) as u64 + 128 * 1024 <= crate::HUD_BYTES,
                    "{kind:?}"
                );
            }
        }
    }

    #[test]
    fn navigator_clips_to_the_map_and_preserves_bridge_draw_order() {
        let mut sim = Simulation::default();
        let mut mesh = Mesh::default();
        let rgb = |n: u32| [16, 8, 0].map(|shift| ((n >> shift) & 255u32) as f32 / 255.);
        for x in District::BRIDGES {
            sim.car.x = x;
            sim.car.z = (District::BAY_NORTH + District::BAY_SOUTH) * 0.5;
            sim.car.yaw = 0.7;
            mesh.verts.clear();
            navigator(&mut mesh, &sim, 148., 1.);
            let colors = mesh.verts.iter().map(|v| v.color);
            let water = colors.clone().rposition(|c| c == rgb(WATER)).unwrap();
            let deck = colors
                .clone()
                .position(|c| c == rgb(area(RoadKind::Harbor).1))
                .unwrap();
            assert!(water < deck);
            for v in &mesh.verts {
                assert!((27.99..=264.01).contains(&v.p[0]));
                assert!((3.99..=144.01).contains(&v.p[1]));
            }
        }
        sim.car.x = District::FLYOVER_X;
        sim.car.z = District::CROSSING_Z;
        mesh.verts.clear();
        navigator(&mut mesh, &sim, 148., 1.);
        let colors = mesh.verts.iter().map(|v| v.color);
        let street = colors
            .clone()
            .rposition(|c| c == rgb(area(RoadKind::Harbor).1))
            .unwrap();
        let flyover = colors.clone().position(|c| c == rgb(OVERPASS)).unwrap();
        assert!(street < flyover);

        sim.travel(RoadKind::Arcade, 0.);
        mesh.verts.clear();
        navigator(&mut mesh, &sim, 148., 1.);
        assert!(mesh.verts.iter().any(|v| v.color == rgb(LANDMARK)));

        sim.travel(RoadKind::Beach, 0.);
        sim.car.z = District::BEACH_NORTH + 70.;
        mesh.verts.clear();
        navigator(&mut mesh, &sim, 148., 1.);
        for tint in [WATER, SAND, area(RoadKind::Beach).1] {
            assert!(mesh.verts.iter().any(|v| v.color == rgb(tint)));
        }
    }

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
