"""Make the release rtx.conf from the dev rtx.conf: every active setting, grouped by topic with a short
explanation; run notes, commented-out lines and development-only settings dropped.

make_release_conf.py DEV_RTX_CONF OUT_RTX_CONF
The height file path becomes @HEIGHT_FILE@ (filled in by the setup, installer/setup-steps.ps1)."""
import re
import sys

DROP = [r"^rtx\.capture", r"^rtx\.spriteLogInterval$", r"^rtx\.drawLogFrames$", r"^rtx\.flow\.testEmitter", r"^rtx\.flow\.logInterval$",
        r"^rtx\.am3DebugLog$", r"^dxvk\.enableAftermath", r"^rtx\.hideTest", r"^rtx\.terrainDumpPath$"]

# Release-only settings, appended at the end (not in the dev rtx.conf).
RELEASE = """# ====================================================================================================
# Release
# RTX Remix's first-start guide is skipped. Its crash and usage reporting to NVIDIA then stays off (no consent is stored);
# players can turn it on in the Remix menu (Alt+X), permissions tab. This setting also hides Remix's own error pop-ups,
# so the AquaMark3 RTX launcher checks the NVIDIA driver version itself.
# ====================================================================================================
rtx.automation.disableBlockingDialogBoxes = True"""

SECTIONS = [  # (title, explanation, key patterns) - first match wins
    ("Camera and geometry",
     "AquaMark3 transforms everything in its vertex shaders, so Remix gets no usable camera or world matrices. The camera is\n"
     "solved from the terrain shader's constants; vertex capture takes the real positions, texture coordinates and colours\n"
     "from the shaders; HUD draws are kept out of ray tracing; texture stages that hold baked lighting are skipped.",
     [r"vertexShaderCamera", r"cameraFromWorld", r"^rtx\.ui", r"shaderTexcoordIndex", r"vertexCapturedTexcoord", r"rawVertexColor",
      r"pixelShaderSkip", r"fadeAlphaShaderNames", r"ignoreTextures", r"skyBoxTextures", r"lightmapTextures", r"particleTextures",
      r"smoothNormalsTextures", r"skipNoEffectDraws", r"skipInvisibleSprites", r"nearCullDistance", r"enableAlwaysCalculateAABB",
      r"enableVsync", r"upscalingMipBias"]),
    ("Terrain",
     "One fixed full-detail ground mesh from the height map (the game rebuilds a coarse one as the camera moves), the game's\n"
     "colour map and baked light as a tint, the ground layers as one per-pixel map, and height-map relief.",
     [r"[Tt]errain", r"displacement"]),
    ("Sun and ambient light",
     "The sun is Remix's distant light in real units (radiance x solid angle; see docs), plus an unshadowed blue-green fill\n"
     "from above that stands in for the light scattered by the water. Caustics on the sun are available but off.",
     [r"fallbackLight", r"ambient(Intensity|Color)", r"caustics"]),
    ("Light from effects",
     "Glow sprites, the game's own per-vertex lights, explosions and laser bolts become real ray-traced lights: grouped,\n"
     "smoothed over time and following the vehicles, explosions in fire colours, lasers in their own colours.",
     [r"lightConverter", r"effectLight", r"spritePull", r"gameLight", r"fireLight", r"lightSoftDistance", r"beamLights"]),
    ("Materials and particles",
     "Self-coloured smoke, fire that turns white where it adds up, faint additive glows kept, smoke puffs as balls, a soft\n"
     "overhead sheen on metal instead of the game's environment maps, and matte soil and rock.",
     [r"particle(Ambient|LightScale)", r"sheenIntensity", r"matteRoughness", r"fire(IntensityScale|Whiteness|Textures)", r"emissiveBlend",
      r"faintGlow", r"smokeVolume"]),
    ("Underwater atmosphere",
     "Remix volumetrics with a constant olive in-scattering, the game's height and distance mist, pale haze over the seabed,\n"
     "sun beams in the water, uneven haze (noise) and marine snow (dust particles).",
     [r"^rtx\.volumetrics", r"^rtx\.dust"]),
    ("NVIDIA Flow smoke",
     "The game's smoke and fire particles drive an NVIDIA Flow 2 simulation; the game's own smoke is hidden except in the\n"
     "three scenes with thick grey clouds (showGameSmokeFrames, in log frames = game frame + 1014).",
     [r"^rtx\.flow"]),
    ("Bubbles",
     "The game's bubble particles drawn as small ray-traced sphere clusters.",
     [r"^rtx\.bubbles"]),
    ("Tone mapping and post effects",
     "Global tone mapper, exposure, bloom and colour grading. Motion blur off: it smeared the ground on fast low passes.",
     [r"tonemap", r"bloom", r"postfx"]),
]


def main(src, dst):
    settings = []
    for line in open(src, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = [x.strip() for x in line.split("=", 1)]
        if any(re.search(p, key) for p in DROP):
            continue
        if key == "rtx.staticTerrainHeightFile":
            val = "@HEIGHT_FILE@"
        settings.append((key, val))
    groups = {t: [] for t, _, _ in SECTIONS}
    other = []
    for key, val in settings:
        sec = next((t for t, _, pats in SECTIONS if any(re.search(p, key) for p in pats)), None)
        (groups[sec] if sec else other).append((key, val))
    out = ["# AquaMark3 RTX - RTX Remix settings (rtx.conf). user.conf (written by the Remix menu, Alt+X) overrides these.", ""]
    for title, text, _ in SECTIONS + ([("Other", "", [])] if other else []):
        items = groups.get(title, other if title == "Other" else [])
        if not items:
            continue
        out.append("# " + "=" * 100)
        out.append("# " + title)
        out += ["# " + l for l in text.splitlines() if text]
        out.append("# " + "=" * 100)
        out += ["%s = %s" % kv for kv in items]
        out.append("")
    out += RELEASE.splitlines() + [""]
    open(dst, "w", encoding="utf-8", newline="\r\n").write("\n".join(out))
    print("%d settings, %d dropped lines" % (len(settings), 0), "other:", [k for k, _ in other])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
