<#
.SYNOPSIS
  Moves Kiln's data out of the program folder, so that replacing the program folder with a newer version cannot
  delete projects, releases or saves.

.DESCRIPTION
  Copies everything from the data folder inside the program folder (.quanta) to %LOCALAPPDATA%\Kiln (or -To), checks
  that every file arrived with the same size, and only then renames the old folder to .quanta.moved-<time>. Nothing
  is deleted: the renamed folder is a full copy you can remove yourself once you have seen Kiln start with your
  projects. Kiln must be stopped first. Run it again and it does nothing, because there is nothing left to move.

.PARAMETER To
  Destination folder. Default: %LOCALAPPDATA%\Kiln. It must be empty or not exist.

.PARAMETER From
  Source folder. Default: .quanta in the program folder.
#>
param([string]$To = '', [string]$From = '')
$requestedTo = $To; $requestedFrom = $From
. (Join-Path $PSScriptRoot '_common.ps1')
$source = if ($requestedFrom) { Resolve-QuantaFullPath $requestedFrom } else { Join-Path $RepoRoot '.quanta' }
$target = if ($requestedTo) { Resolve-QuantaFullPath $requestedTo } else { Join-Path $env:LOCALAPPDATA 'Kiln' }

if (-not (Test-Path -LiteralPath (Join-Path $source 'quanta.db'))) {
    Write-Host "Nothing to move: $source holds no Kiln database."
    exit 0
}
if ($source -eq $target) { Write-Host 'The data is already in that folder.'; exit 0 }
$run = Get-QuantaRunState (Join-Path $source 'run\pids.json')
if ($run.State -eq 'running' -or $run.State -eq 'partial') {
    Write-Host 'Kiln is running on this data. Stop it first (Stop Kiln.cmd), then run this again.'
    exit 1
}
if ((Test-Path -LiteralPath $target) -and @(Get-ChildItem -LiteralPath $target -Force).Count -gt 0) {
    Write-Host "The destination is not empty: $target"
    Write-Host 'Nothing was changed. Choose an empty folder with -To, or empty that folder yourself.'
    exit 1
}

Write-Step "Copying $source to $target"
New-Item -ItemType Directory -Force $target | Out-Null
$files = @(Get-ChildItem -LiteralPath $source -Recurse -File -Force | Where-Object { $_.FullName -notlike (Join-Path $source 'run\*') })
foreach ($file in $files) {
    $relative = $file.FullName.Substring($source.Length).TrimStart('\')
    $destination = Join-Path $target $relative
    New-Item -ItemType Directory -Force (Split-Path -Parent $destination) | Out-Null
    Copy-Item -LiteralPath $file.FullName -Destination $destination -Force
}
$missing = @()
foreach ($file in $files) {
    $relative = $file.FullName.Substring($source.Length).TrimStart('\')
    $copy = Get-Item -LiteralPath (Join-Path $target $relative) -Force -ErrorAction SilentlyContinue
    if (-not $copy -or $copy.Length -ne $file.Length) { $missing += $relative }
}
if ($missing.Count -gt 0) {
    Write-Host "The copy is incomplete ($($missing.Count) file(s) differ, first: $($missing[0]))."
    Write-Host "Nothing was changed in $source. Remove $target and try again."
    exit 1
}
$kept = "$source.moved-" + (Get-Date).ToString('yyyyMMdd-HHmmss')
Rename-Item -LiteralPath $source -NewName (Split-Path -Leaf $kept)
Write-Host ''
Write-Host "Moved $($files.Count) file(s)."
Write-Host "  Data is now in   $target"
Write-Host "  The old copy is  $kept  (delete it yourself once Kiln has started with your projects)"
if ($requestedTo) {
    Write-Host "  Start Kiln with  scripts\dev.ps1 -DataDir `"$target`"  (this folder is not the default location)"
}
