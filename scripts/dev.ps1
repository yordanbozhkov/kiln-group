<#
.SYNOPSIS
  Starts Kiln locally: the platform API (loopback :8765) and the web app (loopback :3000).
  A fresh random session token is generated for every start. It lives only in the environment of the
  two child processes: it is never written to disk, printed, or sent to the browser.
  If this data folder's Kiln is already running, it says so, opens the browser at it and exits 0.
  If the lockfiles or pinned tool versions changed since the last setup (for example after pulling a new version),
  the setup steps they need run again first.
.PARAMETER Dev
  Run the web app with `next dev` (hot reload) instead of the production build.
.PARAMETER NoBrowser
  Do not open the default browser when ready.
.PARAMETER DataDir
  Data folder (projects, database, logs, process record). Default .quanta in the repository. Two copies can run side
  by side with different -DataDir, -ApiPort and -WebPort; stop each with stop.ps1 -DataDir <same folder>.
.PARAMETER SkipUpdate
  Do not re-run setup steps even if the lockfiles or pinned versions changed.
#>
param([int]$ApiPort = 8765, [int]$WebPort = 3000, [string]$DataDir = '', [switch]$Dev, [switch]$NoBrowser, [switch]$SkipUpdate)
# _common.ps1 sets $DataDir to the default data folder, so keep the requested folder before loading it.
$requestedDataDir = $DataDir
. (Join-Path $PSScriptRoot '_common.ps1')
if ($requestedDataDir) { $DataDir = Resolve-QuantaFullPath $requestedDataDir } else { $DataDir = $script:DataDir }
$stopHint = if ($requestedDataDir) { "scripts\stop.ps1 -DataDir `"$DataDir`" (or Stop Kiln.cmd -DataDir `"$DataDir`")" } else { 'scripts\stop.ps1 (or double-click Stop Kiln.cmd)' }

$runDir = Join-Path $DataDir 'run'
$logDir = Join-Path $DataDir 'logs'
New-Item -ItemType Directory -Force $runDir, $logDir | Out-Null
$pidFile = Join-Path $runDir 'pids.json'

# --- Already running? Same test as stop.ps1: process id AND recorded start time. ------------------------------
$run = Get-QuantaRunState $pidFile
if ($run.State -eq 'running') {
    $url = "http://127.0.0.1:$($run.WebPort)/"
    Write-Step "Kiln is already running for this data folder: $url"
    "  Data      $DataDir"
    "  Stop with $stopHint"
    if (-not $NoBrowser -and $run.WebPort) { Start-Process $url }
    exit 0
}
if ($run.State -eq 'partial') {
    throw "Part of Kiln is still running for this data folder and part of it has stopped (see $pidFile). Stop it with $stopHint, then start again."
}
if ($run.State -eq 'stale') {
    Write-Host "  Removing the process record of an earlier run that has ended ($pidFile)."
    Remove-Item -LiteralPath $pidFile -Force
}

