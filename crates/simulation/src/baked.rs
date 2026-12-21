//! Immutable, bounded local district. The client supplies bytes outside the fixed step.
use super::{MapIndex, MapTriangle, Point};

#[derive(Clone, Debug)]
pub struct BakedMap {
    pub spawn: Point,
    /// Empty for legacy maps. A triangle district uses spans only for its minimap.
    pub triangles: Vec<MapTriangle>,
    pub spans: Vec<Span>,
    pub blocks: Vec<Block>,
    pub terrain: Terrain,
    pub index: MapIndex,
    tokyo: bool,
}

/// World XYZ meters. Kinds 0, 1, 2, 3, 4 are street, raised road, rail, loose road, water.
#[derive(Clone, Copy, Debug)]
pub struct Span {
    pub a: [f32; 3],
    pub b: [f32; 3],
    pub half_width: f32,
    pub kind: u32,
}

/// Clockwise yaw about up, RGB packed as 0xRRGGBB. Building, support or decoration.
#[derive(Clone, Copy, Debug)]
pub struct Block {
    pub center: [f32; 3],
    pub half: [f32; 3],
    pub yaw: f32,
    pub color: u32,
    pub kind: u32,
}

#[derive(Clone, Debug)]
pub struct Terrain {
    pub x: f32,
    pub z: f32,
    pub step: f32,
    pub cols: usize,
    pub rows: usize,
    pub heights: Vec<f32>,
}

impl Terrain {
    /// Match the triangle diagonal used by the game mesh and offline road sampler.
    pub fn height(&self, x: f32, z: f32) -> f32 {
        let at = |v: f32, n: usize| {
            let coord = (v / self.step).clamp(0., (n - 1) as f32);
            let i = (coord as usize).min(n - 2);
            (i, coord - i as f32)
        };
        let (i, u) = at(x - self.x, self.cols);
        let (j, v) = at(z - self.z, self.rows);
        let a = j * self.cols + i;
        let h = &self.heights;
        let b = a + self.cols;
        if u + v <= 1. {
            h[a] + (h[a + 1] - h[a]) * u + (h[b] - h[a]) * v
        } else {
            h[b + 1] + (h[b] - h[b + 1]) * (1. - u) + (h[a + 1] - h[b + 1]) * (1. - v)
        }
    }
}

impl BakedMap {
    pub const LEGACY_MAX_BYTES: usize = 16 * 1024 * 1024;
    pub const MAX_BYTES: usize = 96 * 1024 * 1024;

    pub fn new(spawn: Point, spans: Vec<Span>, blocks: Vec<Block>, terrain: Terrain) -> Self {
        Self::with_triangles(spawn, spans, blocks, terrain, Vec::new())
    }

    /// Build a spatial index for trusted, in-memory geometry. Decode files with `decode`.
    pub fn with_triangles(
        spawn: Point,
        spans: Vec<Span>,
        blocks: Vec<Block>,
        terrain: Terrain,
        triangles: Vec<MapTriangle>,
    ) -> Self {
        Self::try_with_triangles(spawn, spans, blocks, terrain, triangles)
            .expect("Trusted geometry exceeds pavement limits")
    }

    fn try_with_triangles(
        spawn: Point,
        spans: Vec<Span>,
        blocks: Vec<Block>,
        terrain: Terrain,
        triangles: Vec<MapTriangle>,
    ) -> Result<Self, &'static str> {
        let mut index = MapIndex::new(&spans, &blocks, &terrain);
        index.index_triangles(&triangles)?;
        Ok(Self {
            spawn,
            triangles,
            spans,
            blocks,
            terrain,
            index,
            tokyo: false,
        })
    }
}

struct Reader<'a>(&'a [u8]);

impl<'a> Reader<'a> {
    fn take(&mut self, n: usize) -> Result<&'a [u8], &'static str> {
        let (front, rest) = self.0.split_at_checked(n).ok_or("Truncated map")?;
        self.0 = rest;
        Ok(front)
    }

