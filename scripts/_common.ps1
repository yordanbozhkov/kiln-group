# Shared helpers for Kiln scripts (function and variable names keep the pre-rebrand Quanta prefix). Dot-source this file; it changes nothing on its own.
# Note for scripts that take a -DataDir parameter: this file sets $DataDir to the default data folder, so copy the
# parameter into another variable BEFORE dot-sourcing it (see dev.ps1 and stop.ps1).
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

# GetFullPath rather than Resolve-Path: Resolve-Path treats [ ] in a folder name (for example a user name) as wildcards.
$script:RepoRoot  = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$script:ToolsDir  = Join-Path $RepoRoot '.tools'
# Where Kiln keeps projects, the database, packages and logs when no -DataDir is given.
# - QUANTA_DATA_DIR, when set, wins.
# - A .quanta folder that already holds a database stays where it is: data is never moved without being asked
#   (scripts\move-data.ps1 moves it on request).
# - Otherwise data lives outside the program folder, in %LOCALAPPDATA%\Kiln, so that replacing the program folder
#   with a newer version cannot delete anyone's work.
function Get-QuantaDefaultDataDir([string]$Root, [string]$LocalAppData, [string]$Override) {
    if ($Override) { return [System.IO.Path]::GetFullPath($Override) }
    $inProgramFolder = Join-Path $Root '.quanta'
    if (Test-Path -LiteralPath (Join-Path $inProgramFolder 'quanta.db')) { return $inProgramFolder }
    if ($LocalAppData) { return (Join-Path $LocalAppData 'Kiln') }
    return $inProgramFolder
}
$script:DataDir   = Get-QuantaDefaultDataDir $RepoRoot $env:LOCALAPPDATA $env:QUANTA_DATA_DIR
$script:RunDir    = Join-Path $DataDir 'run'
$script:Toolchain = Get-Content -LiteralPath (Join-Path $RepoRoot 'toolchain.json') -Raw | ConvertFrom-Json
# Written by setup.ps1 as its very last step; Start Kiln.cmd runs setup whenever it is missing.
$script:SetupMarker = Join-Path $ToolsDir 'setup-complete.json'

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
# The npm download cache also stays inside the repository, unless the user chose another one.
if (-not $env:npm_config_cache) { $env:npm_config_cache = Join-Path $ToolsDir 'npm-cache' }

function Write-Step([string]$Message) { Write-Host "==> $Message" }

function Use-QuantaPath {
    # Prepend the repo-local toolchain to PATH for this process only.
    if (-not (($env:PATH -split ';') -contains $NodeDir)) { $env:PATH = "$NodeDir;" + (Join-Path $ToolsDir 'uv') + ";$env:PATH" }
}

