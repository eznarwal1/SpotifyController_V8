$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Companion = Join-Path $Root "companion"
$Venv = Join-Path $Root ".build-venv"
$Python = Join-Path $Venv "Scripts\python.exe"
$Output = Join-Path $Root "release\companion"
$Work = Join-Path $Root "build\companion"
$Spec = Join-Path $Root "build"

if (-not (Test-Path $Python)) {
    Write-Host "Creating isolated packaging environment..."
    py -3.12 -m venv $Venv
}

Write-Host "Installing application and packaging dependencies..."
& $Python -m pip install --upgrade pip
& $Python -m pip install -r (Join-Path $Companion "requirements.txt")
& $Python -m pip install "pyinstaller>=6.10"

New-Item -ItemType Directory -Force -Path $Output | Out-Null
New-Item -ItemType Directory -Force -Path $Work | Out-Null
New-Item -ItemType Directory -Force -Path $Spec | Out-Null

Write-Host "Building the one-file, windowless companion..."
& $Python -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --name "SpotifyControllerCompanion" `
    --distpath $Output `
    --workpath $Work `
    --specpath $Spec `
    --paths $Companion `
    --add-data "$(Join-Path $Companion 'themes.json');." `
    --collect-submodules winrt `
    --hidden-import comtypes.stream `
    (Join-Path $Companion "tray_app.py")

$Executable = Join-Path $Output "SpotifyControllerCompanion.exe"
if (-not (Test-Path $Executable)) {
    throw "Build completed without producing $Executable"
}

Write-Host ""
Write-Host "Package ready:"
Write-Host $Executable
Write-Host "Copy this one EXE to the other computer and double-click it."