    fn word(&mut self) -> Result<u32, &'static str> {
        Ok(u32::from_le_bytes(self.take(4)?.try_into().unwrap()))
    }

    fn number(&mut self, lo: f32, hi: f32) -> Result<f32, &'static str> {
        let v = f32::from_bits(self.word()?);
        (lo..=hi)
            .contains(&v)
            .then_some(v)
            .ok_or("Invalid map coordinate")
    }

    fn xyz(&mut self) -> Result<[f32; 3], &'static str> {
        Ok([
            self.number(-4096., 4096.)?,
            self.number(-500., 5000.)?,
            self.number(-4096., 4096.)?,
        ])
    }
}

impl BakedMap {
    pub fn tokyo(&self) -> bool {
        self.tokyo
    }

    /// Local JHMAP001 or JHMAP003 core. Check dimensions before allocating arrays.
    pub fn decode(bytes: &[u8]) -> Result<Self, &'static str> {
        let mut r = Reader(bytes);
        let mesh = match r.take(8)? {
            b"JHMAP001" if bytes.len() <= Self::LEGACY_MAX_BYTES => false,
            b"JHMAP003" if bytes.len() <= Self::MAX_BYTES => true,
            _ => return Err("Unsupported map"),
        };
        if r.word()? != crc32fast::hash(r.0) {
            return Err("Map checksum mismatch");
        }
        let len = r.word()? as usize;
        if len > 1_048_576 {
            return Err("Oversized manifest");
        }
        let info: serde_json::Value =
            serde_json::from_slice(r.take(len)?).map_err(|_| "Invalid manifest")?;
        let schema = if mesh {
            "jh.local_map.v3"
        } else {
            "jh.local_map.v1"
        };
        if info["schema"] != schema
            || !info["sources"].is_object()
            || !info["studio"].is_string()
            || !info["result"].is_string()
        {
            return Err("Unknown map provenance");
        }
        let x = r.number(-3000., 0.)?;
        let z = r.number(-3000., 0.)?;
        let step = r.number(2., 32.)?;
        let cols = r.word()? as usize;
        let rows = r.word()? as usize;
        let ns = r.word()? as usize;
        let nb = r.word()? as usize;
        if !(2..=513).contains(&cols)
            || !(2..=513).contains(&rows)
            || ns > if mesh { 240_000 } else { 120_000 }
            || (!mesh && ns == 0)
            || nb > 64_000
        {
            return Err("Invalid map sizes");
        }
        let prefix = 24 + cols * rows * 4 + ns * 32 + nb * 36;
        if mesh {
            let mut header = Reader(r.0.get(prefix..).ok_or("Truncated core")?);
            let count = header.word()? as usize;
            if !(1..=2_000_000).contains(&count) || header.0.len() != count * 44 {
                return Err("Invalid triangle count");
            }
        } else if r.0.len() != prefix {
            return Err("Invalid map sizes");
        }
        let [sx, sy, sz] = r.xyz()?;
        let spawn = Point {
            x: sx,
            y: sy,
            z: sz,
            yaw: r.number(-6.29, 6.29)?,
            pitch: r.number(-1., 1.)?,
            distance: 0.,
            half_width: r.number(1., 32.)?,
        };
        let right = x + (cols - 1) as f32 * step;
        let bottom = z + (rows - 1) as f32 * step;
        if right > 3000.
            || bottom > 3000.
            || !(x + 3. ..=right - 3.).contains(&sx)
            || !(z + 3. ..=bottom - 3.).contains(&sz)
        {
            return Err("Invalid map extent or start");
        }
        let heights = (0..cols * rows)
            .map(|_| r.number(-500., 4500.))
            .collect::<Result<_, _>>()?;
        let terrain = Terrain {
            x,
            z,
            step,
            cols,
            rows,
            heights,
        };
        let mut spans = Vec::with_capacity(ns);
        let mut on_road = false;
        for _ in 0..ns {
            let a = r.xyz()?;
            let b = r.xyz()?;
            let half_width = r.number(0.1, 32.)?;
            let kind = r.word()?;
            let dx = b[0] - a[0];
            let dz = b[2] - a[2];
            let length = dx.hypot(dz);
            if kind > 4 || !(0.01..=256.).contains(&length) {
                return Err("Invalid road or rail section");
            }
            if !mesh && matches!(kind, 0 | 3) {
                let t = (((sx - a[0]) * dx + (sz - a[2]) * dz) / (length * length)).clamp(0., 1.);
                on_road |= (a[0] + dx * t - sx).hypot(a[2] + dz * t - sz) < 0.1
                    && (a[1] + (b[1] - a[1]) * t - sy).abs() < 0.1
                    && half_width >= 1.5;
            }
            spans.push(Span {
                a,
                b,
                half_width,
                kind,
            });
        }
        if !mesh && (!on_road || (terrain.height(sx, sz) - sy).abs() > 0.8) {
            return Err("Start is off the road");
        }
        let mut blocks = Vec::with_capacity(nb);
        for _ in 0..nb {
            let center = r.xyz()?;
            let half = [
                r.number(0.02, 512.)?,
                r.number(0.02, 512.)?,
                r.number(0.02, 512.)?,
            ];
            let yaw = r.number(-6.29, 6.29)?;
            let color = r.word()?;
            let kind = r.word()?;
            if color > 0xffffff || kind > 2 || (mesh && kind != 1) {
                return Err("Invalid map object");
            }
            let (s, c) = yaw.sin_cos();
            let (dx, dz) = (sx - center[0], sz - center[2]);
            if kind < 2
                && center[1] + half[1] > sy
                && center[1] - half[1] < sy + 2.5
                && (dx * c + dz * s).abs() < half[0] + 2.6
                && (dz * c - dx * s).abs() < half[2] + 2.6
            {
                return Err("Obstructed start");
            }
            blocks.push(Block {
                center,
                half,
                yaw,
                color,
                kind,
            });
        }
        let mut triangles = Vec::new();
        if mesh {
            let count = r.word()? as usize;
            triangles.reserve_exact(count);
            for _ in 0..count {
                let triangle = MapTriangle {
                    points: [r.xyz()?, r.xyz()?, r.xyz()?],
                    owner: r.word()?,
                    kind: r.word()?,
                };
                if triangle.owner == 0
                    || triangle.kind > 19
                    || (triangle.kind <= 3 && triangle.twice_area().abs() <= 1e-8)
                {
                    return Err("Invalid map triangle");
                }
                triangles.push(triangle);
            }
        }
        let mut map = Self::try_with_triangles(spawn, spans, blocks, terrain, triangles)?;
        if mesh
            && map
                .support_at(sx, sy, sz, None)
                .is_none_or(|(_, y, _)| (y - sy).abs() > 0.1)
        {
            return Err("Start is off the pavement");
        }
        map.tokyo = info["region"] == "tokyo";
        Ok(map)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn bytes() -> Vec<u8> {
        let mut data = b"JHMAP0010000".to_vec();
        let meta=br#"{"schema":"jh.local_map.v1","studio":"test","result":"test","region":"tokyo","sources":{}}"#;
        data.extend((meta.len() as u32).to_le_bytes());
        data.extend(meta);
        data.extend([-10f32, -10., 20.].map(f32::to_le_bytes).concat());
        data.extend([2u32, 2, 1, 0].map(u32::to_le_bytes).concat());
        data.extend(
            [
                0f32, 2., 0., 0., 0., 4., 2., 2., 2., 3., 0., 2., 5., 0., 2., -5., 4.,
            ]
            .map(f32::to_le_bytes)
            .concat(),
        );
        data.extend(0u32.to_le_bytes());
        checksum(&mut data);
        data
    }
    fn checksum(data: &mut [u8]) {
        let crc = crc32fast::hash(&data[12..]);
        data[8..12].copy_from_slice(&crc.to_le_bytes());
    }
    fn mesh_bytes() -> Vec<u8> {
        let mut data = bytes();
        data[7] = b'3';
        let schema = data.windows(2).position(|p| p == b"v1").unwrap();
        data[schema + 1] = b'3';
        // Elevated spawn with pavement under it but deliberately no map cue.
        let n = data.len();
        data[n - 80..n - 76].copy_from_slice(&0u32.to_le_bytes());
        data[n - 68..n - 64].copy_from_slice(&8f32.to_le_bytes());
        data.truncate(n - 32);
        data.extend(1u32.to_le_bytes());
        data.extend(
            [-5f32, 8., -5., 5., 8., -5., 0., 8., 5.]
                .map(f32::to_le_bytes)
                .concat(),
        );
        data.extend(14u32.to_le_bytes());
        data.extend(1u32.to_le_bytes());
        checksum(&mut data);
        data
    }

