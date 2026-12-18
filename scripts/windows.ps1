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
    Compress-Archive -Path 'dist\japan-horizon.exe','LICENSE','AUTHORS' -DestinationPath 'dist\japan-horizon-0.1.11-windows-x64.zip' -Force
    cargo build --locked --release -p jh-drive-log --target $target
    if ($LASTEXITCODE -ne 0) { throw "jh-drive-log build failed ($LASTEXITCODE)" }
    Copy-Item (Join-Path $base "$target\release\jh-drive-log.exe") 'dist\jh-drive-log.exe' -Force
    Compress-Archive -Path 'dist\jh-drive-log.exe','tools\drive-log\README.md','tools\drive-log\src\main.rs','LICENSE','AUTHORS' -DestinationPath 'dist\jh-drive-log-0.1.11-windows-x64.zip' -Force
} finally {
    Pop-Location
}