# --- Update: re-run the setup steps whose inputs changed since the last completed setup ------------------------
$marker = Read-QuantaSetupMarker $SetupMarker
if (-not $marker) {
    Write-Warning 'No completed setup is recorded (.tools\setup-complete.json is missing). If Kiln does not start, run scripts\setup.ps1.'
} elseif (-not $SkipUpdate) {
    # The function returns its list as one object (leading comma); a cast keeps it a flat list of names, so two or more
    # changed steps reach setup.ps1 -Only as separate values, not as one "tools web" string.
    [string[]]$drift = Get-QuantaSetupDrift $marker (Get-QuantaSetupFingerprint)
    if ((Test-QuantaVenvMoved $RepoRoot) -and ($drift -notcontains 'python')) {
        Write-Step 'This folder was moved or renamed since setup: the Python environment points at the old place and has to be rebuilt.'
        $drift += 'python'
    }
    if ($drift.Count -gt 0) {
        $why = @{ tools = 'the pinned toolchain (toolchain.json)'; python = 'the Python dependencies (uv.lock, pyproject.toml)'; web = 'the web dependencies (package-lock.json, package.json)' }
        Write-Step ('Changed since the last setup: ' + (($drift | ForEach-Object { $why[$_] }) -join '; ') + '. Running setup for: ' + ($drift -join ', '))
        # Reinstalling replaces files that a running copy (another data folder, or a test run) from this folder is using.
        $inUse = @(Get-QuantaProcessesUsing @("$ToolsDir\", (Join-Path $RepoRoot '.venv') + '\'))
        if ($inUse.Count -gt 0) {
            throw ("Another Kiln or test run from this folder is still using the tools that need updating (process ids " +
                (($inUse | ForEach-Object { $_.Id }) -join ', ') + "). Stop it first, then start again. To start without updating, add -SkipUpdate.")
        }
        & (Join-Path $PSScriptRoot 'setup.ps1') -Only $drift
        Write-Step 'Update finished; starting Kiln'
    }
}

# A missing piece after setup finished (a deleted .venv or node_modules, a quarantined node.exe) means the install needs
# repairing: forget that setup finished, so the next Start Kiln.cmd runs it again instead of failing here every time.
$missing = @()
if (-not (Test-Path -LiteralPath $VenvPython)) { $missing += 'the Python environment' }
if (-not (Test-Path -LiteralPath $NodeExe)) { $missing += 'Node.js' }
if (-not (Test-Path -LiteralPath (Join-Path $WebDir 'node_modules\next'))) { $missing += 'the web packages' }
if ($missing.Count -gt 0) {
    Remove-Item -LiteralPath $SetupMarker -Force -ErrorAction SilentlyContinue
    throw ("Kiln is not fully installed (missing: $($missing -join ', ')). Run Start Kiln.cmd again to repair it, " +
           'or run scripts\setup.ps1.')
}
foreach ($port in @($ApiPort, $WebPort)) {
    if (-not (Test-PortFree $port)) { throw "Port $port is already in use on 127.0.0.1. Stop the other program or pass -ApiPort / -WebPort." }
}
if (-not (Test-Path -LiteralPath $GodotExe)) { Write-Warning 'The Godot runtime is not installed: games can be compiled but not played. Run scripts\setup.ps1.' }

$nextBin = Join-Path $WebDir 'node_modules\next\dist\bin\next'
$buildId = Join-Path $WebDir '.next\BUILD_ID'
# Rebuild when the source is newer than the last build (for example after pulling an update), not only on first start.
$staleBuild = $false
if (Test-Path -LiteralPath $buildId) {
    $builtAt = (Get-Item -LiteralPath $buildId).LastWriteTime
    $sources = @(Get-ChildItem -LiteralPath (Join-Path $WebDir 'app'), (Join-Path $WebDir 'components'), (Join-Path $WebDir 'lib'), (Join-Path $WebDir 'public') -Recurse -File)
    # The relay and its security headers, the build settings and the package list change the build too.
    $sources += @('proxy.ts', 'next.config.ts', 'tsconfig.json', 'package.json', 'package-lock.json') |
        ForEach-Object { Join-Path $WebDir $_ } | Where-Object { Test-Path -LiteralPath $_ } | ForEach-Object { Get-Item -LiteralPath $_ }
    $staleBuild = $null -ne ($sources | Where-Object { $_.LastWriteTime -gt $builtAt } | Select-Object -First 1)
}
if (-not $Dev -and (-not (Test-Path -LiteralPath $buildId) -or $staleBuild)) {
    Write-Step $(if ($staleBuild) { 'Rebuilding web app (source changed since the last build)' } else { 'Building web app (first start)' })
    Push-Location $WebDir
    try { & $NodeExe $nextBin build; if ($LASTEXITCODE -ne 0) { throw "web build failed ($LASTEXITCODE)" } } finally { Pop-Location }
}

# Keep the previous five runs of each log instead of overwriting them.
foreach ($name in @('api.out.log', 'api.err.log', 'web.out.log', 'web.err.log')) { Move-QuantaLog (Join-Path $logDir $name) 5 }

# Environment for the children only. The token is removed from this shell again in the finally block.
$env:QUANTA_TOKEN = New-RandomToken
$env:QUANTA_API_PORT = "$ApiPort"
$env:QUANTA_WEB_PORT = "$WebPort"
$env:QUANTA_API_URL = "http://127.0.0.1:$ApiPort"
$env:QUANTA_DATA_DIR = $DataDir
$env:PYTHONPATH = (Join-Path $RepoRoot 'engine') + ';' + (Join-Path $RepoRoot 'services\platform-api')
$env:PYTHONUNBUFFERED = '1'
$started = @()
try {
    Write-Step "Starting platform API on http://127.0.0.1:$ApiPort"
    $api = Start-Process -FilePath $VenvPython -ArgumentList @('-m', 'quanta_api') -WorkingDirectory $RepoRoot -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $logDir 'api.out.log') -RedirectStandardError (Join-Path $logDir 'api.err.log')
    $started += [pscustomobject]@{ name = 'api'; pid = $api.Id; started = $api.StartTime.ToUniversalTime().ToString('o'); port = $ApiPort }

    Write-Step "Starting web app on http://127.0.0.1:$WebPort"
    $mode = if ($Dev) { 'dev' } else { 'start' }
    $web = Start-Process -FilePath $NodeExe -ArgumentList @("`"$nextBin`"", $mode, '--hostname', '127.0.0.1', '--port', "$WebPort") -WorkingDirectory $WebDir `
        -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logDir 'web.out.log') -RedirectStandardError (Join-Path $logDir 'web.err.log')
    $started += [pscustomobject]@{ name = 'web'; pid = $web.Id; started = $web.StartTime.ToUniversalTime().ToString('o'); port = $WebPort }
    ConvertTo-Json -InputObject $started | Set-Content -LiteralPath $pidFile -Encoding utf8

    $deadline = (Get-Date).AddSeconds(90)
    $apiReady = $false; $webReady = $false
    while ((Get-Date) -lt $deadline -and -not ($apiReady -and $webReady)) {
        if ($api.HasExited) { throw "The API exited during start-up. See $logDir\api.err.log" }
        if ($web.HasExited) { throw "The web app exited during start-up. See $logDir\web.err.log" }
        if (-not $apiReady) { try { $apiReady = (Invoke-RestMethod -Uri "http://127.0.0.1:$ApiPort/health" -TimeoutSec 2).status -eq 'ok' } catch { } }
        if (-not $webReady) { try { $webReady = (Invoke-WebRequest -Uri "http://127.0.0.1:$WebPort/" -UseBasicParsing -TimeoutSec 5).StatusCode -eq 200 } catch { } }
        if (-not ($apiReady -and $webReady)) { Start-Sleep -Milliseconds 500 }
    }
    if (-not ($apiReady -and $webReady)) { throw "Kiln did not become ready within 90 seconds (api=$apiReady web=$webReady). See $logDir." }
} catch {
    foreach ($p in $started) { Invoke-QuantaNative { & taskkill.exe /PID $p.pid /T /F 2>$null | Out-Null } }
    if (Test-Path -LiteralPath $pidFile) { Remove-Item -LiteralPath $pidFile -Force }
    throw
} finally {
    Remove-Item Env:QUANTA_TOKEN -ErrorAction SilentlyContinue
}

Write-Step 'Kiln is running'
"  Web app   http://127.0.0.1:$WebPort"
"  API       http://127.0.0.1:$ApiPort (loopback only, token-protected)"
"  Data      $DataDir"
"  Logs      $logDir (the previous five runs are kept)"
"  Stop with $stopHint"
'  Problem?  scripts\diagnostics.ps1 writes a zip of logs and versions to attach to a report (it sends nothing).'
if (-not $NoBrowser) { Start-Process "http://127.0.0.1:$WebPort/" }
