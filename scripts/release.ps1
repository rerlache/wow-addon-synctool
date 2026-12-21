#Requires -Version 7.0
<#
.SYNOPSIS
    Erstellt einen Release für das RH WoW Forever Sync Tool mit ZIP-Paketierung
    
.DESCRIPTION
    Dieses Skript:
    1. Erstellt einen Release-Build mit PyInstaller
    2. Packt die EXE mit README und Changelog in eine ZIP-Datei
    3. Erstellt GitHub Release Tag und Push (optional)
    
.PARAMETER Version
    Versionsnummer (z.B. "0.2.0"). Wenn nicht angegeben, wird aus der letzten Tag gelesen.
    
.PARAMETER CreateGitTag
    Wenn $true, erstellt und pusht einen Git Tag
    
.PARAMETER Draft
    Wenn $true, erstellt einen Draft Release auf GitHub
    
.EXAMPLE
    .\release.ps1 -Version "0.2.0" -CreateGitTag
#>

param(
    [string]$Version,
    [switch]$CreateGitTag,
    [switch]$Draft = $false
)

# --- Konfiguration ---
$RootPath = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$SourceDir = Join-Path $RootPath "src"
$DistDir = Join-Path $RootPath "dist"
$ReleaseDir = Join-Path $RootPath "releases"
$ReadmeSource = Join-Path $RootPath "RELEASE_README.md"
$ChangelogSource = Join-Path $RootPath "CHANGELOG.md"
$PyInstallerScript = Join-Path $SourceDir "rh_wow_forever_sync\__main__.py"
$IconPath = Join-Path $RootPath "assets\RHWoWFToolsLogo-Compact.ico"

# --- Versionierung ermitteln ---
if (-not $Version) {
    # Versuche letzte Git Tag zu lesen
    try {
        $gitTag = & git describe --tags --abbrev=0 2>$null
        $Version = $gitTag -replace '^v', ''
        Write-Host "✓ Version aus Git Tag: $Version" -ForegroundColor Green
    }
    catch {
        Write-Host "⚠ Keine Git Tag gefunden. Bitte Version angeben: .\release.ps1 -Version '0.2.0'" -ForegroundColor Yellow
        exit 1
    }
}

Write-Host ""
Write-Host "🚀 RH WoW Forever Sync Tool - Release $Version" -ForegroundColor Cyan
Write-Host "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━" -ForegroundColor DarkGray

# --- Virtual Environment prüfen/aktivieren ---
Write-Host ""
Write-Host "🔧 Vorbereitung..." -ForegroundColor Cyan

$venvPath = Join-Path $RootPath ".venv"
if (-not (Test-Path $venvPath)) {
    Write-Host "⚠ Virtual Environment nicht gefunden. Erstelle..." -ForegroundColor Yellow
    & python -m venv $venvPath
}

$activateScript = Join-Path $venvPath "Scripts\Activate.ps1"
& $activateScript

# Dependencies installieren
Write-Host "  📦 Installiere Dependencies..." -ForegroundColor DarkGray
& pip install -q -r "$RootPath\requirements.txt" 2>$null
& pip install -q PyInstaller 2>$null

# --- Build durchführen ---
Write-Host ""
Write-Host "🏗️  Baue Release EXE..." -ForegroundColor Cyan

# Clean dist
if (Test-Path $DistDir) {
    Remove-Item $DistDir -Recurse -Force
}

$assetFiles = @(
    "assets/RHWoWFToolsLogo-Compact.png",
    "assets/RHWoWFToolsLogo-Compact.ico",
    "assets/RHWoWFToolsLogo-Header.png",
    "assets/RHWoWFToolsLogo-Square.png"
)

$addDataArgs = @()
foreach ($asset in $assetFiles) {
    $assetPath = Join-Path $RootPath $asset
    if (Test-Path $assetPath) {
        $addDataArgs += "--add-data", "$assetPath;assets"
    }
}

Push-Location $RootPath
try {
    & python -m PyInstaller --noconfirm --clean --onefile --windowed `
        --name RHWoWSync `
        --hidden-import pystray._win32 `
        --copy-metadata Pillow `
        --copy-metadata pystray `
        --icon $IconPath `
        @addDataArgs `
        --distpath $DistDir `
        $PyInstallerScript
    
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller fehlgeschlagen"
    }
    
    $exe = Join-Path $DistDir "RHWoWSync.exe"
    if (-not (Test-Path $exe)) {
        throw "EXE nicht gefunden: $exe"
    }
    
    $exeSize = (Get-Item $exe).Length / 1MB
    Write-Host "✓ EXE erstellt: $exe ($([math]::Round($exeSize, 2))MB)" -ForegroundColor Green
}
finally {
    Pop-Location
}

