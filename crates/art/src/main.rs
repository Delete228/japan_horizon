//! Local-only asset inspection. Generated previews are self-contained and use no server.
use base64::{Engine, engine::general_purpose::STANDARD};
use jh_art::{Pack, Point, SLOTS, STYLES, VEHICLES};
use serde_json::{Value, json};
use std::{env, fs, path::Path};

fn model(name: &str, mesh: &[Point]) -> Value {
    let mut points = Vec::with_capacity(mesh.len() * 9);
    for p in mesh {
        points.extend(p.position.map(|v| json!(v)));
        points.extend(p.uv.map(|v| json!(v)));
        points.extend(p.color.map(|v| json!(v)));
        points.push(json!(p.material));
    }
    json!({"name":name,"points":points})
}

fn preview(root: &Path, art: &Pack, file: Option<&str>) -> Result<(), String> {
    let mut textures = Vec::new();
    for (name, path) in SLOTS {
        let png = fs::read(root.join(path)).map_err(|e| e.to_string())?;
        let url = format!("data:image/png;base64,{}", STANDARD.encode(png));
        textures.push(json!({"name":name,"path":path,"url":url}));
    }
    let hex = |c: u32| format!("#{c:06X}");
    let slot = |id: u32| SLOTS[id as usize - 1].0;
    let styles: Vec<_> = STYLES
        .iter()
        .zip(&art.styles)
        .map(|(name, s)| {
            json!({
                "name":name, "walls":s.walls.map(hex), "accents":s.accents.map(hex),
                "wall":slot(s.wall), "window":slot(s.window), "sign":slot(s.sign),
                "vending":slot(s.vending), "sign_every":s.sign_every,
            })
        })
        .collect();
    let mut models = Vec::new();
    if let Some(path) = file {
        let mesh = jh_art::load_glb(Path::new(path), false)?;
        println!("Custom model: {} triangles", mesh.len() / 3);
        models.push(model("preview", &mesh));
    }
    models.push(model("vending", &art.prop));
    for (slot, name) in VEHICLES.iter().enumerate() {
        let mesh = art.body(slot);
        if mesh.is_empty() {
            let path = format!("vehicles/{}/template.glb", jh_art::template_name(slot));
            let template =
                jh_art::load_glb(&root.join(&path), false).map_err(|e| format!("{path}: {e}"))?;
            models.push(model(name, &template));
        } else {
            models.push(model(name, mesh));
        }
    }
    let data = json!({"textures":textures,"styles":styles,"models":models})
        .to_string()
        .replace('<', "\\u003c");
    let template = fs::read_to_string("tools/art_viewer/index.html").map_err(|e| e.to_string())?;
    let marker = "/*JH_DATA*/null";
    if template.matches(marker).count() != 1 {
        return Err("invalid viewer template".into());
    }
    let html = template.replace(marker, &data);
    fs::write("target/art-viewer.html", html).map_err(|e| e.to_string())?;
    println!("Open target/art-viewer.html");
    Ok(())
}
fn run() -> Result<(), String> {
    let args: Vec<_> = env::args().skip(1).collect();
    let root = Path::new("art");
    let art = jh_art::load(root)?;
    println!(
        "{} textures, {} styles, {} vending triangles, {} bytes of texture data",
        SLOTS.len(),
        STYLES.len(),
        art.prop.len() / 3,
        art.mips.iter().map(Vec::len).sum::<usize>()
    );
    for (slot, name) in VEHICLES.iter().enumerate() {
        let mesh = art.body(slot);
        if !mesh.is_empty() {
            println!("{name} body: {} triangles", mesh.len() / 3);
        }
    }
    fs::create_dir_all("target").map_err(|e| e.to_string())?;
    match args.first().map(String::as_str) {
        None | Some("check") if args.len() <= 1 => Ok(()),
        Some("view") if args.len() <= 2 => preview(root, &art, args.get(1).map(String::as_str)),
        Some("bake") if args.len() == 1 => {
            let bytes = jh_art::pack(&art);
            println!("target/starter.jha: {} bytes", bytes.len());
            fs::write("target/starter.jha", bytes).map_err(|e| e.to_string())
        }
        _ => Err("Usage from workspace root: jh-art [check | view [model.glb] | bake]".into()),
    }
}
fn main() -> std::process::ExitCode {
    match run() {
        Ok(()) => std::process::ExitCode::SUCCESS,
        Err(msg) => {
            eprintln!("jh-art: {msg}");
            std::process::ExitCode::FAILURE
        }
    }
}
