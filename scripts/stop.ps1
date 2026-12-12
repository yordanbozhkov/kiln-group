<#
.SYNOPSIS
  Stops the Quanta processes that scripts\dev.ps1 started, and nothing else. Each recorded process id is
  checked against its recorded start time first, so a reused id belonging to another program is left alone.
#>
param([string]$DataDir = '')
. (Join-Path $PSScriptRoot '_common.ps1')
if ($DataDir -eq '') { $DataDir = $script:DataDir }
$pidFile = Join-Path $DataDir 'run\pids.json'
if (-not (Test-Path $pidFile)) { 'Quanta is not running (no process record found).'; return }

$records = @(Get-Content $pidFile -Raw | ConvertFrom-Json | ForEach-Object { $_ })
foreach ($record in $records) {
    $proc = Get-Process -Id $record.pid -ErrorAction SilentlyContinue
    if (-not $proc) { "  $($record.name): already stopped"; continue }
    $recorded = [datetime]::Parse($record.started, $null, [System.Globalization.DateTimeStyles]::RoundtripKind)
    if ([math]::Abs(($proc.StartTime.ToUniversalTime() - $recorded).TotalSeconds) -gt 2) {
        "  $($record.name): process id $($record.pid) now belongs to another program; left alone"; continue
    }
    # /T also ends children of that process (the Python launcher's interpreter, any game window it opened).
    & taskkill.exe /PID $record.pid /T /F 2>$null | Out-Null
    "  $($record.name): stopped (pid $($record.pid))"
}
Remove-Item $pidFile -Force
'Quanta stopped.'
