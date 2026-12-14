<#
.SYNOPSIS
  Writes one zip with what is needed to report a Kiln problem: the recent logs, the versions of the installed tools,
  the setup marker, and the running API's /diagnostics summary if Kiln is running for this data folder.
  It sends nothing anywhere. The zip is only written to a folder on this computer (printed at the end); you decide
  whether to share it. The only network request is to the running Kiln on 127.0.0.1, and only if it is running.
  Before anything is written, the launch token and anything that looks like a key, secret or password are redacted,
  and your home folder, user name and computer name are replaced with <HOME>, <USER> and <COMPUTER>.
  No project content (blueprints, saves, captures, the database) is included.
.PARAMETER DataDir
  The data folder Kiln was started with (default .quanta in the repository).
.PARAMETER OutDir
  Folder for the zip. Default: <DataDir>\diagnostics.
.PARAMETER MaxLogLines
  Lines kept from the end of each log file (default 4000).
.PARAMETER NoApi
  Do not ask a running Kiln for its /diagnostics summary.
#>
param([string]$DataDir = '', [string]$OutDir = '', [int]$MaxLogLines = 4000, [switch]$NoApi)
# _common.ps1 sets $DataDir to the default data folder, so keep the requested folder before loading it.
$requestedDataDir = $DataDir
. (Join-Path $PSScriptRoot '_common.ps1')
if ($requestedDataDir) { $DataDir = Resolve-QuantaFullPath $requestedDataDir } else { $DataDir = $script:DataDir }
if ($OutDir) { $OutDir = Resolve-QuantaFullPath $OutDir } else { $OutDir = Join-Path $DataDir 'diagnostics' }

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$stage = Join-Path ([System.IO.Path]::GetTempPath()) "kiln-diagnostics-$stamp-$PID"
New-Item -ItemType Directory -Force $stage, (Join-Path $stage 'logs'), $OutDir | Out-Null
$utf8 = New-Object System.Text.UTF8Encoding($false)
$secrets = @(@($env:QUANTA_TOKEN, $env:ANTHROPIC_API_KEY, $env:ANTHROPIC_AUTH_TOKEN) | Where-Object { $_ })
$contents = @()

function Write-Redacted([string]$Name, [string]$Text, [switch]$KeepHashes) {
    $clean = Protect-QuantaDiagnosticText -Text $Text -Secrets $secrets -KeepHashes:$KeepHashes
    [System.IO.File]::WriteAllText((Join-Path $stage $Name), $clean, $utf8)
}

