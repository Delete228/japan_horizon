// SPDX-License-Identifier: GPL-3.0-only
use super::*;
use simulation::akiba::plan;

fn strip(kind: &'static str, width: f32, points: &[[f32; 2]]) -> Street {
    Street {
        id: "fixture",
        kind,
        width,
        points: points.to_vec(),
    }
}

// A synthetic northbound width change beyond the old limit, with one
// cross street. The broken rail has an open service gap before the corner.
fn fixture() -> Plan {
    Plan {
        roads: vec![
            strip("arterial", 14., &[[0., 260.], [0., 300.]]),
            strip("arterial", 18., &[[0., 300.], [0., 400.], [0., 460.]]),
            strip("local", 6.5, &[[-50., 400.], [0., 400.], [50., 400.]]),
        ],
        junctions: vec![[0., 300., 9.], [0., 400., 9.]],
        buildings: vec![],
        rail: vec![],
        upper: vec![],
        loading_bay: [[0.; 2]; 4],
        north_bank: vec![[-50., -10.], [50., -10.]],
        bollards: vec![],
        piers: vec![],
        barriers: vec![
            [-50., -72., -50., 460.],
            [-50., 460., 50., 460.],
            [10.65, 322., 10.65, 350.],
            [10.65, 361., 10.65, 420.],
        ],
        drive: vec![],
    }
}

// Intersect rendered stripes with a line at a fixed station. Check actual
// gaps between inner stripe edges, including the two outer lanes.
fn stripes(m: &Mesh, axis: Section, at: f32) -> Vec<[f32; 2]> {
    let mut result = Vec::new();
    for face in m.verts.as_chunks::<6>().0 {
        if face[0].p[1] != 0.015 {
            continue;
        }
        let mut span = [f32::INFINITY, f32::NEG_INFINITY];
        for i in 0..4 {
            let point = |i: usize| {
                let [x, _, z] = face[[0, 1, 2, 5][i]].p;
                axis.local([x, -z])
            };
            let [a, b] = point(i);
            let [u, v] = point((i + 1) % 4);
            if a.min(u) <= at && at < a.max(u) {
                let t = b + (v - b) * (at - a) / (u - a);
                span = [span[0].min(t), span[1].max(t)];
            }
        }
        if span[1] > span[0] {
            result.push(span);
        }
    }
    result.sort_by(|a, b| a[0].total_cmp(&b[0]));
    result
}

#[test]
fn measured_clear_widths_are_equal_on_both_sides() {
    for (kind, width, lanes, clear) in [
        ("arterial", 14., 4, 3.25),
        ("arterial", 18., 4, 4.25),
        ("local", 6.5, 2, 2.90),
        ("local", 7., 2, 3.15),
        ("local", 8., 2, 3.65),
        ("service", 5., 0, 0.),
        ("access", 5., 0, 0.),
    ] {
        for ends in [[[15., 15.], [15., 50.]], [[15., 15.], [50., 15.]]] {
            let r = strip(kind, width, &ends);
            let section = Section::new(&r);
            let mut mesh = Mesh::default();
            section.detail(&mut mesh, &r, &fixture());
            let paint = stripes(&mesh, section, 16.);
            if lanes == 0 {
                assert!(paint.is_empty());
                continue;
            }
            assert_eq!(paint.len(), lanes + 1);
            for pair in paint.windows(2) {
                assert!((pair[1][0] - pair[0][1] - clear).abs() < 0.001);
                assert!((pair[0][1] - pair[0][0] - 0.15).abs() < 0.001);
            }
        }
    }
}

