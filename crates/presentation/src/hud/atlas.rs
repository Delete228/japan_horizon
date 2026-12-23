//! North-up map. The same projection is used by pointer input and the HUD.
use super::*;
use simulation::Atlas;

#[derive(Debug, Clone, Copy, PartialEq)]
pub enum MapHit {
    Toggle,
    Cursor([f32; 2]),
    ZoomIn,
    ZoomOut,
    Route,
    Jump,
    Clear,
}

const BUTTONS: [(&str, MapHit); 6] = [
    ("LB / -", MapHit::ZoomOut),
    ("RB / +", MapHit::ZoomIn),
    ("A / ENTER ROUTE", MapHit::Route),
    ("X TELEPORT", MapHit::Jump),
    ("Y / BKSP CLEAR", MapHit::Clear),
    ("B / ESC BACK", MapHit::Toggle),
];

struct View {
    scale: f32,
    origin: [f32; 2],
}

impl View {
    fn new(atlas: &Atlas, w: f32, h: f32, unit: f32) -> Self {
        let (extent, centre) = atlas.frame();
        let frame = [w - 50. * unit, h - 144. * unit];
        let scale = (frame[0] / extent[0]).min(frame[1] / extent[1]) * atlas.zoom.clamp(1., 32.);
        // At 1x the whole district is visible. Follow the reticle only when
        // zoomed in, stopping the camera as the edge of the world comes in.
        let origin = std::array::from_fn(|i| {
            let travel = (extent[i] - frame[i] / scale).max(0.) * 0.5;
            let pan = (atlas.centre[i] - centre[i]).clamp(-travel, travel);
            [w, h][i] * 0.5 - (centre[i] + pan) * scale
        });
        Self { scale, origin }
    }

    fn point(&self, [x, z]: [f32; 2]) -> [f32; 2] {
        [
            self.origin[0] + x * self.scale,
            self.origin[1] + z * self.scale,
        ]
    }
}

/// Pointer coordinates and dimensions are in physical pixels.
pub fn map_hit(atlas: &Atlas, [w, h]: [f32; 2], [x, y]: [f32; 2]) -> Option<MapHit> {
    if !(0. ..w).contains(&x) || !(0. ..h).contains(&y) {
        return None;
    }
    let s = (w / 1280.).min(h / 720.);
    if !atlas.open {
        return ((292. ..446.).contains(&(x / s)) && (24. ..64.).contains(&(y / s)))
            .then_some(MapHit::Toggle);
    }
    if y >= h - 64. * s {
        return BUTTONS
            .get((x / w * BUTTONS.len() as f32) as usize)
            .map(|b| b.1);
    }
    if y < 64. * s {
        return None;
    }
    let view = View::new(atlas, w, h, s);
    Some(MapHit::Cursor([
        (x - view.origin[0]) / view.scale,
        (y - view.origin[1]) / view.scale,
    ]))
}

const INK: u32 = 0x0b1423;
const ICE: u32 = 0xe7f3fa;
const MINT: u32 = 0x63edc8;
const ORANGE: u32 = 0xff7056;

// Format whole meters in a bounded stack buffer on both displays.
pub(super) fn distance(m: &mut Mesh, meters: f32, x: f32, y: f32, s: f32) {
    let mut n = meters.round().clamp(0., 99999.) as u32;
    let mut digits = *b"00000 M";
    let mut i = 5;
    loop {
        i -= 1;
        digits[i] += (n % 10) as u8;
        n /= 10;
        if n == 0 {
            break;
        }
    }
    label(
        m,
        std::str::from_utf8(&digits[i..]).unwrap(),
        [x * s, y * s, 0.],
        3. * s,
        1.,
        ROUTE,
    );
}

