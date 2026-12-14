<#
.SYNOPSIS
  Stops the Kiln processes that scripts\dev.ps1 started, and nothing else. Each recorded process id is
  checked against its recorded start time first, so a reused id belonging to another program is left alone.
.PARAMETER DataDir
  The same data folder that was given to dev.ps1 (default .quanta in the repository).
#>
param([string]$DataDir = '')
# _common.ps1 sets $DataDir to the default data folder, so keep the requested folder before loading it.
$requestedDataDir = $DataDir
. (Join-Path $PSScriptRoot '_common.ps1')
if ($requestedDataDir) { $DataDir = Resolve-QuantaFullPath $requestedDataDir } else { $DataDir = $script:DataDir }
$pidFile = Join-Path $DataDir 'run\pids.json'
if (-not (Test-Path -LiteralPath $pidFile)) { "Kiln is not running for $DataDir (no process record found)."; return }

$run = Get-QuantaRunState $pidFile
foreach ($record in $run.Records) {
    $proc = Get-Process -Id $record.pid -ErrorAction SilentlyContinue
    if (-not $proc) { "  $($record.name): already stopped"; continue }
    # Same test as dev.ps1 uses to decide whether Kiln is running: process id AND recorded start time.
    if (-not (Test-QuantaProcessRecord $record)) {
        "  $($record.name): process id $($record.pid) now belongs to another program; left alone"; continue
    }
    # /T also ends children of that process (the Python launcher's interpreter, any game window it opened).
    Invoke-QuantaNative { & taskkill.exe /PID $record.pid /T /F 2>$null | Out-Null }
    "  $($record.name): stopped (pid $($record.pid))"
}
Remove-Item -LiteralPath $pidFile -Force
'Kiln stopped.'