#[test]
fn new_blocks_keep_ground_and_taper_but_clear_the_junction() {
    let p = fixture();
    let r = &p.roads[1];
    let section = Section::new(r);
    let mut mesh = Mesh::default();
    section.detail(&mut mesh, r, &p);
    let outer = |s| stripes(&mesh, section, s).last().unwrap()[1];
    assert!((outer(300.) - 6.875).abs() < 0.001);
    assert!((outer(312.) - 7.875).abs() < 0.001);
    assert!((outer(324.) - 8.875).abs() < 0.001);
    assert!(mesh.verts.iter().all(|v| (-v.p[2] - 400.).abs() >= 9.5));
    // The two opposing stop bars are offset for left-hand traffic.
    for side in [-1., 1.] {
        let n = 400. + side * 13.5;
        assert!(mesh.verts.iter().any(|v| v.p[1] == 0.02
            && (v.p[0] - side * 8.8).abs() < 0.001
            && (-v.p[2] - n).abs() < 0.21));
    }
    let mut footway = Mesh::default();
    section.walks(&mut footway, r, &p);
    let outer_walk = |s| {
        footway
            .verts
            .iter()
            .filter(|v| -v.p[2] == s)
            .map(|v| v.p[0])
            .fold(0_f32, f32::max)
    };
    assert_eq!(outer_walk(336.), 12.5);
    assert_eq!(outer_walk(390.), 14.);
    assert!((12.5..14.).contains(&outer_walk(384.)));
    let mut boards = Mesh::default();
    closures(&mut boards, &p);
    assert!(!boards.verts.is_empty());
    // Only the far north and west ends of the fixture are closed.
    assert!(
        boards
            .verts
            .iter()
            .all(|v| -v.p[2] > 459.85 || v.p[0] < -49.85)
    );

    let mut ground_mesh = Mesh::default();
    banks(&mut ground_mesh, &p, extent(&p));
    assert!(
        ground_mesh
            .verts
            .iter()
            .any(|v| v.p == [50., -0.055, -460.])
    );
}

#[test]
fn greenery_and_rails_respect_the_gap_and_the_sight_triangle() {
    let mut p = fixture();
    p.barriers[3][3] = 382.;
    let mut mesh = Mesh::default();
    planting::build(&mut mesh, &p);
    assert!(mesh.verts.iter().any(|v| v.material == jh_art::BARK));
    assert!(mesh.verts.iter().any(|v| v.material == jh_art::FOLIAGE));
    for &line in &p.barriers[2..] {
        fence(&mut mesh, line, extent(&p), &p);
    }
    for v in &mesh.verts {
        let [x, _, z] = v.p;
        assert!(x >= 9. && (-z <= 350. || -z >= 361.) && -z <= 382.);
    }
    // Reserve each trunk location for a future pier. Trees must yield.
    p.piers = mesh
        .verts
        .iter()
        .filter(|v| v.material == jh_art::BARK)
        .map(|v| [v.p[0], -v.p[2]])
        .collect();
    let mut blocked = Mesh::default();
    planting::build(&mut blocked, &p);
    assert!(blocked.verts.is_empty());
}

#[test]
fn exported_streets_keep_ground_contact_and_signal_supports() {
    let p = plan();
    let mut mesh = Mesh::default();
    signals(&mut mesh, p);
    assert!(!mesh.verts.is_empty());
    for v in &mesh.verts {
        let [x, h, z] = v.p;
        if h < 4. {
            assert!(
                p.bollards
                    .iter()
                    .any(|&[a, b]| (x - a).abs().max((z + b).abs()) <= BOLLARD_HALF)
            );
        }
    }
    if terminal(p).is_none()
        && let Some((e, n)) = store_crossing(p)
    {
        let mut crossing = Mesh::default();
        for r in &p.roads {
            let axis = Section::new(r);
            if axis.along == 1 && axis.center == e && (axis.start..axis.end).contains(&n) {
                axis.detail(&mut crossing, r, p);
                assert!(stripes(&crossing, axis, n).is_empty());
            }
        }
        assert!(
            crossing
                .verts
                .iter()
                .any(|v| v.p[1] == 0.02 && (-v.p[2] - n).abs() <= 1.5)
        );
    }
    let [market_west, market_south] = p
        .buildings
        .iter()
        .find(|b| b.id == "radio_center")
        .unwrap()
        .footprint[0];

    let mut city = Mesh::default();
    build(&mut city, p);
    let trees = city
        .verts
        .iter()
        .filter(|v| v.material == jh_art::BARK)
        .count();
    eprintln!(
        "street vertices {} trunk vertices {}",
        city.verts.len(),
        trees
    );
    assert!(trees > 0);
    for v in &city.verts {
        let [x, h, z] = v.p;
        if v.material == jh_art::ASPHALT {
            assert!((h - ground(-z)).abs() <= 0.006);
        }
        if matches!(v.material, jh_art::BARK | jh_art::FOLIAGE) {
            if h > 1. {
                // No trunk or crown in the view of the corner signs.
                assert!((x - market_west).abs() > 17. || (-z - market_south).abs() > 8.);
            }
            for r in &p.roads {
                assert!(
                    Section::pieces(r).all(|s| !s.near([x, -z], 0.)),
                    "tree in {}",
                    r.id
                );
            }
            assert!(
                p.junctions
                    .iter()
                    .all(|&[a, b, r]| (x - a).hypot(z + b) > r + 7.)
            );
        }
    }
}

