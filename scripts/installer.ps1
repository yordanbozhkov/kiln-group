<#
.SYNOPSIS
  Builds the Windows installer (Inno Setup) for the current commit: build\installer\Kiln-Setup-<version>-<commit>.exe
  with a SHA-256 file beside it.

.DESCRIPTION
  The installer holds exactly the committed files of HEAD (as scripts\package.ps1 does, without artifacts\) plus the
  exported Kiln player (build\windows\Kiln.exe and Kiln.pck) that "Export to a folder" ships with games. The player
  must have been exported from this same commit with a clean tree (artifacts\evidence\export.json says so);
  otherwise scripts\export.ps1 is run first. It installs for the current user only, without administrator rights.

  With -Thumbprint or -PfxPath the player, Setup and the uninstaller are signed (scripts\sign.ps1). Without them the
  installer is unsigned and Windows SmartScreen warns about it. Kiln has no certificate of its own.

.PARAMETER AllowDirty
  Build even when there are uncommitted changes. The installer still holds only committed files, and the player is
  then whatever build\windows holds; such an installer is for testing only.
#>
param([string]$OutDir = '', [string]$Thumbprint = '', [string]$PfxPath = '', [string]$TimestampUrl = '',
      [switch]$AllowUntrusted, [switch]$AllowDirty)
$requestedOut = $OutDir
. (Join-Path $PSScriptRoot '_common.ps1')
$ErrorActionPreference = 'Stop'
$out = if ($requestedOut) { Resolve-QuantaFullPath $requestedOut } else { Join-Path $RepoRoot 'build\installer' }
$signing = [bool]($Thumbprint -or $PfxPath)
$signArgs = @()
if ($Thumbprint) { $signArgs += @('-Thumbprint', $Thumbprint) }
if ($PfxPath) { $signArgs += @('-PfxPath', (Resolve-QuantaFullPath $PfxPath)) }
if ($TimestampUrl) { $signArgs += @('-TimestampUrl', $TimestampUrl) }
if ($AllowUntrusted) { $signArgs += '-AllowUntrusted' }
$signScript = Join-Path $PSScriptRoot 'sign.ps1'

function Invoke-KilnSign([string]$Path) {
    & powershell -NoProfile -ExecutionPolicy Bypass -File $signScript -File $Path @signArgs
    if ($LASTEXITCODE -ne 0) { throw "Signing $Path failed." }
}

Push-Location $RepoRoot
try {
    $commit = (& git rev-parse --verify HEAD).Trim()
    $dirty = @(& git status --porcelain).Count -gt 0
    if ($dirty -and -not $AllowDirty) { Write-Host 'There are uncommitted changes. Commit them first, or pass -AllowDirty for a test build.'; exit 1 }
    $version = (& git show "${commit}:VERSION").Trim()
    # A release tag on this commit (v0.1.0-rc.1, v0.1.0) names the build; otherwise the VERSION file does.
    $tag = @(& git tag --points-at $commit | Where-Object { $_ -like "v$version*" }) | Sort-Object | Select-Object -Last 1
    if ($tag) { $version = $tag.Substring(1) }
    $short = $commit.Substring(0, 12)

    # The player: exported from this commit with a clean tree, or exported now.
    $exportJson = Join-Path $RepoRoot 'artifacts\evidence\export.json'
    $export = if (Test-Path $exportJson) { Get-Content $exportJson -Raw | ConvertFrom-Json } else { $null }
    $launchesOk = $export -and @($export.windows_launch_tests).Count -gt 0 -and @($export.windows_launch_tests | Where-Object { -not $_.ok }).Count -eq 0
    $fresh = $export -and $export.git_commit -eq $commit -and -not $export.git_dirty -and $export.windows.exported -and $launchesOk
    if (-not $fresh -and -not $AllowDirty) {
        Write-Step 'The player was not exported from this commit: running scripts\export.ps1'
        & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'export.ps1')
        if ($LASTEXITCODE -ne 0) { throw 'scripts\export.ps1 failed; no installer was built.' }
    }
    $player = Join-Path $RepoRoot 'build\windows'
    foreach ($f in @('Kiln.exe', 'Kiln.pck')) {
        if (-not (Test-Path (Join-Path $player $f))) { throw "build\windows\$f is missing. Run scripts\export.ps1 first." }
    }

    # Staging: the committed files of HEAD, then the player.
    $staging = Join-Path $RepoRoot "build\installer-staging\Kiln-$version-$short"
    if (Test-Path $staging) { Remove-Item -LiteralPath $staging -Recurse -Force }
    New-Item -ItemType Directory -Force $staging, $out | Out-Null
    $zip = Join-Path $RepoRoot "build\installer-staging\Kiln-$version-$short.zip"
    Write-Step "Staging the committed files of $short"
    & git archive --format=zip -o $zip $commit -- . ':(exclude)artifacts'
    if ($LASTEXITCODE -ne 0) { throw 'git archive failed.' }
    Expand-Archive -LiteralPath $zip -DestinationPath $staging
    Remove-Item -LiteralPath $zip -Force
    $stagedPlayer = Join-Path $staging 'build\windows'
    New-Item -ItemType Directory -Force $stagedPlayer | Out-Null
    Copy-Item (Join-Path $player 'Kiln.exe'), (Join-Path $player 'Kiln.pck') $stagedPlayer
    if ($signing) { Write-Step 'Signing the player'; Invoke-KilnSign (Join-Path $stagedPlayer 'Kiln.exe') }

    $iscc = Install-InnoSetup
    $defines = @("/DAppVersion=$version", "/DCommit=$short", "/DStaging=$staging", "/DOutDir=$out")
    if ($signing) {
        # Inno Setup signs Setup and the uninstaller it embeds by running this command with $f replaced by the file.
        $quoted = ($signArgs | ForEach-Object { if ($_ -match '\s') { '"' + $_ + '"' } else { $_ } }) -join ' '
        $defines += '/DSign'
        $defines += "/Skilnsign=powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$signScript`" -File `$f $quoted"
    }
    Write-Step "Compiling the installer with Inno Setup"
    & $iscc /Q @defines (Join-Path $PSScriptRoot 'installer\kiln.iss')
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed (exit $LASTEXITCODE)." }
    $setup = Join-Path $out "Kiln-Setup-$version-$short.exe"
    $hash = (Get-FileHash -LiteralPath $setup -Algorithm SHA256).Hash.ToLower()
    Set-Content -LiteralPath "$setup.sha256" -Value "$hash  $(Split-Path $setup -Leaf)" -Encoding ascii
    $sig = Get-AuthenticodeSignature -LiteralPath $setup
    Write-Host ''
    Write-Host "  Installer  $setup ($([math]::Round((Get-Item $setup).Length / 1MB, 1)) MB)"
    Write-Host "  SHA-256    $hash"
    Write-Host "  Commit     $commit$(if ($dirty) { '  (uncommitted changes were NOT included; test build)' })"
    Write-Host "  Signature  $(if ($signing) { $sig.Status } else { 'none: unsigned, SmartScreen will warn' })"
    Remove-Item -LiteralPath $staging -Recurse -Force
} finally { Pop-Location }
