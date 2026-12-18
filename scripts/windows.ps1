$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot '..')
try {
    $target = 'x86_64-pc-windows-msvc'
    cargo build --locked --release --bin japan-horizon --target $target
    if ($LASTEXITCODE -ne 0) { throw "cargo build failed ($LASTEXITCODE)" }
    $base = if ($env:CARGO_TARGET_DIR) { $env:CARGO_TARGET_DIR } else { 'target' }
    $exe = Join-Path $base "$target\release\japan-horizon.exe"
    New-Item -ItemType Directory -Force -Path 'dist' | Out-Null
    Copy-Item $exe 'dist\japan-horizon.exe' -Force
    Compress-Archive -Path 'dist\japan-horizon.exe','LICENSE','AUTHORS' -DestinationPath 'dist\japan-horizon-0.1.1-windows-x64.zip' -Force
} finally {
    Pop-Location
}
