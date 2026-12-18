use std::{env, fs, path::PathBuf};

fn main() {
    let source = PathBuf::from("../../art");
    println!("cargo:rerun-if-changed={}", source.display());
    let art = jh_art::load(&source).unwrap_or_else(|msg| panic!("art/: {msg}"));
    let output = PathBuf::from(env::var_os("OUT_DIR").unwrap()).join("starter.jha");
    fs::write(output, jh_art::pack(&art)).expect("write embedded starter art");
}
