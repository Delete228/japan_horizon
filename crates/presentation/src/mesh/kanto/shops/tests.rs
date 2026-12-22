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
    let tall = building("shop_153");
    let low = building("shop_154");
    Front::edge(low, 3).exposed(low, |_, _, _| {
        panic!("shared wall behind the station crossing")
    });
    let mut covered = 0.;
    Front::edge(tall, 1).exposed(tall, |patch, bottom, _| {
        assert!((bottom - low.height).abs() < 0.001);
        covered += patch.half * 2.;
    });
    assert_eq!(covered, 11.);
    let b = building("shop_14");
    let mut upper = 0.;
    Front::edge(b, 2).exposed(b, |patch, bottom, role| {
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
    let mut blind = rear
        .verts
        .iter()
        .filter(|v| v.p[2] < -b.footprint[2][1] - 0.01);
    assert!(blind.clone().any(|v| material(v) == jh_art::METAL));
    assert!(blind.all(|v| matches!(material(v), 0 | jh_art::METAL)));
}

#[test]
fn numbered_sites_fit_their_height_and_leave_roads_junctions_and_piers_free() {
    let plan = akiba::plan();
    let mut bytes = 0;
    for b in plan.buildings.iter().filter(|b| b.id.starts_with("shop_")) {
        let m = render(b);
        bytes += std::mem::size_of_val(m.verts.as_slice());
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
        // Conservative whole-building bounds cover triangle interiors too.
        // All roads in this pilot consist of axis-aligned straight segments.
        for road in &plan.roads {
            for pair in road.points.windows(2) {
                let (p, q) = (Vec2::from(pair[0]), Vec2::from(pair[1]));
                let gap = (p.min(q) - max).max(min - p.max(q));
                assert!(
                    gap.max_element() > road.width * 0.5,
                    "{} at {}",
                    b.id,
                    road.id
                );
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
    eprintln!("Numbered shops: {bytes} vertex bytes");
    // A pilot regression guard for the static vertex stream. Measure GPU
    // cost separately on the handheld with the same car and approach.
    assert!(bytes <= 3_600_000);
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
