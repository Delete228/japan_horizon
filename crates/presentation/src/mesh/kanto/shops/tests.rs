// SPDX-License-Identifier: GPL-3.0-only
use super::*;
use glam::Vec2;
use simulation::akiba;

fn building(id: &str) -> &'static Building {
    akiba::plan().buildings.iter().find(|b| b.id == id).unwrap()
}

fn render(b: &Building) -> Mesh {
    let mut m = Mesh {
        layer: 1,
        ..Mesh::default()
    };
    build(&mut m, b);
    m
}

#[test]
fn shutters_and_recessed_displays_fit_different_frontages() {
    for width in [3.33, 4.5, 5.1, 7.2, 10.8, 13.2, 24., 43.] {
        let f = Front {
            centre: Vec3::ZERO,
            right: Vec3::X,
            half: width * 0.5,
        };
        for id in [
            "shop_14", "shop_79", "shop_87", "shop_91", "shop_92", "shop_94", "shop_154",
        ] {
            let mut m = Mesh::default();
            f.store(&mut m, &Shop::new(building(id)), id == "shop_154", true);

            for v in &m.verts {
                let [x, _, z] = v.p;
                assert!(
                    x.abs() <= f.half + 0.001 && (-0.89..=0.55).contains(&z),
                    "{id} {width} {:?}",
                    v.p
                );
            }
            // Even on a single-door site the actual back panel crosses
            // eye height, with both jambs leading in from the footprint.
            assert!(
                m.verts
                    .as_chunks::<3>()
                    .0
                    .iter()
                    .any(|tri| tri.iter().all(|v| v.p[2] < -0.25)
                        && tri.iter().any(|v| v.p[1] < 1.)
                        && tri.iter().any(|v| v.p[1] > 1.9)),
                "{id} {width}"
            );
            // No full-height wall across a doorway or a display.
            for tri in m.verts.as_chunks::<3>().0 {
                if tri.iter().all(|v| v.p[2].abs() < 0.001)
                    && tri.iter().any(|v| v.p[1] > 1.)
                    && tri.iter().any(|v| v.p[1] < 1.)
                {
                    let extent = tri.iter().map(|v| v.p[0]).fold(f32::NEG_INFINITY, f32::max)
                        - tri.iter().map(|v| v.p[0]).fold(f32::INFINITY, f32::min);
                    assert!(extent < 0.91, "{id} {width}");
                }
            }
        }
    }
}

#[test]
fn adjacent_rooflines_clip_only_their_own_run() {
    let plan = akiba::plan();
    let tall = building("shop_153");
    let low = building("shop_154");
    // Both walls now face a one-meter gap. Keep the skin below the roofline.
    for (b, edge, other) in [(low, 3, tall), (tall, 1, low)] {
        let mut covered = 0.;
        Front::edge(b, edge).exposed(b, &plan.roads, &plan.buildings, |patch, bottom, role| {
            assert_eq!(bottom, FOOT);
            assert!(matches!(role, Exposure::Gap(y) if y == other.height));
            covered += patch.half * 2.;
        });
        assert_eq!(covered, 42.);
    }
    // Touching buildings still share a wall up to the lower roof.
    let row = [
        lot("shop_153", 0., 0., 11., 28.),
        lot("shop_154", 25., 0., 11., 6.2),
    ];
    let [tall, low] = &row;
    Front::edge(low, 3).exposed(low, &[], &row, |_, _, _| panic!("hidden shared wall"));
    let mut covered = 0.;
    Front::edge(tall, 1).exposed(tall, &[], &row, |patch, bottom, _| {
        assert!((bottom - low.height).abs() < 0.001);
        covered += patch.half * 2.;
    });
    assert_eq!(covered, 11.);
    let b = building("shop_14");
    let mut upper = 0.;
    Front::edge(b, 2).exposed(b, &plan.roads, &plan.buildings, |patch, bottom, role| {
        assert_eq!(bottom, FOOT);
        if matches!(role, Exposure::Gap(y) if y==24.) {
            upper += patch.half * 2.;
        }
    });
    assert_eq!(upper, 8.);
}

