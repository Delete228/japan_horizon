// SPDX-License-Identifier: GPL-3.0-only
//! Local Studio geometry. A session pins the open file so replacing the installed
//! district cannot mix a new set of models with the previous driving surfaces.
use crate::Vertex;
use flate2::{Decompress, FlushDecompress, Status};
use glam::Vec3;
use simulation::BakedMap;
use std::{
    fs::File,
    io::{Read, Seek, SeekFrom},
    path::Path,
    sync::{Arc, Mutex},
};

const MAX_INDEX: usize = 16 << 20;
const MAX_RAW: usize = 16 << 20;
const MAX_COMPRESSED: usize = 17 << 20;
const GROUP_BYTES: usize = 80;
const VERTEX_BYTES: usize = 20;

#[derive(Debug)]
pub struct StudioMap {
    file: Mutex<File>,
    pub(crate) models: Vec<Building>,
}

#[derive(Debug)]
pub(crate) struct Building {
    pub(crate) center: [f32; 3],
    pub(crate) top: f32,
    pub(crate) radius: f32,
    pub(crate) first: usize,
    pub(crate) count: usize,
    pub(crate) cuts: Vec<[f32; 7]>,
    pub(crate) vertices: [usize; 3],
    yaw: f32,
    levels: [Level; 3],
}

#[derive(Clone, Copy, Default, Debug)]
struct Level {
    offset: u64,
    compressed: usize,
    raw: usize,
}

struct Reader<'a>(&'a [u8]);

impl<'a> Reader<'a> {
    fn take(&mut self, len: usize) -> Result<&'a [u8], &'static str> {
        let (data, rest) = self
            .0
            .split_at_checked(len)
            .ok_or("Truncated Studio data")?;
        self.0 = rest;
        Ok(data)
    }

    fn word(&mut self) -> Result<u32, &'static str> {
        Ok(u32::from_le_bytes(self.take(4)?.try_into().unwrap()))
    }

    fn count(&mut self) -> Result<usize, &'static str> {
        Ok(self.word()? as usize)
    }

    fn number(&mut self, low: f32, high: f32) -> Result<f32, &'static str> {
        let value = f32::from_bits(self.word()?);
        (low..=high)
            .contains(&value)
            .then_some(value)
            .ok_or("Invalid Studio number")
    }

    fn center(&mut self) -> Result<[f32; 3], &'static str> {
        Ok([
            self.number(-4096., 4096.)?,
            self.number(-500., 5000.)?,
            self.number(-4096., 4096.)?,
        ])
    }
}

fn read(file: &mut File, len: usize) -> Result<Vec<u8>, &'static str> {
    let mut data = vec![0; len];
    file.read_exact(&mut data)
        .map_err(|_| "Cannot read complete district")?;
    Ok(data)
}

