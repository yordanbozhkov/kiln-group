<#
.SYNOPSIS
  Runs every automated check and writes the real outputs to artifacts\evidence\.
    0. New game data: capability registry and gallery presets (scripts\validate_presets.py).
    1. Dependency inventory: DEPENDENCIES.md is what scripts\inventory.py generates from the lockfiles and the
       installed files (scripts\inventory.py --check). A stale file fails the run.
    2. Python suites (pytest): contracts, semantics, world generation, compiler, commands, director, API,
       Godot runtime (headless), native editor, API + runtime integration.
    3. Web typecheck, lint (oxlint, .oxlintrc.json) and production build.
    4. Browser end-to-end tests (Playwright, installed Chrome) against a throwaway real stack.
  Last, scripts\scrub_evidence.py replaces this computer's folder names in the evidence files.
  Exit code is non-zero if any step failed. Nothing here needs administrator rights or the network.
.PARAMETER SkipE2E
  Skip the browser tests.
.PARAMETER SkipWindowed
  Do not open runtime windows (windowed launch, editor screenshots and in-browser Play step are skipped).
#>
param([switch]$SkipE2E, [switch]$SkipWindowed)
. (Join-Path $PSScriptRoot '_common.ps1')
Use-QuantaPath

$evidence = Join-Path $RepoRoot 'artifacts\evidence'
New-Item -ItemType Directory -Force $evidence | Out-Null
if ($SkipWindowed) { $env:QUANTA_SKIP_WINDOWED = '1' } else { Remove-Item Env:QUANTA_SKIP_WINDOWED -ErrorAction SilentlyContinue }
Remove-Item Env:QUANTA_TOKEN -ErrorAction SilentlyContinue

function Invoke-Logged([string]$Name, [string]$Exe, [string[]]$Arguments, [string]$WorkDir) {
    Write-Step $Name
    $log = Join-Path $evidence "$Name-output.txt"
    $out = [System.IO.Path]::GetTempFileName(); $err = [System.IO.Path]::GetTempFileName()
    $started = Get-Date
    $quoted = $Arguments | ForEach-Object { if ($_ -match '\s') { '"' + $_ + '"' } else { $_ } }
    $proc = Start-Process -FilePath $Exe -ArgumentList $quoted -WorkingDirectory $WorkDir -NoNewWindow -Wait -PassThru `
        -RedirectStandardOutput $out -RedirectStandardError $err
    $seconds = [math]::Round(((Get-Date) - $started).TotalSeconds, 1)
    $header = "# $Name`n# command: $(Split-Path $Exe -Leaf) $($Arguments -join ' ')`n# started: $($started.ToUniversalTime().ToString('o'))`n# exit code: $($proc.ExitCode)   duration: ${seconds}s`n"
    $body = (Get-Content $out -Raw) + "`n" + (Get-Content $err -Raw)
    Set-Content -Path $log -Value ($header + $body) -Encoding utf8
    Remove-Item $out, $err -Force
    $tail = ($body -split "`n" | Where-Object { $_.Trim() -ne '' } | Select-Object -Last 4) -join "`n"
    Write-Host $tail
    Write-Host "    exit $($proc.ExitCode) in ${seconds}s -> $log"
    [pscustomobject]@{ name = $Name; exit_code = $proc.ExitCode; seconds = $seconds; log = "artifacts/evidence/$Name-output.txt" }
}

