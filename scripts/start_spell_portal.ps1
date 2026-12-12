[CmdletBinding()]
param(
    [ValidatePattern('^[a-z0-9][a-z0-9_-]{0,80}$')][string]$Project = 'openbexi-spell-operations',
    [ValidateRange(1024,65535)][int]$Port = 19443,
    [string]$NetworkPrefix = '10.231.82',
    [ValidateRange(2,10)][int]$SlotsPerSatellite = 2,
    [switch]$QualificationProcedures,
    [ValidateSet('alice','bob','carol','dana')][string]$Identity,
    [switch]$InstallIdentity,
    [ValidateSet('Edge','Chrome')][string]$OpenBrowser
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$env:SPELL_PORTAL_PORT = $Port
$env:SPELL_PORTAL_NET = $NetworkPrefix
$compose = @('compose','-p',$Project,'-f',(Join-Path $root 'compose.spell-portal.yaml'),'-f',(Join-Path $root 'compose.spell-portal-witness.yaml'))
$images = @{
    'openbexi-v08-local-qualification-runner:20261104-foundation' = 'sha256:509e910592dedece1d466431dff3decbcca4aca3b827ca99ada8d8ffa55bc9a8'
    'openbexi-qualification-gateway:47e0cb376dac' = 'sha256:f500c700cb5714a2040064a1a9bc93e3e86ae086cdc28dc65d363161af3ba94e'
}
foreach ($name in $images.Keys) {
    $found = & docker image inspect --format '{{.Id}}' $name
    if ($LASTEXITCODE -or $found -ne $images[$name]) { throw "Restore the pinned local build image $name" }
}
$worker = 'sha256:489ff81aaa52ecbf09b4281499ed00f22fdd8b19e51e133a0202f2bbb6a40413'
& docker image inspect --format '{{.Id}}' $worker | Out-Null
if ($LASTEXITCODE) { throw "Restore native worker image $worker" }
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { $python = (Get-Command python -CommandType Application).Source }
if ($SlotsPerSatellite -gt 2 -or $QualificationProcedures) {
    $pool=Join-Path $root (".qualification\"+$Project+"\workers.json")
    $poolArgs=@((Join-Path $PSScriptRoot 'render_spell_worker_pool.py'),'--slots',$SlotsPerSatellite,'--output',$pool)
    if ($QualificationProcedures) { $poolArgs+='--qualification-procedures' }
    & $python @poolArgs
    if ($LASTEXITCODE) { throw 'Could not generate the worker pool' }
    $compose+=@('-f',$pool)
}
& docker @compose up --build --pull never -d
if ($LASTEXITCODE) { throw 'Portal deployment failed' }
$serviceDir = Join-Path $env:LOCALAPPDATA ("OpenBEXI\portal\" + $Project)
New-Item -ItemType Directory -Path $serviceDir -Force | Out-Null
$guard = Join-Path $serviceDir 'host.pid'
$existing = if (Test-Path -LiteralPath $guard) {
    $processId = [int](Get-Content -LiteralPath $guard -TotalCount 1)
    Get-CimInstance Win32_Process -Filter "ProcessId = $processId" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -like "*spell_portal_host.py*--project $Project*" }
}
if (-not $existing) {
    $options = @{FilePath=$python;WindowStyle='Hidden';WorkingDirectory=$root;PassThru=$true
        ArgumentList=@('-u','scripts/spell_portal_host.py','--project',$Project)
        RedirectStandardOutput=(Join-Path $serviceDir 'host.log');RedirectStandardError=(Join-Path $serviceDir 'host.err')}
    $service = Start-Process @options
    Set-Content -LiteralPath $guard -Value $service.Id
}
if ($Identity) {
    $folder = & (Join-Path $PSScriptRoot 'export_spell_portal_identity.ps1') -Identity $Identity -Project $Project -Destination $serviceDir
    if ($InstallIdentity) {
        Import-Certificate -FilePath (Join-Path $folder 'ca.pem') -CertStoreLocation Cert:\CurrentUser\Root | Out-Null
        Import-PfxCertificate -FilePath (Join-Path $folder "$Identity.p12") -CertStoreLocation Cert:\CurrentUser\My | Out-Null
    }
}
$url = "https://127.0.0.1:$Port/workspace/"
if ($OpenBrowser) {
    $app = if ($OpenBrowser -eq 'Edge') {'Microsoft\Edge\Application\msedge.exe'} else {'Google\Chrome\Application\chrome.exe'}
    $exe = @([Environment]::GetEnvironmentVariable('ProgramFiles(x86)'),$env:ProgramFiles) | ForEach-Object { Join-Path $_ $app } | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if (-not $exe) { throw "Could not locate $OpenBrowser" }
    Start-Process -FilePath $exe -ArgumentList $url
}
Write-Output $url
