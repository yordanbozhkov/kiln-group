# Shared helpers for Quanta scripts. Dot-source this file; it changes nothing on its own.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$script:RepoRoot  = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$script:ToolsDir  = Join-Path $RepoRoot '.tools'
$script:DataDir   = Join-Path $RepoRoot '.quanta'
$script:RunDir    = Join-Path $DataDir 'run'
$script:Toolchain = Get-Content (Join-Path $RepoRoot 'toolchain.json') -Raw | ConvertFrom-Json

$script:NodeDir   = Join-Path $ToolsDir $Toolchain.node.dir
$script:NodeExe   = Join-Path $NodeDir 'node.exe'
$script:NpmCmd    = Join-Path $NodeDir 'npm.cmd'
$script:UvExe     = Join-Path $ToolsDir 'uv\uv.exe'
$script:GodotDir  = Join-Path $ToolsDir 'godot'
$script:GodotExe  = Join-Path $GodotDir $Toolchain.godot.exe
$script:GodotConsoleExe = Join-Path $GodotDir $Toolchain.godot.console_exe
$script:VenvPython = Join-Path $RepoRoot '.venv\Scripts\python.exe'
$script:WebDir    = Join-Path $RepoRoot 'apps\platform-web'
$script:RuntimeProjectDir = Join-Path $RepoRoot 'apps\game-runtime'

# uv keeps its managed Python and cache inside the repository so nothing is installed system-wide.
$env:UV_PYTHON_INSTALL_DIR = Join-Path $ToolsDir 'python'
$env:UV_CACHE_DIR = Join-Path $ToolsDir 'uv-cache'
$env:UV_PROJECT_ENVIRONMENT = Join-Path $RepoRoot '.venv'
$env:NEXT_TELEMETRY_DISABLED = '1'
$env:npm_config_update_notifier = 'false'
$env:npm_config_fund = 'false'

function Write-Step([string]$Message) { Write-Host "==> $Message" }

function Use-QuantaPath {
    # Prepend the repo-local toolchain to PATH for this process only.
    if ($env:PATH -notlike "*$NodeDir*") { $env:PATH = "$NodeDir;" + (Join-Path $ToolsDir 'uv') + ";$env:PATH" }
}

function Get-FileHashLower([string]$Path, [string]$Algorithm) {
    (Get-FileHash -Path $Path -Algorithm $Algorithm).Hash.ToLowerInvariant()
}

function Get-VerifiedDownload([string]$Url, [string]$OutFile, [string]$Algorithm, [string]$Expected) {
    if ((Test-Path $OutFile) -and ((Get-FileHashLower $OutFile $Algorithm) -eq $Expected)) { return }
    Write-Step "Downloading $Url"
    # curl.exe ships with Windows 10+; --fail makes HTTP errors fatal, -L follows the GitHub redirect.
    & curl.exe --fail --location --silent --show-error --retry 2 --output $OutFile $Url
    if ($LASTEXITCODE -ne 0) { throw "Download failed ($LASTEXITCODE): $Url" }
    $actual = Get-FileHashLower $OutFile $Algorithm
    if ($actual -ne $Expected) {
        Remove-Item $OutFile -Force
        throw "Checksum mismatch for $Url. Expected $Expected, got $actual. File removed."
    }
}

function New-RandomToken {
    $bytes = New-Object byte[] 32
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    -join ($bytes | ForEach-Object { $_.ToString('x2') })
}

function Test-PortFree([int]$Port) {
    $listener = $null
    try {
        $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Port)
        $listener.Start(); return $true
    } catch { return $false } finally { if ($listener) { $listener.Stop() } }
}

function Install-ExportTemplates {
    # Downloads the pinned Godot export templates (about 1 GB) and extracts only the release templates Quanta uses.
    $tplRoot = Join-Path $GodotDir "editor_data\export_templates\$($Toolchain.godot_export_templates.version)"
    if (Test-Path (Join-Path $tplRoot 'windows_release_x86_64.exe')) { return $tplRoot }
    $downloads = Join-Path $ToolsDir 'downloads'
    New-Item -ItemType Directory -Force $downloads, $tplRoot | Out-Null
    $tpz = Join-Path $downloads 'export_templates.tpz'
    Get-VerifiedDownload $Toolchain.godot_export_templates.url $tpz 'SHA512' $Toolchain.godot_export_templates.sha512
    Write-Step 'Extracting required export templates (Windows x64 release, Linux x64 release)'
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $archive = [System.IO.Compression.ZipFile]::OpenRead($tpz)
    try {
        foreach ($entry in $archive.Entries) {
            if ($entry.Name -in @('windows_release_x86_64.exe', 'windows_release_x86_64_console.exe', 'linux_release.x86_64', 'version.txt')) {
                [System.IO.Compression.ZipFileExtensions]::ExtractToFile($entry, (Join-Path $tplRoot $entry.Name), $true)
            }
        }
    } finally { $archive.Dispose() }
    return $tplRoot
}
