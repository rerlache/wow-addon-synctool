param(
    [Parameter(Mandatory = $true)][string]$ExePath,
    [Parameter(Mandatory = $true)][string]$ArchivePath,
    [Parameter(Mandatory = $true)][string]$Version
)

$ErrorActionPreference = 'Stop'
$exe = (Resolve-Path -LiteralPath $ExePath).Path
$readme = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\RELEASE_README.md')).Path
$archive = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($ArchivePath)
if (Test-Path -LiteralPath $archive) {
    throw "Archive already exists: $archive"
}

$info = (Get-Item -LiteralPath $exe).VersionInfo
if ($info.FileVersion -cne $Version -or $info.ProductVersion -cne $Version -or
    -not $info.FileDescription -or -not $info.ProductName -or
    -not $info.CompanyName -or -not $info.LegalCopyright) {
    throw "EXE version metadata is missing or does not match $Version"
}

$tempDir = Join-Path ([System.IO.Path]::GetTempPath()) "RHWoWSync-package-$([guid]::NewGuid())"
try {
    $staging = Join-Path $tempDir 'staging'
    $extracted = Join-Path $tempDir 'extracted'
    New-Item -ItemType Directory -Path $staging, $extracted | Out-Null
    Copy-Item -LiteralPath $exe -Destination (Join-Path $staging 'RHWoWSync.exe')
    Copy-Item -LiteralPath $readme -Destination (Join-Path $staging 'README.md')
    Compress-Archive -LiteralPath (Join-Path $staging 'RHWoWSync.exe'), (Join-Path $staging 'README.md') `
        -DestinationPath $archive

    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zip = [System.IO.Compression.ZipFile]::OpenRead($archive)
    try {
        $names = @($zip.Entries | ForEach-Object { $_.FullName } | Sort-Object)
        if ($names.Count -ne 2 -or $names[0] -cne 'README.md' -or $names[1] -cne 'RHWoWSync.exe') {
            throw "Unexpected ZIP entries: $($names -join ', ')"
        }
    }
    finally {
        $zip.Dispose()
    }
    Expand-Archive -LiteralPath $archive -DestinationPath $extracted
    foreach ($pair in @(@($exe, 'RHWoWSync.exe'), @($readme, 'README.md'))) {
        if ((Get-FileHash -LiteralPath $pair[0]).Hash -cne
            (Get-FileHash -LiteralPath (Join-Path $extracted $pair[1])).Hash) {
            throw "ZIP content differs from source: $($pair[1])"
        }
    }

    $out = Join-Path $tempDir 'check-out.txt'
    $err = Join-Path $tempDir 'check-err.txt'
    $process = Start-Process -FilePath (Join-Path $extracted 'RHWoWSync.exe') -ArgumentList '--check' `
        -WorkingDirectory $extracted -PassThru -RedirectStandardOutput $out -RedirectStandardError $err
    if (-not $process.WaitForExit(60000)) {
        $process.Kill()
        $process.WaitForExit()
        throw 'Packaged EXE runtime check timed out'
    }
    if ($process.ExitCode -ne 0) {
        throw "Packaged EXE runtime check failed ($($process.ExitCode)): $(Get-Content -LiteralPath $err -Raw)"
    }
    Write-Host "Validated archive and packaged EXE: $archive"
}
finally {
    if (Test-Path -LiteralPath $tempDir) {
        Remove-Item -LiteralPath $tempDir -Recurse -Force
    }
}
