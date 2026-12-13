# Guide for AI assistants

You are helping someone bring an old DirectX 8/9 game or benchmark to NVIDIA RTX Remix, and they pointed you at this
repository. It holds AquaMark3 RTX: a 2003 benchmark that draws everything through shaders, made to path-trace with a
modified RTX Remix. This file is what we learned doing that with an AI assistant (Claude), written so you can start from
it instead of from zero. The story for humans is the blog series "How to RTX Remix AquaMark3 from scratch with AI" on
https://am3rtx.skatterbencher.com.

Most of what is here is general; AquaMark3-specific parts are marked **[AM3]**.

## Roles

- **The human** watches every test run in motion, says what looks wrong, and decides what to keep, drop or do next. They
  also know things about the game you can't measure (we didn't learn the whole benchmark is underwater until session 7).
  Ask them.
- **You** measure, read logs, recordings, shaders and source code, propose and build changes, and keep the log.
- Never call visual work done on statistics alone. Brightness and colour can match the original while the picture is
  plainly wrong (flat textures, square explosions). Done means the human has seen it move.
- The goal is usually "better than the original", not "identical". Use the original to find what is missing, misplaced
  or wrong; keep what ray tracing does better unless the human says otherwise.

## Order of work

Each step rests on the one before; tuning a later step early gets thrown away.

1. **Get it running.** Recent graphics driver first (an old one gave us a black screen with everything else "working").
   Game in its own folder, not under Program Files. Read every log: Remix's (`rtx-remix/logs/remix-dxvk.log`,
   `bridge32.log`, `bridge64.log`) and the game's own (old games often write one in My Documents). Read the game's
   manual for requirements (**[AM3]** `-bench` needs a registered copy; without `License.txt` it silently opens the menu).
2. **Make it measurable.** A capture card into a second machine so you can see the screen; full 60 fps recordings of the
   original renderer (capped at 60 fps so every game frame is recorded) before changing anything; a frame counter or
   another way to match frames between runs. See `tools/README.md`.
3. **Read the game.** Unpack its archives (**[AM3]** `tools/pak`), dump its shaders (`DXVK_SHADER_DUMP_PATH`), look for
   anything its developers published. Fog tables, light maps, height maps and the meaning of each texture stage are
   often sitting in the files.
4. **Camera.** If the Remix log says `Trying to raytrace but not detecting a valid camera`, the game computes its camera
   in vertex shaders. Fix this before anything else. See "Camera" below.
5. **Geometry, textures, HUD.** One problem at a time, each checked against the original at the same frame.
6. **Light**, then **atmosphere**, then **effects**.

## How to run a test

- Number every run. Before it: what changed and why, and backups of every file you change (`*.pre-runN`). After it:
  what happened, pictures, the human's verdict in their words.
- One change per run while hunting a bug. If a change doesn't do what you expected, say so plainly and revert it before
  trying the next idea.
- Ask yourself for the cheapest test that settles a question. Two sessions of static reverse-engineering of the game's
  executable found nothing; reading the engine's published description and logging at runtime found the camera.
- Keep a status document that a new session can pick up from. You won't remember the last session; the document will.
- The human starts the game; an interactive 3D session can't be started over SSH. Prepare everything, then tell them
  when to launch, and read the logs and recordings afterwards.

## Traps we hit (check these early)

- **`user.conf` overrides `rtx.conf`.** Remix's Alt+X menu saves to `user.conf`, which loads after `rtx.conf`. A
  forgotten setting there (DLSS frame generation) cost us many runs. Check the option echo in `remix-dxvk.log` to see
  what was actually applied.
- **Config syntax.** Vector options are `a, b, c` without brackets; `(1, 1, 1)` silently parses as zero.
- **CPU affinity.** The game and `NvRemixBridge.exe` can both start pinned to one core and starve each other.
  The launcher (`launcher/AquaMark3RTX.cs`) widens the affinity as soon as each process appears.
- **Early DLL unload.** Some games load `d3d9.dll`, unload it and load it again; Remix is gone by then. A wrapper
  (dxwrapper) in front of Remix survives it.
