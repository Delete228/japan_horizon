//! Road guidance operates on centerlines sampled from the playable world.
//! Build a shortest-path tree toward the pin once. Missing a turn then costs
//! only a new start lookup, with no search or allocation in the fixed step.
use crate::{Car, District, Pilot, Simulation, Track};
use std::cmp::Reverse;
use std::collections::{BinaryHeap, HashMap};
use std::sync::{Arc, OnceLock};

type Position = [f32; 3];
const SPACING: f32 = 4.;
const NO_LINK: usize = usize::MAX;

#[derive(Clone, Debug)]
pub struct Atlas {
    pub pilot: Option<Pilot>,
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
            pilot: None,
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

// World XZ bounds. Include both ends of every barrier, even beyond the
// last road segment. The exported plan is immutable throughout a session.
fn city_bounds() -> [[f32; 2]; 2] {
    static BOUNDS: OnceLock<[[f32; 2]; 2]> = OnceLock::new();
    *BOUNDS.get_or_init(|| {
        let plan = crate::akiba::plan();
        let roads = plan.roads.iter().flat_map(|r| r.points.iter().copied());
        let ends = plan
            .barriers
            .iter()
            .flat_map(|&[e, n, u, v]| [[e, n], [u, v]]);
        let mut min = [f32::INFINITY; 2];
        let mut max = [f32::NEG_INFINITY; 2];
        for [x, n] in roads.chain(ends) {
            for (i, v) in [x, -n].into_iter().enumerate() {
                min[i] = min[i].min(v);
                max[i] = max[i].max(v);
            }
        }
        [min, max]
    })
}

// Distance along a unit vector in east/north coordinates to a closed end.
// Parallel barriers, including fences beside an access lane, leave it open.
fn city_stop([x, n]: [f32; 2], [dx, dn]: [f32; 2]) -> f32 {
    crate::akiba::plan()
        .barriers
        .iter()
        .filter_map(|&[a, b, c, d]| {
            let (u, v) = (c - a, d - b);
            let det = dx * v - dn * u;
            if det.abs() < 1e-5 {
                return None;
            }
            let along = ((a - x) * v - (b - n) * u) / det;
            let t = ((a - x) * dn - (b - n) * dx) / det;
            (along >= 0. && (0.0..=1.).contains(&t)).then_some(along)
        })
        .fold(f32::INFINITY, f32::min)
}

impl Network {
    fn connect(&mut self, a: usize, b: usize) {
        let cm = (100. * squared(self.nodes[a].p, self.nodes[b].p).sqrt()).round() as u32;
        self.nodes[a].links.push((b, cm));
        self.nodes[b].links.push((a, cm));
    }

