<#
.SYNOPSIS
  Installs the pinned Kiln toolchain into .tools/ and project dependencies. No administrator rights,
  no system-wide changes: everything lands inside this repository. Safe to run again.
  Its very last step writes .tools\setup-complete.json (pinned and installed versions, and a hash of the lockfiles and
  toolchain.json). Start Kiln.cmd runs setup whenever that file is missing, and dev.ps1 re-runs only the steps whose
  inputs changed (for example after pulling a new version).
.PARAMETER ExportTemplates
  Also download the Godot export templates (about 1 GB) needed for Windows/Linux exports.
.PARAMETER SkipWeb
  Skip npm install / web build.
.PARAMETER SkipBuild
  Install web dependencies but do not run the production web build.
.PARAMETER HostedAI
  Also install the optional hosted-AI SDK (dependency group hosted-ai). An optional group that is already installed is
  kept on every run without this switch.
.PARAMETER Only
  Run only these steps: tools, python, web. Used by dev.ps1 when the lockfiles or pinned versions changed.
.NOTES
  Run with: powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
  -ExecutionPolicy Bypass applies to this one process only. If your organisation sets the execution policy by Group
  Policy, Bypass is overridden and PowerShell refuses to run the script; ask your administrator.
#>
param([switch]$ExportTemplates, [switch]$SkipWeb, [switch]$SkipBuild, [switch]$HostedAI,
      [ValidateSet('tools', 'python', 'web')][string[]]$Only = @())
. (Join-Path $PSScriptRoot '_common.ps1')

$full = $Only.Count -eq 0
$runTools = $full -or ($Only -contains 'tools')
$runPython = $full -or ($Only -contains 'python')
$runWeb = ($full -or ($Only -contains 'web')) -and -not $SkipWeb
$previousMarker = Read-QuantaSetupMarker $SetupMarker

New-Item -ItemType Directory -Force $ToolsDir, $DataDir, $RunDir | Out-Null
$downloads = Join-Path $ToolsDir 'downloads'
New-Item -ItemType Directory -Force $downloads | Out-Null

# Files extracted from a zip downloaded with a browser carry the Mark of the Web. -ExecutionPolicy Bypass still runs
# them, but a stricter policy set by an administrator would not. Say so instead of failing later without a reason.
try {
    if (Get-Item -LiteralPath (Join-Path $PSScriptRoot '_common.ps1') -Stream 'Zone.Identifier' -ErrorAction SilentlyContinue) {
        Write-Warning ('These files are marked as downloaded from the internet. If Windows or PowerShell blocks them, run once in ' +
            'PowerShell from this folder: Get-ChildItem -Recurse | Unblock-File')
    }
} catch { }

if ($runTools) {
    # --- Node.js -------------------------------------------------------------------------------------------
    if (-not (Test-Path -LiteralPath $NodeExe)) {
        $zip = Join-Path $downloads 'node.zip'
        Get-VerifiedDownload $Toolchain.node.url $zip 'SHA256' $Toolchain.node.sha256
        Write-Step "Extracting Node.js $($Toolchain.node.version)"
        Expand-Archive -LiteralPath $zip -DestinationPath $ToolsDir -Force
    }
    # --- uv (Python package/venv manager) ------------------------------------------------------------------
    # uv.exe has a fixed path, so a pinned-version bump is detected by asking it for its version.
    $uvCurrent = (Test-Path -LiteralPath $UvExe) -and ((Invoke-QuantaVersionProbe $UvExe) -match ('\b' + [regex]::Escape($Toolchain.uv.version) + '\b'))
    if (-not $uvCurrent) {
        $zip = Join-Path $downloads 'uv.zip'
        Get-VerifiedDownload $Toolchain.uv.url $zip 'SHA256' $Toolchain.uv.sha256
        Write-Step "Extracting uv $($Toolchain.uv.version)"
        Expand-Archive -LiteralPath $zip -DestinationPath (Join-Path $ToolsDir 'uv') -Force
    }
    # --- Godot ---------------------------------------------------------------------------------------------
    if (-not (Test-Path -LiteralPath $GodotExe)) {
        $zip = Join-Path $downloads 'godot.zip'
        Get-VerifiedDownload $Toolchain.godot.url $zip 'SHA512' $Toolchain.godot.sha512
        Write-Step "Extracting Godot $($Toolchain.godot.version)"
        Expand-Archive -LiteralPath $zip -DestinationPath $GodotDir -Force
    }
    # Self-contained mode keeps Godot's editor data and export templates inside .tools/godot.
    $sc = Join-Path $GodotDir '._sc_'
    if (-not (Test-Path -LiteralPath $sc)) { New-Item -ItemType File $sc | Out-Null }
}

if ($ExportTemplates) { Install-ExportTemplates | Out-Null }

Use-QuantaPath

