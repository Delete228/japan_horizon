//! Road guidance operates on centerlines sampled from the playable world.
//! Build a shortest-path tree toward the pin once. Missing a turn then costs
//! only a new start lookup, with no search or allocation in the fixed step.
use crate::{Car, District, Simulation, Track};
use std::cmp::Reverse;
use std::collections::{BinaryHeap, HashMap};
use std::sync::Arc;

type Position = [f32; 3];
const SPACING: f32 = 4.;
const NO_LINK: usize = usize::MAX;

#[derive(Clone, Debug)]
pub struct Atlas {
    pub open: bool,
    pub centre: [f32; 2],
    pub zoom: f32,
    /// Upcoming centerline samples, including the destination, in world XYZ.
    pub route: Vec<Position>,
    pub target: Option<[f32; 2]>,
    pub distance: f32,
    network: Option<Arc<Network>>,
    paths: Vec<(u32, usize)>,
    current: usize,
}

impl Default for Atlas {
    fn default() -> Self {
        Self {
            open: false,
            centre: [0.; 2],
            zoom: 1.,
            route: Vec::new(),
            target: None,
            distance: 0.,
            network: None,
            paths: Vec::new(),
            current: NO_LINK,
        }
    }
}

#[derive(Debug)]
struct Node {
    p: Position,
    yaw: f32,
    circuit: Option<f32>,
    links: Vec<(usize, u32)>,
}

#[derive(Default, Debug)]
struct Network {
    nodes: Vec<Node>,
}

fn squared([x, y, z]: Position, [u, v, w]: Position) -> f32 {
    (x - u).powi(2) + (y - v).powi(2) + (z - w).powi(2)
}

impl Network {
    fn connect(&mut self, a: usize, b: usize) {
        let cm = (100. * squared(self.nodes[a].p, self.nodes[b].p).sqrt()).round() as u32;
        self.nodes[a].links.push((b, cm));
        self.nodes[b].links.push((a, cm));
    }

    fn build(track: &Track) -> Self {
        let mut network = Self::default();
        let mut grid = HashMap::<[i32; 2], Vec<usize>>::new();
        // Centerline crossings are at most half a step away on each road.
        // Include height so a crossing cannot turn into a ramp at the flyover.
        let mut line = |a: [f32; 2], b: [f32; 2], above: bool| {
            let [dx, dz] = [b[0] - a[0], b[1] - a[1]];
            let steps = (dx.hypot(dz) / SPACING).ceil().max(1.) as usize;
            let first = network.nodes.len();
            for j in 0..=steps {
                let t = j as f32 / steps as f32;
                let x = a[0] + dx * t;
                let z = a[1] + dz * t;
                let y = if above {
                    District::flyover_height(z)
                } else {
                    District::height(x, z)
                };
                let p = [x, y, z];
                let id = network.nodes.len();
                network.nodes.push(Node {
                    p,
                    yaw: dx.atan2(-dz),
                    circuit: None,
                    links: Vec::new(),
                });
                if j > 0 {
                    network.connect(id - 1, id);
                }
                let [u, v] = [x, z].map(|c| (c / SPACING).floor() as i32);
                for i in u - 1..=u + 1 {
                    for k in v - 1..=v + 1 {
                        if let Some(bucket) = grid.get(&[i, k]) {
                            for &other in bucket {
                                if other < first
                                    && squared(p, network.nodes[other].p) <= SPACING * SPACING
                                {
                                    network.connect(id, other);
                                }
                            }
                        }
                    }
                }
                grid.entry([u, v]).or_default().push(id);
            }
        };
        for road in &track.district.roads {
            if !road.is_pad() {
                line(road.a, road.b, road.is_flyover());
            }
        }
        // Across each open test apron, connect the actual road mouths.
        for (x, other, ends) in [
            (-1930., -1690., [[-1760., 160.], [-2170., 560.]]),
            (-2610., -2370., [[-2450., 160.], [-2370., 585.]]),
        ] {
            for end in ends.into_iter().chain([[other, 400.]]) {
                line([x, 400.], end, false);
            }
        }
        // Keep the closed test circuit ordered by arc length at both decks.
        let junction = track.sample(track.skidpad_distance());
        line([-244., 0.], [junction.x, junction.z], false);
        let first = network.nodes.len();
        let count = (track.length / SPACING).ceil() as usize;
        for i in 0..count {
            let sample = track.sample(junction.distance + i as f32 * track.length / count as f32);
            let id = network.nodes.len();
            network.nodes.push(Node {
                p: [sample.x, sample.y, sample.z],
                yaw: sample.yaw,
                circuit: Some(sample.distance),
                links: Vec::new(),
            });
            network.connect(id - 1, id);
        }
        network.connect(first, network.nodes.len() - 1);
        network
    }