function Resolve-QuantaFullPath([string]$Path) {
    # Absolute path for a user-supplied folder, resolved against the current PowerShell location (not the process
    # directory), so the scripts and the API agree on it. Stray quotes from cmd.exe and a trailing backslash are removed.
    $clean = $Path.Trim().Trim('"').Trim()
    $base = (Get-Location -PSProvider FileSystem).ProviderPath
    $full = [System.IO.Path]::GetFullPath([System.IO.Path]::Combine($base, $clean))
    if ($full.Length -gt 3) { $full = $full.TrimEnd('\') }
    $full
}

function Get-FileHashLower([string]$Path, [string]$Algorithm) {
    (Get-FileHash -LiteralPath $Path -Algorithm $Algorithm).Hash.ToLowerInvariant()
}

function Get-QuantaNetworkHint([int]$CurlExitCode = 0) {
    # Plain-language help for a failed download or package install. Nothing here changes any setting.
    $lines = @()
    switch ($CurlExitCode) {
        5  { $lines += 'The proxy server name could not be resolved. Check the HTTPS_PROXY value.' }
        6  { $lines += 'The download server name could not be resolved: this computer looks offline, or DNS is blocked.' }
        7  { $lines += 'The connection was refused: a firewall or a proxy may be blocking it.' }
        28 { $lines += 'The connection timed out.' }
        35 { $lines += 'The secure connection failed. A company proxy that inspects HTTPS traffic often causes this.' }
        56 { $lines += 'The connection was cut off while downloading.' }
        60 { $lines += 'The server certificate was not trusted. A company proxy that inspects HTTPS traffic often causes this.' }
    }
    $lines += 'Setup needs an internet connection the first time (one set-up checkout measured about 1.2 GB on disk). Files already downloaded to .tools\downloads are'
    $lines += 'reused, so running setup again continues where it stopped.'
    $lines += 'Behind a company proxy, set HTTPS_PROXY in the same terminal before running setup, for example'
    $lines += '  $env:HTTPS_PROXY = "http://proxy.example.com:8080"'
    $lines += 'curl.exe (toolchain), uv (Python packages) and npm (web packages) all read it. If the proxy inspects HTTPS, also set'
    $lines += 'UV_NATIVE_TLS=1 (uv then trusts the Windows certificate store) and npm_config_cafile to your company root certificate.'
    $lines -join [Environment]::NewLine
}

function Get-VerifiedDownload([string]$Url, [string]$OutFile, [string]$Algorithm, [string]$Expected) {
    if ((Test-Path -LiteralPath $OutFile) -and ((Get-FileHashLower $OutFile $Algorithm) -eq $Expected)) { return }
    Write-Step "Downloading $Url"
    # curl.exe ships with Windows 10+; --fail makes HTTP errors fatal, -L follows the GitHub redirect.
    & curl.exe --fail --location --silent --show-error --retry 2 --output $OutFile $Url
    $code = $LASTEXITCODE
    if ($code -eq 35) {
        # Schannel fails when a proxy blocks the certificate revocation lists. The file is checksum-verified below either way.
        Write-Host '    The secure connection failed; retrying once without the certificate revocation check (the checksum is still verified).'
        & curl.exe --fail --location --silent --show-error --retry 2 --ssl-revoke-best-effort --output $OutFile $Url
        $code = $LASTEXITCODE
    }
    if ($code -ne 0) { throw ("Download failed (curl exit code $code): $Url" + [Environment]::NewLine + (Get-QuantaNetworkHint $code)) }
    $actual = Get-FileHashLower $OutFile $Algorithm
    if ($actual -ne $Expected) {
        Remove-Item -LiteralPath $OutFile -Force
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

# --- Process records (run\pids.json) --------------------------------------------------------------------
function Test-QuantaProcessRecord($Record, [double]$ToleranceSeconds = 2) {
    # True only if the recorded process id is alive AND started at the recorded time. Windows reuses process ids,
    # so an id alone (for example after a reboot) proves nothing. Used by both dev.ps1 and stop.ps1.
    if ($null -eq $Record -or -not $Record.pid) { return $false }
    $proc = Get-Process -Id ([int]$Record.pid) -ErrorAction SilentlyContinue
    if (-not $proc) { return $false }
    try { $actual = $proc.StartTime.ToUniversalTime() } catch { return $false }  # no access: not a process we started
    if ($Record.started -is [datetime]) { $recorded = $Record.started.ToUniversalTime() }
    else {
        try {
            $recorded = [datetime]::Parse([string]$Record.started, [System.Globalization.CultureInfo]::InvariantCulture,
                [System.Globalization.DateTimeStyles]::RoundtripKind).ToUniversalTime()
        } catch { return $false }
    }
    [math]::Abs(($actual - $recorded).TotalSeconds) -le $ToleranceSeconds
}

function Get-QuantaRunState([string]$PidFile) {
    # State: none (no record), stale (record, but none of its processes is ours any more), running (all alive), partial.
    $exists = Test-Path -LiteralPath $PidFile
    $records = @()
    if ($exists) {
        try { $records = @(Get-Content -LiteralPath $PidFile -Raw | ConvertFrom-Json | ForEach-Object { $_ }) } catch { $records = @() }
    }
    $alive = @($records | Where-Object { Test-QuantaProcessRecord $_ })
    $state = if (-not $exists) { 'none' } elseif ($alive.Count -eq 0) { 'stale' } elseif ($alive.Count -eq $records.Count) { 'running' } else { 'partial' }
    $web = $records | Where-Object { $_.name -eq 'web' } | Select-Object -First 1
    $api = $records | Where-Object { $_.name -eq 'api' } | Select-Object -First 1
    [pscustomobject]@{
        State = $state; Records = $records; Alive = $alive
        WebPort = $(if ($web) { $web.port } else { $null }); ApiPort = $(if ($api) { $api.port } else { $null })
    }
}

function Get-QuantaProcessesUsing([string[]]$Paths) {
    # Processes of this user whose executable is one of $Paths, or lies under a folder in $Paths (ending in '\').
    @(Get-Process -ErrorAction SilentlyContinue | Where-Object {
        $p = $_.Path
        if (-not $p) { return $false }
        foreach ($want in $Paths) {
            if ($want.EndsWith('\')) { if ($p.StartsWith($want, [StringComparison]::OrdinalIgnoreCase)) { return $true } }
            elseif ($p -ieq $want) { return $true }
        }
        $false
    })
}

# --- Setup completion marker and dependency fingerprint ---------------------------------------------------
function Get-QuantaContentHash([string[]]$Paths, [string[]]$Extra = @()) {
    $parts = @(foreach ($p in $Paths) {
        if (Test-Path -LiteralPath $p) { (Split-Path $p -Leaf) + '=' + (Get-FileHashLower $p 'SHA256') } else { (Split-Path $p -Leaf) + '=missing' }
    })
    $text = (@($parts) + @($Extra)) -join "`n"
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try { -join ($sha.ComputeHash([System.Text.Encoding]::UTF8.GetBytes($text)) | ForEach-Object { $_.ToString('x2') }) } finally { $sha.Dispose() }
}

function Get-QuantaSetupFingerprint([string]$Root = $RepoRoot, [string]$WebRoot = $WebDir) {
    # One hash per setup step. A step must run again when its hash differs from the one in the marker.
    #   tools  - toolchain.json (pinned Node.js, uv, Godot, Python and their checksums)
    #   python - uv.lock, pyproject.toml, pinned Python and uv versions
    #   web    - package-lock.json, package.json, pinned Node.js version
    $tc = Get-Content -LiteralPath (Join-Path $Root 'toolchain.json') -Raw | ConvertFrom-Json
    [ordered]@{
        tools  = Get-QuantaContentHash @((Join-Path $Root 'toolchain.json'))
        python = Get-QuantaContentHash @((Join-Path $Root 'uv.lock'), (Join-Path $Root 'pyproject.toml')) @("python=$($tc.python.version)", "uv=$($tc.uv.version)")
        web    = Get-QuantaContentHash @((Join-Path $WebRoot 'package-lock.json'), (Join-Path $WebRoot 'package.json')) @("node=$($tc.node.version)")
    }
}

function Read-QuantaSetupMarker([string]$Path = $SetupMarker) {
    if (-not (Test-Path -LiteralPath $Path)) { return $null }
    try { Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json } catch { $null }
}

function Test-QuantaVenvMoved([string]$Root) {
    # The Python environment records the absolute folder of its interpreter. After the program folder is moved or
    # renamed that folder is gone (or belongs to another copy), and nothing in the environment starts.
    $cfg = Join-Path $Root '.venv\pyvenv.cfg'
    if (-not (Test-Path -LiteralPath $cfg)) { return $false }
    $line = @(Get-Content -LiteralPath $cfg | Where-Object { $_ -match '^\s*home\s*=' }) | Select-Object -First 1
    if (-not $line) { return $false }
    $recorded = ($line -replace '^\s*home\s*=\s*', '').Trim()
    if (-not $recorded) { return $false }
    $expected = (Join-Path $Root '.tools\python').TrimEnd('\') + '\'
    return (-not (Test-Path -LiteralPath $recorded)) -or (-not $recorded.StartsWith($expected, [System.StringComparison]::OrdinalIgnoreCase))
}

function Get-QuantaSetupDrift($Marker, $Fingerprint) {
    # Names of the setup steps whose inputs changed since the marker was written (all of them without a marker).
    $steps = @()
    foreach ($name in @('tools', 'python', 'web')) {
        $recorded = $null
        if ($Marker -and $Marker.fingerprint) { $recorded = $Marker.fingerprint.$name }
        if ($recorded -ne $Fingerprint[$name]) { $steps += $name }
    }
    ,$steps
}

function Write-QuantaSetupMarker([string]$Path, $Fingerprint, $Installed, [string[]]$Groups = @(), [string[]]$Steps = @(), $Pinned = $null) {
    if ($null -eq $Pinned) {
        $Pinned = [ordered]@{ node = $Toolchain.node.version; uv = $Toolchain.uv.version; godot = $Toolchain.godot.version; python = $Toolchain.python.version }
    }
    $doc = [ordered]@{
        schema = 1
        completed_at = (Get-Date).ToUniversalTime().ToString('o')
        steps_run = @($Steps)
        pinned = $Pinned
        installed = $Installed
        optional_groups = @($Groups)
        fingerprint = $Fingerprint
        note = 'Written by scripts\setup.ps1 as its last step. Delete this file to make Start Kiln.cmd run setup again.'
    }
    $json = ConvertTo-Json -InputObject $doc -Depth 5
    $tmp = "$Path.tmp"
    [System.IO.File]::WriteAllText($tmp, $json, (New-Object System.Text.UTF8Encoding($false)))
    Move-Item -LiteralPath $tmp -Destination $Path -Force
}

# Runs a block that calls a native program whose error output is redirected or discarded. Windows PowerShell 5.1 turns
# each redirected stderr line into an error record, and with $ErrorActionPreference = 'Stop' (set above) the first one
# aborts the whole script, even when the program succeeded. Inside the block the preference is 'Continue'; check
# $LASTEXITCODE afterwards when the result matters.
function Invoke-QuantaNative([scriptblock]$Block) {
    $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try { & $Block } finally { $ErrorActionPreference = $old }
}

function Invoke-QuantaVersionProbe([string]$Exe, [string[]]$Arguments = @('--version')) {
    if (-not (Test-Path -LiteralPath $Exe)) { return 'not installed' }
    $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try { $out = & $Exe @Arguments 2>$null | Select-Object -First 1; if ($null -eq $out) { 'unknown' } else { "$out".Trim() } }
    catch { 'could not be run' } finally { $ErrorActionPreference = $old }
}

function Get-QuantaToolVersions {
    [ordered]@{
        node   = Invoke-QuantaVersionProbe $NodeExe
        npm    = Invoke-QuantaVersionProbe $NpmCmd
        uv     = Invoke-QuantaVersionProbe $UvExe
        python = Invoke-QuantaVersionProbe $VenvPython
        godot  = Invoke-QuantaVersionProbe $GodotConsoleExe
    }
}

# --- Optional Python dependency groups (for example hosted-ai) --------------------------------------------
function ConvertTo-QuantaPackageKey([string]$Name) { ($Name.ToLowerInvariant() -replace '[-_.]+', '-') }

function Get-QuantaDependencyGroups([string]$PyProject = (Join-Path $RepoRoot 'pyproject.toml')) {
    # Package names per [dependency-groups] entry. A small reader for this file's simple layout, not a TOML parser.
    $groups = [ordered]@{}; $section = ''; $current = $null; $buffer = ''
    foreach ($line in (Get-Content -LiteralPath $PyProject)) {
        $t = ($line -replace '#.*$', '').Trim()
        if ($null -eq $current) {
            if ($t -match '^\[([^\]]+)\]$') { $section = $Matches[1].Trim(); continue }
            if ($section -ne 'dependency-groups') { continue }
            if ($t -match '^"?([A-Za-z0-9_.-]+)"?\s*=\s*\[(.*)$') { $current = $Matches[1]; $buffer = $Matches[2] } else { continue }
        } else { $buffer += ' ' + $t }
        $unquoted = ($buffer -replace '\{[^}]*\}', '') -replace '"[^"]*"', ''
        if ($unquoted.Contains(']')) {
            $names = @([regex]::Matches(($buffer -replace '\{[^}]*\}', ''), '"([^"]+)"') | ForEach-Object {
                if ($_.Groups[1].Value -match '^\s*([A-Za-z0-9][A-Za-z0-9._-]*)') { $Matches[1] } })
            $groups[$current] = $names
            $current = $null; $buffer = ''
        }
    }
    $groups
}

function Get-QuantaInstalledOptionalGroups([string]$PyProject = (Join-Path $RepoRoot 'pyproject.toml'),
                                           [string]$SitePackages = (Join-Path $RepoRoot '.venv\Lib\site-packages')) {
    # Optional groups (every group except dev, which uv installs by default) whose packages are all installed now.
    # setup.ps1 passes these to uv sync, because uv sync is exact and would otherwise uninstall them.
    if (-not (Test-Path -LiteralPath $SitePackages) -or -not (Test-Path -LiteralPath $PyProject)) { return }
    $installed = @{}
    Get-ChildItem -LiteralPath $SitePackages -Directory -Filter '*.dist-info' | ForEach-Object {
        $installed[(ConvertTo-QuantaPackageKey ($_.Name -replace '-[^-]+\.dist-info$', ''))] = $true
    }
    $groups = Get-QuantaDependencyGroups $PyProject
    $found = @(foreach ($g in $groups.Keys) {
        if ($g -eq 'dev') { continue }
        $packages = @($groups[$g])
        if ($packages.Count -gt 0 -and @($packages | Where-Object { -not $installed[(ConvertTo-QuantaPackageKey $_)] }).Count -eq 0) { $g }
    })
    $found  # callers wrap the result in @()
}

# --- Logs ------------------------------------------------------------------------------------------------
function Move-QuantaLog([string]$Path, [int]$Keep = 5) {
    # Keeps the previous runs of one log file: <name>.log becomes <name>.<yyyyMMdd-HHmmss>.log (the time that run last
    # wrote to it) and all but the newest $Keep of those are deleted. An empty log is simply removed.
    $dir = Split-Path -Parent $Path; $leaf = Split-Path -Leaf $Path
    $ext = [System.IO.Path]::GetExtension($leaf); $base = [System.IO.Path]::GetFileNameWithoutExtension($leaf)
    if (Test-Path -LiteralPath $Path) {
        $item = Get-Item -LiteralPath $Path
        try {
            if ($item.Length -eq 0) { Remove-Item -LiteralPath $Path -Force }
            else {
                $stamp = $item.LastWriteTime.ToString('yyyyMMdd-HHmmss')
                $target = Join-Path $dir "$base.$stamp$ext"; $n = 1
                while (Test-Path -LiteralPath $target) { $target = Join-Path $dir "$base.$stamp-$n$ext"; $n++ }
                Move-Item -LiteralPath $Path -Destination $target
            }
        } catch { Write-Warning "Could not keep the previous log $Path ($($_.Exception.Message)). It will be overwritten." }
    }
    if (-not (Test-Path -LiteralPath $dir)) { return }
    $pattern = '^' + [regex]::Escape($base) + '\.\d{8}-\d{6}(-\d+)?' + [regex]::Escape($ext) + '$'
    @(Get-ChildItem -LiteralPath $dir -File | Where-Object { $_.Name -match $pattern } | Sort-Object LastWriteTime, Name -Descending) |
        Select-Object -Skip $Keep | ForEach-Object { Remove-Item -LiteralPath $_.FullName -Force -ErrorAction SilentlyContinue }
}

# --- Diagnostics -----------------------------------------------------------------------------------------
function Protect-QuantaDiagnosticText([string]$Text, [string[]]$Secrets = @(), [string]$HomePath = $env:USERPROFILE,
                                      [string]$UserName = $env:USERNAME, [string]$ComputerName = $env:COMPUTERNAME, [switch]$KeepHashes) {
    # Redacts a text before it goes into a diagnostics zip: given secrets, bearer tokens, key/secret/token/password
    # values, well-known key formats, 64-character hex strings (the launch token's format) unless -KeepHashes, then
    # the home folder (<HOME>), the user name (<USER>) and the computer name (<COMPUTER>).
    if ([string]::IsNullOrEmpty($Text)) { return $Text }
    $ic = [System.Text.RegularExpressions.RegexOptions]::IgnoreCase
    foreach ($s in $Secrets) { if ($s -and $s.Length -ge 8) { $Text = $Text.Replace($s, '<redacted-secret>') } }
    $Text = [regex]::Replace($Text, '(bearer\s+)[A-Za-z0-9._~+/=-]{8,}', '$1<redacted>', $ic)
    $Text = [regex]::Replace($Text, 'sk-ant-[A-Za-z0-9_-]{8,}', '<redacted-key>')
    $Text = [regex]::Replace($Text, '\bsk-[A-Za-z0-9_-]{20,}', '<redacted-key>')
    $Text = [regex]::Replace($Text, '\b(AKIA|ASIA)[0-9A-Z]{16}\b', '<redacted-key>')
    $Text = [regex]::Replace($Text, '\bgh[pousr]_[A-Za-z0-9]{30,}\b', '<redacted-key>')
    $Text = [regex]::Replace($Text, '\bxox[abprs]-[A-Za-z0-9-]{10,}', '<redacted-key>')
    $Text = [regex]::Replace($Text, '\bAIza[0-9A-Za-z_-]{35}\b', '<redacted-key>')
    $Text = [regex]::Replace($Text, '\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}', '<redacted-jwt>')
    # name = value, name: value, "name": "value" where the name mentions a key, secret, token, password or credential.
    # Plain numbers, true/false/null/none are kept (for example token counts in the hosted-AI usage log).
    $Text = [regex]::Replace($Text,
        '((?:api[_-]?key|access[_-]?key|private[_-]?key|secret|token|passw(?:or)?d|pwd|credential|authorization|cookie)[A-Za-z0-9_-]*["'']?\s*[:=]\s*["'']?)(?!(?:\d+(?:\.\d+)?|true|false|null|none)\b)([^\s"'',;&}]{4,})',
        '$1<redacted>', $ic)
    if (-not $KeepHashes) { $Text = [regex]::Replace($Text, '(?<![0-9A-Fa-f])[0-9A-Fa-f]{64}(?![0-9A-Fa-f])', '<redacted-hex64>') }
    if ($HomePath) {
        $variants = @($HomePath, $HomePath.Replace('\', '/'), $HomePath.Replace('\', '\\'))
        if ($HomePath -match '^([A-Za-z]):\\(.*)$') { $variants += ('/' + $Matches[1].ToLowerInvariant() + '/' + $Matches[2].Replace('\', '/')) }
        try {
            $short = (New-Object -ComObject Scripting.FileSystemObject).GetFolder($HomePath).ShortPath
            if ($short -and $short -ne $HomePath) { $variants += @($short, $short.Replace('\', '/'), $short.Replace('\', '\\')) }
        } catch { }
        foreach ($v in @($variants | Select-Object -Unique | Sort-Object Length -Descending)) { $Text = [regex]::Replace($Text, [regex]::Escape($v), '<HOME>', $ic) }
    }
    if ($UserName -and $UserName.Length -ge 2) {
        $Text = [regex]::Replace($Text, '(?<![\p{L}\p{N}])' + [regex]::Escape($UserName) + '(?![\p{L}\p{N}])', '<USER>', $ic)
    }
    if ($ComputerName -and $ComputerName.Length -ge 2) {
        $Text = [regex]::Replace($Text, '(?<![\p{L}\p{N}])' + [regex]::Escape($ComputerName) + '(?![\p{L}\p{N}])', '<COMPUTER>', $ic)
    }
    $Text
}

function Get-QuantaGitState([string]$Root = $RepoRoot) {
    # Current commit and whether the working tree has uncommitted changes; nulls when git is not available.
    $commit = $null; $dirty = $null
    if (Get-Command git -ErrorAction SilentlyContinue) {
        $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
        try {
            $commit = "$(& git -C $Root rev-parse HEAD 2>$null)".Trim()
            if ($LASTEXITCODE -ne 0 -or -not $commit) { $commit = $null }
            else { $dirty = [bool](& git -C $Root status --porcelain 2>$null) }
        } catch { $commit = $null } finally { $ErrorActionPreference = $old }
    }
    [pscustomobject]@{ commit = $commit; dirty = $dirty }
}

function Install-ExportTemplates {
    # Downloads the pinned Godot export templates (about 1 GB) and extracts only the release templates Kiln uses.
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

function Install-InnoSetup {
    # Downloads the pinned Inno Setup (about 10 MB), checks its checksum and its publisher signature, and installs it
    # in portable mode into .tools\innosetup for this user only: no registry entry, no Start menu, no uninstaller.
    # Returns the path of ISCC.exe, the command-line compiler that scripts\installer.ps1 uses.
    $pin = $Toolchain.innosetup
    $dir = Join-Path $ToolsDir 'innosetup'
    $iscc = Join-Path $dir 'ISCC.exe'
    if (Test-Path $iscc) { return $iscc }
    $downloads = Join-Path $ToolsDir 'downloads'
    New-Item -ItemType Directory -Force $downloads | Out-Null
    $setup = Join-Path $downloads "innosetup-$($pin.version).exe"
    Get-VerifiedDownload $pin.url $setup 'SHA256' $pin.sha256
    $sig = Get-AuthenticodeSignature -LiteralPath $setup
    if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch [regex]::Escape("O=$($pin.signer)")) {
        throw "The Inno Setup download is not signed by $($pin.signer) (signature: $($sig.Status)). It was not run."
    }
    Write-Step "Installing Inno Setup $($pin.version) into .tools\innosetup (portable, this user only)"
    $proc = Start-Process -FilePath $setup -Wait -PassThru -ArgumentList @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART',
        '/CURRENTUSER', '/PORTABLE=1', '/NOICONS', "/DIR=`"$dir`"")
    if ($proc.ExitCode -ne 0 -or -not (Test-Path $iscc)) { throw "Inno Setup did not install (exit $($proc.ExitCode))." }
    return $iscc
}
