$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot '..')
try {
    $metadata = cargo metadata --locked --no-deps --format-version 1 | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0) { throw "cargo metadata failed ($LASTEXITCODE)" }
    $release = ($metadata.packages | Where-Object { $_.name -eq 'client' }).version
    if (-not $release) { throw 'Missing client version in Cargo metadata' }
    if ($env:JH_BUILD_NUMBER) {
        if ($env:JH_BUILD_NUMBER -notmatch '^[1-9][0-9]*$') { throw 'JH_BUILD_NUMBER must be a positive integer' }
        $release += "-build.$env:JH_BUILD_NUMBER"
    }
    $target = 'x86_64-pc-windows-msvc'
    cargo build --locked --release -p client --bin japan-horizon --no-default-features --target $target
    if ($LASTEXITCODE -ne 0) { throw "cargo build failed ($LASTEXITCODE)" }
    $base = if ($env:CARGO_TARGET_DIR) { $env:CARGO_TARGET_DIR } else { 'target' }
    $exe = Join-Path $base "$target\release\japan-horizon.exe"
    New-Item -ItemType Directory -Force -Path 'dist' | Out-Null
    Copy-Item $exe 'dist\japan-horizon.exe' -Force
    Compress-Archive -Path 'dist\japan-horizon.exe','LICENSE','AUTHORS' -DestinationPath "dist\japan-horizon-$release-windows-x64.zip" -Force
    cargo build --locked --release -p jh-drive-log --target $target
    if ($LASTEXITCODE -ne 0) { throw "jh-drive-log build failed ($LASTEXITCODE)" }
    Copy-Item (Join-Path $base "$target\release\jh-drive-log.exe") 'dist\jh-drive-log.exe' -Force
    Compress-Archive -Path 'dist\jh-drive-log.exe','tools\drive-log\README.md','tools\drive-log\src\main.rs','LICENSE','AUTHORS' -DestinationPath "dist\jh-drive-log-$release-windows-x64.zip" -Force
} finally {
    Pop-Location
}
