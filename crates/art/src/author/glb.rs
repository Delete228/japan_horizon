//! Static, opaque GLB subset. Material names refer to slots in the shared array.
use super::*;
use glam::{Mat4, Vec3};
use gltf::{buffer::Source, material::AlphaMode, mesh::Mode};

pub fn load_glb(path: &Path, vending: bool) -> Result<Vec<Point>, String> {
    let bytes = read(path, 16 << 20)?;
    // A transient partial save must not terminate the editor worker.
    std::panic::catch_unwind(|| decode(&bytes, vending))
        .map_err(|_| "inconsistent glTF accessors".to_owned())?
}
fn decode(bytes: &[u8], vending: bool) -> Result<Vec<Point>, String> {
    let file = gltf::Gltf::from_slice(bytes).map_err(|e| e.to_string())?;
    let data = file.blob.as_deref().ok_or("expected binary GLB")?;
    if file.buffers().len() != 1
        || file
            .buffers()
            .any(|b| !matches!(b.source(), Source::Bin) || b.length() > data.len())
        || file.animations().len() != 0
        || file.skins().len() != 0
        || file.images().len() != 0
        || file.extensions_required().len() != 0
    {
        return Err(
            "export a static GLB without images, skins, animations or required extensions".into(),
        );
    }
    for view in file.views() {
        if view.offset().saturating_add(view.length()) > data.len() {
            return Err("invalid buffer range".into());
        }
    }
    let limit = 3 * if vending { PROP_TRIS } else { BODY_TRIS };
    for a in file.accessors() {
        let view = a.view().ok_or("missing buffer view")?;
        let stride = view.stride().unwrap_or(a.size());
        if a.count() == 0
            || a.count() > limit
            || a.sparse().is_some()
            || stride < a.size()
            || a.offset()
                .saturating_add(stride.saturating_mul(a.count() - 1))
                .saturating_add(a.size())
                > view.length()
        {
            return Err("invalid, sparse or oversized accessor".into());
        }
    }
    let scene = file
        .default_scene()
        .or_else(|| file.scenes().next())
        .ok_or("no scene")?;
    let mut pending: Vec<_> = scene.nodes().map(|n| (n, Mat4::IDENTITY)).collect();
    let mut visited = std::collections::HashSet::new();
    let mut out = Vec::new();
    while let Some((node, parent)) = pending.pop() {
        if !visited.insert(node.index()) {
            return Err("cycle or repeated node".into());
        }
        let matrix = parent * Mat4::from_cols_array_2d(&node.transform().matrix());
        pending.extend(node.children().map(|n| (n, matrix)));
        let Some(mesh) = node.mesh() else { continue };
        for prim in mesh.primitives() {
            if prim.mode() != Mode::Triangles
                || prim.morph_targets().len() != 0
                || prim.material().alpha_mode() != AlphaMode::Opaque
            {
                return Err("expected opaque static triangles".into());
            }
            let material = prim.material();
            let name = material.name().unwrap_or("solid").to_ascii_uppercase();
            // Blender disambiguates reused names such as PAINT.001 on export.
            let key = name
                .rsplit_once('.')
                .filter(|(_, suffix)| {
                    suffix.len() >= 3 && suffix.bytes().all(|b| b.is_ascii_digit())
                })
                .map_or(name.as_str(), |(prefix, _)| prefix);
            let layer = match key {
                "SOLID" => 0,
                "BRAKE_LIGHT" if !vending => BRAKE_LIGHT,
                _ => slot(key)?,
            };
            let [r, g, b, _] = material.pbr_metallic_roughness().base_color_factor();
            let color = [r, g, b].map(|v| {
                if v <= 0.0031308 {
                    12.92 * v
                } else {
                    1.055 * v.powf(1. / 2.4) - 0.055
                }
            });
            let reader = prim.reader(|_| Some(data));
            let vertices: Vec<_> = reader.read_positions().ok_or("POSITION missing")?.collect();
            let uv = reader
                .read_tex_coords(0)
                .map(|a| a.into_f32().collect::<Vec<_>>());
            if uv.as_ref().is_some_and(|u| u.len() != vertices.len())
                || (uv.is_none() && layer != 0 && layer != BRAKE_LIGHT)
            {
                return Err("textured primitives need TEXCOORD_0 matching POSITION".into());
            }
            let ids: Vec<_> = match reader.read_indices() {
                Some(i) => i.into_u32().collect(),
                None => (0..vertices.len() as u32).collect(),
            };
            if !ids.len().is_multiple_of(3) || ids.len() + out.len() > limit {
                return Err(format!("invalid triangles or over {} triangles", limit / 3));
            }
            for id in ids {
                let ix = id as usize;
                let v = Vec3::from_array(*vertices.get(ix).ok_or("index outside mesh")?);
                let position = matrix.transform_point3(v);
                let uv = uv.as_ref().map_or([0.; 2], |u| u[ix]);
                if !position.is_finite()
                    || position.abs().max_element() > 8.0
                    || !uv.iter().all(|t| t.abs() <= 1024.)
                    || !color.iter().all(|v| v.is_finite())
                {
                    return Err("invalid dimensions, UV or color".into());
                }
                if vending
                    && (position.x.abs() > 0.721
                        || !(-0.001..=2.061).contains(&position.y)
                        || !(-0.001..=0.16).contains(&position.z))
                {
                    return Err("vending must fit X ±0.72, Y 0..2.06, Z 0..0.16 m".into());
                }
                out.push(Point {
                    position: position.to_array(),
                    color,
                    uv,
                    material: layer,
                });
            }
        }
    }
    if out.is_empty() || (vending && !out.iter().any(|p| p.material == VENDING_ELECTRIC)) {
        return Err("missing triangles or VENDING_ELECTRIC face".into());
    }
    Ok(out)
}
