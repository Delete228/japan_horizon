//! Embedded starter art. Importers and filesystem access exist only for authors and builds.
use bytemuck::{Pod, Zeroable};

#[cfg(feature = "authoring")]
mod author;
#[cfg(feature = "authoring")]
pub use author::{fingerprint, load, load_glb, pack};

pub const SIZE: u32 = 256;
pub const BRAKE_LIGHT: u32 = u32::MAX;
// The first four slots retain the order of JHA1 packs and existing GLB directories.
pub const VEHICLES: [&str; 5] = ["b600", "supercar", "suv", "drift", "rally"];
const B600: usize = 0;
const RALLY: usize = 4;

/// Rally and B600 have identical hubs and share the original editable starter mesh.
pub fn template_name(slot: usize) -> &'static str {
    VEHICLES[if slot == RALLY { B600 } else { slot }]
}

pub const STYLES: [&str; 3] = ["electric", "old_town", "rural"];
pub const PROP: &str = "props/vending_machine/model.glb";

// Source order is also the layer order in each mip. Zero is solid white.
macro_rules! layers {
    ($($slot:ident => $path:literal),+ $(,)?) => {
        #[allow(non_camel_case_types, clippy::upper_case_acronyms)]
        enum Slot { $($slot),+ }
        $(pub const $slot:u32 = Slot::$slot as u32 + 1;)+
        pub const SLOTS: &[(&str,&str)] = &[$((stringify!($slot), $path)),+];
        pub const LAYERS:u32 = SLOTS.len() as u32 + 1;
    }
}
layers! {
    ASPHALT => "materials/asphalt.png",
    GRAVEL => "materials/gravel.png",
    CONCRETE => "materials/concrete.png",
    GLASS => "materials/glass.png",
    WOOD => "materials/wood.png",
    ROOF => "materials/roof.png",
    GRASS => "materials/grass.png",
    METAL => "materials/metal.png",
    RUBBER => "materials/rubber.png",
    ELECTRIC_WALL => "buildings/electric/wall.png",
    ELECTRIC_WINDOW => "buildings/electric/window.png",
    ELECTRIC_SIGN => "buildings/electric/sign.png",
    OLD_WALL => "buildings/old_town/wall.png",
    OLD_WINDOW => "buildings/old_town/window.png",
    OLD_SIGN => "buildings/old_town/sign.png",
    RURAL_WALL => "buildings/rural/wall.png",
    RURAL_WINDOW => "buildings/rural/window.png",
    VENDING_ELECTRIC => "props/vending_machine/electric/front.png",
    VENDING_OLD => "props/vending_machine/old_town/front.png",
    BARK => "vegetation/bark.png",
    FOLIAGE => "vegetation/foliage.png",
    PAINT => "vehicles/paint.png",
    MOUNTAINS => "environment/mountains.png",
    SIDEWALK => "materials/sidewalk.png",
    AD_H01 => "world/kit/v1/materials/ad_h01/albedo.png",
    AD_H02 => "world/kit/v1/materials/ad_h02/albedo.png",
    AD_H03 => "world/kit/v1/materials/ad_h03/albedo.png",
    AD_H04 => "world/kit/v1/materials/ad_h04/albedo.png",
    AD_H08 => "world/kit/v1/materials/ad_h08/albedo.png",
    AD_V01 => "world/kit/v1/materials/ad_v01/albedo.png",
    AD_V02 => "world/kit/v1/materials/ad_v02/albedo.png",
    AD_V03 => "world/kit/v1/materials/ad_v03/albedo.png",
    AD_V04 => "world/kit/v1/materials/ad_v04/albedo.png",
    AD_P01 => "world/kit/v1/materials/ad_p01/albedo.png",
    AD_P02 => "world/kit/v1/materials/ad_p02/albedo.png",
    AD_P04 => "world/kit/v1/materials/ad_p04/albedo.png",
    SHOP_01 => "world/kit/v1/materials/shop_01/albedo.png",
    SHOP_02 => "world/kit/v1/materials/shop_02/albedo.png",
    DOOR_01 => "world/kit/v1/materials/door_01/albedo.png",
    LIT_03 => "world/kit/v1/materials/lit_03/albedo.png",
    WINDOW_03 => "world/kit/v1/materials/window_03/albedo.png",
}