// The overview uses sparse district labels. More precise landmarks appear
// once adjacent city blocks are large enough to distinguish.
const PLACES: &[([f32; 2], f32, &str, RoadKind)] = &[
    ([-6710., -2700.], 1., "SUMMIT 520 M", RoadKind::Summit),
    ([-5670., -3370.], 1., "NORTH FACE", RoadKind::Summit),
    ([-5300., -1100.], 1., "PASS", RoadKind::Pass),
    ([-6430., 2200.], 1., "HAIRPINS", RoadKind::Summit),
    ([-5200., 1260.], 1., "FOOTHILLS", RoadKind::Hill),
    ([-3060., -1950.], 1., "RICE FIELDS", RoadKind::Fields),
    ([-2180., 890.], 1., "PROVING GROUND", RoadKind::Proving),
    ([-1410., -4170.], 1., "BEACH", RoadKind::Beach),
    ([-1320., -2050.], 1., "TOKYO BAY", RoadKind::Harbor),
    ([-1500., -1250.], 1., "ASAKUSA", RoadKind::Temple),
    ([250., -785.], 1., "AKIHABARA", RoadKind::Arcade),
    ([70., 300.], 1., "CIRCUIT", RoadKind::Mile),
    ([-1440., -3090.], 2., "NORTH WHARF", RoadKind::Harbor),
    ([-1110., -120.], 2., "MILE", RoadKind::Mile),
    ([-2350., -318.], 2., "PARKING AREA", RoadKind::Harbor),
    ([-2640., 265.], 4., "GRAVEL", RoadKind::Gravel),
    ([-1930., 265.], 4., "ASPHALT", RoadKind::Proving),
];

// Fine labels extend away from the street they serve. The last field
// points to the side of the marker where there is room for the caption.
const LANDMARKS: &[([f32; 2], f32, &str, f32)] = &[
    ([-610., -840.], 4., "SHIBUYA CROSSING", 1.),
    ([-450., -321.], 4., "TOKYO TOWER", 1.),
    (District::PARKING_AREA, 4., "P", 1.),
];