$zip = Join-Path $OutDir "kiln-diagnostics-$stamp.zip"
try {
    Write-Step 'Collecting Kiln diagnostics (nothing is sent anywhere)'

    # --- Logs: the newest files in <data>\logs and the export logs, last $MaxLogLines lines of each ---------------
    $logFiles = @()
    $logFiles += @(Get-ChildItem -LiteralPath (Join-Path $DataDir 'logs') -File -ErrorAction SilentlyContinue)
    $logFiles += @(Get-ChildItem -LiteralPath (Join-Path $DataDir 'tmp') -File -Filter 'export-*' -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -match '\.(log|err)$' })
    $logFiles = @($logFiles | Sort-Object LastWriteTime -Descending | Select-Object -First 40)
    foreach ($f in $logFiles) {
        try {
            $lines = @(Get-Content -LiteralPath $f.FullName -Tail $MaxLogLines -Encoding UTF8 -ErrorAction Stop)
            $text = $lines -join "`n"
        } catch { $text = "(could not be read: $($_.Exception.Message))" }
        Write-Redacted ("logs\" + $f.Name) $text
    }
    $contents += "logs\  $($logFiles.Count) log file(s), newest first, at most the last $MaxLogLines lines of each"

    # --- Versions and environment facts -------------------------------------------------------------------------
    $os = $null
    try { $os = Get-CimInstance Win32_OperatingSystem -ErrorAction Stop } catch { }
    $git = Get-QuantaGitState
    $versions = [ordered]@{
        collected_at = (Get-Date).ToUniversalTime().ToString('o')
        os = $(if ($os) { "$($os.Caption) $($os.Version) (build $($os.BuildNumber))" } else { 'unknown' })
        powershell = $PSVersionTable.PSVersion.ToString()
        culture = (Get-Culture).Name
        console_code_page = [Console]::OutputEncoding.CodePage
        installed = Get-QuantaToolVersions
        pinned = [ordered]@{ node = $Toolchain.node.version; uv = $Toolchain.uv.version; godot = $Toolchain.godot.version; python = $Toolchain.python.version }
        optional_python_groups = @(Get-QuantaInstalledOptionalGroups)
        git_commit = $git.commit; git_dirty = $git.dirty
        repository = $RepoRoot; data_dir = $DataDir
        repository_path_has_spaces = $RepoRoot.Contains(' ')
        repository_path_has_non_ascii = ($RepoRoot -match '[^\x00-\x7F]')
        https_proxy_set = [bool]($env:HTTPS_PROXY -or $env:HTTP_PROXY)
    }
    Write-Redacted 'versions.json' (ConvertTo-Json -InputObject $versions -Depth 5)
    $contents += 'versions.json  tool versions, Windows and PowerShell versions, commit, whether paths contain spaces or non-ASCII characters'

    # --- Setup marker --------------------------------------------------------------------------------------------
    if (Test-Path -LiteralPath $SetupMarker) {
        Write-Redacted 'setup-complete.json' (Get-Content -LiteralPath $SetupMarker -Raw -Encoding UTF8) -KeepHashes
        $contents += 'setup-complete.json  the record the last completed setup wrote'
    } else { $contents += 'setup-complete.json  missing: setup has not completed on this computer' }

    # --- Running Kiln: state, /health and /diagnostics (through the local web app, which adds the token itself) -----
    $run = Get-QuantaRunState (Join-Path $DataDir 'run\pids.json')
    $runtime = [ordered]@{ state = $run.State; api_port = $run.ApiPort; web_port = $run.WebPort }
    if ($run.State -eq 'running' -and -not $NoApi) {
        try { $runtime.health = Invoke-RestMethod -Uri "http://127.0.0.1:$($run.ApiPort)/health" -TimeoutSec 5 } catch { $runtime.health_error = $_.Exception.Message }
        try {
            # The relay answers only a caller that holds this start's session cookie (set by any page) and sends the
            # web client header, so load the home page first and reuse its cookie.
            $webUrl = "http://127.0.0.1:$($run.WebPort)"
            $webSession = New-Object Microsoft.PowerShell.Commands.WebRequestSession
            [void](Invoke-WebRequest -Uri "$webUrl/" -WebSession $webSession -TimeoutSec 20 -UseBasicParsing)
            $runtime.diagnostics = Invoke-RestMethod -Uri "$webUrl/api/q/diagnostics" -WebSession $webSession -Headers @{ 'X-Quanta-Client' = 'web' } -TimeoutSec 20 -UseBasicParsing
        }
        catch { $runtime.diagnostics_error = $_.Exception.Message }
    } elseif ($run.State -eq 'running') { $runtime.note = 'Not asked (-NoApi).' }
    else { $runtime.note = 'Kiln was not running for this data folder, so no live summary was collected.' }
    Write-Redacted 'kiln-runtime.json' (ConvertTo-Json -InputObject $runtime -Depth 8)
    $contents += 'kiln-runtime.json  whether Kiln was running, and the API''s /health and /diagnostics answers if it was'

    $readme = @(
        'Kiln diagnostics',
        "Created $((Get-Date).ToUniversalTime().ToString('o')) by scripts\diagnostics.ps1.",
        'Nothing was sent anywhere. This zip was only written to this computer.',
        'Redacted: the launch token, anything that looked like a key, secret or password, 64-character hex strings in logs;',
        'the home folder, user name and computer name are replaced with <HOME>, <USER> and <COMPUTER>.',
        'No project content (blueprints, saves, captures, the database) is included.',
        '',
        'Contents:'
    ) + @($contents | ForEach-Object { "  $_" })
    Write-Redacted 'README.txt' ($readme -join "`r`n")

    if (Test-Path -LiteralPath $zip) { Remove-Item -LiteralPath $zip -Force }
    # Entries are added one by one with forward-slash names: Windows PowerShell's CreateFromDirectory writes backslashes,
    # which unzip tools on other systems do not treat as folders.
    Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
    $archive = [System.IO.Compression.ZipFile]::Open($zip, [System.IO.Compression.ZipArchiveMode]::Create)
    try {
        foreach ($file in @(Get-ChildItem -LiteralPath $stage -Recurse -File)) {
            $entryName = $file.FullName.Substring($stage.Length).TrimStart('\').Replace('\', '/')
            [void][System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($archive, $file.FullName, $entryName)
        }
    } finally { $archive.Dispose() }
} finally {
    Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue
}

Write-Step 'Diagnostics zip written. Nothing was sent anywhere.'
"  Folder  $OutDir"
"  File    $zip"
'Attach the file to your report. You can open it first to check what it contains.'
