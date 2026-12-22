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

#[derive(Debug)]
pub struct Building {
    pub id: &'static str,
    /// Absolute elevation of the underside. The top is base + height.
    pub base: f32,
    pub height: f32,
    /// Counterclockwise ring without a repeated closing vertex.
    pub footprint: Vec<[f32; 2]>,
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
        assert!((length - 718.85).abs() < 0.01);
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
    fn access_lane_stops_at_the_square_and_the_shops_block_the_tracks() {
        let plan = plan();
        let lane = plan.roads.iter().find(|r| r.id == "station_lane").unwrap();
        assert_eq!(lane.points, [[155.5, 0.], [155.5, 95.]]);
        assert!(plan.barriers.contains(&[151., 95., 160., 95.]));
        assert!(plan.barriers.contains(&[78., 93., 78., 118.]));
        assert!(plan.barriers.contains(&[12., 118., 78., 118.]));
        assert!(plan.barriers.contains(&[78., 48., 78., 54.]));
        assert!(plan.barriers.contains(&[151., 48., 151., 58.]));
        for n in 0..92 {
            let p = [155.5, n as f32];
            assert!(plan.barriers.iter().all(|&b| line_distance(p, b) > 2.5));
        }
        let mut edge = 9.;
        for b in plan
            .buildings
            .iter()
            .filter(|b| b.id.starts_with("under_rail_"))
        {
            assert_eq!(b.footprint[0], [160., edge]);
            assert_eq!(b.footprint[2][0], 181.);
            assert!(b.base == 0. && b.height >= 3. && b.height < 7.);
            edge = b.footprint[2][1];
        }
        assert_eq!(edge, 118.);
    }
}
