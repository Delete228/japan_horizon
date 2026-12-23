use super::*;

fn root() -> std::path::PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("../../art")
}

#[test]
fn starter_pack_roundtrips_every_layer_and_template() {
    let root = root();
    let mut source = load(&root).unwrap();
    assert_eq!(source.mips.len(), SIZE.ilog2() as usize + 1);
    for (side, mip) in levels().zip(&source.mips) {
        assert_eq!(mip.len(), (side * side * 4 * LAYERS) as usize);
        assert!(mip[..(4 * side * side) as usize].iter().all(|v| *v == 255));
        assert!(mip.iter().skip(3).step_by(4).all(|a| *a == 255));
    }
    for (slot, body) in source.bodies.iter_mut().enumerate() {
        let name = VEHICLES[slot];
        let path = root.join(format!("vehicles/{}/template.glb", template_name(slot)));
        let template =
            load_glb(&path, false).unwrap_or_else(|err| panic!("{}: {err}", path.display()));
        if body.is_empty() {
            *body = template;
        }
        assert!(
            body.iter().any(|p| p.material == BRAKE_LIGHT),
            "{name} has no brake lamp"
        );
    }
    let bytes = pack(&source);
    assert!(bytes.starts_with(JHA2));
    let restored = unpack(&bytes).unwrap();
    assert_eq!(source.styles, restored.styles);
    assert_eq!(source.prop, restored.prop);
    assert_eq!(source.bodies, restored.bodies);
    assert_eq!(source.mips, restored.mips);
    assert!(unpack(&bytes[..bytes.len() - 20]).is_err());
    assert!(unpack(b"JHA0").is_err());
}

#[test]
fn rally_override_is_independent_and_legacy_packs_still_share_b600() {
    let mut source = load(&root()).unwrap();
    source.bodies[B600].clear();
    source.bodies[RALLY].clear();
    assert!(source.body(B600).is_empty());
    assert!(source.body(RALLY).is_empty());

    let coupe = load_glb(&root().join("vehicles/b600/template.glb"), false).unwrap();
    source.bodies[B600] = coupe.clone();
    let legacy = pack(&source);
    assert!(legacy.starts_with(b"JHA1"));
    let mut restored = unpack(&legacy).unwrap();
    assert!(restored.bodies[RALLY].is_empty());
    assert_eq!(restored.body(RALLY), coupe);
    assert_eq!(restored.mips, source.mips);

    restored.bodies[RALLY] = coupe.clone();
    restored.bodies[RALLY][0].color = [0., 0., 1.];
    assert_ne!(restored.body(RALLY), coupe);
    assert_eq!(restored.body(B600), coupe);
    restored.bodies[B600].clear();
    assert!(!restored.body(RALLY).is_empty());
}

#[test]
fn invalid_art_reports_the_responsible_value() {
    assert!(texture(b"not a texture".to_vec()).is_err());
    assert!(load_glb(&root().join(SLOTS[0].1), false).is_err());
    assert!(colors(["#fg905d".to_owned()]).is_err());
    assert!(slot("missing").unwrap_err().contains("missing"));
    let input = fs::read_to_string(root().join(style_path("electric"))).unwrap();
    assert!(
        style(
            input
                .lines()
                .filter(|l| !l.starts_with("sign_every"))
                .chain(["sign_every = 0"])
                .collect::<Vec<_>>()
                .join("\n")
                .as_bytes()
        )
        .unwrap_err()
        .contains("sign_every")
    );
}
#[test]
fn mips_average_light_and_keep_alpha() {
    let rgba = [
        0, 0, 255, 255, 255, 0, 0, 255, 0, 0, 255, 255, 255, 0, 0, 255,
    ];
    assert_eq!(resize(&rgba, 2, 2, 1), [180, 0, 180, 255]);
    assert_eq!(resize(&rgba[..4], 1, 1, 3), [0, 0, 255, 255].repeat(9));
}
#[test]
fn slots_are_stable_unique_and_named_after_materials() {
    for (i, (name, path)) in SLOTS.iter().enumerate() {
        assert_eq!(slot(name).unwrap(), i as u32 + 1);
        assert!(!SLOTS[..i].iter().any(|(_, p)| p == path));
    }
    assert_eq!(slot("VENDING_ELECTRIC"), Ok(VENDING_ELECTRIC));
    assert_eq!(slot("SIDEWALK"), Ok(SIDEWALK));
}