# --- environment record -------------------------------------------------------------------------------
Write-Step 'Recording environment'
$os = Get-CimInstance Win32_OperatingSystem
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$gpus = @(Get-CimInstance Win32_VideoController | ForEach-Object { [pscustomobject]@{ name = $_.Name; driver = $_.DriverVersion } })
$commit = Invoke-QuantaNative { & git -C $RepoRoot rev-parse HEAD 2>$null }
$dirty = [bool](Invoke-QuantaNative { & git -C $RepoRoot status --porcelain 2>$null })
$environment = [pscustomobject]@{
    recorded_at = (Get-Date).ToUniversalTime().ToString('o')
    os = "$($os.Caption) $($os.Version) (build $($os.BuildNumber))"
    cpu = $cpu.Name.Trim(); logical_processors = $cpu.NumberOfLogicalProcessors
    memory_gb = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1)
    gpus = $gpus
    node = (& $NodeExe --version); npm = (& $NpmCmd --version); python = ((& $VenvPython --version) -replace 'Python ', '')
    uv = ((& $UvExe --version) -replace 'uv ', ''); godot = (& $GodotConsoleExe --version)
    git_commit = $commit; git_dirty = $dirty
    windowed_tests = -not $SkipWindowed
}
$environment | ConvertTo-Json -Depth 4 | Set-Content -Path (Join-Path $evidence 'environment.json') -Encoding utf8

# --- checks -------------------------------------------------------------------------------------------
$results = @()
$results += Invoke-Logged 'new-game-data' $VenvPython @((Join-Path $RepoRoot 'scripts\validate_presets.py')) $RepoRoot
$results += Invoke-Logged 'inventory' $VenvPython @((Join-Path $RepoRoot 'scripts\inventory.py'), '--check') $RepoRoot
$results += Invoke-Logged 'pytest' $VenvPython @('-m', 'pytest', 'tests', '-v', '-W', 'ignore::DeprecationWarning',
    "--junitxml=$(Join-Path $evidence 'pytest-junit.xml')") $RepoRoot
$nodeModules = Join-Path $WebDir 'node_modules'
$results += Invoke-Logged 'web-typecheck' $NodeExe @((Join-Path $nodeModules 'typescript\bin\tsc'), '--noEmit') $WebDir
$results += Invoke-Logged 'e2e-typecheck' $NodeExe @((Join-Path $nodeModules 'typescript\bin\tsc'), '--noEmit', '-p', 'tests') $WebDir
$results += Invoke-Logged 'web-lint' $NodeExe @((Join-Path $nodeModules 'oxlint\bin\oxlint'), '--deny-warnings') $WebDir
$results += Invoke-Logged 'web-build' $NodeExe @((Join-Path $nodeModules 'next\dist\bin\next'), 'build') $WebDir
if (-not $SkipE2E) {
    $results += Invoke-Logged 'e2e' $NodeExe @((Join-Path $nodeModules '@playwright\test\cli.js'), 'test') $WebDir
    # The browser tests use a throwaway data directory; remove the ones this run and earlier runs left behind.
    Get-ChildItem -Path $DataDir -Directory -Filter 'e2e-*' -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
}

$failed = @($results | Where-Object { $_.exit_code -ne 0 })
[pscustomobject]@{
    finished_at = (Get-Date).ToUniversalTime().ToString('o'); git_commit = $commit; git_dirty = $dirty
    passed = ($failed.Count -eq 0); skipped = @(if ($SkipE2E) { 'e2e' }); steps = $results
} | ConvertTo-Json -Depth 4 | Set-Content -Path (Join-Path $evidence 'summary.json') -Encoding utf8

# Last, after every evidence file is written: replace this computer's folder names in them, so a user name is never committed.
Write-Step 'Removing local folder names from the evidence'
& $VenvPython (Join-Path $RepoRoot 'scripts\scrub_evidence.py')
$scrubExit = $LASTEXITCODE

Write-Step 'Summary'
$results | ForEach-Object { '  {0,-14} {1}  ({2}s)' -f $_.name, $(if ($_.exit_code -eq 0) { 'PASS' } else { "FAIL (exit $($_.exit_code))" }), $_.seconds }
if ($failed.Count -gt 0) { Write-Host "`n$($failed.Count) step(s) failed. See artifacts\evidence\*-output.txt"; exit 1 }
if ($scrubExit -ne 0) { Write-Host "`nscripts\scrub_evidence.py failed (exit $scrubExit): check artifacts\evidence for local folder names before committing."; exit 1 }
Write-Host "`nAll checks passed. Evidence: $evidence"
