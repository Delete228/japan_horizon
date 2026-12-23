// SPDX-License-Identifier: GPL-3.0-only
//! Shared ground plan for the Akihabara pilot. Horizontal coordinates are
//! [east, north] in meters. Engine XYZ is [east, ground(north), -north].
//! Regenerate with `python3 docs/proposals/kanto/streets/export.py --write`.

use std::sync::OnceLock;

mod baked;

/// Half-widths of the pier foot, pedestrian post and barrier in meters.
pub const PIER_HALF: f32 = 0.88;
pub const BOLLARD_HALF: f32 = 0.12;
pub const BARRIER_HALF: f32 = 0.12;

#[derive(Debug)]
pub struct Street {
    pub id: &'static str,
    pub kind: &'static str,
    pub width: f32,
    pub points: Vec<[f32; 2]>,
}

impl Street {
    /// Test the actual paved strip, including the angled river street.
    /// Intersection aprons and the loading bay are separate surfaces.
    pub fn contains(&self, [x, n]: [f32; 2]) -> bool {
        self.points.windows(2).any(|pair| {
            let [[a, b], [e, f]] = [pair[0], pair[1]];
            let (dx, dn) = (e - a, f - b);
            let len2 = dx * dx + dn * dn;
            let along = (x - a) * dx + (n - b) * dn;
            let across = (x - a) * dn - (n - b) * dx;
            len2 > 0.
                && (0. ..=len2).contains(&along)
                && across * across <= len2 * self.width * self.width * 0.25
        })
    }
}

#[derive(Debug)]
pub struct Building {
    pub id: &'static str,
    /// Absolute elevation of the underside. The top is base + height.
    pub base: f32,
    pub height: f32,
    /// Counterclockwise ring without a repeated closing vertex.
    pub footprint: Vec<[f32; 2]>,
}

impl Building {
    /// Both maps use the bounds of the entire footprint, including curved corners.
    pub fn map_center(&self) -> [f32; 2] {
        let center = |axis: usize| {
            let coordinates = self.footprint.iter().map(|p| p[axis]);
            (coordinates.clone().fold(f32::INFINITY, f32::min)
                + coordinates.fold(f32::NEG_INFINITY, f32::max))
                * 0.5
        };
        [center(0), -center(1)]
    }
}

#[derive(Debug)]
pub struct Plan {
    pub roads: Vec<Street>,
    /// Paved aprons as [east, north, radius].
    pub junctions: Vec<[f32; 3]>,
    /// Ground-level shells, including the occupied bays under the tracks.
    pub buildings: Vec<Building>,
    /// Overhead decks and upper volumes stay clear of street traffic.
    pub rail: Vec<Building>,
    pub upper: Vec<Building>,
    /// Tapered stopping bay beside the Radio Kaikan frontage.
    pub loading_bay: [[f32; 2]; 4],
    pub north_bank: Vec<[f32; 2]>,
    pub bollards: Vec<[f32; 2]>,
    pub piers: Vec<[f32; 2]>,
    /// Solid lines [east1, north1, east2, north2] shared with rendering.
    pub barriers: Vec<[f32; 4]>,
    /// Open path sampled at most one meter apart. Both ends face the
    /// direction of travel in separate lanes of the same bridge approach.
    pub drive: Vec<[f32; 2]>,
}

pub fn plan() -> &'static Plan {
    static PLAN: OnceLock<Plan> = OnceLock::new();
    PLAN.get_or_init(baked::load)
}

