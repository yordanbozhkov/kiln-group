<#
.SYNOPSIS
  Exports the Kiln runtime as standalone executables and launch-tests the Windows one.
    build\windows\Kiln.exe (+ Kiln.pck)                           Windows x64 release
    build\linux-server\kiln-server.x86_64 (+ .pck)                 Linux x64 dedicated-server export
  Needs the Godot export templates (about 1 GB); they are downloaded and checksum-verified on first use.
  The Windows build is then started headless against a showcase release: its own unit tests, package
  validation, and a scripted playthrough. The Linux build cannot be started on Windows and is reported as not run.
  Results: artifacts\evidence\export.json
#>
. (Join-Path $PSScriptRoot '_common.ps1')

$templates = Install-ExportTemplates
$evidence = Join-Path $RepoRoot 'artifacts\evidence'
$build = Join-Path $RepoRoot 'build'
$winDir = Join-Path $build 'windows'; $linuxDir = Join-Path $build 'linux-server'
New-Item -ItemType Directory -Force $evidence, $winDir, $linuxDir | Out-Null
# Output of builds from before the Kiln rename (Quanta.exe, quanta-server.x86_64) is our own export output: remove it
# so the file list and checksums describe only this build.
Remove-Item (Join-Path $winDir 'Quanta.*'), (Join-Path $linuxDir 'quanta-server.*') -Force -ErrorAction SilentlyContinue

function Invoke-Export([string]$Preset, [string]$Target) {
    Write-Step "Exporting '$Preset'"
    Remove-Item $Target -Force -ErrorAction SilentlyContinue
    $log = Join-Path $DataDir ("tmp\export-" + ($Preset -replace '\s', '-') + '.log')
    New-Item -ItemType Directory -Force (Split-Path $log) | Out-Null
    # Keep the previous five runs of each export log.
    Move-QuantaLog $log 5; Move-QuantaLog "$log.err" 5
    $proc = Start-Process -FilePath $GodotConsoleExe -NoNewWindow -Wait -PassThru -RedirectStandardOutput $log -RedirectStandardError "$log.err" `
        -ArgumentList @('--headless', '--path', "`"$RuntimeProjectDir`"", '--export-release', "`"$Preset`"", "`"$Target`"")
    $ok = ($proc.ExitCode -eq 0) -and (Test-Path $Target)
    $files = @()
    if ($ok) {
        $files = @(Get-ChildItem (Split-Path $Target) -File | ForEach-Object {
            [pscustomobject]@{ name = $_.Name; bytes = $_.Length; sha256 = (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant() } })
    }
    $errors = @(Get-Content $log, "$log.err" -ErrorAction SilentlyContinue | Where-Object { $_ -match '^(ERROR|SCRIPT ERROR)' } | Select-Object -First 8)
    [pscustomobject]@{ preset = $Preset; exported = $ok; exit_code = $proc.ExitCode; files = $files; errors = $errors }
}

$windows = Invoke-Export 'Windows Desktop' (Join-Path $winDir 'Kiln.exe')
$linux = Invoke-Export 'Linux Server' (Join-Path $linuxDir 'kiln-server.x86_64')

# --- launch tests of the exported Windows build against an installed showcase release --------------------
$launch = @()
$exported = Join-Path $winDir 'Kiln.exe'
$package = Get-ChildItem (Join-Path $DataDir 'releases') -Directory -ErrorAction SilentlyContinue |
    Where-Object { Test-Path (Join-Path $_.FullName 'manifest.json') } | Select-Object -First 1
if ($windows.exported -and $package) {
    foreach ($mode in @('unit', 'validate', 'test')) {
        Write-Step "Launch test of the exported build: --mode=$mode"
        $result = Join-Path $DataDir "tmp\export-$mode.json"
        Remove-Item $result -Force -ErrorAction SilentlyContinue
        $pkgPath = $package.FullName -replace '\\', '/'
        $scratch = Join-Path $DataDir "tmp\export-scratch-$mode"
        # Empty for every run: saves left by an earlier run would fail the "no save yet" checks.
        if (Test-Path $scratch) { Remove-Item -LiteralPath $scratch -Recurse -Force }
        New-Item -ItemType Directory -Force $scratch | Out-Null
        Move-QuantaLog (Join-Path $DataDir "tmp\export-$mode.log") 5
        $started = Get-Date
        $proc = Start-Process -FilePath $exported -NoNewWindow -Wait -PassThru -WorkingDirectory $winDir `
            -RedirectStandardOutput (Join-Path $DataDir "tmp\export-$mode.log") `
            -ArgumentList @('--headless', '--fixed-fps', '60', '--', "--mode=$mode", "--package=`"$pkgPath`"", "--result=`"$($result -replace '\\', '/')`"", "--tmp-dir=`"$($scratch -replace '\\', '/')`"")
        $doc = if (Test-Path $result) { Get-Content $result -Raw | ConvertFrom-Json } else { $null }
        $launch += [pscustomobject]@{ mode = $mode; exit_code = $proc.ExitCode; ok = ($proc.ExitCode -eq 0 -and $doc -and $doc.ok)
            seconds = [math]::Round(((Get-Date) - $started).TotalSeconds, 1); release_id = $(if ($doc) { $doc.release_id } else { $null })
            detail = $(if ($doc -and $mode -eq 'test') { "completed=$($doc.completed), $(@($doc.objectives).Count) objectives, game $($doc.game_id)" }
                       elseif ($doc -and $mode -eq 'unit') { "$($doc.passed) unit checks passed, $($doc.failed) failed" } else { $null }) }
    }
} elseif ($windows.exported) {
    Write-Host "No installed release found under $DataDir\releases; run scripts\setup.ps1 first. Launch test not run."
}

$git = Get-QuantaGitState
$report = [pscustomobject]@{
    recorded_at = (Get-Date).ToUniversalTime().ToString('o'); godot = (& $GodotConsoleExe --version)
    git_commit = $git.commit; git_dirty = $git.dirty
    templates = $templates.Replace($RepoRoot + '\', '')
    windows = $windows; windows_launch_tests = $launch
    linux_server = $linux; linux_launch_test = 'not run: a Linux executable cannot be started on this Windows machine'
}
$report | ConvertTo-Json -Depth 6 | Set-Content -Path (Join-Path $evidence 'export.json') -Encoding utf8
Write-Step 'Export summary'
"  Windows export: $(if ($windows.exported) { 'ok' } else { 'FAILED' })"
$launch | ForEach-Object { "    launch --mode=$($_.mode): $(if ($_.ok) { 'ok' } else { 'FAILED' }) (exit $($_.exit_code), $($_.seconds)s) $($_.detail)" }
"  Linux server export: $(if ($linux.exported) { 'ok (not launched)' } else { 'FAILED' })"
# Last, after the evidence is written: replace this computer's folder names in it, so a user name is never committed.
& $VenvPython (Join-Path $RepoRoot 'scripts\scrub_evidence.py')
$scrubExit = $LASTEXITCODE
if (-not $windows.exported -or @($launch | Where-Object { -not $_.ok }).Count -gt 0) { exit 1 }
if ($scrubExit -ne 0) { Write-Host "scripts\scrub_evidence.py failed (exit $scrubExit): check artifacts\evidence for local folder names before committing."; exit 1 }
