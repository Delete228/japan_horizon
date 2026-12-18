#![cfg_attr(target_os = "windows", windows_subsystem = "windows")]

fn main() {
    #[cfg(not(target_os = "android"))]
    jh_client::run();
}
