[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('alice','bob','carol','dana')][string]$Identity,
    [string]$Project = 'openbexi-spell-portal',
    [string]$Destination = (Join-Path $env:LOCALAPPDATA 'OpenBEXI\portal'),
    [switch]$ForAutomation
)
$ErrorActionPreference = 'Stop'
if ($Project -notmatch '^[a-z0-9][a-z0-9_-]{0,90}$') { throw 'Invalid Compose project name' }
$folder = Join-Path $Destination $Identity
New-Item -ItemType Directory -Path $folder -Force | Out-Null
$sid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
& icacls.exe $folder /inheritance:r /grant:r ("*" + $sid + ':(OI)(CI)F') | Out-Null
if ($LASTEXITCODE) { throw 'Could not restrict the credential directory to this Windows user' }
$files = @('ca.pem', "$Identity.p12")
if ($ForAutomation) { $files += 'tls.key','tls.pem' }
foreach ($file in $files) {
    & docker cp ("{0}-provision-1:/deployment/{1}/{2}" -f $Project,$Identity,$file) (Join-Path $folder $file)
    if ($LASTEXITCODE) { throw "Failed to export $file" }
}
Write-Output $folder
