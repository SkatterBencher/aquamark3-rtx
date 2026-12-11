<#
.SYNOPSIS
  Build our RTX Remix runtime (external/dxvk-remix, release x64) and stage d3d9.dll in build\runtime\.trex.
.NOTES
  Needs the dxvk-remix build requirements (Visual Studio 2022, Windows SDK, Vulkan SDK, Python 3, Meson, Ninja).
  The other runtime files (bridge, DLSS, NRC, Flow and other NVIDIA DLLs) come from an RTX Remix runtime release:
  give its unpacked folder as -RemixRuntime to assemble a complete runtime in build\runtime.
#>
param(
  [string]$RemixRuntime,
  [switch]$Clean
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$src = Join-Path $repo 'external\dxvk-remix'
if (-not (Test-Path (Join-Path $src 'build_common.ps1'))) {
  git -C $repo submodule update --init --recursive
}
Push-Location $src
try {
  if ($Clean -and (Test-Path '_CompRelease_x64')) { Remove-Item -Recurse -Force '_CompRelease_x64' }
  . .\build_common.ps1
  if (Test-Path '_CompRelease_x64') {
    SetupBuild -BuildArch x64
    Push-Location '_CompRelease_x64'
    & meson compile
    if ($LASTEXITCODE -eq 0) { & meson compile }   # second pass picks up freshly compiled shaders
    $rc = $LASTEXITCODE
    Pop-Location
    if ($rc -ne 0) { throw "build failed ($rc)" }
  } else {
    PerformBuild -BuildFlavour release -BuildSubDir _CompRelease_x64 -Backend ninja -EnableTracy false -BuildArch x64
  }
} finally { Pop-Location }

$out = Join-Path $repo 'build\runtime'
if ($RemixRuntime) { Copy-Item -Path (Join-Path $RemixRuntime '*') -Destination $out -Recurse -Force }
New-Item -ItemType Directory -Force (Join-Path $out '.trex') | Out-Null
Copy-Item (Join-Path $src '_CompRelease_x64\src\d3d9\d3d9.dll') (Join-Path $out '.trex\d3d9.dll') -Force
Write-Host "Runtime d3d9.dll staged in $out\.trex"
