# AquaMark3 RTX

AquaMark3 (2003) path-traced with NVIDIA RTX Remix: ray-traced lighting and shadows, neural radiance cache,
upscaled PBR textures, NVIDIA Flow smoke, underwater mist and marine snow, lasers and explosions that light
their surroundings. Built in the spirit of Quake II RTX: the runtime source and all our mod files are here,
you bring your own copy of AquaMark3.

> Status: **work in progress** (private, pre-v1). Teaser video: coming.

## What you need

- Windows 10/11 64-bit, an NVIDIA RTX GPU (developed on an RTX 4090, driver 621.40). Path tracing at 1080p
  without upscaling runs at about 25-35 fps on an RTX 4090.
- **Your own AquaMark3 install** (the 2003 benchmark by Massive Development) and the
  **AquaMark3 Vista/x64 patch** (2008, patched `aquamark.exe` + `direcpll.dll`); without it the game
  doesn't run on 64-bit Windows.
- The runtime package from this repo's Releases page (`aquamark3-rtx-runtime-*.zip`), or build it yourself
  (see [Building](#building-the-runtime)).
- About 5 GB of disk space: this repo holds the textures directly (about 2 GB), the install another 2 GB plus the game.

## Install

```powershell
git clone --recurse-submodules git@github.com:SkatterBencher/aquamark3-rtx.git
cd aquamark3-rtx
powershell -ExecutionPolicy Bypass -File scripts\install.ps1 `
    -GameDir "C:\Program Files (x86)\AquaMark3" `
    -RuntimeZip "$HOME\Downloads\aquamark3-rtx-runtime.zip"
```

The installer leaves your AquaMark3 folder untouched. It makes a new folder (default `%USERPROFILE%\AquaMark3-RTX`):

1. copies your game files there and checks that the Vista/x64 patch is applied;
2. changes one setting in your copy of `pak\data1.pak` (terrain `MinimumResolution` 30 -> 60, a finer
   distant ground mesh; the benchmark score is then not comparable with stock any more);
3. builds the terrain height file from your `data1.pak`;
4. adds the RTX Remix runtime, our material mod (`rtx-remix\mods\am3_upscaled`) and the configs.

## Run

Double-click `Start-AquaMark3-RTX.cmd` in the install folder (keeps the window open while the game runs; it
spreads the game and the Remix bridge over all CPU cores - started directly, both end up pinned to one
core and the game stalls). Then start the benchmark from the menu.

- **First start:** RTX Remix shows its first-use guide (including whether it may send crash and usage reports).
  Click through it once; until then it holds the mouse and keyboard, so the AquaMark3 menu behind it doesn't react.
- **Unregistered AquaMark3:** the menu only offers 1024x768.
- **Registered (commercial) AquaMark3:** `Start-AquaMark3-RTX.cmd -Bench` runs the automated benchmark with
  `BenchConfig.txt` (1920x1080 by default), and the menu offers all resolutions.
  The registration lives in `Documents\AquaMark3\License.txt`; without it the game ignores `-Bench` and opens the menu.

Alt+X opens the RTX Remix menu (upscaler, quality, debug views).

## What's in here

| Folder | What |
|---|---|
| `external/dxvk-remix` | our RTX Remix runtime: NVIDIA's dxvk-remix plus our changes as topic commits (submodule) |
| `mod/am3_upscaled` | the material mod: 4x upscaled textures (4x-UltraSharp), PBR normal and roughness maps (PBRify), emissive masks, leaf translucency |
| `config` | `rtx.conf` (all our settings, grouped and explained; made from the dev config by `tools/release/make_release_conf.py`), `user.conf`, `BenchConfig.txt` |
| `scripts` | `install.ps1`, the launcher, `build.ps1` |
| `tools` | the archive reader (`pak`), the texture pipeline that made the mod (`texture-upscale`), capturing and frame-by-frame comparison of runs (`capture`, `compare`, see `tools/README.md`) |
| `AGENTS.md` | a guide for AI assistants: start your own RTX Remix project from what we learned |

The changes to the runtime, one commit each in `external/dxvk-remix`: camera from the vertex shader
constants, shader-path texture and vertex handling, static terrain, materials and particles, game / effect /
fire lights and caustics, underwater atmosphere, NVIDIA Flow smoke, bubbles, beam lights, and a fix for a
GPU crash after scene clears (also fixed upstream in dxvk-remix `ed6755759d`).

## Building the runtime

Requirements as for [dxvk-remix](https://github.com/NVIDIAGameWorks/dxvk-remix) (Visual Studio 2022,
Windows SDK, Vulkan SDK, Python 3, Meson, Ninja). Then:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build.ps1
```

This builds `external/dxvk-remix`: the renderer (`.trex\d3d9.dll`) and the bridge (`.trex\NvRemixBridge.exe`,
`d3d9_remix.dll`, `NvRemixLauncher32.exe`), staged in `build\runtime`. The NVIDIA components (DLSS, NRC, Flow, ...)
and dxwrapper come from our release package or an RTX Remix runtime release: `scripts\build.ps1 -BaseRuntime <folder>`.

## Credits and licences

- [NVIDIA RTX Remix / dxvk-remix](https://github.com/NVIDIAGameWorks/dxvk-remix) (MIT) and its bundled
  NVIDIA components (each under its own licence).
- Textures upscaled with **4x-UltraSharp** by Kim2091 (CC BY-NC-SA 4.0): the textures in `mod/` are for
  **non-commercial use only** and shared under the same licence.
- PBR maps made with [PBRify](https://github.com/Kim2091/PBRify_Remix) (CC0).
- AquaMark3 belongs to its rights holders. **No game files are included**: you need your own copy.
- Our own code, scripts and configs: MIT (see `LICENSE`).