#[derive(Clone, Copy, Debug, PartialEq, Zeroable, Pod)]
#[repr(C)]
pub struct Style {
    pub walls: [u32; 6],
    pub accents: [u32; 5],
    pub wall: u32,
    pub window: u32,
    pub sign: u32,
    pub vending: u32,
    pub sign_every: u32,
}

#[derive(Clone, Copy, Debug, PartialEq, Zeroable, Pod)]
#[repr(C)]
pub struct Point {
    pub position: [f32; 3],
    pub uv: [f32; 2],
    pub color: [f32; 3],
    pub material: u32,
}

pub struct Pack {
    pub mips: Vec<Vec<u8>>,
    pub styles: [Style; 3],
    pub prop: Vec<Point>,
    pub bodies: [Vec<Point>; VEHICLES.len()],
}

impl Pack {
    /// Resolve an optional GLB. An empty slice selects the profile's procedural shell.
    /// Older artists' packs used a single B600 override for both B600 and Rally.
    pub fn body(&self, slot: usize) -> &[Point] {
        if slot == RALLY && self.bodies[slot].is_empty() {
            &self.bodies[B600]
        } else {
            &self.bodies[slot]
        }
    }
}

// The private file is rebuilt with the binary, never read from an installed mod.
// All supported build hosts and runtime targets are little endian.
#[cfg(not(target_endian = "little"))]
compile_error!("Starter art packs require a little-endian target");

const JHA1: &[u8] = b"JHA1";
const JHA2: &[u8] = b"JHA2";
const LEGACY_BODY_COUNT: usize = 4;
fn levels() -> impl Iterator<Item = u32> {
    (0..=SIZE.ilog2()).map(|i| SIZE >> i)
}
const PROP_TRIS: usize = 48;
const BODY_TRIS: usize = 32_000;
pub fn unpack(bytes: &[u8]) -> Result<Pack, &'static str> {
    use std::io::Read;
    let (payload, body_count) = if let Some(payload) = bytes.strip_prefix(JHA1) {
        (payload, LEGACY_BODY_COUNT)
    } else {
        (
            bytes.strip_prefix(JHA2).ok_or("bad art header")?,
            VEHICLES.len(),
        )
    };
    let data = miniz_oxide::inflate::decompress_to_vec_zlib_with_limit(payload, 32 << 20)
        .map_err(|_| "invalid compressed art")?;
    let mut data = data.as_slice();
    let mut styles = [Style::zeroed(); 3];
    data.read_exact(bytemuck::cast_slice_mut(&mut styles))
        .map_err(|_| "missing styles")?;
    let mut points = |limit: usize| {
        let mut n = [0u8; 4];
        data.read_exact(&mut n)
            .map_err(|_| "missing vertex count")?;
        let n = u32::from_le_bytes(n) as usize;
        if n > limit * 3 || !n.is_multiple_of(3) {
            return Err("invalid vertex count");
        }
        let mut v = vec![Point::zeroed(); n];
        data.read_exact(bytemuck::cast_slice_mut(&mut v))
            .map_err(|_| "missing vertices")?;
        Ok(v)
    };
    let prop = points(PROP_TRIS)?;
    let mut bodies = std::array::from_fn(|_| Vec::new());
    for v in &mut bodies[..body_count] {
        *v = points(BODY_TRIS)?;
    }
    let mut mips = Vec::new();
    for side in levels() {
        let len = (side * side * LAYERS * 4) as usize;
        mips.push(data.split_off(..len).ok_or("missing mip")?.to_vec());
    }
    if !data.is_empty() {
        return Err("trailing art data");
    }
    Ok(Pack {
        styles,
        prop,
        bodies,
        mips,
    })
}