    #[test]
    fn triangle_core_requires_valid_sizes_owners_and_road_start() {
        let data = mesh_bytes();
        let map = BakedMap::decode(&data).unwrap();
        assert!(map.spans.is_empty() && map.tokyo());
        assert_eq!(map.support_at(0., 8., 0., None), Some((14, 8., [0., 0.])));
        let n = data.len();
        for (at, word) in [
            (n - 48, u32::MAX),
            (n - 48, 0),
            (n - 44, f32::NAN.to_bits()),
            (n - 8, 0),
            (n - 4, 20),
            (n - 4, 4),
            (n - 12, (-5f32).to_bits()),
            (n - 84, 3f32.to_bits()),
        ] {
            let mut bad = data.clone();
            bad[at..at + 4].copy_from_slice(&word.to_le_bytes());
            checksum(&mut bad);
            assert!(
                BakedMap::decode(&bad).is_err(),
                "invalid word {word} at {at}"
            );
        }
        let mut corrupt = data.clone();
        corrupt[n - 1] ^= 1;
        assert!(BakedMap::decode(&corrupt).is_err());
        for k in 16..n {
            let mut short = data[..k].to_vec();
            checksum(&mut short);
            assert!(BakedMap::decode(&short).is_err(), "size {k}");
        }
    }

