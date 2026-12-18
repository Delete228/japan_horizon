#![cfg_attr(
    all(target_os = "windows", not(feature = "art-dev")),
    windows_subsystem = "windows"
)]

fn main() {
    #[cfg(not(target_os = "android"))]
    jh_client::run();
}
