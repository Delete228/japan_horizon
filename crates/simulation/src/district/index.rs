//! Fixed broad phases for the immutable road union and building footprints.
//! Each cell follows authored order for equal gaps and contact resolution.
use super::{Plot, Road};
use std::collections::HashMap;

const CELL: f32 = 64.;

#[derive(Clone, Debug, Default)]
struct Grid(HashMap<[i32; 2], Vec<usize>>);

fn cell(v: f32) -> i32 {
    (v / CELL).floor() as i32
}

impl Grid {
    fn insert(&mut self, i: usize, a: [f32; 2], b: [f32; 2], pad: f32) {
        let range = |k: usize| cell(a[k].min(b[k]) - pad)..=cell(a[k].max(b[k]) + pad);
        for x in range(0) {
            for z in range(1) {
                self.0.entry([x, z]).or_default().push(i);
            }
        }
    }

    fn near(&self, x: f32, z: f32) -> &[usize] {
        self.0.get(&[cell(x), cell(z)]).map_or(&[], Vec::as_slice)
    }

    // Construction only. A reference can occur in several visited cells, so
    // use this to reject a candidate, never to resolve a contact twice.
    fn any(&self, [x, z]: [f32; 2], radius: f32, mut overlaps: impl FnMut(usize) -> bool) -> bool {
        let range = |v: f32| cell(v - radius)..=cell(v + radius);
        for i in range(x) {
            for j in range(z) {
                if let Some(items) = self.0.get(&[i, j])
                    && items.iter().copied().any(&mut overlaps)
                {
                    return true;
                }
            }
        }
        false
    }
}

#[derive(Clone, Debug, Default)]
pub(crate) struct Index {
    roads: Grid,
    plots: Grid,
}

impl Index {
    pub(super) fn build(roads: &[Road]) -> Self {
        let mut index = Self::default();
        for (i, road) in roads.iter().enumerate() {
            index.roads.insert(i, road.a, road.b, road.half_width + 8.);
        }
        index
    }

    pub(super) fn near(&self, x: f32, z: f32) -> &[usize] {
        self.roads.near(x, z)
    }

    pub(super) fn add_plot(&mut self, id: usize, p: &Plot) {
        // Include the reach of the vehicle and the contact margin. Keep
        // insertion order so a point query is ready for fixed-step use.
        self.plots.insert(id, p.centre, p.centre, p.radius() + 6.);
    }

    pub(crate) fn near_plots(&self, x: f32, z: f32) -> Option<&[usize]> {
        (!self.plots.0.is_empty()).then(|| self.plots.near(x, z))
    }

    pub(super) fn any_road(&self, p: &Plot, intersects: impl FnMut(usize) -> bool) -> bool {
        self.roads.any(p.centre, p.radius(), intersects)
    }

    pub(super) fn any_plot(&self, p: &Plot, intersects: impl FnMut(usize) -> bool) -> bool {
        self.plots.any(p.centre, p.radius(), intersects)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::Track;

    #[test]
    fn plot_cells_cover_vehicle_reach_once_in_contact_order() {
        let track = Track::default();
        let map = &track.district;
        assert_eq!(Index::default().near_plots(0., 0.), None);
        assert_eq!(map.index.near_plots(5000., 5000.), Some([].as_slice()));
        for (i, plot) in map.plots.iter().enumerate() {
            let [x, z] = plot.centre;
            let r = plot.radius() + 6.;
            for (a, b) in [(r, r), (r, -r), (-r, r), (-r, -r), (0., 0.)] {
                let ids = map.index.near_plots(x + a, z + b).unwrap();
                assert!(ids.windows(2).all(|pair| pair[0] < pair[1]));
                assert!(ids.binary_search(&i).is_ok());
            }
        }
    }
}
