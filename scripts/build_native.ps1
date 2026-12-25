# Build and install the optional ultron_native PyO3 extension into .venv.
# Requires:
#   1. Rust stable MSVC toolchain (`rustup default stable-x86_64-pc-windows-msvc`)
#   2. Visual Studio Build Tools with "Desktop development with C++"
#   3. maturin in .venv (`pip install maturin`)
$ErrorActionPreference = 'Stop'

$repoRoot = Split-Path -Parent $PSScriptRoot
$crateDir = Join-Path $repoRoot 'native\ultron_native'
$venvPython = Join-Path $repoRoot '.venv\Scripts\python.exe'

if (-not (Test-Path $venvPython)) {
    throw "Virtualenv python not found at $venvPython"
}

$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio/Installer/vswhere.exe'
if (-not (Test-Path -LiteralPath $vswhere)) {
    throw 'Visual Studio Build Tools not found. Install with: winget install Microsoft.VisualStudio.2022.BuildTools --override "--quiet --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"'
}
$vsPath = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $vsPath) {
    throw 'Visual Studio C++ tools workload is missing. Enable "Desktop development with C++" and a Windows SDK.'
}

$devShell = Join-Path $vsPath 'Common7/Tools/Launch-VsDevShell.ps1'
& $devShell -Arch amd64 -HostArch amd64 -SkipAutomaticLocation

Push-Location $crateDir
try {
    & $venvPython -m pip install --upgrade maturin
    & $venvPython -m maturin develop --release
    if ($LASTEXITCODE -ne 0) {
        throw "maturin develop failed with exit code $LASTEXITCODE"
    }
    Write-Output 'ultron_native installed into .venv successfully!'
} finally {
    Pop-Location
}