/// Match the easing across Manseibashi in streets/plan.py.
pub fn ground(north: f32) -> f32 {
    let t = (-north / 38.).clamp(0., 1.);
    1.25 * t * t * (3. - 2. * t)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn line_distance([x, y]: [f32; 2], [a, b, c, d]: [f32; 4]) -> f32 {
        let (u, v) = (c - a, d - b);
        let s = (((x - a) * u + (y - b) * v) / (u * u + v * v)).clamp(0., 1.);
        (x - a - u * s).hypot(y - b - v * s)
    }

    #[test]
    fn store_marker_includes_the_western_arc_facing_the_island() {
        let store = plan()
            .buildings
            .iter()
            .find(|b| b.id == "yodobashi")
            .unwrap();
        assert_eq!(store.map_center(), [264., -197.]);
    }

    #[test]
    fn bridge_and_turns_keep_the_study_corridor_clear() {
        let plan = plan();
        assert_eq!(plan.drive.first(), Some(&[-5.25, -65.]));
        assert_eq!(plan.drive.last(), Some(&[5.25, -65.]));
        let mut length = 0.;
        for pair in plan.drive.windows(2) {
            let [[x, y], [u, v]] = [pair[0], pair[1]];
            let run = (u - x).hypot(v - y);
            assert!(run > 0. && run <= 1.001);
            assert!((ground(v) - ground(y)).abs() <= run * 0.05);
            length += run;
        }
        assert!((length - 666.85).abs() < 0.01);
        assert_eq!([ground(-65.), ground(-19.), ground(0.)], [1.25, 0.625, 0.]);
        for &p in &plan.drive {
            for &line in &plan.barriers {
                assert!(
                    line_distance(p, line) > 1.25 + BARRIER_HALF,
                    "{p:?} {line:?}"
                );
            }
            for (points, half) in [(&plan.piers, PIER_HALF), (&plan.bollards, BOLLARD_HALF)] {
                for &[x, y] in points {
                    let clearance = (p[0] - x).abs().max((p[1] - y).abs()) - half;
                    assert!(clearance > 1.25, "{p:?} near [{x}, {y}]");
                }
            }
        }
    }

    #[test]
    fn access_follows_the_frontage_but_stops_at_the_station_and_the_tracks() {
        let plan = plan();
        let lane = plan.roads.iter().find(|r| r.id == "station_lane").unwrap();
        assert_eq!(lane.points, [[129.5, 40.], [129.5, 95.], [129.5, 108.]]);
        assert!(plan.barriers.contains(&[52., 112., 134., 112.]));
        assert!(plan.barriers.contains(&[52., 99., 125., 99.]));
        for east in 42..=129 {
            let p = [east as f32, 108.];
            assert!(plan.barriers.iter().all(|&b| line_distance(p, b) > 2.5));
            assert!(
                plan.bollards
                    .iter()
                    .all(|&[x, y]| (p[0] - x).hypot(p[1] - y) > 2.5)
            );
        }
        assert!(plan.barriers.contains(&[12., 118., 52., 118.]));
        assert!(plan.barriers.contains(&[62., 62., 86., 62.]));
        assert!(plan.barriers.contains(&[125., 55., 125., 61.]));
        for n in 40..=108 {
            let p = [129.5, n as f32];
            assert!(plan.barriers.iter().all(|&b| line_distance(p, b) > 2.5));
        }
        let mut edge = 49.;
        for b in plan
            .buildings
            .iter()
            .filter(|b| b.id.starts_with("under_rail_"))
        {
            assert_eq!(b.footprint[0], [134., edge]);
            assert_eq!(b.footprint[2][0], 181.);
            assert!(b.base == 0. && b.height >= 3. && b.height < 7.);
            edge = b.footprint[2][1];
        }
        assert_eq!(edge, 118.);
    }

    #[test]
    fn road_and_turn_surfaces_clear_every_pier_and_bollard() {
        let plan = plan();
        for &[x, n, radius] in &plan.junctions {
            for (props, half) in [(&plan.piers, PIER_HALF), (&plan.bollards, BOLLARD_HALF)] {
                for &[a, b] in props {
                    let dx = ((a - x).abs() - half).max(0.);
                    let dy = ((b - n).abs() - half).max(0.);
                    assert!(dx.hypot(dy) >= radius, "post in the turn at {x}, {n}");
                }
            }
        }
        for r in &plan.roads {
            for pair in r.points.windows(2) {
                let [[x, n], [u, v]] = [pair[0], pair[1]];
                for (props, half) in [(&plan.piers, PIER_HALF), (&plan.bollards, BOLLARD_HALF)] {
                    for &[a, b] in props {
                        let radius = if u == x || n == v {
                            half
                        } else {
                            half * 2_f32.sqrt()
                        };
                        assert!(
                            line_distance([a, b], [x, n, u, v]) >= r.width * 0.5 + radius,
                            "{} cuts a post at {a}, {b}",
                            r.id
                        );
                    }
                }
            }
        }
    }

    #[test]
    fn short_rails_leave_room_for_the_outer_lanes_and_crossings() {
        let plan = plan();
        let avenue = plan.roads.iter().find(|r| r.id == "chuo_north").unwrap();
        for sign in [-1., 1.] {
            let mut last = 246.;
            let mut count = 0;
            for &[x, n, u, v] in &plan.barriers {
                if x != u || x.signum() != sign || x.abs() > 15. || n < 222. {
                    continue;
                }
                assert!(x.abs() - BARRIER_HALF > avenue.width * 0.5 + 1.);
                assert!(n - last >= 16. && (6. ..=10.).contains(&(v - n)));
                for &[e, y, radius] in &plan.junctions {
                    if e == 0. {
                        assert!((y - y.clamp(n, v)).abs() > radius + 12.);
                    }
                }
                for b in &plan.buildings {
                    let [a, s] = b.footprint[0];
                    let [c, t] = b.footprint[2];
                    if n <= t && v >= s {
                        assert!((x - x.clamp(a, c)).abs() - BARRIER_HALF >= 2.5);
                    }
                }
                last = v;
                count += 1;
            }
            assert_eq!(count, 6);
        }
    }

    #[test]
    fn chuo_widens_beyond_the_span_and_keeps_both_shopping_approaches_open() {
        let plan = plan();
        let sections: Vec<_> = plan
            .roads
            .iter()
            .filter(|s| s.id.starts_with("chuo"))
            .collect();
        assert_eq!(sections.first().unwrap().width, 14.);
        assert_eq!(sections.first().unwrap().points.last(), Some(&[0., 160.]));
        for pair in sections.windows(2) {
            assert_eq!(pair[0].points.last(), pair[1].points.first());
            assert!((0.5..=1.).contains(&(pair[1].width - pair[0].width)));
        }
        let avenue = sections.last().unwrap();
        assert_eq!(avenue.points[0], [0., 184.]);
        assert_eq!(avenue.points.last(), Some(&[0., 600.]));
        assert_eq!(avenue.width, 18.);
        let store = plan.buildings.iter().find(|b| b.id == "yodobashi").unwrap();
        let area = store
            .footprint
            .iter()
            .zip(store.footprint.iter().cycle().skip(1))
            .map(|([x, y], [u, v])| x * v - u * y)
            .sum::<f32>()
            * 0.5;
        assert_eq!(area, 4942.5);
        for x in [224., 307.] {
            assert!(plan.junctions.iter().any(|&[e, n, _]| e == x && n == 246.));
        }
    }
}