#[test]
fn open_corner_faces_shops_and_the_pedestrian_return_stays_blind() {
    let b = building("shop_94");
    let [east, north] = b.footprint[2];
    let m = render(b);
    let material = |v: &crate::Vertex| v.material & !crate::CLAMP;
    assert!(
        m.verts
            .iter()
            .any(|v| material(v) == jh_art::SHOP_01 && (0.7..0.9).contains(&(north + v.p[2])))
    );
    assert!(m.verts.iter().any(|v| material(v) == jh_art::DOOR_01
        && v.p[1] > 4.
        && (0.9..0.95).contains(&(east - v.p[0]))));
    let b = building("shop_118");
    let rear = render(b);
    // The angled river street still gets a shop door on the opposite face.
    assert!(
        rear.verts.iter().any(|v| material(v) == jh_art::DOOR_01
            && (0.8..0.9).contains(&(-v.p[2] - b.footprint[0][1])))
    );
    let mut blind = rear
        .verts
        .iter()
        .filter(|v| v.p[2] < -b.footprint[2][1] - 0.01);
    assert!(blind.clone().any(|v| material(v) == jh_art::METAL));
    assert!(blind.all(|v| matches!(material(v), 0 | jh_art::METAL)));
}

#[test]
fn both_bridge_posters_survive_the_quay_split() {
    for (id, art) in [("shop_14", jh_art::AD_P01), ("shop_79", jh_art::AD_P02)] {
        let b = building(id);
        assert!(
            render(b)
                .verts
                .iter()
                .any(|v| v.material & !crate::CLAMP == art && -v.p[2] < b.footprint[0][1]),
            "{id}"
        );
    }
}

#[test]
fn elevations_fit_their_height_and_leave_roads_junctions_and_piers_free() {
    let plan = akiba::plan();
    let mut core = 0;
    let mut extra = 0;
    let mut count = 0;
    let mut landmarks = 0;
    for b in &plan.buildings {
        let mut m = Mesh {
            layer: 1,
            ..Mesh::default()
        };
        if b.id.starts_with("shop_") {
            build(&mut m, b);
            let bytes = std::mem::size_of_val(m.verts.as_slice());
            if Shop::new(b).id < 180 {
                core += bytes;
            } else {
                extra += bytes;
                count += 1;
            }
        } else if matches!(b.id, "namco" | "sofmap" | "radio_kaikan") {
            super::super::landmarks::build(&mut m, b);
            landmarks += std::mem::size_of_val(m.verts.as_slice());
        } else {
            continue;
        }
        assert!(!m.verts.is_empty());
        let mut min = Vec2::splat(f32::INFINITY);
        let mut max = -min;
        for tri in m.verts.as_chunks::<3>().0 {
            let [a, c, d] = tri.map(|v| Vec3::from(v.p));
            assert!(
                (c - a).cross(d - a).length() > 0.00001,
                "degenerate {:?} {a:?} {c:?} {d:?}",
                b.id
            );
            for v in [a, c, d] {
                assert!(
                    v.y <= b.base + b.height + 0.001 && v.y >= b.base + FOOT - 0.001,
                    "{} {v:?}",
                    b.id
                );
                let p = Vec2::new(v.x, -v.z);
                min = min.min(p);
                max = max.max(p);
            }
        }
        // Project the whole building box onto the street normal as well
        // as the map axes. This also covers triangle interiors at a bend.
        let center = (min + max) * 0.5;
        let extent = (max - min) * 0.5;
        for road in &plan.roads {
            for pair in road.points.windows(2) {
                let (p, q) = (Vec2::from(pair[0]), Vec2::from(pair[1]));
                let gap = (p.min(q) - max).max(min - p.max(q));
                let normal = (q - p).normalize().perp();
                let across = (center - p).dot(normal).abs() - extent.dot(normal.abs());
                assert!(
                    gap.max_element().max(across) > road.width * 0.5,
                    "{} at {}",
                    b.id,
                    road.id
                );
            }
        }
        // Check the short curb rails on the extended avenue separately.
        // The long perimeter barriers can coincide with rear lot lines.
        for &[x, y, u, v] in &plan.barriers {
            if x == u && x.abs() <= 12. && y.min(v) >= 192. && y.min(v) < max.y && y.max(v) > min.y
            {
                assert!(min.x > x || max.x < x, "{} at rail {x} {y}", b.id);
            }
        }
        for &[x, y, r] in &plan.junctions {
            let p = Vec2::new(x, y);
            assert!(
                p.distance(p.clamp(min, max)) > r,
                "{} at junction {p:?}",
                b.id
            );
        }
        for &pos in &plan.piers {
            let p = Vec2::from(pos);
            assert!(
                (p - p.clamp(min, max)).abs().max_element() > akiba::PIER_HALF,
                "{} at pier {p:?}",
                b.id
            );
        }
    }
    eprintln!(
        "Vertex bytes, original shops {core}, added sites {extra} ({count} shops), plaza {landmarks}"
    );
    // A pilot regression guard for the static vertex stream. Measure GPU
    // cost separately on the handheld with the same car and approach.
    assert!(core <= 3_600_000);
    assert!(landmarks <= 800_000);
    // Allow 300 triangles per added building on average, plus a shared
    // allowance for the card stalls and the tower at the crossing.
    assert!(extra <= 36_000 * count + 140_000);
}

