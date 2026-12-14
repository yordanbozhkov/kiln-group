<#
.SYNOPSIS
  Builds a portable zip of this commit for testers, with a SHA-256 file beside it.

.DESCRIPTION
  Uses `git archive`, so the zip holds exactly the committed files of the chosen commit: no data, no logs, no
  downloaded tools, nothing uncommitted. Evidence under artifacts\ is left out. The zip is a source tree that the
  tester starts with "Start Kiln.cmd" (which downloads the pinned tools once); it is not an installer and it is not
  signed. Refuses to run when there are uncommitted changes, unless -AllowDirty is given (the zip still holds only
  committed files).

.PARAMETER Ref
  Commit, branch or tag to package. Default: HEAD.

.PARAMETER OutDir
  Where to write. Default: build\package.
#>
param([string]$Ref = 'HEAD', [string]$OutDir = '', [switch]$AllowDirty)
$requestedOut = $OutDir
. (Join-Path $PSScriptRoot '_common.ps1')
$out = if ($requestedOut) { Resolve-QuantaFullPath $requestedOut } else { Join-Path $RepoRoot 'build\package' }

$git = (Get-Command git -ErrorAction SilentlyContinue)
if (-not $git) { Write-Host 'Git is not installed or not on PATH. Nothing was written.'; exit 1 }
Push-Location $RepoRoot
try {
    $commit = (& git rev-parse --verify --quiet "$Ref^{commit}")
    if ($LASTEXITCODE -ne 0 -or -not $commit) { Write-Host "Not a commit: $Ref. Nothing was written."; exit 1 }
    $dirty = @(& git status --porcelain).Count -gt 0
    if ($dirty -and -not $AllowDirty) {
        Write-Host 'There are uncommitted changes. Commit them first, or pass -AllowDirty to package the last commit as it is.'
        exit 1
    }
    $version = Invoke-QuantaNative { & git show "${commit}:VERSION" 2>$null }
    if (-not $version) { $version = '0.0.0' }
    $version = "$version".Trim()
    $name = "Kiln-$version-$($commit.Substring(0, 12))"
    New-Item -ItemType Directory -Force $out | Out-Null
    $zip = Join-Path $out "$name.zip"
    Write-Step "Writing $name.zip from commit $($commit.Substring(0, 12))"
    & git archive --format=zip --prefix="$name/" -o $zip $commit -- . ':(exclude)artifacts'
    if ($LASTEXITCODE -ne 0) { Write-Host 'git archive failed. Nothing usable was written.'; Remove-Item -LiteralPath $zip -Force -ErrorAction SilentlyContinue; exit 1 }
    $hash = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLower()
    Set-Content -LiteralPath "$zip.sha256" -Value "$hash  $name.zip" -Encoding ascii
    $size = [math]::Round((Get-Item -LiteralPath $zip).Length / 1MB, 1)
    Write-Host ''
    Write-Host "  Zip      $zip ($size MB)"
    Write-Host "  SHA-256  $hash"
    Write-Host "  Commit   $commit$(if ($dirty) { '  (working tree had uncommitted changes; they are NOT in the zip)' })"
    Write-Host '  Not an installer and not signed. The tester runs "Start Kiln.cmd", which downloads the pinned tools once.'
} finally { Pop-Location }