    fn build(track: &Track) -> Self {
        let mut network = Self::default();
        if matches!(
            track.pilot,
            Some(Pilot::HarunaA | Pilot::HarunaB | Pilot::HarunaB2 | Pilot::HarunaB2Wide)
        ) {
            // A pass has no turn-offs. A nearby switchback is never a junction.
            for (i, point) in track.points.iter().enumerate() {
                network.nodes.push(Node {
                    p: [point.x, point.y, point.z],
                    yaw: point.yaw,
                    circuit: Some(point.distance),
                    links: Vec::new(),
                });
                if i > 0 {
                    network.connect(i - 1, i);
                }
            }
            return network;
        }
        let city = track.pilot == Some(Pilot::Akihabara);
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
                let y = if city {
                    crate::akiba::ground(-z)
                } else if above {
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
        if city {
            // All junctions are explicit vertices. Inset the dead ends from
            // the construction barriers so a parked car clears them.
            for street in &crate::akiba::plan().roads {
                for pair in street.points.windows(2) {
                    let [[x, n], [u, v]] = [pair[0], pair[1]];
                    let len = (u - x).hypot(v - n);
                    if len == 0. {
                        continue;
                    }
                    let (dx, dn) = ((u - x) / len, (v - n) / len);
                    let inset = |p, dir| (SPACING - city_stop(p, dir)).max(0.);
                    let a = inset(pair[0], [-dx, -dn]);
                    let b = inset(pair[1], [dx, dn]);
                    if a + b < len {
                        line([x + a * dx, -n - a * dn], [u - b * dx, -v + b * dn], false);
                    }
                }
            }
            return network;
        }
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
    /// World-space extent and center, shared by pointer and gamepad.
    pub fn frame(&self) -> ([f32; 2], [f32; 2]) {
        match self.pilot {
            Some(Pilot::Akihabara) => {
                let [[x, z], [u, v]] = city_bounds();
                ([u - x + 40., v - z + 40.], [(x + u) * 0.5, (z + v) * 0.5])
            }
            Some(Pilot::HarunaA | Pilot::HarunaB | Pilot::HarunaB2 | Pilot::HarunaB2Wide) => {
                ([4500., 2550.], [2000., -1050.])
            }
            None => ([8800., 7000.], [-3700., -900.]),
        }
    }

    pub fn bounded(&self, [x, z]: [f32; 2]) -> [f32; 2] {
        if self.pilot.is_none() {
            return [x.clamp(-8000., 500.), z.clamp(-4250., 2450.)];
        }
        let ([w, h], [u, v]) = self.frame();
        [
            x.clamp(u - w * 0.5, u + w * 0.5),
            z.clamp(v - h * 0.5, v + h * 0.5),
        ]
    }

    pub(crate) fn for_track(track: &Track) -> Self {
        Self {
            pilot: track.pilot,
            ..Self::default()
        }
    }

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
        if !p.iter().all(|v| v.is_finite()) {
            return;
        }
        let graph = self.roads();
        let n = &graph.nodes[graph.nearest(p, None)];
        let ([x, y, z], yaw, arc) = (n.p, n.yaw, n.circuit);
        if let Some(distance) = arc {
            let mut start = self.track.sample(distance);
            if self.track.pilot.is_some() && distance >= self.track.length - 8. {
                start.yaw = crate::wrap(start.yaw + std::f32::consts::PI);
            }
            self.restart_at(start, 0.);
        } else {
            let mut start = self.track.district_point(x, z, yaw);
            start.y = y;
            if self.track.pilot == Some(Pilot::Akihabara) {
                start.distance = self.track.project(x, z, 0.).0.distance;
                // Park facing away from the barriers at blind ends.
                if city_stop([x, -z], [yaw.sin(), yaw.cos()]) <= 2. * SPACING {
                    start.yaw = crate::wrap(yaw + std::f32::consts::PI);
                }
            }
            self.restart_at(start, 0.);
        }
    }

    pub fn navigate(&mut self, p: Option<[f32; 2]>) {
        self.atlas.clear();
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
    fn city_frame_and_jumps_reach_the_current_perimeter() {
        let mut sim = Simulation::with_pilot(Pilot::Akihabara);
        let ([w, h], [cx, cz]) = sim.atlas.frame();
        for &[a, b, c, d] in &crate::akiba::plan().barriers {
            for [x, n] in [[a, b], [c, d]] {
                assert!((x - cx).abs() <= w * 0.5 - 20. && (n + cz).abs() <= h * 0.5 - 20.);
            }
        }
        for road in &crate::akiba::plan().roads {
            for &[x, n] in &road.points {
                assert_eq!(sim.atlas.bounded([x, -n]), [x, -n]);
                sim.jump_to([x, -n]);
                let c = &sim.car;
                assert!((x - c.x).hypot(n + c.z) <= SPACING + 0.01, "{}", road.id);
                assert!(
                    city_stop([c.x, -c.z], [c.yaw.sin(), c.yaw.cos()]) > SPACING,
                    "{}",
                    road.id
                );
            }
        }
        let graph = sim.roads();
        assert!(graph.paths_to(0).iter().all(|&(cost, _)| cost < u32::MAX));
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