#[test]
fn first_crossing_pairs_the_diner_flats_with_a_karaoke_lobby() {
    let west = Shop::new(building("shop_30"));
    let east = building("shop_87");
    assert!(west.style == Style::Flats && Shop::new(east).style == Style::Brick);
    assert!(render(east).verts.iter().any(|v|
        v.material & !crate::CLAMP == jh_art::AD_H04 && -v.p[2]<east.footprint[0][1]
    ));
}

fn lot(id: &'static str, x: f32, n: f32, span: f32, h: f32) -> Building {
    Building {
        id,
        base: 0.,
        height: h,
        footprint: vec![[x, n], [x + 25., n], [x + 25., n + span], [x, n + span]],
    }
}

fn avenue(width: f32, from: f32, to: f32) -> Street {
    Street {
        id: "chuo_extension",
        kind: "arterial",
        width,
        points: vec![[0., from], [0., to]],
    }
}

#[test]
fn a_blade_obeys_the_widest_section_even_when_only_one_end_faces_it() {
    let b = lot("shop_chuo_0", 10.6, 227., 24., 16.);
    let mut roads = [avenue(14., 192., 240.), avenue(18., 240., 600.)];
    let mut m = Mesh::default();
    build_site(&mut m, &b, &roads, &[]);
    assert!(m.verts.iter().any(|v| v.p[0] < 10.));
    assert!(m.verts.iter().all(|v| v.p[0] > 9.));
    roads.reverse();
    let mut other = Mesh::default();
    build_site(&mut other, &b, &roads, &[]);
    assert_eq!(
        bytemuck::cast_slice::<_, u8>(&m.verts),
        bytemuck::cast_slice::<_, u8>(&other.verts)
    );
}

#[test]
fn named_frontages_on_both_banks_keep_their_recesses_and_fit_the_lot() {
    let roads = [avenue(18., 192., 600.)];
    let mut triangles = 0;
    let mut sites = 0;
    for (index, id) in [
        "shop_chuo_east_a",
        "shop_chuo_208",
        "shop_chuo_west_studio",
        "shop_18446744073709551615",
    ]
    .into_iter()
    .enumerate()
    {
        for n in [248., 340., 450., 565.] {
            for (span, h) in [
                (3.33, 9.),
                (4.8, 11.),
                (6.2, 15.),
                (10., 18.),
                (14.25, 27.),
                (21., 30.),
                (35., 82.),
            ] {
                let x = if index % 2 == 0 { 13. } else { -38. };
                let b = lot(id, x, n, span, h);
                assert!(Shop::new(&b).id > 179);
                let mut m = Mesh::default();
                build_site(&mut m, &b, &roads, &[]);
                triangles += m.verts.len() / 3;
                sites += 1;
                let f = Front::edge(&b, if x > 0. { 3 } else { 1 });
                assert!(
                    m.verts.iter().any(|v| {
                        let d = v.p[0].abs() - 13.;
                        (0.28..0.91).contains(&d)
                            && (1.9..2.88).contains(&v.p[1])
                            && v.material & !crate::CLAMP != 0
                    }),
                    "{id} {span} {h}"
                );
                for tri in m.verts.as_chunks::<3>().0 {
                    let [a, c, d] = tri.map(|v| Vec3::from(v.p));
                    assert!(
                        (c - a).cross(d - a).length() > 0.00001,
                        "{id} {span} {h} {a:?}"
                    );
                    for p in [a, c, d] {
                        assert!(p.y <= h + 0.001 && p.y >= FOOT - 0.001 && p.x.abs() > 9.);
                        if p.x.abs() < 13. {
                            assert!((p - f.centre).dot(f.right).abs() <= f.half + 0.001);
                            if p.y < 4. {
                                assert!(p.x.abs() >= 12.45);
                            }
                        }
                    }
                }
            }
        }
    }
    eprintln!("{sites} synthetic lots, {triangles} triangles");
}