- **Debug vs release builds** of the bridge behave differently and log differently; `build_bridge_all.bat` leaves only the
  last-built configuration in `_output`.
- **Auto exposure** maps the median to mid-grey: a dark underwater scene came out bright until we used a fixed exposure.
- **Light units.** Work out what your sun, fill light and exposure settings mean in radiance before tuning them. Our
  estimates were off by a factor of 40 to 170 for weeks (the sun's angle setting is the full disc, and its radiance is
  per solid angle).
- **Remix's debug views** (Alt+X) show albedo, normals, direct and indirect light separately. Check which ingredient is
  wrong before changing light.

## Camera

Remix reads the camera from fixed-function `SetTransform`. Shader-based games pass one fused world-view-projection matrix
per object instead, so Remix sees no camera. Our solution (topic commit "Camera from vertex shader constants" in
`external/dxvk-remix`, options `rtx.vertexShaderCamera*`, `rtx.cameraFromWorldShaderNames`):

- Find the shaders whose position output is `m4x4 oPos, v0, cN` (or `dp4 oPos.x ...`) in the shader dump; `cN` is the
  matrix. List them explicitly: other shaders reuse the same registers for other data, and treating that as a camera
  corrupts their draws.
- Find a draw whose geometry is already in world space (**[AM3]** the terrain shader). Its matrix is projection times
  view only. The view rows have unit length, so the row lengths are the projection scales; divide them out to get the
  rotation, and the position is -R^T t. Check the result against any camera position constant the game passes (**[AM3]**
  `c2` of the terrain shader, matched to float precision).
- Getting the scales from the matrix, instead of assuming a field of view, keeps the camera right when the game zooms.

Others have solved the same gap differently, for example a proxy DLL for Devil May Cry 4
(https://github.com/mencelot/dmc4-camera-proxy) and engine hooks for Prototype (https://github.com/bolven08/Prototype1-rtx).

## What Remix tends to get wrong in shader games

Each of these is a separate option in `config/rtx.conf`, grouped and explained there, and a topic commit in
`external/dxvk-remix`:

- **The wrong texture as albedo**: games bind caustics, light maps or masks at stage 0. Skip them
  (`rtx.lightmapTextures`, `rtx.pixelShaderSkip*`) and use the texture coordinates of the real albedo stage.
- **HUD drawn as world geometry**: Remix only recognises fixed-function UI. Classify the HUD shaders as UI (`rtx.ui*`).
- **Per-particle colour treated as baked lighting** and normalised to white (`rtx.rawVertexColor*`).
- **Blend modes Remix doesn't know** (ZERO / INVSRCCOLOR drew opaque squares).
- **Objects moved only by shader constants** keep a stale acceleration structure for a frame: NVIDIA rtx-remix issue
  #1141, fixed in our build.
- **A terrain the game rebuilds as the camera moves** shifts its shading every few frames under real light. **[AM3]** We
  replaced it with one static full-detail mesh from the game's height map (`rtx.staticTerrain*`).
- **Lights the game never declares**: per-vertex lights computed in shaders, lamps that are glow sprites, explosions.
  They have to be recovered from shader constants and sprites (`rtx.gameLight*`, `rtx.effectLight*`, `rtx.fireLight*`,
  `rtx.beamLights.*`).

## Where things are

| | |
|---|---|
| `external/dxvk-remix` | the modified Remix, one commit per topic on top of NVIDIA's dxvk-remix |
| `config/rtx.conf` | every option we use, grouped by topic with explanations |
| `mod/am3_upscaled` | the material mod (upscaled textures, PBR maps, emissive masks) |
| `tools/pak` | **[AM3]** reader/writer for the game's MASSIVEFILE archives |
| `tools/texture-upscale` | the pipeline that made the mod (upscaling, PBR maps, categories) |
| `tools/capture`, `tools/compare` | capturing runs and comparing them frame by frame with the original |
| `scripts` | installer, launcher (with the CPU affinity fix), build script |

Development logging in the runtime is behind `rtx.am3DebugLog` (off by default).