    fn nearest(&self, [x, z]: [f32; 2], height: Option<f32>) -> usize {
        let mut nearest = 0;
        let mut dist = f32::INFINITY;
        for (id, node) in self.nodes.iter().enumerate() {
            let [u, v, w] = node.p;
            let d = (u - x).powi(2) + (w - z).powi(2) + height.map_or(0., |y| (y - v).powi(2));
            if d < dist {
                nearest = id;
                dist = d;
            }
        }
        nearest
    }

    fn paths_to(&self, pin: usize) -> Vec<(u32, usize)> {
        let mut costs = vec![(u32::MAX, NO_LINK); self.nodes.len()];
        let mut queue = BinaryHeap::from([Reverse((0, pin))]);
        costs[pin] = (0, NO_LINK);
        while let Some(Reverse((d, node))) = queue.pop() {
            if d != costs[node].0 {
                continue;
            }
            for &(next, cm) in &self.nodes[node].links {
                if d + cm < costs[next].0 {
                    costs[next] = (d + cm, node);
                    queue.push(Reverse((d + cm, next)));
                }
            }
        }
        costs
    }
}

impl Atlas {
    pub(crate) fn clear(&mut self) {
        self.target = None;
        self.distance = 0.;
        self.current = NO_LINK;
        self.route.clear();
    }

    pub(crate) fn update(&mut self, c: &Car) {
        let Some(graph) = &self.network else {
            return;
        };
        let id = graph.nearest([c.x, c.z], Some(c.y));
        let distance = self.paths[id].0;
        if distance == u32::MAX
            || (distance < 850 && squared([c.x, c.y, c.z], graph.nodes[id].p) < 144.)
        {
            self.clear();
            return;
        }
        if self.current == id {
            return;
        }
        self.current = id;
        self.distance = distance as f32 * 0.01;
        self.route.clear();
        let mut next = id;
        while next != NO_LINK {
            let p = graph.nodes[next].p;
            if self.route.last().is_none_or(|q| squared(*q, p) > 0.01) {
                self.route.push(p);
            }
            next = self.paths[next].1;
        }
    }
}

impl Simulation {
    fn roads(&mut self) -> &Network {
        self.atlas
            .network
            .get_or_insert_with(|| Arc::new(Network::build(&self.track)))
    }

    /// Snap to a safe centerline, never into the water or a building.
    pub fn jump_to(&mut self, p: [f32; 2]) {
        // The atlas only contains the bundled road network and circuit.
        if self.track.map.is_some() || !p.iter().all(|v| v.is_finite()) {
            return;
        }
        let graph = self.roads();
        let n = &graph.nodes[graph.nearest(p, None)];
        let ([x, y, z], yaw, arc) = (n.p, n.yaw, n.circuit);
        if let Some(distance) = arc {
            self.teleport(distance, 0.);
        } else {
            let mut start = self.track.district_point(x, z, yaw);
            start.y = y;
            self.restart_at(start, 0.);
        }
    }