#[test]
fn the_three_shopping_blocks_keep_different_elevations_without_lettering() {
    let mut signatures = Vec::new();
    for n in [250., 345., 461.] {
        let b = lot("shop_chuo_parts", 13., n, 23., 34.);
        let mut m = Mesh::default();
        build_site(&mut m, &b, &[avenue(18., 192., 600.)], &[]);
        let shape: Vec<_> = m
            .verts
            .iter()
            .filter(|v| v.p[0] < 13. && v.p[1] > 4.1)
            .map(|v| [v.p[0], v.p[1]])
            .collect();
        assert!(!shape.is_empty() && !signatures.contains(&shape));
        signatures.push(shape);
    }
}

#[test]
fn the_west_counter_and_stair_lobby_survive_both_station_layouts() {
    for south in [54., 67.] {
        let b = Building {
            id: "radio_kaikan",
            base: 0.,
            height: 43.,
            footprint: vec![
                [78., south],
                [111., south],
                [111., 95.],
                [80., 95.],
                [78., 93.],
            ],
        };
        let mut m = Mesh::default();
        station::envelope(&mut m, &b, if south == 54. { 0. } else { 19. });
        for (low, high) in [(84.4, 93.), (74.4, 84.4), (68.4, 74.4)] {
            assert!(
                m.verts
                    .iter()
                    .any(|v| v.material & !crate::CLAMP == jh_art::DOOR_01
                        && (78.7..78.9).contains(&v.p[0])
                        && (low..high).contains(&-v.p[2])),
                "missing door at {low} on {south}"
            );
        }
        if south == 67. {
            // No freight shutter or second threshold in the compact lobby.
            assert!(!m.verts.iter().any(|v| (67.1..74.3).contains(&-v.p[2])
                && v.p[1] < 2.91
                && (78.21..78.34).contains(&v.p[0])));
        }
    }
}

#[test]
fn non_numeric_addresses_vary_the_same_narrow_front_without_reassigning_numbered_sites() {
    for (id, n) in [
        ("shop_7", 7),
        ("shop_94", 94),
        ("shop_153", 153),
        ("shop_180", 180),
    ] {
        let b = lot(id, 13., 240., 9., 18.);
        assert_eq!(Shop::new(&b).id, n);
    }
    let mut variants = std::collections::HashSet::new();
    for id in [
        "shop_chuo_parts",
        "shop_chuo_audio",
        "shop_chuo_studio",
        "shop_chuo_records",
    ] {
        let b = lot(id, 13., 248., 8., 17.);
        let render = || {
            let mut m = Mesh::default();
            chuo::front(&mut m, &Front::edge(&b, 3), &Shop::new(&b), 4.);
            bytemuck::cast_slice::<_, u8>(&m.verts).to_vec()
        };
        let shape = render();
        assert_eq!(shape, render());
        variants.insert(shape);
    }
    assert!(variants.len() >= 3);
}

#[test]
fn a_long_return_has_separate_workshop_and_shop_doors() {
    let b = lot("shop_chuo_231", -84., 500., 40., 17.);
    let road = Street {
        id: "west",
        kind: "local",
        width: 7.,
        points: vec![[-52., 330.], [-52., 552.]],
    };
    let mut m = Mesh::default();
    build_site(&mut m, &b, &[road], &[]);
    for (low, high) in [(500., 511.), (529., 540.)] {
        assert!(m.verts.iter().any(|v| (-60.0..-59.2).contains(&v.p[0])
            && v.p[1] < 2.91
            && (low..high).contains(&-v.p[2])));
    }
    assert!(
        !m.verts
            .iter()
            .any(|v| (511.1..528.9).contains(&-v.p[2]) && (-60.0..-59.2).contains(&v.p[0]))
    );
}
