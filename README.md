# AquaMark3 RTX

AquaMark3 (2003) path-traced with NVIDIA RTX Remix: ray-traced lighting and shadows, neural radiance cache,
upscaled PBR textures, NVIDIA Flow smoke, underwater mist and marine snow, lasers and explosions that light
their surroundings. Built in the spirit of Quake II RTX: the runtime source and all our mod files are here,
you bring your own copy of AquaMark3.

**Teaser:** https://www.youtube.com/watch?v=WTpYuYk-Yuw · **Project page and blog:** https://am3rtx.skatterbencher.com

## What you need

- Windows 10/11 64-bit and an NVIDIA GeForce RTX graphics card with driver 610.47 or newer. Developed on an
  RTX 4090 (driver 621.40): path-traced at 1080p without upscaling it runs at about 25-35 fps.
- **Your own AquaMark3 install** (the 2003 benchmark by Massive Development).
- About 5 GB of free disk space.

## Install

Download one of the two setups from the [Releases](https://github.com/SkatterBencher/aquamark3-rtx/releases) page:

| Setup | Download |
|---|---|
| **Online** | `AquaMark3-RTX-<version>-setup-online.exe` (4 MB); setup downloads the runtime and the textures (about 1.1 GB) |
| **Offline** | `AquaMark3-RTX-<version>-setup-offline.exe` **and** `AquaMark3-RTX-<version>-setup-offline-1.bin` (1.2 GB), in the same folder |

Setup asks for your AquaMark3 folder and leaves it untouched. It makes a new folder (default `%USERPROFILE%\AquaMark3-RTX`):

1. copies your game files there;
2. if your `aquamark.exe` and `direcpll.dll` are the original 2003 files, replaces them in the copy with the
   community Vista/x64 fix (2008): the original `aquamark.exe` doesn't start on current Windows;
3. changes one setting in the copy of `pak\data1.pak` (terrain `MinimumResolution` 30 -> 60, a finer distant
   ground mesh) and builds the terrain height file from it;
4. adds the RTX Remix runtime, our material mod (`rtx-remix\mods\am3_upscaled`), the settings and the launcher.

Silent install: `setup.exe /VERYSILENT /GAMEDIR="<AquaMark3 folder>" [/LICENCE="<License.txt>"] [/DIR="<install folder>"]`.

## Run

Start **AquaMark3 RTX** from the Start menu or desktop shortcut. The launcher:

- checks for an NVIDIA card and driver;
- shows whether your AquaMark3 registration is present and lets you add it (your `License.txt`, or name and key
  entered in the game);
- starts either the **AquaMark3 menu** or a **benchmark run** at the resolution you choose (registered copies only);
- spreads the game and the Remix bridge over all CPU cores (started directly, both can end up on one core and the
  game stalls).

Alt+X opens the RTX Remix menu (upscaler, quality, debug views). RTX Remix's first-start guide is skipped and its
crash and usage reporting to NVIDIA stays off; you can turn it on in the Remix menu, permissions tab.

**Unregistered AquaMark3** runs from its menu at 1024x768 only. The automated benchmark and the other resolutions
need your own AquaMark3 registration (`Documents\AquaMark3\License.txt`).

## Known issues

- **Rare GPU crash** ("RTX Remix runtime encountered a GPU crash", `VK_ERROR_DEVICE_LOST`): roughly one run in six
  on our test PC, at a random point. Start the run again.
- **Scores are not comparable** with stock AquaMark3: the renderer and the terrain setting are different.

## What's in here

| Folder | What |
|---|---|
| `external/dxvk-remix` | our RTX Remix runtime: NVIDIA's dxvk-remix plus our changes as topic commits (submodule) |
| `mod/am3_upscaled` | the material mod: 4x upscaled textures (4x-UltraSharp), PBR normal and roughness maps (PBRify), emissive masks, leaf translucency |
| `config` | `rtx.conf` (all our settings, grouped and explained; made from the dev config by `tools/release/make_release_conf.py`), `user.conf`, `BenchConfig.txt` |
| `installer` | the Inno Setup script, the setup steps (terrain setting, height file) and `build.ps1`, which builds both setups and the release archives |
| `launcher` | the AquaMark3 RTX launcher (C#, built with the .NET Framework compiler that comes with Windows) |
| `scripts` | `build.ps1`: builds the runtime from source |
| `tools` | the archive reader (`pak`), the texture pipeline that made the mod (`texture-upscale`), capturing and frame-by-frame comparison of runs (`capture`, `compare`, see `tools/README.md`) |
| `AGENTS.md` | a guide for AI assistants: start your own RTX Remix project from what we learned |

The changes to the runtime, one commit each in `external/dxvk-remix`: camera from the vertex shader
constants, shader-path texture and vertex handling, static terrain, materials and particles, game / effect /
fire lights and caustics, underwater atmosphere, NVIDIA Flow smoke, bubbles, beam lights, a fix for a
GPU crash after scene clears (also fixed upstream in dxvk-remix `ed6755759d`), and a fix for a bridge crash when the
mouse moves while the game re-creates its device.

## Building

```powershell
git clone --recurse-submodules https://github.com/SkatterBencher/aquamark3-rtx.git
cd aquamark3-rtx
powershell -ExecutionPolicy Bypass -File scripts\build.ps1 -BaseRuntime <unpacked RTX Remix runtime release>
```

Requirements as for [dxvk-remix](https://github.com/NVIDIAGameWorks/dxvk-remix) (Visual Studio 2022,
Windows SDK, Vulkan SDK, Python 3, Meson, Ninja). This builds the renderer (`.trex\d3d9.dll`) and the bridge
(`.trex\NvRemixBridge.exe`, `d3d9_remix.dll`, `NvRemixLauncher32.exe`) on top of `-BaseRuntime`, which supplies the
NVIDIA components (DLSS, NRC, Flow, ...), dxwrapper and their licence files; the result is in `build\runtime`.
**Note:** our releases were built from the same sources on our development PC; `scripts\build.ps1` itself has not
yet been tested on a clean clone.

The setups: zip `build\runtime`, then
`powershell -ExecutionPolicy Bypass -File installer\build.ps1 -RuntimeZip <zip> -FixedExe <Vista/x64-fixed aquamark.exe>`
(needs Inno Setup 6.7+ and 7-Zip; see the script header).

## Credits and licences

- [NVIDIA RTX Remix / dxvk-remix](https://github.com/NVIDIAGameWorks/dxvk-remix) (MIT) and the components that come
  with its runtime, each under its own licence: NVIDIA DLSS, NRD, NRC, Flow, Aftermath, RTX IO, Reflex, CUDA runtime,
  Intel XeSS, OpenUSD, oneTBB, Crashpad and [dxwrapper](https://github.com/elishacloud/dxwrapper) (zlib). The setups
  include NVIDIA's licence and third-party notice files and our `LICENSES.txt` (installer/docs).
- Textures upscaled with **4x-UltraSharp** by Kim2091 (CC BY-NC-SA 4.0): the textures in `mod/` are for
  **non-commercial use only** and shared under the same licence.
- PBR maps made with [PBRify](https://github.com/Kim2091/PBRify_Remix) (CC0).
- AquaMark3 belongs to its rights holders. This repository contains no AquaMark3 files; the setups contain only the
  2008 community Vista/x64 fix (`aquamark.exe`, `direcpll.dll`), used when your install still has the original 2003 files.
- Our own code, scripts and configs: MIT (see `LICENSE`).

Not affiliated with or endorsed by Massive Development or NVIDIA.
