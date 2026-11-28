# Construit dist\USB-AirPrint\ (PyInstaller) puis dist\USB-AirPrint-Setup-x.y.z.exe (Inno Setup).
#   powershell -ExecutionPolicy Bypass -File build.ps1
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

$version = (Select-String -Path src\moteur.py -Pattern '^VERSION = "(.+)"').Matches[0].Groups[1].Value
Write-Host "== USB AirPrint $version"

python -m pip install --user -q -r requirements.txt pyinstaller
python tools\make_icon.py

python -m PyInstaller --noconfirm --clean --windowed --onedir `
    --name USB-AirPrint --icon assets\icon.ico `
    --add-data "assets;assets" `
    --hidden-import pystray._win32 `
    --version-file installer\version_info.txt `
    --distpath build\dist --workpath build\work `
    src\app.py
if ($LASTEXITCODE) { throw "PyInstaller a échoué" }

$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
          "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
          "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 introuvable (winget install JRSoftware.InnoSetup)" }
& $iscc /Qp "/DAppVersion=$version" installer\usb-airprint.iss
if ($LASTEXITCODE) { throw "Inno Setup a échoué" }

Compress-Archive -Path build\dist\USB-AirPrint\*-DestinationPath "dist\USB-AirPrint-$version-portable.zip" -Force
Get-ChildItem dist -File | Format-Table Name, @{n='Mo'; e={[math]::Round($_.Length / 1MB, 1)}}