    pub fn navigate(&mut self, p: Option<[f32; 2]>) {
        self.atlas.clear();
        if self.track.map.is_some() {
            return;
        }
        let Some(p) = p.filter(|p| p.iter().all(|v| v.is_finite())) else {
            return;
        };
        let graph = self.roads();
        let goal = graph.nearest(p, None);
        let [x, _, z] = graph.nodes[goal].p;
        let capacity = graph.nodes.len();
        self.atlas.paths = graph.paths_to(goal);
        self.atlas.route.reserve(capacity);
        self.atlas.target = Some([x, z]);
        self.atlas.update(&self.car);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::RoadKind;
    #[test]
    fn switching_worlds_drops_bundled_routes_and_obstacles() {
        use crate::{BakedMap, Span, Terrain};
        let mut s = Simulation::default();
        s.navigate(Some([-610., -515.]));
        assert!(s.atlas.target.is_some());
        s.atlas.open = true;
        let spawn = s.track.sample(0.);
        let road = Span {
            a: [spawn.x, spawn.y, spawn.z - 5.],
            b: [spawn.x, spawn.y, spawn.z + 5.],
            kind: 0,
            half_width: 4.,
        };
        let terrain = Terrain {
            x: spawn.x - 5.,
            z: spawn.z - 5.,
            step: 10.,
            cols: 2,
            rows: 2,
            heights: vec![spawn.y; 4],
        };
        let map = BakedMap::new(spawn, vec![road], vec![], terrain);
        s.set_world(Some(Arc::new(map)));
        assert!(!s.atlas.open && s.atlas.target.is_none() && s.atlas.route.is_empty());
        assert!(s.impacts.is_empty() && s.posts.is_empty());
        s.navigate(Some([-610., -515.]));
        s.jump_to([-1430., -1960.]);
        assert!(s.atlas.network.is_none() && s.atlas.target.is_none());
        assert_eq!([s.car.x, s.car.y, s.car.z], [spawn.x, spawn.y, spawn.z]);
        s.set_world(None);
        s.travel(RoadKind::Arcade, 0.);
        assert_eq!(s.impacts.len(), s.track.district.props.len());
        assert_eq!(s.posts.len(), s.track.district.posts.len());
        s.navigate(Some([-610., -1680.]));
        assert!(s.atlas.target.is_some());
    }

    #[test]
    fn routes_are_connected_and_do_not_jump_decks() {
        let mut s = Simulation::default();
        let g = s.roads();
        let costs = g.paths_to(0);
        let orphans: Vec<_> = g
            .nodes
            .iter()
            .zip(costs)
            .filter(|(_, cost)| cost.0 == u32::MAX)
            .map(|(n, _)| n.p)
            .take(5)
            .collect();
        assert!(orphans.is_empty(), "{orphans:?}");
        s.jump_to([-2080., -1290.]);
        s.navigate(Some([-2040., -1250.]));
        assert!(s.atlas.distance > 290.);
        assert!(s.atlas.route.windows(2).all(|w| squared(w[0], w[1]) < 17.));
        s.travel(RoadKind::Summit, 0.);
        assert!(s.atlas.target.is_none());
        s.navigate(Some([-610., -515.]));
        assert!(s.atlas.distance > 6800.);
        let capacity = s.atlas.route.capacity();
        s.car.x = -610.;
        s.car.y = 0.;
        s.car.z = -710.;
        s.atlas.update(&s.car);
        assert!((184. ..202.).contains(&s.atlas.distance));
        assert_eq!(s.atlas.route.capacity(), capacity);
        s.car.z = -515.;
        s.atlas.update(&s.car);
        assert_eq!(s.atlas.target, None);
        s.jump_to([-1430., -1960.]);
        assert!(s.track.district.clearance(s.car.x, s.car.z) < -4.);
        assert_eq!((s.car.speed, s.laps), (0., 0));
    }
}