impl StudioMap {
    /// Read only the driving map and range index here. Workers verify each
    /// zlib stream and its contents when that level of detail is requested.
    pub fn open(path: &Path) -> Result<(BakedMap, Option<Arc<Self>>), &'static str> {
        let mut file = File::open(path).map_err(|_| "Cannot open the local map")?;
        let info = file.metadata().map_err(|_| "Cannot check the local map")?;
        if !info.is_file() {
            return Err("Expected a regular local map file");
        }
        let magic = read(&mut file, 8)?;
        if magic == b"JHMAP001" || magic == b"JHMAP003" {
            let limit = if magic == b"JHMAP003" {
                BakedMap::MAX_BYTES
            } else {
                BakedMap::LEGACY_MAX_BYTES
            };
            if info.len() > limit as u64 {
                return Err("Oversized driving map");
            }
            file.rewind().map_err(|_| "Cannot rewind the local map")?;
            return Ok((
                BakedMap::decode(&read(&mut file, info.len() as usize)?)?,
                None,
            ));
        }
        if info.len() > 4u64 << 30 {
            return Err("Studio district exceeds 4 GiB");
        }
        if magic != b"JHMAP002" {
            return Err("Unsupported map");
        }
        let header = read(&mut file, 16)?;
        let mut header = Reader(&header);
        let core_len = header.count()?;
        let index_len = header.count()?;
        let checksum = header.word()?;
        let count = header.count()?;
        if core_len > BakedMap::LEGACY_MAX_BYTES
            || index_len > MAX_INDEX
            || count > 64_000
            || count * 68 > index_len
        {
            return Err("Invalid Studio header");
        }
        let start = (24 + core_len + index_len) as u64;
        if start > info.len() {
            return Err("Truncated Studio header");
        }
        let core = read(&mut file, core_len)?;
        if !core.starts_with(b"JHMAP001") {
            return Err("Invalid Studio driving core");
        }
        let map = BakedMap::decode(&core)?;
        drop(core);
        let index = read(&mut file, index_len)?;
        if crc32fast::hash(&index) != checksum {
            return Err("Studio index checksum mismatch");
        }
        let models = directory(&index, count, &map, start, info.len())?;
        Ok((
            map,
            Some(Arc::new(Self {
                file: Mutex::new(file),
                models,
            })),
        ))
    }

    /// Decode outside the file lock so other workers can start their reads.
    pub(crate) fn decode(&self, id: usize, lod: usize) -> Result<Vec<Vertex>, &'static str> {
        let building = self.models.get(id).ok_or("Unknown Studio building")?;
        let level = building.levels.get(lod).ok_or("Unknown Studio level")?;
        let compressed = {
            let mut file = self.file.lock().map_err(|_| "Studio reader unavailable")?;
            file.seek(SeekFrom::Start(level.offset))
                .map_err(|_| "Cannot seek to Studio model")?;
            read(&mut file, level.compressed)?
        };
        let mut data = vec![0; level.raw + 1];
        let mut codec = Decompress::new(true);
        let status = codec
            .decompress(&compressed, &mut data, FlushDecompress::Finish)
            .map_err(|_| "Invalid Studio stream")?;
        if status != Status::StreamEnd
            || codec.total_in() != level.compressed as u64
            || codec.total_out() != level.raw as u64
        {
            return Err("Studio stream length mismatch");
        }
        drop(compressed);
        decode_groups(&data[..level.raw], building, building.vertices[lod])
    }
}

fn directory(
    bytes: &[u8],
    count: usize,
    map: &BakedMap,
    mut offset: u64,
    end: u64,
) -> Result<Vec<Building>, &'static str> {
    let mut index = Reader(bytes);
    let mut models = Vec::with_capacity(count);
    let mut unclaimed: Vec<_> = map.blocks.iter().map(|b| b.kind == 0).collect();
    let mut remaining_cuts = 64_000;
    for _ in 0..count {
        let center = index.center()?;
        let yaw = index.number(-6.29, 6.29)?;
        let radius = index.number(f32::MIN_POSITIVE, 2048.)?;
        let first = index.count()?;
        let count = index.count()?;
        let cut_count = index.count()?;
        if first > map.blocks.len()
            || count > map.blocks.len() - first
            || cut_count > 4096
            || cut_count > remaining_cuts
        {
            return Err("Invalid Studio block range");
        }
        remaining_cuts -= cut_count;
        let mut top = center[1];
        let range = first..first + count;
        for (b, free) in map.blocks[range.clone()].iter().zip(&mut unclaimed[range]) {
            if !std::mem::take(free) {
                return Err("Invalid or duplicate Studio block");
            }
            top = top.max(b.center[1] + b.half[1]);
        }
        let mut cuts = Vec::with_capacity(cut_count);
        for _ in 0..cut_count {
            let [x, y, z] = index.center()?;
            cuts.push([
                x,
                y,
                z,
                index.number(f32::MIN_POSITIVE, 512.)?,
                index.number(f32::MIN_POSITIVE, 512.)?,
                index.number(f32::MIN_POSITIVE, 512.)?,
                index.number(-6.29, 6.29)?,
            ]);
        }
        let mut levels = [Level::default(); 3];
        let mut vertices = [0; 3];
        for (level, n) in levels.iter_mut().zip(&mut vertices) {
            let compressed = index.count()?;
            let raw = index.count()?;
            *n = index.count()?;
            // Bound counts before multiplying. The residue must consist of
            // complete headers, with at least one triangle per material.
            if !(1..=MAX_COMPRESSED).contains(&compressed)
                || raw > MAX_RAW
                || *n > raw / VERTEX_BYTES
                || !n.is_multiple_of(3)
            {
                return Err("Invalid Studio level sizes");
            }
            let headers = raw - *n * VERTEX_BYTES;
            if !headers.is_multiple_of(GROUP_BYTES)
                || !(1..=*n / 3).contains(&(headers / GROUP_BYTES))
            {
                return Err("Invalid Studio group sizes");
            }
            *level = Level {
                offset,
                compressed,
                raw,
            };
            offset += compressed as u64;
        }
        models.push(Building {
            center,
            top: top + 10.,
            radius,
            first,
            count,
            cuts,
            vertices,
            yaw,
            levels,
        });
    }
    if !index.0.is_empty() || offset != end || unclaimed.contains(&true) {
        return Err("Incomplete Studio directory");
    }
    Ok(models)
}