# --- ZIP-Paketierung ---
Write-Host ""
Write-Host "📦 Erstelle ZIP-Paket..." -ForegroundColor Cyan

if (-not (Test-Path $ReleaseDir)) {
    New-Item -ItemType Directory -Path $ReleaseDir | Out-Null
}

$tempPackageDir = Join-Path $RootPath "temp_release_package"
if (Test-Path $tempPackageDir) {
    Remove-Item $tempPackageDir -Recurse -Force
}

New-Item -ItemType Directory -Path $tempPackageDir | Out-Null

# Kopiere Dateien
Copy-Item (Join-Path $DistDir "RHWoWSync.exe") "$tempPackageDir/" -Force
Copy-Item $ReadmeSource "$tempPackageDir/README.md" -Force
Copy-Item $ChangelogSource "$tempPackageDir/CHANGELOG.md" -Force

# Erstelle ZIP
$zipFileName = "RHWoWSync-v${Version}-win64.zip"
$zipPath = Join-Path $ReleaseDir $zipFileName

if (Test-Path $zipPath) {
    Remove-Item $zipPath -Force
}

Compress-Archive -Path "$tempPackageDir/*" -DestinationPath $zipPath -Force

$zipSize = (Get-Item $zipPath).Length / 1MB
Write-Host "✓ ZIP erstellt: $zipPath ($([math]::Round($zipSize, 2))MB)" -ForegroundColor Green

# Cleanup
Remove-Item $tempPackageDir -Recurse -Force

# --- Git Tag erstellen (optional) ---
if ($CreateGitTag) {
    Write-Host ""
    Write-Host "🏷️  Erstelle Git Tag..." -ForegroundColor Cyan
    
    $tagName = "v$Version"
    
    # Prüfe ob Tag existiert
    $existingTag = & git tag -l $tagName 2>$null
    if ($existingTag) {
        Write-Host "⚠ Tag $tagName existiert bereits" -ForegroundColor Yellow
        $response = Read-Host "Überschreiben? (j/n)"
        if ($response -eq 'j') {
            & git tag -d $tagName 2>$null
        }
        else {
            Write-Host "Abgebrochen." -ForegroundColor Yellow
            exit 1
        }
    }
    
    # Lese Changelog-Einträge für diese Version
    $changelogContent = Get-Content $ChangelogSource -Raw
    $tagMessage = "Release $Version`n`nSiehe CHANGELOG.md für Details."
    
    & git tag -a $tagName -m $tagMessage
    Write-Host "✓ Tag erstellt: $tagName" -ForegroundColor Green
    
    # Push (optional)
    $pushResponse = Read-Host "Tag jetzt pushen? (j/n)"
    if ($pushResponse -eq 'j') {
        & git push origin $tagName
        Write-Host "✓ Tag gepusht" -ForegroundColor Green
    }
}

# --- Release-Zusammenfassung ---
Write-Host ""
Write-Host "✅ Release fertig!" -ForegroundColor Green
Write-Host ""
Write-Host "Release-Dateien:" -ForegroundColor Cyan
Write-Host "  📦 $zipFileName"
Write-Host "  💾 Speicherort: $ReleaseDir"
Write-Host ""
Write-Host "Nächste Schritte:" -ForegroundColor Cyan
if (-not $CreateGitTag) {
    Write-Host "  1. .\release.ps1 -Version '$Version' -CreateGitTag"
    Write-Host "  2. Oder manuell: git tag -a v$Version -m 'Release $Version'"
}
else {
    Write-Host "  1. Release in GitHub hochladen (Releases → Draft Release)"
    Write-Host "  2. ZIP und CHANGELOG.md als Assets hinzufügen"
    Write-Host "  3. Release veröffentlichen"
}
Write-Host ""
Write-Host "Oder verwende GitHub Actions:" -ForegroundColor Cyan
Write-Host "  git push origin v$Version  # Triggert automatischen Release-Build"
Write-Host ""