pub(super) fn draw(m: &mut Mesh, w: f32, h: f32, s: f32, sim: &Simulation) {
    let (w, h) = (w / s, h / s);
    let atlas = &sim.atlas;
    let view = View::new(atlas, w, h, 1.);
    let city = atlas.pilot == Some(Pilot::Akihabara);
    let pass = matches!(
        atlas.pilot,
        Some(Pilot::HarunaA | Pilot::HarunaB | Pilot::HarunaB2 | Pilot::HarunaB2Wide)
    );
    let at = |x: f32, y: f32| [x * s, y * s, 0.];
    let map = |x, z| view.point([x, z]);
    let scale = view.scale;
    let [ox, oy] = view.origin;
    let [cx, cy] = view.point(atlas.centre);
    let [px, py] = map(sim.car.x, sim.car.z);
    m.panel(0., 0., 0., w * s, h * s, 0x17293b);

    // Grid and scale bar always use the same distance. At 1x the mountain
    // and field ranges are visible together with both coasts.
    let level = (atlas.zoom.clamp(1., 32.) as u32).ilog2() as usize;
    let (meters, caption) = match atlas.pilot {
        Some(Pilot::Akihabara) => [
            (50., "50 M"),
            (25., "25 M"),
            (10., "10 M"),
            (5., "5 M"),
            (2., "2 M"),
            (1., "1 M"),
        ],
        Some(Pilot::HarunaA | Pilot::HarunaB | Pilot::HarunaB2 | Pilot::HarunaB2Wide) => [
            (500., "500 M"),
            (250., "250 M"),
            (100., "100 M"),
            (50., "50 M"),
            (25., "25 M"),
            (10., "10 M"),
        ],
        None => [
            (1000., "1 KM"),
            (500., "500 M"),
            (250., "250 M"),
            (100., "100 M"),
            (50., "50 M"),
            (25., "25 M"),
        ],
    }[level];
    let pitch = scale * meters;
    let mut x = ox.rem_euclid(pitch);
    while x < w {
        m.panel(x * s, 0., 0., s, h * s, 0x20354a);
        x += pitch;
    }
    let mut y = oy.rem_euclid(pitch);
    while y < h {
        m.panel(0., y * s, 0., w * s, s, 0x20354a);
        y += pitch;
    }

    geography(
        sim,
        [(w * 0.5 - ox) / scale, (h * 0.5 - oy) / scale],
        scale,
        w.max(h) * 0.5 / scale,
        map,
        |quad, tint| m.quad(quad.map(|[x, y]| at(x, y)), tint),
    );

    let regions = PLACES
        .iter()
        .map(|&(world, zoom, name, kind)| (world, zoom, name, 0., area(kind).1));
    let places = LANDMARKS
        .iter()
        .map(|&(world, zoom, name, side)| (world, zoom, name, side, LANDMARK));
    // Anchor names to the same footprints as the diamonds. Moving a
    // storefront toward the curb must not leave the label in its old lot.
    let buildings = sim.track.district.plots.iter().filter_map(|p| {
        let (zoom, name, side) = match p.id {
            40000 => (2., "PASS SHRINE", -1.),
            40001 => (4., "ASAKUSA TEMPLE", -1.),
            41000 => (8., "AKIBA STATION", 1.),
            41001 => (8., "VOLT RADIO", -1.),
            41002 => (8., "SORA CAMERA", -1.),
            42000 => (4., "BAY 310", 1.),
            _ => return None,
        };
        Some((p.centre, zoom, name, side, LANDMARK))
    });
    let bay = regions
        .chain(places)
        .chain(buildings)
        .filter(|_| atlas.pilot.is_none());
    let sites = if city {
        akiba::plan().buildings.as_slice()
    } else {
        &[]
    };
    let shops = sites.iter().filter_map(|b| {
        let (zoom, name, side) = match b.id {
            "station" => (1., "JR AKIBA", 0.),
            "radio_kaikan" if atlas.zoom < 2. => (1., "KAIKAN", 0.),
            "radio_kaikan" => (2., "RADIO KAIKAN", 0.),
            "yodobashi" => (1., "YODOBASHI", 1.),
            "radio_center" => (2., "RADIO CENTER", 0.),
            "namco" => (2., "NAMCO", 0.),
            _ => return None,
        };
        let [x, n] = b.footprint[0];
        let [u, v] = b
            .footprint
            .iter()
            .fold([x, n], |[a, b], &[e, h]| [a.max(e), b.max(h)]);
        Some(([(x + u) * 0.5, -(n + v) * 0.5], zoom, name, side, LANDMARK))
    });
    let points = &sim.track.points;
    let finish = if matches!(atlas.pilot, Some(Pilot::HarunaB2 | Pilot::HarunaB2Wide)) {
        "750 M"
    } else {
        "753 M"
    };
    let ends = [(points.first(), "1160 M", -1.), (points.last(), finish, 1.)]
        .into_iter()
        .filter_map(|(p, name, side)| {
            let p = p.filter(|_| pass)?;
            Some(([p.x, p.z], 1., name, side, LANDMARK))
        });
    let lookout = (atlas.pilot == Some(Pilot::HarunaB2Wide)).then(|| {
        let p = sim.track.sample(Pilot::TAKANE_M);
        let (s, c) = p.yaw.sin_cos();
        let r = sim.track.edge_width(p, 1.);
        ([p.x + c * r, p.z + s * r], 1., "TAKANE", 1., LANDMARK)
    });
    for (world, min_zoom, name, side, tint) in bay.chain(shops).chain(ends).chain(lookout) {
        if atlas.zoom < min_zoom || (name == "AKIHABARA" && atlas.zoom > 2.) {
            continue;
        }
        let [u, y] = view.point(world);
        let half = 4.4 * name.len() as f32;
        let x = u + side * (half + 27.);
        let obscured = |a: f32, b: f32| (a - x).abs() < half + 24. && (b - y).abs() < 28.;
        if x < half + 6.
            || x > w - half - 6.
            || y < 78.
            || y > h - 78.
            || obscured(cx, cy)
            || obscured(px, py)
            || atlas.route.iter().any(|&[tx, _, tz]| {
                let [u, v] = map(tx, tz);
                (u - x).abs() < half + 7. && (v - y).abs() < 12.
            })
            || atlas.target.is_some_and(|p| {
                let [u, v] = view.point(p);
                obscured(u, v)
            })
        {
            continue;
        }
        if side != 0. {
            m.panel(u * s, (y - 0.7) * s, 0., side * 24. * s, 1.4 * s, LANDMARK);
            m.quad(
                [at(u - 4., y), at(u, y - 4.), at(u + 4., y), at(u, y + 4.)],
                LANDMARK,
            );
        }
        m.panel(
            (x - half - 5.) * s,
            (y - 9.) * s,
            0.,
            (half * 2. + 10.) * s,
            18. * s,
            INK,
        );
        label(m, name, at(x - half + 1., y - 5.5), 2.2 * s, 1., tint);
    }

    let ([width, _], [centre, _]) = atlas.frame();
    if level == 0 && !pass && map(centre - width * 0.5, 0.)[0] > 245. {
        let y = h * 0.5 - 94.;
        m.panel(30. * s, y * s, 0., 186. * s, 188. * s, INK);
        label(m, "MAP KEY", at(48., y + 20.), 3. * s, 1., MINT);
        let key = if city {
            let line = if atlas.target.is_none() {
                ("719 M DRIVE", SUGGESTED)
            } else {
                ("ROUTE", ROUTE)
            };
            [
                ("YOUR CAR", ORANGE),
                line,
                ("KANDA RIVER", WATER),
                ("STREET", CITY_STREET),
                ("LANDMARK", LANDMARK),
            ]
        } else {
            [
                ("YOUR CAR", ORANGE),
                ("ROUTE", ROUTE),
                ("BEACH", area(RoadKind::Beach).1),
                ("DIRT TRAIL", area(RoadKind::Trail).1),
                ("LANDMARK", LANDMARK),
            ]
        };
        for (i, (caption, tint)) in key.into_iter().enumerate() {
            let row = y + 55. + i as f32 * 26.;
            if i == 0 {
                m.tri(
                    at(57., row - 8.),
                    at(50., row + 6.),
                    at(64., row + 6.),
                    tint,
                );
            } else if i == 4 {
                m.quad(
                    [
                        at(51., row),
                        at(57., row - 6.),
                        at(63., row),
                        at(57., row + 6.),
                    ],
                    tint,
                );
            } else {
                m.panel(48. * s, (row - 2.) * s, 0., 18. * s, 4. * s, tint);
            }
            label(m, caption, at(78., row - 6.), 2.4 * s, 1., ICE);
        }
    }
    let (sin, cos) = sim.car.yaw.sin_cos();
    for (r, tint) in [(14., INK), (11., ORANGE)] {
        let tip = |dx: f32, dy: f32| {
            at(
                px + r * (dx * cos - dy * sin),
                py + r * (dx * sin + dy * cos),
            )
        };
        m.tri(tip(0., -1.), tip(-0.77, 0.8), tip(0.77, 0.8), tint);
    }
    // Leave the point itself clear, even when selecting the player's car.
    for (r, tint) in [(2.5, INK), (1.3, ICE)] {
        for d in [-1., 1.] {
            m.panel(
                (cx + d * 11.) * s,
                (cy - r) * s,
                0.,
                d * 11. * s,
                2. * r * s,
                tint,
            );
            m.panel(
                (cx - r) * s,
                (cy + d * 11.) * s,
                0.,
                2. * r * s,
                d * 11. * s,
                tint,
            );
        }
    }

    m.panel(0., 0., 0., w * s, 64. * s, INK);
    m.panel(0., (h - 64.) * s, 0., w * s, 64. * s, INK);
    m.panel(24. * s, 15. * s, 0., 7. * s, 34. * s, ORANGE);
    let title = match atlas.pilot {
        Some(Pilot::Akihabara) => "AKIHABARA",
        Some(Pilot::HarunaA) => "HARUNA A",
        Some(Pilot::HarunaB) => "HARUNA B",
        Some(Pilot::HarunaB2) => "HARUNA B2",
        Some(Pilot::HarunaB2Wide) => "HARUNA B2 WIDE",
        None => "TOKYO BAY",
    };
    label(m, title, at(46., 21.), 4.5 * s, 1., ICE);
    let caption_x = 230_f32.max(46. + title.len() as f32 * 18. + 22.);
    label(m, "WORLD MAP", at(caption_x, 25.), 3. * s, 1., MINT);
    let mag = ["1X", "2X", "4X", "8X", "16X", "32X"][level];
    label(m, mag, at(w * 0.5 - 168., 25.), 3. * s, 1., ICE);
    label(m, caption, at(w * 0.5 - 104., 25.), 3. * s, 1., ICE);
    let left = w * 0.5 - 24.;
    m.panel(left * s, 31. * s, 0., pitch * s, 3. * s, MINT);
    for x in [left, left + pitch] {
        m.panel((x - 1.) * s, 25. * s, 0., 3. * s, 14. * s, MINT);
    }
    if atlas.target.is_some() {
        label(m, "ROUTE", at(w - 304., 25.), 3. * s, 1., ICE);
        distance(m, atlas.distance, w - 218., 25., s);
    } else {
        label(m, "STICK / ARROWS MOVE", at(w - 304., 25.), 3. * s, 1., ICE);
    }
    m.tri(at(w - 55., 14.), at(w - 62., 43.), at(w - 48., 43.), ORANGE);
    label(m, "N", at(w - 36., 25.), 3. * s, 1., ICE);
    let slot = w / BUTTONS.len() as f32;
    for (i, (title, action)) in BUTTONS.iter().enumerate() {
        let x = i as f32 * slot;
        let (fg, bg) = match action {
            MapHit::Route => (INK, MINT),
            MapHit::Jump => (LANDMARK, 0x25354b),
            _ => (ICE, 0x18283e),
        };
        m.panel(
            (x + 3.) * s,
            (h - 56.) * s,
            0.,
            (slot - 6.) * s,
            48. * s,
            bg,
        );
        let width = (title.len() * 4 - 1) as f32 * 2.8;
        label(
            m,
            title,
            at(x + 0.5 * (slot - width), h - 39.),
            2.8 * s,
            1.,
            fg,
        );
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn map_pointer_tracks_every_zoom_and_each_touch_button() {
        let mut atlas = Atlas::default();
        let size = [1280., 720.];
        assert_eq!(map_hit(&atlas, size, [320., 39.]), Some(MapHit::Toggle));
        assert_eq!(map_hit(&atlas, size, [100., 39.]), None);
        atlas.open = true;
        for (i, (caption, button)) in BUTTONS.iter().enumerate() {
            assert!(caption.chars().all(|c| c == ' ' || glyph(c) != 0));
            let x = (i as f32 + 0.5) * 1280. / BUTTONS.len() as f32;
            assert_eq!(map_hit(&atlas, size, [x, 688.]), Some(*button));
        }
        for [w, h] in [[1280., 720.], [1024., 768.], [1900., 900.]] {
            for centre in [[-7520., -2300.], [-610., -515.], [179., 80.]] {
                atlas.centre = centre;
                for zoom in [1., 2., 4., 8., 16., 32.] {
                    atlas.zoom = zoom;
                    let view = View::new(&atlas, w, h, (w / 1280.).min(h / 720.));
                    let Some(MapHit::Cursor(hit)) = map_hit(&atlas, [w, h], view.point(centre))
                    else {
                        panic!("cursor outside map at {centre:?} and {zoom}x");
                    };
                    assert!((hit[0] - centre[0]).hypot(hit[1] - centre[1]) < 0.01);
                }
            }
        }
    }

    #[test]
    fn pilots_share_the_pointer_frame_and_keep_their_own_geography() {
        let mut m = Mesh::default();
        let color = |n: u32| [16, 8, 0].map(|shift| ((n >> shift) & 255) as f32 / 255.);
        let has = |m: &Mesh, tint| m.verts.iter().any(|v| v.color == color(tint));
        for pilot in Pilot::ALL {
            let city = pilot == Pilot::Akihabara;
            let mut sim = Simulation::with_pilot(pilot);
            sim.atlas.open = true;
            assert_eq!(sim.atlas.pilot, Some(pilot));
            let end = sim.track.sample(sim.track.length);
            let goal = if city { [68., -108.] } else { [end.x, end.z] };
            for target in [None, Some(goal)] {
                sim.navigate(target);
                assert_eq!(sim.atlas.target.is_some(), target.is_some());
                for zoom in [1., 2., 4., 8., 16., 32.] {
                    sim.atlas.zoom = zoom;
                    sim.atlas.centre = goal;
                    for [w, h] in [[1280., 720.], [1024., 768.]] {
                        let s = (w / 1280.0_f32).min(h / 720.);
                        let view = View::new(&sim.atlas, w, h, s);
                        let Some(MapHit::Cursor([x, z])) =
                            map_hit(&sim.atlas, [w, h], view.point(goal))
                        else {
                            panic!("pilot cursor outside the map");
                        };
                        assert!((x - goal[0]).hypot(z - goal[1]) < 0.01);
                        m.verts.clear();
                        draw(&mut m, w, h, s, &sim);
                        agent_banner(&mut m, w, h);
                        assert!(size_of_val(m.verts.as_slice()) as u64 <= crate::HUD_BYTES);
                        assert!(m.verts.iter().all(|v| v.p.iter().all(|n| n.is_finite())));
                        assert!(!has(&m, SAND));
                        assert_eq!(has(&m, WATER), city);
                        assert_eq!(has(&m, SHOP), city);
                        assert_eq!(has(&m, SUGGESTED), city && target.is_none());
                        assert_eq!(has(&m, ROUTE), target.is_some());
                    }
                }
            }
        }
    }

    #[test]
    fn rotating_pilot_instruments_stay_inside_their_panel() {
        let mut m = Mesh::default();
        for pilot in Pilot::ALL {
            let mut sim = Simulation::with_pilot(pilot);
            for p in sim.track.points.iter().step_by(13) {
                (sim.car.x, sim.car.z, sim.car.yaw) = (p.x, p.z, p.yaw);
                m.verts.clear();
                navigator(&mut m, &sim, 696., 1.);
                assert!(m.verts.len() < 40_000);
                assert!(m.verts.iter().all(|v| {
                    (27.99..=264.01).contains(&v.p[0]) && (551.99..=692.01).contains(&v.p[1])
                }));
            }
        }
    }

    #[test]
    fn pass_roads_share_edges_without_a_finish_to_start_shortcut() {
        for kind in [
            Pilot::HarunaA,
            Pilot::HarunaB,
            Pilot::HarunaB2,
            Pilot::HarunaB2Wide,
        ] {
            let sim = Simulation::with_pilot(kind);
            let mut edges = Vec::new();
            geography(
                &sim,
                [2000., -1050.],
                1.,
                5000.,
                |x, z| [x, z],
                |quad, _| edges.push(quad),
            );
            assert_eq!(edges.len() + 1, sim.track.points.len());
            for pair in edges.windows(2) {
                assert_eq!(pair[0][2], pair[1][1]);
                assert_eq!(pair[0][3], pair[1][0]);
            }
            for (quad, &p) in edges.iter().zip(&sim.track.points) {
                let (s, c) = p.yaw.sin_cos();
                for (side, [x, z]) in [(-1., quad[0]), (1., quad[1])] {
                    let offset = side * sim.track.edge_width(p, side);
                    assert!((x - p.x - c * offset).hypot(z - p.z - s * offset) < 0.001);
                }
            }
        }
    }

    #[test]
    fn long_route_fits_at_all_zooms_and_the_instrument_panel_stays_small() {
        let mut sim = Simulation::default();
        sim.travel(RoadKind::Arcade, 0.);
        sim.navigate(Some([-7473., -2300.]));
        assert!(sim.atlas.distance > 6800.);
        let mut m = Mesh::default();
        let route = [16, 8, 0].map(|shift| ((ROUTE >> shift) & 255u32) as f32 / 255.);
        for speed in [0., 90.] {
            sim.car.speed = speed;
            super::super::draw(
                &mut m,
                1280.,
                720.,
                &sim,
                Input::default(),
                &Stats::default(),
                true,
            );
            agent_banner(&mut m, 1280., 720.);
            assert!(m.verts.len() < 40_000);
            assert!(m.verts.iter().any(|v| v.color == route));
        }
        sim.atlas.open = true;
        for centre in [[-610., -515.], [-7473., -2300.], [-3100., -1080.]] {
            sim.atlas.centre = centre;
            for zoom in [1., 2., 4., 8., 16., 32.] {
                sim.atlas.zoom = zoom;
                super::super::draw(
                    &mut m,
                    1280.,
                    720.,
                    &sim,
                    Input::default(),
                    &Stats::default(),
                    false,
                );
                agent_banner(&mut m, 1280., 720.);
                assert!(size_of_val(m.verts.as_slice()) as u64 <= crate::HUD_BYTES);
            }
        }
    }
}
