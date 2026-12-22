//! Embedded starter art. Importers and filesystem access exist only for authors and builds.
use bytemuck::{Pod, Zeroable};

#[cfg(feature = "authoring")]
mod author;
#[cfg(feature = "authoring")]
pub use author::{fingerprint, load, load_glb, pack};

pub const SIZE: u32 = 256;
pub const BRAKE_LIGHT: u32 = u32::MAX;
pub const VEHICLES: [&str; 4] = ["b600", "supercar", "suv", "drift"];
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
    KIT_AD_H01 => "world/kit/v1/materials/ad_h01/albedo.png",
    KIT_AD_H02 => "world/kit/v1/materials/ad_h02/albedo.png",
    KIT_AD_H03 => "world/kit/v1/materials/ad_h03/albedo.png",
    KIT_AD_H04 => "world/kit/v1/materials/ad_h04/albedo.png",
    KIT_AD_H05 => "world/kit/v1/materials/ad_h05/albedo.png",
    KIT_AD_H06 => "world/kit/v1/materials/ad_h06/albedo.png",
    KIT_AD_H07 => "world/kit/v1/materials/ad_h07/albedo.png",
    KIT_AD_H08 => "world/kit/v1/materials/ad_h08/albedo.png",
    KIT_AD_H09 => "world/kit/v1/materials/ad_h09/albedo.png",
    KIT_AD_H10 => "world/kit/v1/materials/ad_h10/albedo.png",
    KIT_AD_H11 => "world/kit/v1/materials/ad_h11/albedo.png",
    KIT_AD_H12 => "world/kit/v1/materials/ad_h12/albedo.png",
    KIT_AD_H13 => "world/kit/v1/materials/ad_h13/albedo.png",
    KIT_AD_H14 => "world/kit/v1/materials/ad_h14/albedo.png",
    KIT_AD_H15 => "world/kit/v1/materials/ad_h15/albedo.png",
    KIT_AD_H16 => "world/kit/v1/materials/ad_h16/albedo.png",
    KIT_AD_P01 => "world/kit/v1/materials/ad_p01/albedo.png",
    KIT_AD_P02 => "world/kit/v1/materials/ad_p02/albedo.png",
    KIT_AD_P03 => "world/kit/v1/materials/ad_p03/albedo.png",
    KIT_AD_P04 => "world/kit/v1/materials/ad_p04/albedo.png",
    KIT_AD_P05 => "world/kit/v1/materials/ad_p05/albedo.png",
    KIT_AD_P06 => "world/kit/v1/materials/ad_p06/albedo.png",
    KIT_AD_P07 => "world/kit/v1/materials/ad_p07/albedo.png",
    KIT_AD_P08 => "world/kit/v1/materials/ad_p08/albedo.png",
    KIT_AD_V01 => "world/kit/v1/materials/ad_v01/albedo.png",
    KIT_AD_V02 => "world/kit/v1/materials/ad_v02/albedo.png",
    KIT_AD_V03 => "world/kit/v1/materials/ad_v03/albedo.png",
    KIT_AD_V04 => "world/kit/v1/materials/ad_v04/albedo.png",
    KIT_AD_V05 => "world/kit/v1/materials/ad_v05/albedo.png",
    KIT_AD_V06 => "world/kit/v1/materials/ad_v06/albedo.png",
    KIT_AD_V07 => "world/kit/v1/materials/ad_v07/albedo.png",
    KIT_AD_V08 => "world/kit/v1/materials/ad_v08/albedo.png",
    KIT_AD_V09 => "world/kit/v1/materials/ad_v09/albedo.png",
    KIT_AD_V10 => "world/kit/v1/materials/ad_v10/albedo.png",
    KIT_AD_V11 => "world/kit/v1/materials/ad_v11/albedo.png",
    KIT_AD_V12 => "world/kit/v1/materials/ad_v12/albedo.png",
    KIT_AD_V13 => "world/kit/v1/materials/ad_v13/albedo.png",
    KIT_AD_V14 => "world/kit/v1/materials/ad_v14/albedo.png",
    KIT_AD_V15 => "world/kit/v1/materials/ad_v15/albedo.png",
    KIT_AD_V16 => "world/kit/v1/materials/ad_v16/albedo.png",
    KIT_BRICK => "world/kit/v1/materials/brick/albedo.png",
    KIT_CERAMIC => "world/kit/v1/materials/ceramic/albedo.png",
    KIT_CLAD => "world/kit/v1/materials/clad/albedo.png",
    KIT_DOOR_01 => "world/kit/v1/materials/door_01/albedo.png",
    KIT_DOOR_02 => "world/kit/v1/materials/door_02/albedo.png",
    KIT_GARAGE_01 => "world/kit/v1/materials/garage_01/albedo.png",
    KIT_GLOW => "world/kit/v1/materials/glow/albedo.png",
    KIT_LIT_01 => "world/kit/v1/materials/lit_01/albedo.png",
    KIT_LIT_02 => "world/kit/v1/materials/lit_02/albedo.png",
    KIT_LIT_03 => "world/kit/v1/materials/lit_03/albedo.png",
    KIT_LIT_04 => "world/kit/v1/materials/lit_04/albedo.png",
    KIT_PLAQUE_01 => "world/kit/v1/materials/plaque_01/albedo.png",
    KIT_PLASTER => "world/kit/v1/materials/plaster/albedo.png",
    KIT_SHEET => "world/kit/v1/materials/sheet/albedo.png",
    KIT_SHOP_01 => "world/kit/v1/materials/shop_01/albedo.png",
    KIT_SHOP_02 => "world/kit/v1/materials/shop_02/albedo.png",
    KIT_SHUTTER_01 => "world/kit/v1/materials/shutter_01/albedo.png",
    KIT_SIDING => "world/kit/v1/materials/siding/albedo.png",
    KIT_SIGN_01 => "world/kit/v1/materials/sign_01/albedo.png",
    KIT_SIGN_02 => "world/kit/v1/materials/sign_02/albedo.png",
    KIT_SLAT => "world/kit/v1/materials/slat/albedo.png",
    KIT_TILE => "world/kit/v1/materials/tile/albedo.png",
    KIT_VENT_01 => "world/kit/v1/materials/vent_01/albedo.png",
    KIT_WINDOW_01 => "world/kit/v1/materials/window_01/albedo.png",
    KIT_WINDOW_02 => "world/kit/v1/materials/window_02/albedo.png",
    KIT_WINDOW_03 => "world/kit/v1/materials/window_03/albedo.png",
    KIT_WINDOW_04 => "world/kit/v1/materials/window_04/albedo.png",
}