#[test]
fn the_crosswalk_and_stop_bar_can_land_in_separate_width_sections() {
    let mut p = fixture();
    p.roads = vec![
        strip("arterial", 14., &[[0., 280.], [0., 300.]]),
        strip("arterial", 15., &[[0., 300.], [0., 306.]]),
        strip("arterial", 16., &[[0., 306.], [0., 312.]]),
        strip("arterial", 17., &[[0., 312.], [0., 320.], [0., 360.]]),
        strip("local", 8., &[[-20., 320.], [0., 320.]]),
    ];
    p.junctions = vec![[0., 320., 10.5]];
    let mut mesh = Mesh::default();
    for r in &p.roads[..4] {
        Section::new(r).detail(&mut mesh, r, &p);
    }
    let axis = Section::new(&p.roads[0]);
    let outer = |s| stripes(&mesh, axis, s).last().unwrap()[1];
    assert!((outer(299.99) - outer(300.)).abs() < 0.002);
    assert!((outer(303.) - 7.125).abs() < 0.001);
    for s in [305., 307.5, 311., 320., 333.] {
        assert!(stripes(&mesh, axis, s).is_empty());
    }
    // One approaching bar and the following zebra. No second crossing at the seam.
    assert!(
        mesh.verts
            .iter()
            .any(|v| v.p[1] == 0.02 && v.p[0] < -7. && (-v.p[2] - 305.).abs() < 0.21)
    );
    assert!(mesh.verts.iter().any(|v| v.p[1] == 0.02 && v.p[2] == -309.));
}

#[test]
fn planting_follows_short_rail_sections_on_either_side_of_the_avenue() {
    let mut p = fixture();
    p.barriers.truncate(2);
    let mut empty = Mesh::default();
    planting::build(&mut empty, &p);
    assert!(empty.verts.is_empty());
    for sign in [-1., 1.] {
        p.barriers.push([sign * 10.25, 330., sign * 10.25, 337.]);
    }
    let mut mesh = Mesh::default();
    planting::build(&mut mesh, &p);
    for sign in [-1., 1.] {
        assert!(
            mesh.verts
                .iter()
                .any(|v| v.material == jh_art::BARK && v.p[0] * sign > 10.25)
        );
    }
    assert!(
        mesh.verts
            .iter()
            .all(|v| (330.0..=337.0).contains(&-v.p[2]) && v.p[0].abs() > 9.)
    );
}

#[test]
fn store_walk_follows_the_footprint_unless_a_junction_or_fence_occupies_it() {
    let mut p = fixture();
    p.roads = vec![strip("local", 8., &[[32., 300.], [32., 460.]])];
    p.buildings.push(simulation::akiba::Building {
        id: "yodobashi",
        base: 0.,
        height: 44.,
        footprint: vec![[40., 360.], [110., 360.], [110., 400.], [40., 400.]],
    });
    assert_eq!(store_crossing(&p), Some((32., 356.)));
    p.buildings[0].footprint = vec![[40., 327.], [80., 327.], [80., 397.], [40., 397.]];
    assert_eq!(store_crossing(&p), Some((32., 323.)));
    p.junctions.push([32., 331., 7.]);
    assert!(store_crossing(&p).is_none());
    p.junctions.pop();
    p.barriers.push([36.5, 320., 36.5, 326.]);
    assert!(store_crossing(&p).is_none());
}

#[test]
fn two_crossings_connect_the_island_and_stop_short_of_the_curbs() {
    let mut p = fixture();
    p.roads = vec![
        strip("service", 5., &[[15., 300.], [15., 360.]]),
        strip("local", 8., &[[37., 300.], [37., 360.]]),
    ];
    p.buildings.push(simulation::akiba::Building {
        id: "terminal_island",
        base: 0.,
        height: 0.32,
        footprint: vec![[21., 309.], [31., 309.], [31., 352.], [21., 352.]],
    });
    let t = terminal(&p).unwrap();
    assert_eq!(t.crossing, 330.5);
    assert!(t.open(&p));
    for r in &p.roads {
        let s = Section::new(r);
        let mut m = Mesh::default();
        s.detail(&mut m, r, &p);
        let mut bars = 0;
        for v in &m.verts {
            if v.p[1] == 0.02 {
                assert!((v.p[0] - s.center).abs() < s.half);
                assert!((-v.p[2] - t.crossing).abs() <= 1.5);
                bars += 1;
            }
        }
        assert!(bars > 0);
        assert!(stripes(&m, s, t.crossing).is_empty());
    }
    p.barriers.push([33., 309., 33., 352.]);
    assert!(!t.open(&p));
}

