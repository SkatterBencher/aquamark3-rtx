<#
.SYNOPSIS
  Build our RTX Remix runtime from external/dxvk-remix: the renderer (x64) and the bridge (x64 server, x86 game-side
  client), and stage them in build\runtime.
.NOTES
  Needs the dxvk-remix build requirements (Visual Studio 2022 with the x64 and x86 tools, Windows SDK, Vulkan SDK,
  Python 3, Meson, Ninja). The NVIDIA components (DLSS, NRC, Flow, ...) and dxwrapper come from an RTX Remix runtime
  release or from our release package: give its unpacked folder as -BaseRuntime to get a complete runtime.
  Output (on top of -BaseRuntime):
    build\runtime\.trex\d3d9.dll           renderer     (src\d3d9 of dxvk-remix)
    build\runtime\.trex\NvRemixBridge.exe  bridge server (bridge, x64)
    build\runtime\d3d9_remix.dll           bridge client (bridge, x86; loaded by dxwrapper's d3d9.dll)
    build\runtime\NvRemixLauncher32.exe
#>
param(
  [string]$BaseRuntime,
  [switch]$Clean,
  [switch]$SkipBridge
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$src = Join-Path $repo 'external\dxvk-remix'
if (-not (Test-Path (Join-Path $src 'build_common.ps1'))) {
  git -C $repo submodule update --init --recursive
}

# Renderer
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
    if ($rc -ne 0) { throw "renderer build failed ($rc)" }
  } else {
    PerformBuild -BuildFlavour release -BuildSubDir _CompRelease_x64 -Backend ninja -EnableTracy false -BuildArch x64
  }
} finally { Pop-Location }

# Bridge (NVIDIA's bridge build script; it writes to bridge\_output)
if (-not $SkipBridge) {
  Push-Location (Join-Path $src 'bridge')
  try {
    . .\build_bridge.ps1
    Build -Platform x64 -BuildFlavour release -BuildSubDir _compRelease_x64
    if ($LASTEXITCODE -ne 0 -and $null -ne $LASTEXITCODE) { throw "bridge x64 build failed ($LASTEXITCODE)" }
    Build -Platform x86 -BuildFlavour release -BuildSubDir _compRelease_x86
    if ($LASTEXITCODE -ne 0 -and $null -ne $LASTEXITCODE) { throw "bridge x86 build failed ($LASTEXITCODE)" }
  } finally { Pop-Location }
}

# Stage
$out = Join-Path $repo 'build\runtime'
New-Item -ItemType Directory -Force (Join-Path $out '.trex') | Out-Null
if ($BaseRuntime) { Copy-Item -Path (Join-Path $BaseRuntime '*') -Destination $out -Recurse -Force }
Copy-Item (Join-Path $src '_CompRelease_x64\src\d3d9\d3d9.dll') (Join-Path $out '.trex\d3d9.dll') -Force
if (-not $SkipBridge) {
  $bo = Join-Path $src 'bridge\_output'
  Copy-Item (Join-Path $bo '.trex\NvRemixBridge.exe') (Join-Path $out '.trex\NvRemixBridge.exe') -Force
  Copy-Item (Join-Path $bo 'd3d9.dll') (Join-Path $out 'd3d9_remix.dll') -Force
  Copy-Item (Join-Path $bo 'NvRemixLauncher32.exe') (Join-Path $out 'NvRemixLauncher32.exe') -Force
}
Write-Host "Runtime staged in $out"
