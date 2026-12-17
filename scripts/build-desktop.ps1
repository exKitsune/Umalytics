[CmdletBinding()]
param([switch]$SkipFrontend, [switch]$SkipService, [string]$DevelopmentSimulatorSource,
    [string]$AdvisorTrainingPackets, [string]$LlvmProfdata,
    [ValidatePattern('^[A-Za-z0-9._-]+\.exe$')][string]$OutputFile = 'Umalytics.exe')
$ErrorActionPreference = 'Stop'
$workspace = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
Set-Location -LiteralPath $workspace
$python = Join-Path $workspace '.cache/proxy-venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Build Python environment is missing; see docs/desktop-package.md.' }
$requiredPython = (Get-Content -LiteralPath (Join-Path $workspace '.python-version') -Raw).Trim()
$actualPython = (& $python -c "import platform; print(platform.python_version())").Trim()
if ($LASTEXITCODE -ne 0 -or $actualPython -ne $requiredPython) { throw "Recreate .cache/proxy-venv with Python $requiredPython; found $actualPython." }
$simSource = Join-Path $workspace '.cache/globalsim-saved'
# CI supplies the exact committed fork pin. Local review builds explicitly
# select a source snapshot; no build fetches or changes the source checkout.
$simArguments = @()
if ($DevelopmentSimulatorSource) {
    $simSource = (Resolve-Path -LiteralPath $DevelopmentSimulatorSource).Path
    $simArguments = @('--development')
    if ($OutputFile -eq 'Umalytics.exe') { $OutputFile = 'Umalytics-test.exe' }
}
& $python scripts/simulator_source.py --source $simSource @simArguments
if ($LASTEXITCODE -ne 0) { throw 'Saved simulator source verification failed.' }
& $python desktop/generate_manifest.py
if ($LASTEXITCODE -ne 0) { throw 'Reference manifest generation failed.' }
$buildInfo = Get-Content -LiteralPath 'desktop/build-info.json' -Raw | ConvertFrom-Json
$packageVersion = (Get-Content -LiteralPath 'package.json' -Raw | ConvertFrom-Json).version
if ($buildInfo.version -cne $packageVersion -or $buildInfo.version -cnotmatch '^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$') {
    throw 'Desktop build version is invalid or differs from package.json.'
}
$releasePublicKey = (Get-Content -LiteralPath 'desktop/update-public-key.txt' -Raw).Trim()
if ($releasePublicKey -notmatch '^[0-9a-f]{64}$') { throw 'Embedded update public key is invalid.' }
if (-not $SkipFrontend) {
    & npm.cmd run build
    if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed.' }
    & node scripts/build-inference.mjs
    if ($LASTEXITCODE -ne 0) { throw 'Versioned inference bundle build failed.' }
} else {
    $bundles = Get-Content -LiteralPath 'simulation/installed-bundles.json' -Raw | ConvertFrom-Json
    $inference = @($bundles.bundles | Where-Object { $_.kind -eq 'inference' })
    if ($inference.Count -eq 0) { throw 'Shared frontend is missing its versioned inference bundle.' }
    foreach ($bundle in $inference) {
        if ((Get-FileHash -LiteralPath $bundle.artifact -Algorithm SHA256).Hash.ToLowerInvariant() -ne $bundle.artifact_sha256 -or
            (Get-FileHash -LiteralPath $bundle.data -Algorithm SHA256).Hash.ToLowerInvariant() -ne $bundle.data_sha256) {
            throw 'Shared inference bundle hash mismatch.'
        }
    }
}
$env:CARGO_HOME = Join-Path $workspace '.cache/cargo'
$env:CARGO_TARGET_DIR = Join-Path $workspace '.cache/desktop-target'
if (Test-Path -LiteralPath (Join-Path $workspace '.cache/rustup/toolchains')) { $env:RUSTUP_HOME = Join-Path $workspace '.cache/rustup' }
$cargo = Join-Path $env:USERPROFILE '.cargo/bin/cargo.exe'
if (-not (Test-Path -LiteralPath $cargo)) { $cargo = (Get-Command cargo.exe -ErrorAction Stop).Source }
$env:Path = (Split-Path $cargo) + ';' + $env:Path
# A fresh release runner needs the locked Rust source notices before packaging
# the combined offline license bundle inside the service.
& $cargo fetch --locked --manifest-path src-tauri/Cargo.toml
if ($LASTEXITCODE -ne 0) { throw 'Locked Rust dependency download failed.' }
& $python scripts/prepare-simulator.py --source $simSource @simArguments
if ($LASTEXITCODE -ne 0) { throw 'Simulator instrumentation preparation failed.' }
# The test crate and the fast-alloc worker resolve separate lockfiles.
# Fetch both before the offline build and tests.
& $cargo fetch --locked --manifest-path .cache/globalsim-traced/Cargo.toml
if ($LASTEXITCODE -ne 0) { throw 'Locked simulator test dependency download failed.' }
& $cargo fetch --locked --manifest-path simulation/simulator-worker/Cargo.toml
if ($LASTEXITCODE -ne 0) { throw 'Locked simulator worker dependency download failed.' }
if ($AdvisorTrainingPackets) {
    if (-not $LlvmProfdata) { throw 'Supply the matching llvm-profdata for the local training packets.' }
    & $python scripts/profile-advisor.py --packets $AdvisorTrainingPackets --profdata $LlvmProfdata --target $env:CARGO_TARGET_DIR
} else {
    & $cargo build --release --locked --offline --manifest-path simulation/simulator-worker/Cargo.toml
}
if ($LASTEXITCODE -ne 0) { throw 'Pinned simulator worker build failed.' }
& $cargo test --locked --offline --manifest-path .cache/globalsim-traced/Cargo.toml --no-default-features --lib decision_trace
if ($LASTEXITCODE -ne 0) { throw 'Simulator trace regression tests failed.' }
& $python scripts/package-simulator.py --source $simSource --engine (Join-Path $env:CARGO_TARGET_DIR 'release/umalytics-globalsim-worker.exe') @simArguments
if ($LASTEXITCODE -ne 0) { throw 'Simulator bundle verification failed.' }
& $python desktop/generate_icon.py
if ($LASTEXITCODE -ne 0) { throw 'Desktop icon generation failed.' }
$analysisRuntime = Join-Path $workspace '.cache/analysis-runtime'
New-Item -ItemType Directory -Path $analysisRuntime -Force | Out-Null
$nodeBinary = (Get-Command node.exe -ErrorAction Stop).Source
$nodeVersion = (& $nodeBinary --version).Trim()
if ($nodeVersion -notmatch '^v22\.\d+\.\d+$') { throw 'Service analysis requires Node 22.' }
Copy-Item -LiteralPath $nodeBinary -Destination (Join-Path $analysisRuntime 'node.exe') -Force
Invoke-WebRequest -Uri "https://raw.githubusercontent.com/nodejs/node/$nodeVersion/LICENSE" -OutFile (Join-Path $analysisRuntime 'LICENSE')
& $python desktop/generate_licenses.py
if ($LASTEXITCODE -ne 0) { throw 'Dependency license collection failed.' }
if (-not $SkipService) {
    & $python scripts/collector-artifact.py restore
    $collectorCacheMiss = $LASTEXITCODE
    if ($collectorCacheMiss -notin @(0, 2)) { throw 'Collector identity calculation failed.' }
    if ($collectorCacheMiss -eq 2) {
    $env:PYINSTALLER_CONFIG_DIR = Join-Path $workspace '.cache/pyinstaller-config'
    & $python -m PyInstaller --noconfirm --clean --distpath .cache/desktop-service --workpath .cache/desktop-pyinstaller desktop/collector.spec
    if ($LASTEXITCODE -ne 0) { throw 'Collector packaging failed.' }
    & $python scripts/collector-artifact.py save
    if ($LASTEXITCODE -ne 0) { throw 'Collector artifact cache failed.' }
    }
}
$env:UMATRACE_SERVICE_DIGEST = (Get-FileHash -LiteralPath '.cache/desktop-service/UmaTraceService.exe' -Algorithm SHA256).Hash.ToLowerInvariant()
& $cargo build --locked --release --manifest-path src-tauri/Cargo.toml
if ($LASTEXITCODE -ne 0) { throw 'Tauri build failed.' }
New-Item -ItemType Directory -Path '.cache/dist' -Force | Out-Null
$artifactPath = Join-Path (Join-Path $workspace '.cache/dist') $OutputFile
Copy-Item -LiteralPath (Join-Path $env:CARGO_TARGET_DIR 'release/umatrace.exe') -Destination $artifactPath -Force
if ($OutputFile -eq 'Umalytics.exe') {
    & $python scripts/collector-artifact.py stamp
    if ($LASTEXITCODE -ne 0) { throw 'Component identity stamping failed.' }
}
$artifact = Get-Item -LiteralPath $artifactPath
Write-Output "Built $($artifact.FullName) ($([Math]::Round($artifact.Length / 1MB, 1)) MiB)."