fn material(bytes: &[u8]) -> Result<u32, &'static str> {
    let n = bytes
        .iter()
        .position(|&byte| byte == 0)
        .ok_or("Unterminated material name")?;
    if n == 0 || bytes[n..].iter().any(|&v| v != 0) {
        return Err("Invalid material padding");
    }
    let name = std::str::from_utf8(&bytes[..n]).map_err(|_| "Invalid material name")?;
    if name == "SOLID" {
        return Ok(0);
    }
    jh_art::SLOTS
        .iter()
        .position(|&(slot, _)| {
            slot == name
                || (name.as_bytes()[0].is_ascii_lowercase()
                    && slot
                        .strip_prefix("KIT_")
                        .is_some_and(|suffix| suffix.eq_ignore_ascii_case(name)))
        })
        .map(|i| i as u32 + 1)
        .ok_or("Unknown Studio material")
}

fn srgb(linear: f32) -> f32 {
    if linear <= 0.0031308 {
        12.92 * linear
    } else {
        1.055 * linear.powf(1. / 2.4) - 0.055
    }
}

fn decode_groups(
    bytes: &[u8],
    building: &Building,
    expected: usize,
) -> Result<Vec<Vertex>, &'static str> {
    let mut reader = Reader(bytes);
    let (s, c) = building.yaw.sin_cos();
    let center = Vec3::from(building.center);
    let mut result = Vec::with_capacity(expected);
    while !reader.0.is_empty() {
        let material = material(reader.take(64)?)?;
        let tint = [
            reader.number(0., 1.)?,
            reader.number(0., 1.)?,
            reader.number(0., 1.)?,
        ]
        .map(srgb);
        let count = reader.count()?;
        if count == 0 || !count.is_multiple_of(3) || count > expected - result.len() {
            return Err("Invalid Studio triangle count");
        }
        let mut point = || -> Result<_, &'static str> {
            let x = reader.number(-4096., 4096.)?;
            let y = reader.number(-4096., 4096.)?;
            let z = reader.number(-4096., 4096.)?;
            // Studio and the PNG loader both start UVs at the top left.
            let uv = [
                reader.number(-65536., 65536.)?,
                reader.number(-65536., 65536.)?,
            ];
            Ok((center + Vec3::new(c * x - s * z, y, s * x + c * z), uv))
        };
        for _ in 0..count / 3 {
            let triangle = [point()?, point()?, point()?];
            let [a, b, c] = triangle.map(|(position, _)| position);
            let normal = (b - a).cross(c - a).normalize_or_zero();
            // Viewer axes are east, north, up. Here +Z points south.
            let light = 0.82 + normal.dot(Vec3::new(0.06, 0.30, 0.15));
            let color = tint.map(|v| v * light);
            result.extend(triangle.map(|(p, uv)| Vertex {
                p: p.to_array(),
                color,
                layer: 1,
                uv,
                material,
            }));
        }
    }
    if result.len() != expected {
        return Err("Incomplete Studio geometry");
    }
    Ok(result)
}