// Tokyo Bay and imported Studio models share the same texture layers.
pub use self::{
    KIT_AD_H01 as AD_H01, KIT_AD_H02 as AD_H02, KIT_AD_H03 as AD_H03, KIT_AD_H04 as AD_H04,
    KIT_AD_H08 as AD_H08, KIT_AD_P01 as AD_P01, KIT_AD_P02 as AD_P02, KIT_AD_P04 as AD_P04,
    KIT_AD_V01 as AD_V01, KIT_AD_V02 as AD_V02, KIT_AD_V03 as AD_V03, KIT_AD_V04 as AD_V04,
    KIT_DOOR_01 as DOOR_01, KIT_LIT_03 as LIT_03, KIT_SHOP_01 as SHOP_01, KIT_SHOP_02 as SHOP_02,
    KIT_WINDOW_03 as WINDOW_03,
};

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
    pub bodies: [Vec<Point>; 4],
}

// The private file is rebuilt with the binary, never read from an installed mod.
// All supported build hosts and runtime targets are little endian.
#[cfg(not(target_endian = "little"))]
compile_error!("Starter art packs require a little-endian target");

const MAGIC: &[u8] = b"JHA1";
fn levels() -> impl Iterator<Item = u32> {
    (0..=SIZE.ilog2()).map(|i| SIZE >> i)
}
const PROP_TRIS: usize = 48;
const BODY_TRIS: usize = 32_000;
pub fn unpack(bytes: &[u8]) -> Result<Pack, &'static str> {
    use std::io::Read;
    let data = miniz_oxide::inflate::decompress_to_vec_zlib_with_limit(
        bytes.strip_prefix(MAGIC).ok_or("bad art header")?,
        // All mip levels, four body templates and the shared prop.
        48 << 20,
    )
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
    for v in &mut bodies {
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
