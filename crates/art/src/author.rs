use crate::*;
use serde::Deserialize;
use std::{
    fs,
    hash::{DefaultHasher, Hash, Hasher},
    io::{Cursor, Read},
    path::Path,
};

mod glb;
#[cfg(test)]
mod tests;
pub use glb::load_glb;

fn read(path: &Path, limit: u64) -> Result<Vec<u8>, String> {
    let mut bytes = Vec::new();
    if !fs::symlink_metadata(path)
        .map_err(|e| e.to_string())?
        .is_file()
    {
        return Err("expected regular file".into());
    }
    fs::File::open(path)
        .and_then(|f| f.take(limit + 1).read_to_end(&mut bytes))
        .map_err(|e| e.to_string())?;
    if bytes.len() as u64 > limit {
        return Err("file exceeds import limit".into());
    }
    Ok(bytes)
}

fn body_path(id: &str) -> String {
    format!("vehicles/{id}/body.glb")
}
fn style_path(id: &str) -> String {
    format!("styles/{id}.toml")
}

/// Monitor only declared input files. Editor caches and preview exports are irrelevant.
pub fn fingerprint(root: &Path) -> Result<u64, String> {
    let mut hash = DefaultHasher::new();
    let mut visit = |relative: &str, optional: bool| -> Result<(), String> {
        relative.hash(&mut hash);
        match fs::metadata(root.join(relative)) {
            Ok(meta) => {
                meta.len().hash(&mut hash);
                meta.modified().map_err(|e| e.to_string())?.hash(&mut hash);
            }
            Err(e) if optional && e.kind() == std::io::ErrorKind::NotFound => {}
            Err(e) => return Err(format!("{relative}: {e}")),
        }
        Ok(())
    };
    for (_, path) in SLOTS {
        visit(path, false)?;
    }
    for name in STYLES {
        visit(&style_path(name), false)?;
    }
    visit(PROP, false)?;
    for name in VEHICLES {
        visit(&body_path(name), true)?;
    }
    Ok(hash.finish())
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Palette {
    walls: [String; 6],
    accents: [String; 5],
    wall: String,
    window: String,
    sign: String,
    vending: String,
    sign_every: u32,
}

fn slot(name: &str) -> Result<u32, String> {
    SLOTS
        .iter()
        .position(|s| s.0 == name)
        .map(|i| i as u32 + 1)
        .ok_or_else(|| format!("unknown texture {name:?}"))
}
fn colors<const N: usize>(names: [String; N]) -> Result<[u32; N], String> {
    let mut result = [0; N];
    for (out, name) in result.iter_mut().zip(names) {
        *out = name
            .strip_prefix('#')
            .filter(|s| s.len() == 6 && s.bytes().all(|b| b.is_ascii_hexdigit()))
            .and_then(|s| u32::from_str_radix(s, 16).ok())
            .ok_or_else(|| format!("expected #RRGGBB, got {name:?}"))?;
    }
    Ok(result)
}
fn style(bytes: &[u8]) -> Result<Style, String> {
    let p: Palette = toml::from_str(std::str::from_utf8(bytes).map_err(|e| e.to_string())?)
        .map_err(|e| e.to_string())?;
    if !(1..=1024).contains(&p.sign_every) {
        return Err("sign_every must be 1..1024".into());
    }
    Ok(Style {
        walls: colors(p.walls)?,
        accents: colors(p.accents)?,
        wall: slot(&p.wall)?,
        window: slot(&p.window)?,
        sign: slot(&p.sign)?,
        vending: slot(&p.vending)?,
        sign_every: p.sign_every,
    })
}

fn texture(bytes: Vec<u8>) -> Result<Vec<u8>, String> {
    let mut decoder = png::Decoder::new(Cursor::new(bytes));
    decoder.set_limits(png::Limits { bytes: 64 << 20 });
    decoder.set_transformations(png::Transformations::EXPAND);
    let mut reader = decoder.read_info().map_err(|e| e.to_string())?;
    let (w, h) = reader.info().size();
    if !(1..=2048).contains(&w)
        || !(1..=2048).contains(&h)
        || reader.info().animation_control.is_some()
    {
        return Err("expected one PNG, up to 2048 x 2048".into());
    }
    let mut pixels = vec![0; reader.output_buffer_size().ok_or("image too big")?];
    let frame = reader.next_frame(&mut pixels).map_err(|e| e.to_string())?;
    reader.finish().map_err(|e| e.to_string())?;
    if frame.bit_depth != png::BitDepth::Eight {
        return Err("export 8-bit PNG".into());
    }
    let rgba = match frame.color_type {
        png::ColorType::Rgb => pixels
            .as_chunks::<3>()
            .0
            .iter()
            .flat_map(|c| [c[0], c[1], c[2], 255])
            .collect(),
        png::ColorType::Rgba if pixels.as_chunks::<4>().0.iter().all(|c| c[3] == 255) => pixels,
        _ => return Err("expected opaque RGB or RGBA".into()),
    };
    Ok(if (w, h) == (SIZE, SIZE) {
        rgba
    } else {
        resize(&rgba, w, h, SIZE)
    })
}

// Integer box filter in approximate linear light. Each layer is reduced separately,
// including its last 1x1 mip, so a bright sign cannot bleed into a neighboring wall.
fn resize(src: &[u8], w: u32, h: u32, side: u32) -> Vec<u8> {
    let mut dst = Vec::with_capacity((4 * side * side) as usize);
    for y in 0..side {
        let top = y * h / side;
        let bottom = ((y + 1) * h / side).max(top + 1);
        for x in 0..side {
            let left = x * w / side;
            let right = ((x + 1) * w / side).max(left + 1);
            let count = (bottom - top) * (right - left);
            let mut sum = [0u32; 3];
            for j in top..bottom {
                for i in left..right {
                    let off = ((j * w + i) * 4) as usize;
                    for k in 0..3 {
                        sum[k] += u32::from(src[off + k]).pow(2);
                    }
                }
            }
            dst.extend(sum.map(|s| (s / count).isqrt() as u8));
            dst.push(255);
        }
    }
    dst
}

pub fn load(root: &Path) -> Result<Pack, String> {
    let mut styles = [Style::zeroed(); 3];
    for (style_out, name) in styles.iter_mut().zip(STYLES) {
        let file = style_path(name);
        *style_out = read(&root.join(&file), 16384)
            .and_then(|b| style(&b))
            .map_err(|e| format!("{file}: {e}"))?;
    }
    let prop = load_glb(&root.join(PROP), true).map_err(|e| format!("{PROP}: {e}"))?;
    let mut bodies = std::array::from_fn(|_| Vec::new());
    for (out, id) in bodies.iter_mut().zip(VEHICLES) {
        let file = body_path(id);
        let path = root.join(&file);
        if path.try_exists().map_err(|e| e.to_string())? {
            *out = load_glb(&path, false).map_err(|e| format!("{file}: {e}"))?;
        }
    }
    let mut mips: Vec<_> = levels()
        .map(|s| {
            let mut mip = Vec::with_capacity((4 * s * s * LAYERS) as usize);
            mip.resize((4 * s * s) as usize, 255);
            mip
        })
        .collect();
    for (_, file) in SLOTS {
        let mut image = read(&root.join(file), 20 << 20)
            .and_then(texture)
            .map_err(|e| format!("{file}: {e}"))?;
        for (mip, side) in mips.iter_mut().zip(levels()) {
            mip.extend_from_slice(&image);
            if side > 1 {
                image = resize(&image, side, side, side / 2);
            }
        }
    }
    Ok(Pack {
        styles,
        prop,
        bodies,
        mips,
    })
}

pub fn pack(art: &Pack) -> Vec<u8> {
    // Keep the previous byte layout until a dedicated Rally GLB is supplied.
    let (header, bodies) = if art.bodies[RALLY].is_empty() {
        (JHA1, &art.bodies[..LEGACY_BODY_COUNT])
    } else {
        (JHA2, art.bodies.as_slice())
    };
    let mut data = bytemuck::cast_slice::<_, u8>(&art.styles).to_vec();
    for v in std::iter::once(&art.prop).chain(bodies) {
        data.extend((v.len() as u32).to_le_bytes());
        data.extend_from_slice(bytemuck::cast_slice(v));
    }
    for mip in &art.mips {
        data.extend_from_slice(mip);
    }
    let mut bytes = header.to_vec();
    bytes.extend(miniz_oxide::deflate::compress_to_vec_zlib(&data, 3));
    bytes
}
