//! Local free roam. Triangle maps follow pavement owners across shared vertices.
mod pavement;
use super::{
    BakedMap, Block, Car, Point, Span, Terrain,
    collision::{self, CONTACT_MARGIN, Contact},
    obstacles,
};
pub use pavement::MapTriangle;

/// Maximum step between compatible road surfaces, in meters. Crossing a deck
/// from below requires a continuous approach at the lower level.
const STEP: f32 = 0.8;

#[derive(Clone, Debug)]
pub struct MapIndex {
    roads: Tree,
    solids: Tree,
    pavement: pavement::Pavement,
    bounds: [f32; 4],
}

// Median split, stored in preorder. Each item is stored once, even for a long
// span. A rejected branch skips its entire subtree without a stack or a heap.
#[derive(Clone, Debug, Default)]
struct Tree(Vec<Node>);

#[derive(Clone, Debug)]
struct Node {
    id: usize,
    bounds: [f32; 4],
    subtree: usize,
}

impl Tree {
    fn new(items: impl Iterator<Item = (usize, [f32; 4])>) -> Self {
        fn build(nodes: &mut [Node], axis: usize) {
            if nodes.len() < 2 {
                return;
            }
            let mid = nodes.len() / 2;
            nodes.select_nth_unstable_by(mid, |a, b| {
                let key = |n: &Node| n.bounds[axis] + n.bounds[axis + 2];
                key(a).total_cmp(&key(b)).then(a.id.cmp(&b.id))
            });
            nodes.swap(0, mid);
            nodes[0].subtree = nodes.len();
            let (root, rest) = nodes.split_first_mut().unwrap();
            let (left, right) = rest.split_at_mut(mid);
            for child in [left, right] {
                build(child, 1 - axis);
                if let Some(child) = child.first() {
                    for i in 0..2 {
                        root.bounds[i] = root.bounds[i].min(child.bounds[i]);
                        root.bounds[i + 2] = root.bounds[i + 2].max(child.bounds[i + 2]);
                    }
                }
            }
        }
        let mut nodes: Vec<_> = items
            .map(|(id, bounds)| Node {
                id,
                bounds,
                subtree: 1,
            })
            .collect();
        build(&mut nodes, 0);
        Self(nodes)
    }

    fn near(&self, x: f32, z: f32, radius: f32) -> impl Iterator<Item = usize> + '_ {
        let mut i = 0;
        std::iter::from_fn(move || {
            while let Some(node) = self.0.get(i) {
                let [w, n, e, s] = node.bounds;
                if x + radius < w || z + radius < n || x - radius > e || z - radius > s {
                    i += node.subtree;
                } else {
                    i += 1;
                    return Some(node.id);
                }
            }
            None
        })
    }
}

impl MapIndex {
    pub fn new(spans: &[Span], blocks: &[Block], terrain: &Terrain) -> Self {
        let roads = Tree::new(spans.iter().enumerate().filter_map(|(id, span)| {
            let [x, _, z] = span.a;
            let [u, _, v] = span.b;
            let r = span.half_width;
            matches!(span.kind, 0 | 1 | 3)
                .then_some((id, [x.min(u) - r, z.min(v) - r, x.max(u) + r, z.max(v) + r]))
        }));
        let solids = Tree::new(blocks.iter().enumerate().filter_map(|(id, b)| {
            let [x, _, z] = b.center;
            let r = b.half[0].hypot(b.half[2]);
            (b.kind < 2).then_some((id, [x - r, z - r, x + r, z + r]))
        }));
        let bounds = [
            terrain.x,
            terrain.z,
            terrain.x + terrain.step * (terrain.cols - 1) as f32,
            terrain.z + terrain.step * (terrain.rows - 1) as f32,
        ];
        Self {
            roads,
            solids,
            pavement: pavement::Pavement::default(),
            bounds,
        }
    }
}

struct Surface {
    offset: [f32; 2],
    distance: f32,
    y: f32,
    width: f32,
    dx: f32,
    dz: f32,
}

