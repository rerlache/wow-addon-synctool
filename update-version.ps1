# -*- coding: utf-8 -*-
<#
.SYNOPSIS
    Aktualisiert die Versionsnummer zentral in version.py und erstellt einen Git-Tag
.DESCRIPTION
    Dieses Skript aktualisiert:
    - VERSION in src/rh_wow_forever_sync/version.py
    - Erstellt einen Git-Tag v<version>
    - Aktualisiert CHANGELOG.md mit Versionierung
.PARAMETER NewVersion
    Die neue Versionsnummer (z.B. "1.0.1" oder "2.0.0")
.PARAMETER Message
    Optionale Release-Notes / Commit-Nachricht
.EXAMPLE
    .\update-version.ps1 -NewVersion "1.0.1"
    .\update-version.ps1 -NewVersion "1.1.0" -Message "New addon sync features"
#>

param(
    [Parameter(Mandatory = $true)]
    [string] $NewVersion,
    
    [Parameter(Mandatory = $false)]
    [string] $Message
)

$ErrorActionPreference = 'Stop'

# Validiere Versionsformat
if (-not ($NewVersion -match '^\d+\.\d+\.\d+(-[a-zA-Z0-9]+)?$')) {
    throw "Invalid version format. Use semantic versioning (e.g., 1.0.0, 2.1.3-beta)"
}

$repoRoot = $PSScriptRoot
$versionFile = Join-Path $repoRoot "src/rh_wow_forever_sync/version.py"
$changelogFile = Join-Path $repoRoot "CHANGELOG.md"

Write-Host "📌 Aktualisiere Versionsnummer auf $NewVersion" -ForegroundColor Cyan
Write-Host ""

# 1. Lese aktuelle Version
Write-Host "1️⃣  Lese aktuelle Version..." -ForegroundColor DarkCyan
$versionContent = Get-Content $versionFile -Raw
if ($versionContent -match '__version__\s*=\s*"([^"]+)"') {
    $currentVersion = $matches[1]
    Write-Host "   Aktuelle Version: $currentVersion" -ForegroundColor DarkGray
} else {
    throw "VERSION nicht in version.py gefunden"
}

# 2. Aktualisiere version.py
Write-Host ""
Write-Host "2️⃣  Aktualisiere version.py..." -ForegroundColor DarkCyan
$newContent = $versionContent -replace '__version__\s*=\s*"[^"]+"', "__version__ = `"$NewVersion`""
$newContent = $newContent -replace '__version_info__\s*=\s*\([^)]+\)', "__version_info__ = ($(($NewVersion -split '\.')[0]), $(($NewVersion -split '\.')[1]), $(($NewVersion -split '\.')[2]))"
$newContent | Set-Content -LiteralPath $versionFile -Encoding UTF8
Write-Host "   ✓ version.py aktualisiert" -ForegroundColor Green

# 3. Aktualisiere CHANGELOG.md (falls Nachricht vorhanden)
if ($Message) {
    Write-Host ""
    Write-Host "3️⃣  Aktualisiere CHANGELOG.md..." -ForegroundColor DarkCyan
    
    $date = Get-Date -Format "yyyy-MM-dd"
    $newEntry = "## [$NewVersion] - $date`n`n$Message`n`n"
    
    $changelogContent = Get-Content $changelogFile -Raw
    # Suche nach der ersten Versionslinie und füge dort ein
    $updateChangelog = $changelogContent -replace "^(# Changelog\n+)", "`$1$newEntry"
    $updateChangelog | Set-Content -LiteralPath $changelogFile -Encoding UTF8
    Write-Host "   ✓ CHANGELOG.md aktualisiert" -ForegroundColor Green
}

# 4. Git Commit und Tag
Write-Host ""
Write-Host "4️⃣  Git Commit und Tag..." -ForegroundColor DarkCyan

Push-Location $repoRoot
try {
    # Prüfe ob Git verfügbar ist
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
        throw "Git nicht gefunden. Bitte installieren Sie Git."
    }
    
    # Prüfe ob Änderungen vorhanden sind
    $status = git status --porcelain
    if (-not $status) {
        Write-Host "   ⚠ Keine Änderungen zum Committen" -ForegroundColor Yellow
    } else {
        # Stage und Commit
        git add "src/rh_wow_forever_sync/version.py"
        if ($Message) {
            git add "CHANGELOG.md"
        }
        
        $commitMessage = "Release v$NewVersion"
        if ($Message) {
            $commitMessage = "$commitMessage`n`n$Message"
        }
        $commitMessage += "`n`nCo-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
        
        git commit -m $commitMessage
        Write-Host "   ✓ Commit erstellt: v$NewVersion" -ForegroundColor Green
        
        # Erstelle Tag
        git tag -a "v$NewVersion" -m "Version $NewVersion"
        Write-Host "   ✓ Git-Tag erstellt: v$NewVersion" -ForegroundColor Green
    }
    
    Write-Host ""
    Write-Host "✅ Versionierung abgeschlossen!" -ForegroundColor Green
    Write-Host ""
    Write-Host "Nächste Schritte:" -ForegroundColor Cyan
    Write-Host "  1. Überprüfe die Änderungen: git log --oneline -5" -ForegroundColor DarkGray
    Write-Host "  2. Push zum Remote: git push origin main --tags" -ForegroundColor DarkGray
    Write-Host "  3. Release-Workflow auf GitHub Actions startet automatisch" -ForegroundColor DarkGray
    Write-Host ""
}
finally {
    Pop-Location
}