// Compare against each source segment independently of the mesh frame.
// The same check runs on the old straight return and the angled export.
fn check_edges(r: &Street, p: &Plan) {
    let mut pieces = Section::pieces(r);
    let straight = r.points.iter().all(|point| point[1] == r.points[0][1]);
    let pairs = if straight {
        vec![[r.points[0], *r.points.last().unwrap()]]
    } else {
        r.points.windows(2).map(|pair| [pair[0], pair[1]]).collect()
    };
    for [a, b] in pairs {
        let axis = pieces.next().unwrap();
        let dx = b[0] - a[0];
        let dn = b[1] - a[1];
        let len = dx.hypot(dn);
        let normal = |[x, _, z]: [f32; 3]| ((-z - a[1]) * dx - (x - a[0]) * dn) / len;
        let mut pavement = Mesh::default();
        axis.lay(&mut pavement, p);
        for side in [-1., 1.] {
            for point in [a, b] {
                let edge = [
                    point[0] - side * dn / len * axis.half,
                    point[1] + side * dx / len * axis.half,
                ];
                assert!(
                    pavement
                        .verts
                        .iter()
                        .any(|v| (edge[0] - v.p[0]).hypot(edge[1] + v.p[2]) < 0.001)
                );
            }
        }
        for v in &pavement.verts {
            let [x, h, z] = v.p;
            let dist = normal(v.p).abs();
            assert!(dist <= r.width * 0.5 + 0.001);
            if h > ground(-z) + 0.001 {
                assert!(p.rail.iter().any(|deck| {
                    let [w, s, e, n] = bounds(&deck.footprint);
                    x >= w - 0.001 && x <= e + 0.001 && -z >= s - 0.001 && -z <= n + 0.001
                }));
            }
        }
        let mut paint = Mesh::default();
        axis.detail(&mut paint, r, p);
        for v in paint.verts.iter().filter(|v| v.p[1] == 0.015) {
            let d = normal(v.p).abs();
            assert!(
                (d < 0.001 && a[1] == 0. && b[1] == 0.)
                    || (d - 0.075).abs() < 0.001
                    || ((d - 3.8).abs() - 0.075).abs() < 0.001
            );
            assert!(
                p.junctions
                    .iter()
                    .all(|&[x, y, rad]| (v.p[0] - x).hypot(v.p[2] + y) >= rad + 0.49)
            );
        }
        if a[1] == 0. && b[1] == 0. {
            // On the bridge the center stripe is sliced at grade breaks.
            assert!(
                paint
                    .verts
                    .iter()
                    .any(|v| (normal(v.p) - 3.875).abs() < 0.001)
            );
            continue;
        }
        let count = (1..(len * 2.) as usize)
            .filter(|&i| {
                let paint = stripes(&paint, axis, axis.start + i as f32 * 0.5 + 0.183);
                if paint.len() != 3 {
                    return false;
                }
                for pair in paint.windows(2) {
                    assert!((pair[1][0] - pair[0][1] - 3.65).abs() < 0.001);
                }
                true
            })
            .count();
        assert!(count > 0, "missing lane stripes {a:?} to {b:?}");
        for (posts, w) in [
            (&p.piers, simulation::akiba::PIER_HALF),
            (&p.bollards, BOLLARD_HALF),
        ] {
            for &[x, y] in posts {
                let along = ((x - a[0]) * dx + (y - a[1]) * dn) / len;
                let reach = (dx.abs() + dn.abs()) / len * w;
                if (-reach..=len + reach).contains(&along) {
                    assert!(normal([x, 0., -y]).abs() > r.width * 0.5 + reach);
                }
            }
        }
        eprintln!("E/N {a:?} to {b:?}, {count} painted half-meter samples, clear gap 3.65 m");
    }
    assert!(pieces.next().is_none());
}

#[test]
fn street_edges_paint_and_deck_shadow_follow_each_segment() {
    let p = plan();
    let source = p.roads.iter().find(|r| r.id == "return").unwrap();
    check_edges(source, p);
    let mut other = fixture();
    other.roads = vec![strip("local", 8., &[[-40., 310.], [0., 314.], [48., 318.]])];
    other
        .roads
        .push(strip("service", 5., &[[0., 314.], [0., 355.]]));
    other.junctions = vec![[0., 314., 5.]];
    other.rail.push(simulation::akiba::Building {
        id: "deck",
        base: 7.,
        height: 2.,
        footprint: vec![[15., 290.], [32., 290.], [32., 335.], [15., 335.]],
    });
    check_edges(&other.roads[0], &other);
}