impl Span {
    fn project(&self, x: f32, z: f32) -> Surface {
        let [ax, ay, az] = self.a;
        let (dx, dy, dz) = (self.b[0] - ax, self.b[1] - ay, self.b[2] - az);
        let len2 = (dx * dx + dz * dz).max(1e-8);
        let t = ((x - ax) * dx + (z - az) * dz) / len2;
        let rise = if (0. ..=1.).contains(&t) {
            dy / len2
        } else {
            0.
        };
        let t = t.clamp(0., 1.);
        let offset = [x - ax - t * dx, z - az - t * dz];
        Surface {
            offset,
            distance: offset[0].hypot(offset[1]),
            y: ay + t * dy,
            width: self.half_width,
            dx: dx * rise,
            dz: dz * rise,
        }
    }
}

impl BakedMap {
    /// Solid buildings and piers near a horizontal query. Check the final
    /// oriented footprint and vertical extent before reporting contact.
    pub fn near_blocks(&self, x: f32, z: f32, radius: f32) -> impl Iterator<Item = &Block> {
        self.index.solids.near(x, z, radius).filter_map(move |i| {
            let b = &self.blocks[i];
            let reach = radius + b.half[0].hypot(b.half[2]);
            ((b.center[0] - x).powi(2) + (b.center[2] - z).powi(2) <= reach * reach).then_some(b)
        })
    }

    /// All street levels touching this horizontal disk. Ignore visual rail and water spans.
    pub fn near_roads(&self, x: f32, z: f32, radius: f32) -> impl Iterator<Item = &Span> {
        self.index.roads.near(x, z, radius).filter_map(move |i| {
            let span = &self.spans[i];
            (span.project(x, z).distance <= span.half_width + radius).then_some(span)
        })
    }

