<#
.SYNOPSIS
  Build the AquaMark3 RTX installers: offline (setup + data files) and online (small setup + release archives).
.DESCRIPTION
  Stages the payload in <Work>\payload, then builds into <Work>\out:
    AquaMark3-RTX-<ver>-setup-offline.exe (+ -1.bin, -2.bin ...)   everything inside
    AquaMark3-RTX-<ver>-setup-online.exe                             downloads the three archives below
    aquamark3-rtx-runtime-<ver>.7z, aquamark3-rtx-mod-<ver>-1.7z, -2.7z   release assets for the online setup
  Needs Inno Setup 6.7+ and 7-Zip. Run from the repo: powershell -ExecutionPolicy Bypass -File installer\build.ps1 ...
.EXAMPLE
  installer\build.ps1 -Version 0.1 -RuntimeZip D:\am3-release\aquamark3-rtx-runtime.zip -FixedExe <Vista/x64-fixed aquamark.exe> -Work D:\am3-build
#>
param(
  [string]$Version = '0.1',
  [Parameter(Mandatory = $true)][string]$RuntimeZip,
  [Parameter(Mandatory = $true)][string]$FixedExe,
  [string]$FixedDll = (Join-Path (Split-Path $FixedExe) 'Direcpll.dll'),
  [string]$Work = (Join-Path $PSScriptRoot '..\build\installer'),
  [string]$BaseUrl,
  [switch]$SkipOffline,
  [switch]$SkipOnline
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
if (-not $BaseUrl) { $BaseUrl = "https://github.com/SkatterBencher/aquamark3-rtx/releases/download/v$Version/" }
$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
$7z = @("$env:ProgramFiles\7-Zip\7z.exe", "${env:ProgramFiles(x86)}\7-Zip\7z.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw 'Inno Setup 6 (ISCC.exe) not found' }
if (-not $7z) { throw '7-Zip (7z.exe) not found' }
$FixedSha = '84b1fa57341dd676bbca0c731aba2b2b4bb2a5792d6e03d8db5b9bd8105164c5'
if ((Get-FileHash $FixedExe -Algorithm SHA256).Hash.ToLower() -ne $FixedSha) { throw "$FixedExe is not the Vista/x64-fixed aquamark.exe" }
if ((Get-FileHash $FixedDll -Algorithm SHA256).Hash.ToLower() -ne '8bc95e00d2a3a62d1ac064c20166bed74f24df694b3d4af3f5f66ae26a3cd3ed') { throw "$FixedDll is not direcpll.dll 4.10.01.53" }

function Step($t) { Write-Host "== $t" -ForegroundColor Cyan }
$payload = Join-Path $Work 'payload'
$out = Join-Path $Work 'out'
New-Item -ItemType Directory -Force $payload, $out | Out-Null

Step 'payload: runtime'
$rt = Join-Path $payload 'runtime'
foreach ($d in $rt, (Join-Path $payload 'docs')) { if (Test-Path $d) { Remove-Item $d -Recurse -Force } }
Expand-Archive -Path $RuntimeZip -DestinationPath $rt
# Players don't need debug symbols, and analysis notes from debugging don't belong in a release.
Get-ChildItem $rt -Recurse -File -Include *.pdb, 'analyze_*.txt' | Remove-Item -Force
if (-not (Test-Path (Join-Path $rt '.trex\d3d9.dll'))) { throw 'runtime incomplete: .trex\d3d9.dll missing' }
# NVIDIA's licence files from the RTX Remix runtime release go to the docs folder: in the install folder, the runtime's
# License.txt would replace AquaMark3's own license.txt.
New-Item -ItemType Directory -Force (Join-Path $payload 'docs') | Out-Null
$nv = @{ 'License.txt' = 'RTX-Remix-License.txt'; 'ThirdPartyLicenses-dxvk.txt' = 'ThirdPartyLicenses-dxvk.txt';
         'ThirdPartyLicenses-bridge.txt' = 'ThirdPartyLicenses-bridge.txt'; 'ThirdPartyLicenses-dxwrapper.txt' = 'ThirdPartyLicenses-dxwrapper.txt' }
foreach ($k in $nv.Keys) {
  $f = Join-Path $rt $k
  if (-not (Test-Path $f)) { throw "runtime incomplete: $k missing (take it from the RTX Remix runtime release)" }
  Move-Item $f (Join-Path $payload "docs\$($nv[$k])") -Force
}

Step 'payload: mod, configs, fixed aquamark.exe, launcher, setup steps, docs'
robocopy (Join-Path $repo 'mod\am3_upscaled') (Join-Path $payload 'mod\am3_upscaled') /MIR /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { throw "robocopy failed ($LASTEXITCODE)" }
New-Item -ItemType Directory -Force (Join-Path $payload 'config'), (Join-Path $payload 'fix'), (Join-Path $payload 'launcher'), (Join-Path $payload 'installer'), (Join-Path $payload 'docs') | Out-Null
foreach ($f in 'rtx.conf', 'user.conf', 'BenchConfig.txt') { Copy-Item (Join-Path $repo "config\$f") (Join-Path $payload 'config') -Force }
Copy-Item $FixedExe (Join-Path $payload 'fix\aquamark.exe') -Force
Copy-Item $FixedDll (Join-Path $payload 'fix\direcpll.dll') -Force
& cmd.exe /c (Join-Path $repo 'launcher\build.cmd')
if ($LASTEXITCODE -ne 0) { throw 'launcher build failed' }
Copy-Item (Join-Path $repo 'launcher\AquaMark3 RTX.exe'), (Join-Path $repo 'launcher\aquamark3-rtx.ico') (Join-Path $payload 'launcher') -Force
Copy-Item (Join-Path $PSScriptRoot 'setup-steps.ps1') (Join-Path $payload 'installer') -Force
Copy-Item (Join-Path $PSScriptRoot 'docs\*') (Join-Path $payload 'docs') -Force
Copy-Item (Join-Path $repo 'LICENSE') (Join-Path $payload 'docs\LICENSE.txt') -Force

$iss = Join-Path $PSScriptRoot 'AquaMark3-RTX.iss'
if (-not $SkipOffline) {
  Step 'offline setup'
  & $iscc /Q "/DAppVer=$Version" "/DPayload=$payload" "/DOutDir=$out" $iss
  if ($LASTEXITCODE -ne 0) { throw 'ISCC (offline) failed' }
}

if (-not $SkipOnline) {
  Step 'online archives'
  $a = @{
    runtime = Join-Path $out "aquamark3-rtx-runtime-$Version.7z"
    mod1 = Join-Path $out "aquamark3-rtx-mod-$Version-1.7z"
    mod2 = Join-Path $out "aquamark3-rtx-mod-$Version-2.7z"
  }
  $a.Values | Where-Object { Test-Path $_ } | Remove-Item -Force
  Push-Location $rt
  & $7z a -t7z -mx=5 -ms=off -bso0 -bsp0 $a.runtime '*'
  if ($LASTEXITCODE -ne 0) { throw '7z runtime failed' }
  Pop-Location
  # Non-solid (-ms=off): Inno extracts solid 7z archives very slowly (12 min for the mod). GitHub release assets are limited to 2 GB each: split the textures by the first character of their hash.
  Push-Location (Join-Path $payload 'mod\am3_upscaled')
  $tex = Get-ChildItem textures -File
  $p1 = @('mod.usda') + ($tex | Where-Object { $_.Name[0] -match '[0-7]' } | ForEach-Object { "textures\$($_.Name)" })
  $p2 = $tex | Where-Object { $_.Name[0] -notmatch '[0-7]' } | ForEach-Object { "textures\$($_.Name)" }
  $l1 = Join-Path $Work 'mod1.txt'; $l2 = Join-Path $Work 'mod2.txt'
  [IO.File]::WriteAllLines($l1, [string[]]$p1); [IO.File]::WriteAllLines($l2, [string[]]$p2)
  & $7z a -t7z -mx=3 -ms=off -bso0 -bsp0 $a.mod1 "@$l1"
  if ($LASTEXITCODE -ne 0) { throw '7z mod part 1 failed' }
  & $7z a -t7z -mx=3 -ms=off -bso0 -bsp0 $a.mod2 "@$l2"
  if ($LASTEXITCODE -ne 0) { throw '7z mod part 2 failed' }
  Pop-Location
  foreach ($k in $a.Keys) { if ((Get-Item $a[$k]).Length -ge 2GB) { throw "$($a[$k]) is 2 GB or more: GitHub won't take it" } }

  Step 'online setup'
  $d = @("/DAppVer=$Version", "/DPayload=$payload", "/DOutDir=$out", '/DOnline', "/DBaseUrl=$BaseUrl")
  foreach ($k in @(@('Runtime', 'runtime'), @('Mod1', 'mod1'), @('Mod2', 'mod2'))) {
    $f = $a[$k[1]]
    $d += "/D$($k[0])Size=$((Get-Item $f).Length)"
    $d += "/D$($k[0])Hash=$((Get-FileHash $f -Algorithm SHA256).Hash.ToLower())"
  }
  & $iscc /Q @d $iss
  if ($LASTEXITCODE -ne 0) { throw 'ISCC (online) failed' }
}

Step 'done'
Get-ChildItem $out | Select-Object Name, @{ n = 'MB'; e = { [math]::Round($_.Length / 1MB, 1) } } | Format-Table -AutoSize
