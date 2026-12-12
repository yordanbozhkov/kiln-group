<#
.SYNOPSIS
  Installs the pinned Quanta toolchain into .tools/ and project dependencies. No administrator rights,
  no system-wide changes: everything lands inside this repository.
.PARAMETER ExportTemplates
  Also download the Godot export templates (about 1 GB) needed for Windows/Linux exports.
.PARAMETER SkipWeb
  Skip npm install / web build.
#>
param([switch]$ExportTemplates, [switch]$SkipWeb, [switch]$SkipBuild)
. (Join-Path $PSScriptRoot '_common.ps1')

New-Item -ItemType Directory -Force $ToolsDir, $DataDir, $RunDir | Out-Null
$downloads = Join-Path $ToolsDir 'downloads'
New-Item -ItemType Directory -Force $downloads | Out-Null

# --- Node.js -----------------------------------------------------------------------------------
if (-not (Test-Path $NodeExe)) {
    $zip = Join-Path $downloads 'node.zip'
    Get-VerifiedDownload $Toolchain.node.url $zip 'SHA256' $Toolchain.node.sha256
    Write-Step "Extracting Node.js $($Toolchain.node.version)"
    Expand-Archive -Path $zip -DestinationPath $ToolsDir -Force
}
# --- uv (Python package/venv manager) ----------------------------------------------------------
if (-not (Test-Path $UvExe)) {
    $zip = Join-Path $downloads 'uv.zip'
    Get-VerifiedDownload $Toolchain.uv.url $zip 'SHA256' $Toolchain.uv.sha256
    Write-Step "Extracting uv $($Toolchain.uv.version)"
    Expand-Archive -Path $zip -DestinationPath (Join-Path $ToolsDir 'uv') -Force
}
# --- Godot -------------------------------------------------------------------------------------
if (-not (Test-Path $GodotExe)) {
    $zip = Join-Path $downloads 'godot.zip'
    Get-VerifiedDownload $Toolchain.godot.url $zip 'SHA512' $Toolchain.godot.sha512
    Write-Step "Extracting Godot $($Toolchain.godot.version)"
    Expand-Archive -Path $zip -DestinationPath $GodotDir -Force
}
# Self-contained mode keeps Godot's editor data and export templates inside .tools/godot.
$sc = Join-Path $GodotDir '._sc_'
if (-not (Test-Path $sc)) { New-Item -ItemType File $sc | Out-Null }

if ($ExportTemplates) {
    $tplRoot = Join-Path $GodotDir "editor_data\export_templates\$($Toolchain.godot_export_templates.version)"
    if (-not (Test-Path (Join-Path $tplRoot 'windows_release_x86_64.exe'))) {
        $tpz = Join-Path $downloads 'export_templates.tpz'
        Get-VerifiedDownload $Toolchain.godot_export_templates.url $tpz 'SHA512' $Toolchain.godot_export_templates.sha512
        Write-Step 'Extracting required export templates (Windows x64 release, Linux x64 release)'
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        New-Item -ItemType Directory -Force $tplRoot | Out-Null
        $archive = [System.IO.Compression.ZipFile]::OpenRead($tpz)
        try {
            foreach ($entry in $archive.Entries) {
                if ($entry.Name -in @('windows_release_x86_64.exe', 'windows_release_x86_64_console.exe', 'linux_release.x86_64', 'version.txt')) {
                    [System.IO.Compression.ZipFileExtensions]::ExtractToFile($entry, (Join-Path $tplRoot $entry.Name), $true)
                }
            }
        } finally { $archive.Dispose() }
    }
}

Use-QuantaPath

# --- Python environment ------------------------------------------------------------------------
Write-Step 'Syncing Python environment (uv sync --locked when a lockfile exists)'
Push-Location $RepoRoot
try {
    if (Test-Path (Join-Path $RepoRoot 'uv.lock')) { & $UvExe sync --locked --python $Toolchain.python.version }
    else { & $UvExe sync --python $Toolchain.python.version }
    if ($LASTEXITCODE -ne 0) { throw "uv sync failed ($LASTEXITCODE)" }
} finally { Pop-Location }

# --- Web dependencies --------------------------------------------------------------------------
if (-not $SkipWeb -and (Test-Path (Join-Path $WebDir 'package.json'))) {
    Push-Location $WebDir
    try {
        if (Test-Path 'package-lock.json') { Write-Step 'npm ci'; & $NpmCmd ci --no-audit }
        else { Write-Step 'npm install'; & $NpmCmd install --no-audit }
        if ($LASTEXITCODE -ne 0) { throw "npm install failed ($LASTEXITCODE)" }
        if (-not $SkipBuild) {
            Write-Step 'Building web app (next build)'
            & $NpmCmd run build
            if ($LASTEXITCODE -ne 0) { throw "web build failed ($LASTEXITCODE)" }
        }
    } finally { Pop-Location }
}

# --- Godot project import (creates .godot cache so first launch is fast) -------------------------
if (Test-Path (Join-Path $RuntimeProjectDir 'project.godot')) {
    Write-Step 'Importing Godot project (headless)'
    & $GodotConsoleExe --headless --path $RuntimeProjectDir --import 2>&1 | Out-Null
}

# --- Seed showcase projects and releases ---------------------------------------------------------
if (Test-Path (Join-Path $RepoRoot 'scripts\seed.py')) {
    Write-Step 'Seeding showcase projects and local releases'
    & $VenvPython (Join-Path $RepoRoot 'scripts\seed.py')
    if ($LASTEXITCODE -ne 0) { throw "seed failed ($LASTEXITCODE)" }
}

Write-Step 'Versions'
"node   $(& $NodeExe --version)"
"npm    $(& $NpmCmd --version)"
"uv     $(& $UvExe --version)"
"python $(& $VenvPython --version)"
"godot  $(& $GodotConsoleExe --version)"
Write-Step 'Setup complete. Start with: powershell -ExecutionPolicy Bypass -File scripts\dev.ps1'