# --- Python environment ------------------------------------------------------------------------------------
$groups = @()
if ($runPython) {
    # uv sync is exact: it uninstalls anything the selected groups do not list. Keep optional groups (hosted-ai) that
    # are installed already, and add hosted-ai when asked.
    $groups = @(Get-QuantaInstalledOptionalGroups)
    if ($HostedAI -and $groups -notcontains 'hosted-ai') { $groups += 'hosted-ai' }
    $groupArgs = @($groups | ForEach-Object { '--group'; $_ })
    $label = if ($groups.Count -gt 0) { " with optional group(s): $($groups -join ', ')" } else { '' }
    Write-Step "Syncing Python environment (uv sync --locked when a lockfile exists)$label"
    Push-Location $RepoRoot
    try {
        if (Test-Path (Join-Path $RepoRoot 'uv.lock')) { & $UvExe sync --locked --python $Toolchain.python.version @groupArgs }
        else { & $UvExe sync --python $Toolchain.python.version @groupArgs }
        if ($LASTEXITCODE -ne 0) {
            throw ("uv sync failed ($LASTEXITCODE). The lines above say why." + [Environment]::NewLine + (Get-QuantaNetworkHint))
        }
    } finally { Pop-Location }
} elseif ($previousMarker -and $previousMarker.optional_groups) {
    $groups = @($previousMarker.optional_groups)
}

# --- Web dependencies --------------------------------------------------------------------------------------
if ($runWeb -and (Test-Path (Join-Path $WebDir 'package.json'))) {
    Push-Location $WebDir
    try {
        # --ignore-scripts: no package's install script is run. None of the locked packages has one (a test checks
        # the lock file), so nothing is lost, and a dependency that gains one later cannot run code during setup.
        if (Test-Path 'package-lock.json') { Write-Step 'npm ci'; & $NpmCmd ci --no-audit --ignore-scripts }
        else { Write-Step 'npm install'; & $NpmCmd install --no-audit --ignore-scripts }
        if ($LASTEXITCODE -ne 0) {
            throw ("npm install failed ($LASTEXITCODE). The lines above say why." + [Environment]::NewLine + (Get-QuantaNetworkHint))
        }
        if (-not $SkipBuild) {
            Write-Step 'Building web app (next build)'
            & $NpmCmd run build
            if ($LASTEXITCODE -ne 0) { throw "web build failed ($LASTEXITCODE)" }
        }
    } finally { Pop-Location }
}

# --- Godot project import (creates .godot cache so first launch is fast) -------------------------------------
if ($runTools -and (Test-Path (Join-Path $RuntimeProjectDir 'project.godot'))) {
    Write-Step 'Importing Godot project (headless)'
    Invoke-QuantaNative { & $GodotConsoleExe --headless --path $RuntimeProjectDir --import 2>&1 | Out-Null }
}

$seeded = $false
# --- Seed showcase projects and releases ---------------------------------------------------------------------
if ($full -and (Test-Path (Join-Path $RepoRoot 'scripts\seed.py'))) {
    Write-Step 'Seeding showcase projects and local releases'
    & $VenvPython (Join-Path $RepoRoot 'scripts\seed.py') --data-dir $DataDir
    # The showcases are examples, not part of the program. A slow or unusual PC can miss Kiln Check's time limit; that
    # must not leave setup unfinished, or every start would run the whole setup again.
    $seeded = $LASTEXITCODE -eq 0
    if (-not $seeded) {
        Write-Warning ("Not every showcase game could be built (seed exit $LASTEXITCODE; the lines above say which). Kiln itself " +
            'is installed and works. Run scripts\setup.ps1 again later to retry the showcases.')
    }
}

Write-Step 'Versions'
$installed = Get-QuantaToolVersions
foreach ($k in $installed.Keys) { '{0,-6} {1}' -f $k, $installed[$k] }

# --- Completion marker: the very last step, so a run that failed earlier leaves no marker ----------------------
$fingerprint = Get-QuantaSetupFingerprint
if ($SkipWeb) { $fingerprint['web'] = 'skipped' }
if (-not $full -and $previousMarker -and $previousMarker.fingerprint) {
    # Steps that did not run keep what the earlier completed setup recorded for them.
    foreach ($name in @('tools', 'python', 'web')) { if ($Only -notcontains $name) { $fingerprint[$name] = $previousMarker.fingerprint.$name } }
}
if (-not $full -and -not $previousMarker) {
    Write-Warning 'Only some setup steps ran and no earlier completed setup is recorded, so no completion marker was written. Run scripts\setup.ps1 without -Only.'
} else {
    $stepsRun = @(if ($full) { 'tools', 'python', 'web', 'import'; if ($seeded) { 'seed' } } else { $Only })
    Write-QuantaSetupMarker -Path $SetupMarker -Fingerprint $fingerprint -Installed $installed -Groups $groups -Steps $stepsRun
}
Write-Step 'Setup complete. Start with: powershell -ExecutionPolicy Bypass -File scripts\dev.ps1 (or double-click Start Kiln.cmd)'