    fn surfaces(
        &self,
        x: f32,
        y: f32,
        z: f32,
        reach: f32,
    ) -> impl Iterator<Item = (usize, Surface)> + '_ {
        self.index.roads.near(x, z, reach).filter_map(move |id| {
            let p = self.spans[id].project(x, z);
            (p.distance <= p.width + reach && (p.y - y).abs() <= STEP).then_some((id, p))
        })
    }

    pub(super) fn ground(&self, c: &Car) -> Point {
        let (x, z) = (c.x, c.z);
        if !self.triangles.is_empty() {
            return self.pavement_ground(c).0;
        }
        let road = self.surfaces(x, c.y, z, 0.).min_by(|(i, a), (j, b)| {
            a.distance
                .total_cmp(&b.distance)
                .then_with(|| (a.y - c.y).abs().total_cmp(&(b.y - c.y).abs()))
                .then(i.cmp(j))
        });
        let (y, dx, dz, half_width) = match road {
            Some((_, p)) => (p.y, p.dx, p.dz, p.width),
            None => {
                let h = |x, z| self.terrain.height(x, z);
                (
                    h(x, z),
                    h(x + 0.5, z) - h(x - 0.5, z),
                    h(x, z + 0.5) - h(x, z - 0.5),
                    0.,
                )
            }
        };
        Point {
            x,
            y,
            z,
            yaw: dx.atan2(-dz),
            pitch: dx.hypot(dz).atan(),
            distance: 0.,
            half_width,
        }
    }

    pub(super) fn wheel_surfaces(&self, c: &Car) -> [f32; 4] {
        if !self.triangles.is_empty() {
            return self.pavement_grip(c);
        }
        let (s, k) = c.yaw.sin_cos();
        std::array::from_fn(|i| {
            let [right, along] = c.hub_offset(i);
            let x = c.x + along * s + right * k;
            let z = c.z - along * k + right * s;
            // Paving wins at a junction. A tire straddling an edge gets a
            // continuous blend into loose roads or bare ground.
            self.surfaces(x, c.y, z, 0.5)
                .filter(|(id, _)| self.spans[*id].kind != 3)
                .map(|(_, p)| (0.5 + p.distance - p.width).max(0.))
                .fold(1., f32::min)
        })
    }

    // Keep the whole body inside the installed area. If the next step down
    // exceeds the level tolerance, use the edge of the union of nearby decks.
    fn edges(&self, c: &mut Car, touching: &mut bool, exit: f32) -> bool {
        let [w, n, e, s] = self.index.bounds;
        let [rear, front, width] = collision::bounds(c);
        let (sin, cos) = c.yaw.sin_cos();
        let mut contacts = [Contact::default(); 8];
        let mut count = 0;
        let mut gap = f32::INFINITY;
        let raised = (self.terrain.height(c.x, c.z) - c.y).abs() > exit * 0.5;
        for along in [rear, front] {
            for across in [-width, width] {
                let x = c.x + along * sin + across * cos;
                let z = c.z - along * cos + across * sin;
                let mut add = |d: f32, nx: f32, nz: f32| {
                    gap = gap.min(-d);
                    if d >= -CONTACT_MARGIN && count < contacts.len() {
                        let f = nx * sin - nz * cos;
                        let r = nx * cos + nz * sin;
                        contacts[count] = Contact::new(c, along, across, f, r, d);
                        count += 1;
                    }
                };
                add(w - x, -1., 0.);
                add(x - e, 1., 0.);
                add(n - z, 0., -1.);
                add(z - s, 0., 1.);
                if raised && (self.terrain.height(x, z) - c.y).abs() > exit {
                    if !self.triangles.is_empty() {
                        if let Some((depth, nx, nz)) = self.pavement_edge(c, x, z) {
                            add(depth, nx, nz);
                        }
                    } else if let Some((_, p)) =
                        self.surfaces(x, c.y, z, 4.).min_by(|(_, a), (_, b)| {
                            (a.distance - a.width).total_cmp(&(b.distance - b.width))
                        })
                        && p.distance > 0.
                    {
                        add(
                            p.distance - p.width,
                            p.offset[0] / p.distance,
                            p.offset[1] / p.distance,
                        );
                    }
                }
            }
        }
        collision::apply(c, &mut contacts[..count], gap, touching)
    }

    pub(super) fn resolve(
        &self,
        c: &mut Car,
        last: Point,
        touching: &mut bool,
        building: &mut bool,
    ) -> bool {
        let [rear, front, width] = collision::bounds(c);
        let radius = front.max(-rear).hypot(width) + 0.08;
        let blocks = self.near_blocks(c.x, c.z, radius);
        let impact = obstacles::resolve_blocks(c, blocks, building);
        let exit = self.exit_tolerance(last, c.support);
        let edge = self.edges(c, touching, exit);
        let (ground, support) = if self.triangles.is_empty() {
            (self.ground(c), None)
        } else {
            self.pavement_ground(c)
        };
        // Fallback for a gap wider than the vehicle or an abrupt, unsupported
        // height change. Never teleport a car from a viaduct to the street.
        let max_change = if support.is_some() { STEP } else { exit };
        if (ground.y - last.y).abs() > max_change {
            c.x = last.x;
            c.z = last.z;
            c.speed = 0.;
            c.side_speed = 0.;
            c.yaw_rate = 0.;
            return impact || edge;
        }
        let (sin, cos) = (c.yaw - ground.yaw).sin_cos();
        c.support = support;
        c.y = ground.y;
        c.pitch = ground.pitch * cos + c.pitch_bias;
        c.roll = ground.pitch * sin + c.roll_bias;
        impact || edge
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{Base, Simulation};
    use model::Input;
    use std::{f32::consts::FRAC_PI_2, sync::Arc};

    fn road(a: [f32; 3], b: [f32; 3], kind: u32) -> Span {
        Span {
            a,
            b,
            kind,
            half_width: 4.,
        }
    }

    fn site(y: f32, yaw: f32, spans: Vec<Span>, blocks: Vec<Block>) -> Simulation {
        let terrain = Terrain {
            x: -100.,
            z: -100.,
            step: 100.,
            cols: 3,
            rows: 3,
            heights: vec![0.; 9],
        };
        let spawn = Point {
            x: 0.,
            y,
            z: 0.,
            yaw,
            pitch: 0.,
            distance: 0.,
            half_width: 4.,
        };
        let mut sim = Simulation::default();
        sim.set_world(Some(Arc::new(BakedMap::new(spawn, spans, blocks, terrain))));
        sim
    }

    #[test]
    #[ignore = "set JH_TEST_MAP to a locally baked district"]
    fn installed_map_drive() {
        use std::io::Read;

        let path = std::env::var_os("JH_TEST_MAP").expect("JH_TEST_MAP");
        let mut bytes = Vec::new();
        // The optional Studio container embeds the same independent driving core.
        use std::io::Seek;
        let mut file = std::fs::File::open(path).unwrap();
        let mut header = [0; 24];
        file.read_exact(&mut header).unwrap();
        let cap = if &header[..8] == b"JHMAP002" {
            let length = u32::from_le_bytes(header[8..12].try_into().unwrap()) as usize;
            assert!(length <= BakedMap::MAX_BYTES);
            length
        } else {
            file.rewind().unwrap();
            BakedMap::MAX_BYTES + 1
        };
        file.take(cap as u64).read_to_end(&mut bytes).unwrap();
        let map = BakedMap::decode(&bytes).expect("valid local map");
        let spawn = map.spawn;
        let mut sim = Simulation::with_setup(Base::B600.setup()).unwrap();
        let practice = sim.track.clone();
        sim.set_world(Some(Arc::new(map)));
        let mut largest_step = 0f32;
        for _ in 0..480 {
            let last = sim.car.y;
            sim.tick(Input {
                gas: 0.7,
                ..Input::default()
            });
            let c = &sim.car;
            assert!(
                [
                    c.x,
                    c.y,
                    c.z,
                    c.yaw,
                    c.pitch,
                    c.roll,
                    c.speed,
                    c.rpm,
                    c.side_speed,
                    c.yaw_rate
                ]
                .into_iter()
                .all(f32::is_finite)
            );
            largest_step = largest_step.max((c.y - last).abs());
        }
        let distance = (sim.car.x - spawn.x).hypot(sim.car.z - spawn.z);
        println!(
            "Local map, 4 s B600, 70% throttle: {distance:.2} m from start, {} contacts, largest height step {largest_step:.3} m",
            sim.contacts
        );
        assert!(distance > 5. && largest_step <= STEP);
        assert_eq!(sim.laps, 0);
        sim.reset();
        assert_eq!(
            (sim.car.x, sim.car.z, sim.car.speed),
            (spawn.x, spawn.z, 0.)
        );
        sim.set_world(None);
        assert!(Arc::ptr_eq(&sim.track, &practice));
        assert_eq!(
            sim.car,
            Simulation::with_setup(Base::B600.setup()).unwrap().car
        );
    }

    #[test]
    fn lower_and_upper_roads_select_distinct_heights_and_tire_surfaces() {
        let spans = vec![
            road([-95., 0., 0.], [95., 0., 0.], 3),
            road([0., 6., -95.], [0., 6., 95.], 1),
            road([-95., 0.3, 0.], [95., 0.3, 0.], 2),
            road([0., 6.2, -95.], [0., 6.2, 95.], 4),
        ];
        for (level, yaw, loose) in [(0., FRAC_PI_2, 1.), (6., 0., 0.)] {
            let mut sim = site(level, yaw, spans.clone(), vec![]);
            sim.teleport(77., 21.);
            for _ in 0..135 {
                assert_eq!(sim.wheel_surfaces(), [loose; 4]);
                sim.tick(Input::default());
                assert_eq!(sim.car.y, level);
                assert_eq!(sim.laps, 0);
            }
            assert!(sim.car.x.hypot(sim.car.z) > 18. && sim.contacts == 0);
            let map = sim.track.map.as_ref().unwrap();
            assert_eq!(map.near_roads(0., 0., 1.).count(), 2);
        }
    }

    #[test]
    fn ramp_joins_and_vehicle_changes_preserve_the_deck() {
        let mut sim = site(
            0.,
            0.,
            vec![
                road([0., 0., 12.], [0., 0., -5.], 0),
                road([0., 0., -5.], [0., 5., -55.], 1),
                road([0., 5., -55.], [0., 5., -95.], 1),
            ],
            vec![],
        );
        sim.teleport(0., 28.);
        for _ in 0..310 {
            sim.tick(Input::default());
            assert!((sim.car.y - ((-sim.car.z - 5.) * 0.1).clamp(0., 5.)).abs() < 0.001);
            if (-50. ..-8.).contains(&sim.car.z) {
                assert!((sim.ground().pitch - 0.1f32.atan()).abs() < 0.001);
                assert!(sim.car.pitch > 0.);
            }
        }
        assert_eq!(sim.car.y, 5.);
        assert_eq!(sim.contacts, 0);
        let pose = (sim.car.x, sim.car.z, sim.car.y);
        sim.select_vehicle(Base::Rally);
        assert_eq!((sim.car.x, sim.car.z, sim.car.y), pose);
        assert_eq!((sim.car.speed, sim.ticks), (0., 0));
        sim.next_destination();
        assert_eq!((sim.car.x, sim.car.z, sim.car.y), (0., 0., 0.));
        assert_eq!(sim.road_kind(), None);
        assert!(sim.posts.is_empty());
        sim.set_world(None);
        assert_eq!(sim.posts.len(), sim.track.district.posts.len());
        assert!(sim.track.map.is_none() && !sim.posts.is_empty());
        sim.next_destination();
        assert_eq!(sim.road_kind(), Some(crate::RoadKind::Mile));
    }

    #[test]
    fn deck_and_map_edges_retain_the_car_through_contact() {
        for (y, end) in [(0., 100.), (6., 4.)] {
            let mut sim = site(
                y,
                FRAC_PI_2,
                vec![road([0., y, 80.], [0., y, -80.], 1)],
                vec![],
            );
            sim.teleport(0., 58.);
            for _ in 0..380 {
                sim.tick(Input::default());
                assert!(sim.car.x < end - 2.);
                assert_eq!(sim.car.y, y);
            }
            assert!(sim.car.x > end - 2.5 && sim.car.speed.abs() < 0.01);
            assert_eq!(sim.contacts, 1);
        }
    }

    #[test]
    fn solid_blocks_use_their_rotated_extent_and_vertical_interval() {
        for kind in [0, 1] {
            let yaw = 0.72f32;
            let (s, k) = yaw.sin_cos();
            let block = |d: f32, y: f32, kind| Block {
                center: [s * d, y, -k * d],
                half: [2., 1., 0.6],
                yaw,
                kind,
                color: 0,
            };
            let blocks = vec![
                block(4., 1., 2),
                block(6., 3.5, 0),
                block(9., -1.2, 1),
                block(13., 1., kind),
            ];
            let mut sim = site(0., yaw, vec![], blocks);
            sim.teleport(0., 38.);
            for _ in 0..120 {
                sim.tick(Input::default());
            }
            assert!((sim.car.x.hypot(sim.car.z) - (13. - 0.6 - 2.1)).abs() < 0.01);
            assert_eq!(sim.contacts, 1);
            assert!(sim.car.speed.abs() < 0.001);
            sim.reset();
            assert_eq!((sim.contacts, sim.ticks), (0, 0));
        }
    }

    #[test]
    fn spatial_queries_agree_with_a_full_scan_across_negative_coordinates() {
        let spans: Vec<_> = (-150..155)
            .map(|i| {
                let x = i as f32;
                let z = (i * 7 % 55) as f32;
                road([x, 0., z], [x + 3., 0., z + 18.], i32::abs(i % 5) as u32)
            })
            .collect();
        let sim = site(0., 0., spans, vec![]);
        let map = sim.track.map.as_ref().unwrap();
        for i in -70..75 {
            let x = i as f32;
            let z = (i * 3 % 12) as f32;
            let all = map
                .spans
                .iter()
                .filter(|s| {
                    matches!(s.kind, 0 | 1 | 3) && s.project(x, z).distance < s.half_width + 8.00001
                })
                .count();
            assert_eq!(map.near_roads(x, z, 8.).count(), all);
        }
    }
}