    #[test]
    fn reject_unbounded_local_contact_searches_even_with_a_valid_crc() {
        for distinct in [false, true] {
            let mut data = mesh_bytes();
            let n = data.len();
            let count: u32 = if distinct { 33 } else { 1025 };
            data[n - 48..n - 44].copy_from_slice(&count.to_le_bytes());
            let mut triangle = data[n - 44..].to_vec();
            for i in 1..count {
                if distinct {
                    triangle[36..40].copy_from_slice(&(14 + i).to_le_bytes());
                }
                data.extend_from_slice(&triangle);
            }
            checksum(&mut data);
            assert!(BakedMap::decode(&data).is_err());
        }
    }

    #[test]
    fn decode_checks_dimensions_damage_ground_and_start() {
        let mut data = bytes();
        let map = BakedMap::decode(&data).unwrap();
        assert!(map.tokyo());
        assert_eq!(map.terrain.height(5., 5.), 2.5);
        assert_eq!(map.terrain.height(500., 500.), 3.);
        for i in 0..data.len() {
            assert!(BakedMap::decode(&data[..i]).is_err());
        }
        let n = data.len();
        for (offset, value) in [
            (n - 4, 2),
            (n - 32, f32::NAN.to_bits()),
            (n - 72, 8f32.to_bits()),
            (n - 80, u32::MAX),
        ] {
            let mut bad = data.clone();
            bad[offset..offset + 4].copy_from_slice(&value.to_le_bytes());
            checksum(&mut bad);
            assert!(BakedMap::decode(&bad).is_err());
        }
        data[20] ^= 1;
        assert!(BakedMap::decode(&data).is_err());
    }
}
