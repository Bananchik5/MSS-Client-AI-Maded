# Сборка релиза: exe + папка source
$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
Set-Location $Root

Write-Host "Installing dependencies..."
python -m pip install -r requirements.txt -q
python -m pip install pyinstaller -q

Write-Host "Building EXE..."
$iconArg = @()
if (Test-Path (Join-Path $Root "data\icon.ico")) {
    $iconArg = @("--icon", (Join-Path $Root "data\icon.ico"))
}
python -m PyInstaller --noconfirm --onefile --windowed `
    --name "MSS Client" `
    @iconArg `
    --add-data "data;data" `
    --add-data "plugins;plugins" `
    --hidden-import=customtkinter `
    --hidden-import=PIL `
    --hidden-import=mcstatus `
    --hidden-import=psutil `
    --hidden-import=requests `
    --hidden-import=tabulate `
    --hidden-import=sounddevice `
    --hidden-import=numpy `
    --collect-all customtkinter `
    main.py

$Release = Join-Path $Root "release\MSS Client"
$SourceDest = Join-Path $Release "source"

if (Test-Path $Release) { Remove-Item $Release -Recurse -Force }
New-Item -ItemType Directory -Path $Release -Force | Out-Null
New-Item -ItemType Directory -Path $SourceDest -Force | Out-Null

Copy-Item (Join-Path $Root "dist\MSS Client.exe") $Release
Write-Host "Copied EXE"

$exclude = @("venv", ".venv", "dist", "build", "release", "__pycache__", ".git")
Get-ChildItem $Root -Force | Where-Object {
    $n = $_.Name
    $n -notin $exclude -and $n -notlike "*.spec"
} | ForEach-Object {
    Copy-Item $_.FullName $SourceDest -Recurse -Force
}

Write-Host "Done: $Release"
Write-Host "  - MSS Client.exe"
Write-Host "  - source\"
