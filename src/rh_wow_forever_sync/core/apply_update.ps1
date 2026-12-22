$ErrorActionPreference = 'Stop'
$executable = $env:RH_UPDATE_EXECUTABLE
$staged = $env:RH_UPDATE_STAGED
$backup = "$staged.backup"
$movedOriginal = $false
$installed = $false
function Show-UpdateError([string]$failure, [string]$backupPath) {
    Add-Type -AssemblyName System.Windows.Forms
    [System.Windows.Forms.MessageBox]::Show(
        "Update failed: $failure`nPrevious executable backup (if created): $backupPath",
        'RHWoWSync Update', 'OK', 'Error'
    ) | Out-Null
}
try {
    $parent = Get-Process -Id ([int]$env:RH_UPDATE_PID) -ErrorAction SilentlyContinue
    if ($parent -and -not $parent.WaitForExit(120000)) {
        throw 'The application did not exit within two minutes.'
    }

    for ($attempt = 0; $attempt -lt 120; $attempt++) {
        try {
            Move-Item -LiteralPath $executable -Destination $backup -ErrorAction Stop
            $movedOriginal = $true
            break
        } catch {
            if ($attempt -eq 119) { throw }
            Start-Sleep -Milliseconds 500
        }
    }
    Move-Item -LiteralPath $staged -Destination $executable -ErrorAction Stop
    $installed = $true
    $process = Start-Process -FilePath $executable -WorkingDirectory (Split-Path -LiteralPath $executable) `
        -PassThru -ErrorAction Stop
    if ($process.WaitForExit(3000) -and $process.ExitCode -ne 0) {
        throw "The updated executable exited with code $($process.ExitCode)."
    }
} catch {
    $failure = $_.Exception.Message
    if ($movedOriginal) {
        try {
            if ($installed) { Move-Item -LiteralPath $executable -Destination $staged -ErrorAction Stop }
            Move-Item -LiteralPath $backup -Destination $executable -ErrorAction Stop
        } catch {
            $failure += "`nCould not restore the previous executable: $($_.Exception.Message)`nBackup: $backup"
        }
    }
    Show-UpdateError $failure $backup
}
