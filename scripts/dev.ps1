<#
.SYNOPSIS
  Starts Kiln locally: the platform API (loopback :8765) and the web app (loopback :3000).
  A fresh random session token is generated for every start. It lives only in the environment of the
  two child processes: it is never written to disk, printed, or sent to the browser.
.PARAMETER Dev
  Run the web app with `next dev` (hot reload) instead of the production build.
.PARAMETER NoBrowser
  Do not open the default browser when ready.
#>
param([int]$ApiPort = 8765, [int]$WebPort = 3000, [string]$DataDir = '', [switch]$Dev, [switch]$NoBrowser)
. (Join-Path $PSScriptRoot '_common.ps1')

if (-not (Test-Path $VenvPython) -or -not (Test-Path $NodeExe)) {
    throw 'The toolchain is not installed. Run scripts\setup.ps1 first.'
}
if (-not (Test-Path (Join-Path $WebDir 'node_modules\next'))) { throw 'Web dependencies are missing. Run scripts\setup.ps1 first.' }
if ($DataDir -eq '') { $DataDir = $script:DataDir }
$runDir = Join-Path $DataDir 'run'
$logDir = Join-Path $DataDir 'logs'
New-Item -ItemType Directory -Force $runDir, $logDir | Out-Null
$pidFile = Join-Path $runDir 'pids.json'

if (Test-Path $pidFile) {
    $alive = @(Get-Content $pidFile -Raw | ConvertFrom-Json | ForEach-Object { $_ } | Where-Object { Get-Process -Id $_.pid -ErrorAction SilentlyContinue })
    if ($alive.Count -gt 0) { throw "Kiln already appears to be running (see $pidFile). Run scripts\stop.ps1 first." }
    Remove-Item $pidFile -Force
}
foreach ($port in @($ApiPort, $WebPort)) {
    if (-not (Test-PortFree $port)) { throw "Port $port is already in use on 127.0.0.1. Stop the other program or pass -ApiPort / -WebPort." }
}
if (-not (Test-Path $GodotExe)) { Write-Warning 'The Godot runtime is not installed: games can be compiled but not played. Run scripts\setup.ps1.' }

$nextBin = Join-Path $WebDir 'node_modules\next\dist\bin\next'
$buildId = Join-Path $WebDir '.next\BUILD_ID'
# Rebuild when the source is newer than the last build (for example after pulling an update), not only on first start.
$staleBuild = $false
if (Test-Path $buildId) {
    $builtAt = (Get-Item $buildId).LastWriteTime
    $staleBuild = $null -ne (Get-ChildItem -Path (Join-Path $WebDir 'app'), (Join-Path $WebDir 'components'), (Join-Path $WebDir 'lib'), (Join-Path $WebDir 'public') -Recurse -File |
        Where-Object { $_.LastWriteTime -gt $builtAt } | Select-Object -First 1)
}
if (-not $Dev -and (-not (Test-Path $buildId) -or $staleBuild)) {
    Write-Step $(if ($staleBuild) { 'Rebuilding web app (source changed since the last build)' } else { 'Building web app (first start)' })
    Push-Location $WebDir
    try { & $NodeExe $nextBin build; if ($LASTEXITCODE -ne 0) { throw "web build failed ($LASTEXITCODE)" } } finally { Pop-Location }
}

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
    ConvertTo-Json -InputObject $started | Set-Content -Path $pidFile -Encoding utf8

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
    foreach ($p in $started) { & taskkill.exe /PID $p.pid /T /F 2>$null | Out-Null }
    if (Test-Path $pidFile) { Remove-Item $pidFile -Force }
    throw
} finally {
    Remove-Item Env:QUANTA_TOKEN -ErrorAction SilentlyContinue
}

Write-Step 'Kiln is running'
"  Web app   http://127.0.0.1:$WebPort"
"  API       http://127.0.0.1:$ApiPort (loopback only, token-protected)"
"  Data      $DataDir"
"  Logs      $logDir"
'  Stop with scripts\stop.ps1'
if (-not $NoBrowser) { Start-Process "http://127.0.0.1:$WebPort/" }
