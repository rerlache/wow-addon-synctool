param(
    [string] $PythonPath,
    [string] $OutputDirectory = (Join-Path $PSScriptRoot 'dist')
)

$ErrorActionPreference = 'Stop'

if (-not $PythonPath) {
    $candidates = @(
        (Join-Path $PSScriptRoot '.venv\Scripts\python.exe'),
        (Join-Path $PSScriptRoot '..\.venv\Scripts\python.exe')
    )
    $PythonPath = $candidates | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } |
        Select-Object -First 1
}
if (-not $PythonPath -or -not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) {
    throw 'Python-Umgebung nicht gefunden. Siehe WindowsSync\README.md zur Einrichtung oder -PythonPath angeben.'
}
$PythonPath = (Resolve-Path -LiteralPath $PythonPath).Path
$OutputDirectory = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)

Push-Location $PSScriptRoot
try {
    & $PythonPath -m PyInstaller --noconfirm --clean --onefile --windowed `
        --name SagaLogSync --hidden-import pystray._win32 `
        --copy-metadata Pillow --copy-metadata pystray `
        --icon SagaLog.ico --add-data 'SagaLog.jpg;.' --add-data 'SagaLog.ico;.' `
        --distpath $OutputDirectory app.py
    if ($LASTEXITCODE -ne 0) {
        throw 'EXE-Build fehlgeschlagen. Abhaengigkeiten pruefen und eine laufende SagaLogSync.exe beenden.'
    }

    $exe = Join-Path $OutputDirectory 'SagaLogSync.exe'
    $process = Start-Process -FilePath $exe -ArgumentList '--check' -Wait -PassThru
    if ($process.ExitCode -ne 0) {
        throw "EXE-Laufzeitpruefung fehlgeschlagen (Exitcode $($process.ExitCode))."
    }
    Write-Host "EXE erfolgreich erstellt und geprueft: $exe"
}
finally {
    Pop-Location
}
