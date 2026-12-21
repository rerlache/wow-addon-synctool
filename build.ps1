param(
    [string] $PythonPath,
    [string] $OutputDirectory = (Join-Path $PSScriptRoot 'dist')
)

$ErrorActionPreference = 'Stop'

# Prüfe ob Virtual Environment aktiv ist
$venvActive = $null
if ($env:VIRTUAL_ENV) {
    $venvActive = $env:VIRTUAL_ENV
    Write-Host "✓ Virtual Environment aktiv: $venvActive" -ForegroundColor Green
} else {
    Write-Host "⚠ Kein Virtual Environment aktiv. Versuche zu aktivieren..." -ForegroundColor Yellow
    
    $venvScripts = @(
        (Join-Path $PSScriptRoot '.venv\Scripts\Activate.ps1'),
        (Join-Path $PSScriptRoot '.\.venv\Scripts\Activate.ps1')
    )
    
    $venvActivateScript = $venvScripts | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } |
        Select-Object -First 1
    
    if ($venvActivateScript) {
        Write-Host "  Aktiviere: $venvActivateScript" -ForegroundColor Cyan
        & $venvActivateScript
        if ($LASTEXITCODE -eq 0) {
            Write-Host "✓ Virtual Environment aktiviert" -ForegroundColor Green
            $venvActive = $env:VIRTUAL_ENV
        } else {
            throw "Fehler beim Aktivieren des Virtual Environment"
        }
    } else {
        Write-Host "⚠ Virtual Environment nicht gefunden. Erstelle eines..." -ForegroundColor Yellow
        Push-Location $PSScriptRoot
        try {
            python -m venv .venv
            Write-Host "✓ Virtual Environment erstellt" -ForegroundColor Green
            & .\.venv\Scripts\Activate.ps1
            Write-Host "✓ Virtual Environment aktiviert" -ForegroundColor Green
            $venvActive = $env:VIRTUAL_ENV
            
            Write-Host ""
            Write-Host "Installiere Abhängigkeiten..." -ForegroundColor Cyan
            pip install --upgrade pip setuptools wheel
            pip install -r requirements.txt
            pip install -r requirements-build.txt
            Write-Host "✓ Abhängigkeiten installiert" -ForegroundColor Green
        }
        finally {
            Pop-Location
        }
    }
}

if (-not $PythonPath) {
    $candidates = @(
        (Join-Path $venvActive 'Scripts\python.exe'),
        (Join-Path $PSScriptRoot '.venv\Scripts\python.exe'),
        (Join-Path $PSScriptRoot '..\.venv\Scripts\python.exe'),
        'python.exe'
    )
    $PythonPath = $candidates | Where-Object { 
        if ($_ -eq 'python.exe') {
            # System Python
            (Get-Command python -ErrorAction SilentlyContinue) -ne $null
        } else {
            Test-Path -LiteralPath $_ -PathType Leaf
        }
    } | Select-Object -First 1
}

if (-not $PythonPath -or -not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) {
    throw 'Python-Umgebung nicht gefunden. Virtual Environment kann nicht aktiviert werden.'
}

$PythonPath = (Resolve-Path -LiteralPath $PythonPath).Path
$OutputDirectory = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)

Write-Host ""
Write-Host "🏗️  Baue Executable..." -ForegroundColor Cyan
Write-Host "  Python: $PythonPath" -ForegroundColor DarkGray
Write-Host "  Output: $OutputDirectory" -ForegroundColor DarkGray
Write-Host ""

Push-Location $PSScriptRoot
try {
    & $PythonPath -m PyInstaller --noconfirm --clean --onefile --windowed `
        --name RHWoWSync --hidden-import pystray._win32 `
        --copy-metadata Pillow --copy-metadata pystray `
        --icon assets/RHWoWFToolsLogo-Compact.ico `
        --add-data "assets/RHWoWFToolsLogo-Compact.png;assets" `
        --add-data "assets/RHWoWFToolsLogo-Compact.ico;assets" `
        --add-data "assets/RHWoWFToolsLogo-Header.png;assets" `
        --add-data "assets/RHWoWFToolsLogo-Square.png;assets" `
        --distpath $OutputDirectory `
        "src/rh_wow_forever_sync/__main__.py"
    
    if ($LASTEXITCODE -ne 0) {
        throw 'EXE-Build fehlgeschlagen. Abhängigkeiten prüfen und eine laufende RHWoWSync.exe beenden.'
    }

    # With --onefile, the exe is directly in the dist folder
    $exe = Join-Path $OutputDirectory 'RHWoWSync.exe'
    if (-not (Test-Path $exe)) {
        throw "EXE nicht gefunden: $exe"
    }
    
    Write-Host ""
    Write-Host "✓ Führe Laufzeitprüfung durch..." -ForegroundColor Cyan
    $process = Start-Process -FilePath $exe -ArgumentList '--check' -Wait -PassThru -RedirectStandardOutput "$PSScriptRoot\check_output.txt" -RedirectStandardError "$PSScriptRoot\check_error.txt"
    
    if ($process.ExitCode -ne 0) {
        $output = Get-Content "$PSScriptRoot\check_output.txt" -ErrorAction SilentlyContinue
        $error_output = Get-Content "$PSScriptRoot\check_error.txt" -ErrorAction SilentlyContinue
        Write-Host "❌ Laufzeitprüfung fehlgeschlagen (Exitcode $($process.ExitCode))." -ForegroundColor Red
        if ($output) {
            Write-Host "   Output: $output" -ForegroundColor DarkRed
        }
        if ($error_output) {
            Write-Host "   Error: $error_output" -ForegroundColor DarkRed
        }
        throw "EXE-Laufzeitprüfung fehlgeschlagen"
    }
    
    # Lese und zeige Check-Output
    $check_result = Get-Content "$PSScriptRoot\check_output.txt" -ErrorAction SilentlyContinue
    if ($check_result) {
        Write-Host "   Ergebnis: $check_result" -ForegroundColor Green
    }
    
    Write-Host ""
    Write-Host "✅ EXE erfolgreich erstellt und getestet:" -ForegroundColor Green
    Write-Host "   $exe" -ForegroundColor Green
    Write-Host ""
    Write-Host "📦 Größe: $((Get-Item $exe).Length / 1MB -as [int])MB" -ForegroundColor DarkGray
    
    # Cleanup temp files
    Remove-Item "$PSScriptRoot\check_output.txt" -ErrorAction SilentlyContinue
    Remove-Item "$PSScriptRoot\check_error.txt" -ErrorAction SilentlyContinue
}
finally {
    Pop-Location
}