#[cfg(test)]
mod tests {
    use super::*;
    use flate2::{Compression, write::ZlibEncoder};
    use std::{
        io::Write,
        sync::atomic::{AtomicU32, Ordering},
    };

    fn open(bytes: &[u8]) -> Result<(BakedMap, Option<Arc<StudioMap>>), &'static str> {
        static ID: AtomicU32 = AtomicU32::new(0);
        let path = std::env::temp_dir().join(format!(
            "jh-studio-{}-{}.jhmap",
            std::process::id(),
            ID.fetch_add(1, Ordering::Relaxed)
        ));
        File::create_new(&path).unwrap().write_all(bytes).unwrap();
        let result = StudioMap::open(&path);
        std::fs::remove_file(path).unwrap();
        result
    }

    fn core() -> Vec<u8> {
        let mut bytes = b"JHMAP0010000".to_vec();
        let info = br#"{"schema":"jh.local_map.v1","studio":"test","result":"test","region":"tokyo","sources":{}}"#;
        bytes.extend((info.len() as u32).to_le_bytes());
        bytes.extend(info);
        bytes.extend([-10f32, -10., 20.].map(f32::to_le_bytes).concat());
        bytes.extend([2u32, 2, 1, 1].map(u32::to_le_bytes).concat());
        bytes.extend(
            [
                0f32, 2., 0., 0., 0., 4., 2., 2., 2., 2., 0., 2., 5., 0., 2., -5., 4.,
            ]
            .map(f32::to_le_bytes)
            .concat(),
        );
        bytes.extend(0u32.to_le_bytes());
        bytes.extend(
            [6f32, 4., 6., 1., 2., 1., 0.]
                .map(f32::to_le_bytes)
                .concat(),
        );
        bytes.extend([0u8; 8]);
        let crc = crc32fast::hash(&bytes[12..]);
        bytes[8..12].copy_from_slice(&crc.to_le_bytes());
        bytes
    }

    #[test]
    fn standalone_road_mesh_has_no_studio_archive() {
        let mut data = core();
        data[..8].copy_from_slice(b"JHMAP003");
        let version = data.windows(3).position(|w| w == b".v1").unwrap();
        data[version + 2] = b'3';
        // Turn the fixture's obstacle into a support.
        let end = data.len();
        data[end - 4..].copy_from_slice(&1u32.to_le_bytes());
        data.extend(1u32.to_le_bytes());
        data.extend(
            [-4f32, 2., 4., 4., 2., 4., 0., 2., -5.]
                .map(f32::to_le_bytes)
                .concat(),
        );
        data.extend([1u32, 0].map(u32::to_le_bytes).concat());
        let crc = crc32fast::hash(&data[12..]);
        data[8..12].copy_from_slice(&crc.to_le_bytes());
        let (map, studio) = open(&data).unwrap();
        assert!(studio.is_none());
        assert_eq!(map.triangles.len(), 1);
        assert_eq!(map.triangles[0].points[2], [0., 2., -5.]);
        assert_eq!(map.blocks[0].kind, 1);
        assert!(open(&data[..data.len() - 1]).is_err());
        let mut wrapped = b"JHMAP002".to_vec();
        wrapped.extend([data.len() as u32, 0, 0, 0].map(u32::to_le_bytes).concat());
        wrapped.extend(data);
        assert!(matches!(open(&wrapped), Err("Invalid Studio driving core")));
    }

    fn triangle() -> Vec<u8> {
        let mut raw = b"SOLID".to_vec();
        raw.resize(64, 0);
        raw.extend([1f32, 0., 0.].map(f32::to_le_bytes).concat());
        raw.extend(3u32.to_le_bytes());
        raw.extend(
            [0f32, 0., 0., 0., 1., 1., 0., 0., 1., 1., 0., 1., 0., 0., 0.]
                .map(f32::to_le_bytes)
                .concat(),
        );
        raw
    }

    fn package() -> Vec<u8> {
        let mut index = [6., 2., 6., std::f32::consts::FRAC_PI_2, 4.]
            .map(f32::to_le_bytes)
            .concat();
        index.extend([0u32, 1, 1].map(u32::to_le_bytes).concat());
        index.extend(
            [6f32, 2., 6., 1., 1., 1., 0.]
                .map(f32::to_le_bytes)
                .concat(),
        );
        let mut payload = Vec::new();
        for n in [3, 2, 1] {
            let raw = triangle().repeat(n);
            let mut zlib = ZlibEncoder::new(Vec::new(), Compression::fast());
            zlib.write_all(&raw).unwrap();
            let compressed = zlib.finish().unwrap();
            index.extend(
                [compressed.len() as u32, raw.len() as u32, 3 * n as u32]
                    .map(u32::to_le_bytes)
                    .concat(),
            );
            payload.extend(compressed);
        }
        let mut bytes = b"JHMAP002".to_vec();
        let map = core();
        bytes.extend(
            [
                map.len() as u32,
                index.len() as u32,
                crc32fast::hash(&index),
                1,
            ]
            .map(u32::to_le_bytes)
            .concat(),
        );
        bytes.extend(map);
        bytes.extend(index);
        bytes.extend(payload);
        bytes
    }

    #[test]
    fn legacy_and_indexed_maps_load_and_levels_seek_independently() {
        assert!(open(&core()).unwrap().1.is_none());
        let (map, studio) = open(&package()).unwrap();
        assert!(map.tokyo());
        let studio = studio.unwrap();
        let model = &studio.models[0];
        assert_eq!(model.top, 16.);
        assert_eq!(model.cuts.len(), 1);
        assert_eq!(model.vertices, [9, 6, 3]);
        for lod in [2, 0, 1] {
            let vertices = studio.decode(0, lod).unwrap();
            assert_eq!(vertices.len(), model.vertices[lod]);
            assert_eq!(vertices[1].p, [6., 2., 7.]);
            assert_eq!(vertices[2].p, [6., 3., 6.]);
            assert_eq!(vertices[0].uv, [0., 1.]);
            assert_eq!(vertices[0].material, 0);
            assert_eq!(vertices[0].layer, 1);
            assert!((vertices[0].color[0] - 0.76).abs() < 0.001);
        }
        assert!(studio.decode(1, 0).is_err());
        assert!(studio.decode(0, 3).is_err());
    }

    #[test]
    fn reject_bad_index_at_open_and_bad_stream_on_demand() {
        let mut bytes = package();
        assert!(open(&bytes[..bytes.len() - 1]).is_err());
        bytes.push(0);
        assert!(open(&bytes).is_err());
        bytes.pop();
        *bytes.last_mut().unwrap() ^= 1;
        let studio = open(&bytes).unwrap().1.unwrap();
        assert!(studio.decode(0, 0).is_ok());
        assert!(studio.decode(0, 2).is_err());
        let start = 24 + core().len();
        bytes[start + 24] = 0;
        assert!(matches!(
            open(&bytes),
            Err("Studio index checksum mismatch")
        ));
        let crc = crc32fast::hash(&bytes[start..start + 96]);
        bytes[16..20].copy_from_slice(&crc.to_le_bytes());
        assert!(matches!(open(&bytes), Err("Incomplete Studio directory")));
    }

    #[test]
    fn reject_unsafe_geometry_and_unknown_materials() {
        let studio = open(&package()).unwrap().1.unwrap();
        for (offset, value) in [
            (0, 1),
            (60, 1),
            (64, 2f32.to_bits()),
            (76, u32::MAX),
            (80, f32::NAN.to_bits()),
            (92, f32::INFINITY.to_bits()),
        ] {
            let mut raw = triangle();
            raw[offset..offset + 4].copy_from_slice(&value.to_le_bytes());
            assert!(decode_groups(&raw, &studio.models[0], 3).is_err());
        }
        let slot = material(b"window_01\0").unwrap();
        assert!(slot > 0);
        assert_eq!(slot, material(b"KIT_WINDOW_01\0").unwrap());
    }
}
