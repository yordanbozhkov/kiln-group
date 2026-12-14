<#
.SYNOPSIS
  Signs one Windows file (an .exe) with a code-signing certificate, and checks the signature it wrote.

.DESCRIPTION
  Uses PowerShell's own Set-AuthenticodeSignature (SHA-256), so no Windows SDK is needed. The certificate comes from
  the current user's or this computer's certificate store (-Thumbprint), or from a .pfx file (-PfxPath) whose
  password is read from the environment variable KILN_SIGN_PFX_PASSWORD, never from the command line.
  Kiln has no certificate of its own: whoever releases Kiln provides one. Without -TimestampUrl the signature stops
  being valid when the certificate expires; real releases should pass the timestamp address of their certificate
  authority.

.PARAMETER AllowUntrusted
  Accept a signature whose certificate chain this computer does not trust. Only for testing with a self-made
  certificate: such a file still shows "Unknown publisher" everywhere else.
#>
param(
    [Parameter(Mandatory = $true)][string]$File,
    [string]$Thumbprint = '',
    [string]$PfxPath = '',
    [string]$TimestampUrl = '',
    [switch]$AllowUntrusted
)
$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath $File)) { Write-Host "Nothing to sign: $File does not exist."; exit 1 }

$cert = $null
if ($Thumbprint) {
    $clean = ($Thumbprint -replace '[^0-9A-Fa-f]', '').ToUpperInvariant()
    $cert = @(Get-ChildItem "Cert:\CurrentUser\My\$clean", "Cert:\LocalMachine\My\$clean" -ErrorAction SilentlyContinue) | Select-Object -First 1
    if (-not $cert) { Write-Host "No certificate with thumbprint $clean in the CurrentUser or LocalMachine 'My' store."; exit 1 }
} elseif ($PfxPath) {
    if (-not $env:KILN_SIGN_PFX_PASSWORD) { Write-Host 'Set KILN_SIGN_PFX_PASSWORD to the password of the .pfx file first.'; exit 1 }
    $flags = [System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::EphemeralKeySet
    $cert = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2((Resolve-Path -LiteralPath $PfxPath).Path, $env:KILN_SIGN_PFX_PASSWORD, $flags)
} else {
    Write-Host 'Give -Thumbprint or -PfxPath. Kiln has no certificate of its own.'; exit 1
}
if (-not $cert.HasPrivateKey) { Write-Host "The certificate $($cert.Subject) has no private key here, so it cannot sign."; exit 1 }
$codeSigning = '1.3.6.1.5.5.7.3.3'
$ekus = @($cert.Extensions | Where-Object { $_ -is [System.Security.Cryptography.X509Certificates.X509EnhancedKeyUsageExtension] } |
    ForEach-Object { $_.EnhancedKeyUsages } | ForEach-Object { $_.Value })
if ($ekus -notcontains $codeSigning) { Write-Host "The certificate $($cert.Subject) is not for code signing."; exit 1 }
if ($cert.NotAfter -lt (Get-Date)) { Write-Host "The certificate $($cert.Subject) expired on $($cert.NotAfter)."; exit 1 }

$arguments = @{ FilePath = $File; Certificate = $cert; HashAlgorithm = 'SHA256'; IncludeChain = 'NotRoot' }
if ($TimestampUrl) { $arguments.TimestampServer = $TimestampUrl }
$result = Set-AuthenticodeSignature @arguments
$check = Get-AuthenticodeSignature -LiteralPath $File
$signedByThis = $check.SignerCertificate -and $check.SignerCertificate.Thumbprint -eq $cert.Thumbprint
$name = Split-Path $File -Leaf
if ($check.Status -eq 'Valid' -and $signedByThis) {
    Write-Host "Signed $name ($($cert.Subject))$(if ($TimestampUrl) { ', timestamped' } else { ', not timestamped' })."
    exit 0
}
if ($AllowUntrusted -and $signedByThis -and $check.Status -in @('UnknownError', 'NotTrusted')) {
    Write-Host "Signed $name with a certificate this computer does not trust ($($check.StatusMessage)). Test use only."
    exit 0
}
Write-Host "Signing $name failed: $($result.StatusMessage) / $($check.StatusMessage)"
exit 1
