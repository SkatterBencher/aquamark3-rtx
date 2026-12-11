"""AquaMark3 texture upscaling pilot: captured albedo DDS -> 4x Real-ESRGAN -> BC7 DDS + generated
tangent-space (DirectX) normal map -> Remix mod (mod.usda overriding /RootNode/Looks/mat_<HASH>).

usage: tex_pipeline.py preview HASH...      decode + contact sheet only
       tex_pipeline.py build HASH...        full pipeline, (re)writes the mod
       tex_pipeline.py emissives HASH...    emissive masks for glowing textures listed in emissive.json
       tex_pipeline.py pbr HASH...          PBRify normal + roughness maps (AM3_PBR=0 + mod: revert)
       tex_pipeline.py rough HASH...        re-encode roughness from saved raw output with AM3_ROUGH_MIN (0.4)
       tex_pipeline.py fx HASH...           effect sprites (rtx.particleTextures): upscaled albedo+alpha only
       tex_pipeline.py terrain              real ground detail texture + terrain-wide colour/light map (needs AM3_TERRAIN_SRC)
       tex_pipeline.py masks HASH...        metal + smoothness maps from the game's environment-map masks (albedo alpha)
       tex_pipeline.py fxtone [HASH...]     weaker / softer versions of the effect sprites listed in FX_TONE
       tex_pipeline.py terrainlift          brighten the dark areas of the ground map (AM3_UP=up_us for the live textures)
       tex_pipeline.py plants [HASH...]     plant colours with the tint of the game's shader (PLANT_TINT)
options via env: AM3_NORMAL_STRENGTH (default 3.0), AM3_ROUGHNESS (default 0.75)"""
import os, subprocess, sys, glob
import numpy as np
from PIL import Image

ROOT = os.environ.get("AM3_TEX_ROOT", os.path.dirname(os.path.abspath(__file__)))  # models, work files, *.json
CAP_TEX = os.environ.get("AM3_CAPTURE_TEXTURES", os.path.join("rtx-remix", "captures", "textures"))  # Remix capture textures of your game
MOD_DIR = os.path.join("rtx-remix", "mods", "am3_upscaled")
TEXCONV = os.path.join(ROOT, "bin", "texconv.exe")
MODEL = os.environ.get("AM3_MODEL", os.path.join(ROOT, "models", "RealESRGAN_x4plus.pth"))
WORK = os.path.join(ROOT, "work")
# Alternate build (e.g. 4x-UltraSharp) next to the live mod: AM3_MOD_DIR=<staging mod folder>, AM3_UP=<work subdir>
MOD_DIR = os.environ.get("AM3_MOD_DIR", MOD_DIR)
UP = os.environ.get("AM3_UP", "up")
TILE = int(os.environ.get("AM3_TILE", "512"))
STRENGTH = float(os.environ.get("AM3_NORMAL_STRENGTH", "3.0"))
ROUGHNESS = float(os.environ.get("AM3_ROUGHNESS", "0.75"))
# Emissive intensity for "additive" category materials (light-shaft sprite 9E9A9496, session 12 run 84)
ADDITIVE_INTENSITY = float(os.environ.get("AM3_ADDITIVE_INTENSITY", "2.0"))

def run(args):
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(" ".join(args) + "\n" + r.stdout[-2000:] + r.stderr[-2000:])

def decode(h):
    out = os.path.join(WORK, "src")
    os.makedirs(out, exist_ok=True)
    png = os.path.join(out, h + ".png")
    if not os.path.exists(png):
        run([TEXCONV, "-nologo", "-y", "-m", "1", "-ft", "png", "-f", "R8G8B8A8_UNORM", "-o", out, os.path.join(CAP_TEX, h + ".dds")])
    return Image.open(png).convert("RGBA")

_model = None
def upscale_rgb(rgb, pad_mode="circular"):  # HxWx3 uint8 -> 4H x 4W x 3 uint8
    global _model
    import torch
    from spandrel import ModelLoader
    if _model is None:
        _model = ModelLoader().load_from_file(MODEL).cuda().eval()
    t = torch.from_numpy(rgb).float().div(255).permute(2, 0, 1).unsqueeze(0).cuda()
    # Pad by wrapping (game textures tile) so the borders upscale seamlessly, then crop.
    # Sprites (fx) don't tile: mirror instead so opposite edges don't bleed into each other.
    p = min(16, rgb.shape[0] - 1, rgb.shape[1] - 1)
    t = torch.nn.functional.pad(t, (p, p, p, p), mode=pad_mode)
    # Tiled (TILE px input, p px overlap) so 1024 px sources fit a small GPU; <= TILE is one pass as before.
    H, W = rgb.shape[:2]
    out = None
    with torch.no_grad():
        for y in range(0, H, TILE):
            for x in range(0, W, TILE):
                h, w = min(TILE, H - y), min(TILE, W - x)
                o = _model(t[..., y:y + h + 2 * p, x:x + w + 2 * p])
                s = o.shape[-1] // (w + 2 * p)
                o = o[..., p * s:(p + h) * s, p * s:(p + w) * s]
                if out is None:
                    out = np.zeros((H * s, W * s, 3), np.uint8)
                out[y * s:(y + h) * s, x * s:(x + w) * s] = (o.clamp(0, 1)[0].permute(1, 2, 0).cpu().numpy() * 255 + 0.5).astype(np.uint8)
    return out

def blur(a, sigma):
    # separable gaussian with wrap-around (tiling textures)
    r = int(3 * sigma)
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2); k /= k.sum()
    out = a.copy()
    for axis in (0, 1):
        acc = np.zeros_like(out)
        for i, w in enumerate(k):
            acc += w * np.roll(out, i - r, axis=axis)
        out = acc
    return out

def normal_from_albedo(rgb):
    lum = (rgb[..., :3].astype(np.float32) / 255.0) @ np.array([0.299, 0.587, 0.114], np.float32)
    h = lum - blur(lum, 24.0)            # keep surface detail, drop large-scale shading
    h = blur(h, 1.0)                     # tame upscaler noise
    gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5
    gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 0.5
    k = STRENGTH * h.shape[1] / 512.0    # strength relative to a 512-px texture
    n = np.stack([-k * gx, -k * gy, np.ones_like(h)], -1)   # DirectX: +Y = down the image (+V)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return ((n * 0.5 + 0.5) * 255 + 0.5).astype(np.uint8)

def encode(png, fmt, out_dir, srgb):
    args = [TEXCONV, "-nologo", "-y", "-m", "0", "-f", fmt, "-o", out_dir]
    if srgb:
        args += ["-srgb"]
    run(args + [png])

def build(hashes):
    tex_out = os.path.join(MOD_DIR, "textures")
    up_dir = os.path.join(WORK, UP)
    os.makedirs(tex_out, exist_ok=True); os.makedirs(up_dir, exist_ok=True)
    done = []
    for h in hashes:
        src = np.asarray(decode(h))
        rgb = upscale_rgb(np.ascontiguousarray(src[..., :3]))
        alpha = src[..., 3]
        if alpha.min() < 250:  # real alpha: upscale it with the model too (keeps cutout edges sharp)
            a = upscale_rgb(np.ascontiguousarray(np.repeat(alpha[..., None], 3, -1)))[..., 0]
        else:
            a = np.full(rgb.shape[:2], 255, np.uint8)
        alb = os.path.join(up_dir, h + "_a.png")
        nrm = os.path.join(up_dir, h + "_n.png")
        Image.fromarray(np.dstack([rgb, a])).save(alb)
        Image.fromarray(normal_from_albedo(rgb)).save(nrm)
        encode(alb, "BC7_UNORM_SRGB", tex_out, True)
        encode(nrm, "BC7_UNORM", tex_out, False)
        done.append(h)
        print("built", h, src.shape[1], "->", rgb.shape[1], flush=True)
    write_mod(done)

def fx(hashes):
    # Effect sprites (rtx.particleTextures): albedo + alpha only, no normal/roughness. Mirror padding.
    tex_out = os.path.join(MOD_DIR, "textures")
    up_dir = os.path.join(WORK, UP)
    os.makedirs(tex_out, exist_ok=True); os.makedirs(up_dir, exist_ok=True)
    for h in hashes:
        src = np.asarray(decode(h))
        rgb = upscale_rgb(np.ascontiguousarray(src[..., :3]), "reflect")
        alpha = src[..., 3]
        if alpha.min() < 250:
            a = upscale_rgb(np.ascontiguousarray(np.repeat(alpha[..., None], 3, -1)), "reflect")[..., 0]
        else:
            a = np.full(rgb.shape[:2], 255, np.uint8)
        alb = os.path.join(up_dir, h + "_a.png")
        Image.fromarray(np.dstack([rgb, a])).save(alb)
        encode(alb, "BC7_UNORM_SRGB", tex_out, True)
        print("fx", h, src.shape[1], "->", rgb.shape[1], flush=True)
    write_mod(hashes)

# Per-category material settings (categories.json: hash -> category). "drop" = no override.
CATEGORY_PARAMS = {
    "ground":    dict(metallic=0.0, roughness=0.9,  height=True),
    "rock":      dict(metallic=0.0, roughness=0.85, height=False),
    "veg":       dict(metallic=0.0, roughness=0.5,  height=False),
    "metal":     dict(metallic=0.6, roughness=0.35, height=False),
    "painted":   dict(metallic=0.0, roughness=0.4,  height=False),  # run 74: was 0.2 (paint is dielectric; olive sheen on hulls)
    "structure": dict(metallic=0.1, roughness=0.6,  height=False),
}
DISPLACE_IN = float(os.environ.get("AM3_DISPLACE_IN", "0.02"))

def load_categories():
    import json
    p = os.path.join(ROOT, "categories.json")
    return json.load(open(p)) if os.path.exists(p) else {}

def height_from_albedo(rgb):
    lum = (rgb[..., :3].astype(np.float32) / 255.0) @ np.array([0.299, 0.587, 0.114], np.float32)
    h = blur(lum - blur(lum, 24.0), 1.0)
    lo, hi = np.percentile(h, 1), np.percentile(h, 99.5)
    return (np.clip((h - lo) / max(hi - lo, 1e-6), 0, 1) * 255 + 0.5).astype(np.uint8)  # white = surface

def heights(hashes):
    tex_out = os.path.join(MOD_DIR, "textures")
    for h in hashes:
        rgb = np.asarray(Image.open(os.path.join(WORK, UP, h + "_a.png")).convert("RGB"))
        png = os.path.join(WORK, UP, h + "_h.png")
        Image.fromarray(height_from_albedo(rgb)).save(png)
        encode(png, "BC4_UNORM", tex_out, False)
        print("height", h, flush=True)
    write_mod(hashes)

def emissive_mask(rgb, thresh):
    """Mask of bright/saturated pixels (lit windows, lamps): 0 = dark, 255 = full glow. Soft-edged."""
    f = rgb[..., :3].astype(np.float32) / 255.0
    mx, mn = f.max(-1), f.min(-1)
    sat = (mx - mn) / np.maximum(mx, 1e-4)
    score = mx * (0.35 + 0.65 * sat)      # bright AND colourful beats plain white/grey surface
    m = np.clip((score - thresh) / 0.15, 0, 1)
    return (blur(m, 1.0) * 255 + 0.5).astype(np.uint8)

def load_emissive():
    """emissive.json: hash -> {"intensity": float, "threshold": float (optional, default 0.6), "color": bool}
    Remix reads emissive_mask_texture as the emissive COLOUR. color true: glow in the albedo's own colour (BC7).
    color false (default): single-channel BC4, which glows pure red. Kept on the vehicles on purpose (user likes it)."""
    import json
    p = os.path.join(ROOT, "emissive.json")
    return json.load(open(p)) if os.path.exists(p) else {}

def load_sss():
    """sss.json (session 14, run 192): hash -> {"distance": float, "albedo": [r,g,b], "anisotropy": float}.
    Remix thin-opaque subsurface scattering: light passing through thin leaves. Enabled by
    subsurface_measurement_distance > 0; the transmitted colour comes from the leaf's own upscaled albedo
    (subsurface_transmittance_texture), so each plant glows in its own colours when lit from behind."""
    import json
    p = os.path.join(ROOT, "sss.json")
    return json.load(open(p)) if os.path.exists(p) else {}

def emissives(hashes):
    """Write BC4 emissive masks (from the upscaled albedo) for the listed hashes, then rewrite the mod."""
    tex_out = os.path.join(MOD_DIR, "textures")
    cfg = load_emissive()
    for h in hashes:
        rgb = np.asarray(Image.open(os.path.join(WORK, UP, h + "_a.png")).convert("RGB"))
        m = emissive_mask(rgb, cfg.get(h, {}).get("threshold", 0.6))
        png = os.path.join(WORK, UP, h + "_e.png")
        Image.fromarray(m).save(png)
        Image.fromarray(np.dstack([rgb[..., :3] * (m[..., None] / 255.0)]).astype(np.uint8)).save(
            os.path.join(WORK, UP, h + "_e_preview.png"))   # eyeball what will glow
        if cfg.get(h, {}).get("color"):
            Image.fromarray((rgb[..., :3] * (m[..., None] / 255.0)).astype(np.uint8)).save(png)
            encode(png, "BC7_UNORM_SRGB", tex_out, True)   # same format as the albedo
        else:
            encode(png, "BC4_UNORM", tex_out, False)
        print("emissive", h, "coverage %.1f%%" % (100.0 * (m > 127).mean()), flush=True)
    write_mod(hashes)

PBR_DIR = os.path.join(ROOT, "models", "pbrify")   # CC0 models from github.com/Kim2091/PBRify_Remix
USE_PBR = os.environ.get("AM3_PBR", "1") != "0"
ROUGH_MIN = float(os.environ.get("AM3_ROUGH_MIN", "0.4"))  # run 72: raw PBRify roughness made rock/hulls too glossy      # AM3_PBR=0 + `mod` = back to luminance normals/constant roughness
_pbr = {}
def pbr_model(name):
    if name not in _pbr:
        from spandrel import ModelLoader
        _pbr[name] = ModelLoader().load_from_file(os.path.join(PBR_DIR, "1x-PBRify_%s.pth" % name)).cuda().eval()
    return _pbr[name]

def run_1x(m, rgb, tile=512, pad=16):
    """1x model over a tiling texture: circular padding, tiled so 4096 px textures fit the GPU."""
    import torch
    x = torch.from_numpy(np.ascontiguousarray(rgb)).float().div(255).permute(2, 0, 1).unsqueeze(0).cuda()
    x = torch.nn.functional.pad(x, (pad,) * 4, mode="circular")
    H, W = rgb.shape[:2]
    out = np.zeros((H, W, 3), np.uint8)
    with torch.no_grad():
        for y in range(0, H, tile):
            for xx in range(0, W, tile):
                h, w = min(tile, H - y), min(tile, W - xx)
                o = m(x[..., y:y + h + 2 * pad, xx:xx + w + 2 * pad])[..., pad:pad + h, pad:pad + w]
                out[y:y + h, xx:xx + w] = (o.clamp(0, 1)[0].permute(1, 2, 0).cpu().numpy() * 255 + 0.5).astype(np.uint8)
    return out

def remap_rough(r):
    """Raw model roughness 0..1 -> ROUGH_MIN..1 (keeps per-pixel variation, removes mirror-smooth texels)."""
    return (ROUGH_MIN * 255 + (1 - ROUGH_MIN) * r.astype(np.float32) + 0.5).astype(np.uint8)

def rough(hashes):
    """Re-encode roughness maps from the saved raw model output with the current AM3_ROUGH_MIN (no model run)."""
    tex_out = os.path.join(MOD_DIR, "textures")
    for h in hashes:
        raw = os.path.join(WORK, UP, h + "_r_raw.png")
        if not os.path.exists(raw):                       # first batch saved the raw output as _r.png
            os.replace(os.path.join(WORK, UP, h + "_r.png"), raw)
        r = remap_rough(np.asarray(Image.open(raw)))
        png = os.path.join(WORK, UP, h + "_r.png")
        Image.fromarray(r).save(png)
        encode(png, "BC4_UNORM", tex_out, False)
    print("rough", len(hashes), "min", ROUGH_MIN, flush=True)
    write_mod(hashes)

def pbr(hashes):
    """PBRify normal (DirectX convention, verified against normal_from_albedo) + per-pixel roughness."""
    tex_out = os.path.join(MOD_DIR, "textures")
    for h in hashes:
        rgb = np.asarray(Image.open(os.path.join(WORK, UP, h + "_a.png")).convert("RGB"))
        n = run_1x(pbr_model("NormalV3"), rgb)
        r = run_1x(pbr_model("RoughnessV2"), rgb)[..., 0]
        Image.fromarray(r).save(os.path.join(WORK, UP, h + "_r_raw.png"))
        r = remap_rough(r)
        for suf, img, fmt in (("_pn", n, "BC7_UNORM"), ("_r", r, "BC4_UNORM")):
            png = os.path.join(WORK, UP, h + suf + ".png")
            Image.fromarray(img).save(png)
            encode(png, fmt, tex_out, False)
        print("pbr", h, rgb.shape[1], "rough mean %.2f" % (r.mean() / 255), flush=True)
    write_mod(hashes)

# Terrain (session 14). The pixel shader is lerp(s1, s0, s2.a) * s2.rgb * s3 * 8 * light and s2.a is almost 0 everywhere, so the
# visible ground is s1 (material_1), not the s0 sand that Remix picks. SEABED (s0) is the material Remix sees; it gets the maps
# made from s1 (GROUND) and a terrain-wide map (s2 * s3 * baked light, TERRAIN_MAP) in the metallic slot, which the patched
# shader reads by world position (rtx.terrainMapExtent). Sources: data1.pak, map/aquamark/terrain/.
SEABED, GROUND, TERRAIN_MAP = "6D303905197A9389", "4B0615217CBE63B7", "terrain_map"
TERRAIN_SRC = os.environ.get("AM3_TERRAIN_SRC", os.path.join(ROOT, "terrain-src"))

def terrain(_hashes):
    tex_out, up_dir = os.path.join(MOD_DIR, "textures"), os.path.join(WORK, UP)
    def src(name):
        return [p for p in glob.glob(os.path.join(TERRAIN_SRC, "**", name), recursive=True) if "second" not in p.lower()][0]
    def dds(name):
        out = os.path.join(TERRAIN_SRC, "png"); os.makedirs(out, exist_ok=True)
        run([TEXCONV, "-nologo", "-y", "-m", "1", "-ft", "png", "-f", "R8G8B8A8_UNORM", "-o", out, src(name)])
        return Image.open(os.path.join(out, name[:-4] + ".png")).convert("RGB")
    # ground detail, 4096 px per 128 units. material_1 is only 256 px of blocky DXT1 (upscaling it 16x with a model turned the
    # blocks into fake structures), so it gives the large shapes and the upscaled s0 sand the fine detail (s0 repeats twice as often).
    from PIL import ImageFilter
    def wrapped(im, size, sigma):                          # smooth resize of a tiling image
        big = Image.fromarray(np.tile(np.asarray(im), (3, 3, 1))).filter(ImageFilter.GaussianBlur(sigma))
        w = im.size[0]
        return np.asarray(big.crop((w // 2, w // 2, 5 * w // 2, 5 * w // 2)).resize((2 * size, 2 * size), Image.BICUBIC)
                          .crop((size // 2, size // 2, 3 * size // 2, 3 * size // 2))).astype(np.float32)
    base = wrapped(dds("material_1.dds"), 4096, 0.9)
    sand_im = Image.open(os.path.join(up_dir, SEABED + "_a.png")).convert("RGB")
    sand = np.asarray(sand_im).astype(np.float32)
    coarse = wrapped(sand_im.resize((256, 256), Image.BOX), 2048, 5.0)
    ratio = np.clip((sand.mean(2) + 4) / (coarse.mean(2) + 4), 0.2, 2.5) ** 1.3
    rgb = np.clip(base * np.tile(ratio, (2, 2))[..., None], 0, 255)
    rgb = (np.clip(rgb * base.mean() / rgb.mean(), 0, 255) + 0.5).astype(np.uint8)
    alb = os.path.join(up_dir, GROUND + "_a.png")
    Image.fromarray(np.dstack([rgb, np.full(rgb.shape[:2], 255, np.uint8)])).save(alb)
    encode(alb, "BC7_UNORM_SRGB", tex_out, True)
    png = os.path.join(up_dir, GROUND + "_h.png")
    Image.fromarray(height_from_albedo(np.asarray(Image.fromarray(rgb).resize((2048, 2048), Image.BOX)))).save(png)
    encode(png, "BC4_UNORM", tex_out, False)
    # terrain-wide map, 1 texel per unit; stored at half value so it can brighten up to 2x
    N = 4096
    f = lambda im: np.asarray(im.resize((N, N), Image.BICUBIC)).astype(np.float32) / 255
    colour = f(Image.open(src("material_s.tga")).convert("RGB").transpose(Image.FLIP_TOP_BOTTOM))   # raw row order = v
    macro = np.tile(np.asarray(dds("material_3.dds")).astype(np.float32) / 255, (8, 8, 1))
    light = f(dds("lightmap.dds"))
    k = float(os.environ.get("AM3_TERRAIN_GAIN", "8.0")); strength = float(os.environ.get("AM3_TERRAIN_LIGHT", "0.75"))
    m = colour * macro * k * (1 - strength + strength * light * 4.5)
    print("terrain map mean %s p99 %.2f" % (m.mean((0, 1)).round(2), np.percentile(m[::8, ::8], 99)), flush=True)
    png = os.path.join(up_dir, TERRAIN_MAP + ".png")
    # right half: world-space normals from the height tiles (z = (R + G/256) * 4, one sample per 4 units, file row order = y),
    # so the shading does not change when the game swaps terrain LOD meshes
    z = np.zeros((1025, 1025), np.float32)
    for r in range(4):
        for c in range(4):
            t = np.asarray(Image.open(src("hmap_%d_%d.tga" % (r, c))).convert("RGB").transpose(Image.FLIP_TOP_BOTTOM)).astype(np.float32)
            z[r * 256:r * 256 + 257, c * 256:c * 256 + 257] = (t[..., 0] + t[..., 1] / 256) * 4
    z = blur(z, 0.7)                                       # the steps of the height data would show as facets
    gy, gx = np.gradient(z, 4.0)
    up = lambda a: np.asarray(Image.fromarray(a[:1024, :1024]).resize((N, N), Image.BICUBIC))
    n = np.dstack([-up(gx), -up(gy), np.ones((N, N), np.float32)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    atlas = np.hstack([np.clip(m / 2, 0, 1), n * 0.5 + 0.5])
    print("terrain height %.0f-%.0f, mean slope %.0f deg" % (z.min(), z.max(), np.degrees(np.arccos(n[..., 2])).mean()), flush=True)
    Image.fromarray((atlas * 255 + 0.5).astype(np.uint8)).save(png)
    terrainlift([])
    pbr([GROUND])

# The ground map contains the light baked by the game, and our own sun shades the ground again, so areas the game painted dark came out black
# (hill at frame 3760, run 143). Areas below TERRAIN_LIFT_BELOW are brightened, judged by their blurred brightness, so fine detail keeps its contrast.
def terrainlift(_):
    below = float(os.environ.get("AM3_TERRAIN_LIFT_BELOW", "1.1")); power = float(os.environ.get("AM3_TERRAIN_LIFT_POWER", "0.5"))   # power 1 = off
    Image.MAX_IMAGE_PIXELS = None
    a = np.asarray(Image.open(os.path.join(WORK, UP, TERRAIN_MAP + ".png")).convert("RGB")).astype(np.float32) / 255
    N = a.shape[0]
    m = a[:, :N] * 2
    level = np.maximum(blur(m.mean(2), 20.0), 0.02)
    gain = np.where(level < below, (level / below) ** (power - 1), 1.0)
    gain = np.minimum(gain, 3.0)
    lifted = m * gain[..., None]
    print("terrain lift below %.2f power %.2f: median %.2f -> %.2f, 10%% %.2f -> %.2f, area changed %.0f%%" % (
        below, power, np.median(m[::8, ::8]), np.median(lifted[::8, ::8]), np.percentile(m[::8, ::8], 10), np.percentile(lifted[::8, ::8], 10), 100 * (gain > 1.02).mean()), flush=True)
    out = np.hstack([np.clip(lifted / 2, 0, 1), a[:, N:]])
    tmp = os.path.join(WORK, "terrainlift"); os.makedirs(tmp, exist_ok=True)
    png = os.path.join(tmp, TERRAIN_MAP + ".png")
    Image.fromarray((out * 255 + 0.5).astype(np.uint8)).save(png)
    encode(png, "BC7_UNORM", os.path.join(MOD_DIR, "textures"), False)

# Environment-map masks (session 14, run 123). Hulls and structures are lerp(lit colour, cube map, albedo alpha) in the game, so the
# alpha channel is a hand-painted "bare metal" mask. Outside the UV islands it is filled with white on black; that filler is replaced
# by the nearest island values so it doesn't bleed into the edges at lower mip levels.
MASK_METAL = float(os.environ.get("AM3_MASK_METAL", "0.85"))      # metallic at mask 1
MASK_ROUGH = float(os.environ.get("AM3_MASK_ROUGH", "0.18"))      # roughness at mask 1
MASK_FLAT = float(os.environ.get("AM3_MASK_FLAT", "0.85"))        # how much of the normal map is flattened at mask 1 (run 123: metal looked like crumpled foil)
def clean_mask(src):
    rgb, m = src[..., :3].max(-1), src[..., 3].astype(np.float32) / 255
    hole = ((rgb <= 6) & (m > 0.97)).astype(np.float32)
    hole = blur(hole, 1.5) > 0.9                                   # only areas, not single black texels
    for _ in range(4):                                            # grow back over the soft island border
        hole = (blur(hole.astype(np.float32), 1.0) > 0.05) & (m > 0.6) & (rgb <= 24) | hole
    known = (~hole).astype(np.float32); val = m * known
    for _ in range(48):
        n = sum(np.roll(known, d, a) for a in (0, 1) for d in (-1, 1)); v = sum(np.roll(val, d, a) for a in (0, 1) for d in (-1, 1))
        new = (known == 0) & (n > 0)
        val[new] = v[new] / n[new]; known[new] = 1
    return val, hole

def masks(hashes):
    tex_out = os.path.join(MOD_DIR, "textures")
    for h in hashes:
        val, hole = clean_mask(np.asarray(decode(h)))
        up = np.asarray(Image.open(os.path.join(WORK, UP, h + "_a.png")))
        size = (up.shape[1], up.shape[0])
        big = np.asarray(Image.fromarray(val).resize(size, Image.BILINEAR))
        near = np.asarray(Image.fromarray(hole.astype(np.float32)).resize(size, Image.BILINEAR)) > 0.01
        m = np.where(near, big, up[..., 3].astype(np.float32) / 255)
        r = np.asarray(Image.open(os.path.join(WORK, UP, h + "_r.png"))).astype(np.float32) / 255
        r = r + (np.minimum(r, MASK_ROUGH) - r) * m
        for suf, img in (("_m", m * MASK_METAL), ("_rm", r)):
            png = os.path.join(WORK, UP, h + suf + ".png")
            Image.fromarray((img.clip(0, 1) * 255 + 0.5).astype(np.uint8)).save(png)
            encode(png, "BC4_UNORM", tex_out, False)
        n = np.asarray(Image.open(os.path.join(WORK, UP, h + "_pn.png")).convert("RGB")).astype(np.float32) / 127.5 - 1
        flat = np.sqrt(m)[..., None] * MASK_FLAT                  # square root: half-worn metal is mostly smooth already
        n = n * (1 - flat) + np.array([0, 0, 1], np.float32) * flat
        n /= np.linalg.norm(n, axis=-1, keepdims=True)
        png = os.path.join(WORK, UP, h + "_pnm.png")
        Image.fromarray(((n + 1) * 127.5 + 0.5).clip(0, 255).astype(np.uint8)).save(png)
        encode(png, "BC7_UNORM", tex_out, False)
        print("mask", h, "filler %.2f" % hole.mean(), "metal mean %.2f" % m[~near].mean(), flush=True)
    write_mod(hashes)

# Effect sprites that come out too strong in Remix (run 130): hash -> (colour gain, alpha gain, blur in upscaled pixels).
FX_TONE = {"75F307B964CA6A67": (1.0, 1.0, 0.0), "52C3FF744BD5E8E0": (1.0, 1.0, 0.0),   # bubbles: white pearls at 1.0 (run 130), not visible at 0.40/0.45 (run 173) or 0.80 (run 175)
           "63CA24E476E07B75": (0.45, 1.0, 14.0),                                             # bubble band on the 52-vertex ring (VS_55e9d9bd)
           "7F9AD6A32FB24C20": (0.45, 1.0, 8.0)}                                              # shock wave: the hard white/blue streak ring (run 175 draw log, VS_e8214a9e, additive)
def fxtone(hashes):
    tex_out = os.path.join(MOD_DIR, "textures")
    tmp = os.path.join(WORK, "fxtone"); os.makedirs(tmp, exist_ok=True)
    for h in hashes or FX_TONE:
        cg, ag, sigma = FX_TONE[h]
        a = np.asarray(Image.open(os.path.join(WORK, "up", h + "_a.png")).convert("RGBA")).astype(np.float32)
        if sigma > 0:
            a = np.dstack([blur(a[..., c], sigma) for c in range(4)])
        a = a * np.array([cg, cg, cg, ag], np.float32)
        png = os.path.join(tmp, h + "_a.png")
        Image.fromarray(a.clip(0, 255).astype(np.uint8)).save(png)
        encode(png, "BC7_UNORM_SRGB", tex_out, True)
        print("fxtone", h, FX_TONE[h], flush=True)

# The game draws plants unlit as texture * 2 * one colour per plant (FS_2c80ee2a), about 0.5/0.52/0.6 in the stock recording. The texture alone came out dark
# orange. Factors in display space, a bit above stock because ours also get shadows.
PLANT_TINT = {"2E3184B563748E9A": (1.30, 1.38, 1.60)}   # flowers of the vegetation chapter
def plants(hashes):
    tex_out = os.path.join(MOD_DIR, "textures")
    base = os.path.join(WORK, "plants_base"); tmp = os.path.join(WORK, "plants"); os.makedirs(base, exist_ok=True); os.makedirs(tmp, exist_ok=True)
    for h in hashes or PLANT_TINT:
        src = os.path.join(base, h + "_a.png")
        if not os.path.exists(src):   # first run: keep the live texture as the base, so that the tint never adds up
            run([TEXCONV, "-nologo", "-y", "-m", "1", "-ft", "png", "-srgb", "-f", "R8G8B8A8_UNORM_SRGB", "-o", base, os.path.join(tex_out, h + "_a.dds")])
        a = np.asarray(Image.open(src).convert("RGBA")).astype(np.float32)
        before = a[a[..., 3] > 180][:, :3].mean(0)
        a[..., :3] *= np.array(PLANT_TINT[h], np.float32)
        png = os.path.join(tmp, h + "_a.png")
        Image.fromarray(a.clip(0, 255).astype(np.uint8)).save(png)
        encode(png, "BC7_UNORM_SRGB", tex_out, True)
        print("plants", h, "mean", before.round(), "->", a[a[..., 3] > 180][:, :3].clip(0, 255).mean(0).round(), flush=True)

def write_mod(_built):
    # Every material with an upscaled albedo in the mod folder (all batches so far).
    tex_out = os.path.join(MOD_DIR, "textures")
    hashes = [os.path.basename(p)[:-6] for p in glob.glob(os.path.join(tex_out, "*_a.dds"))]
    cats = load_categories()
    emis = load_emissive()
    sss = load_sss()
    lines = ['#usda 1.0', '(', '    upAxis = "Z"', ')', '', 'over "RootNode"', '{', '    over "Looks"', '    {']
    for h in sorted(hashes):
        cat = cats.get(h, "structure")
        if cat == "drop":
            continue
        if cat == "additive":  # light-shaft sprite: unlit additive glow (albedo * alpha * intensity), ignores the game's blend state
            lines += ['        over "mat_%s"' % h, '        {', '            over "Shader"', '            {',
                      '                asset inputs:diffuse_texture = @./textures/%s_a.dds@ (' % h,
                      '                    colorSpace = "auto"', '                )',
                      '                bool inputs:use_legacy_alpha_state = 0',
                      '                bool inputs:blend_enabled = 1',
                      '                int inputs:blend_type = 1',
                      '                bool inputs:enable_emission = 1',
                      '                asset inputs:emissive_mask_texture = @./textures/%s_a.dds@ (' % h,
                      '                    colorSpace = "auto"', '                )',
                      '                float inputs:emissive_intensity = %g' % ADDITIVE_INTENSITY,
                      '            }', '        }']
            continue
        if not os.path.exists(os.path.join(tex_out, h + "_n.dds")):  # fx sprite: albedo only
            lines += ['        over "mat_%s"' % h, '        {', '            over "Shader"', '            {',
                      '                asset inputs:diffuse_texture = @./textures/%s_a.dds@ (' % h,
                      '                    colorSpace = "auto"', '                )',
                      '            }', '        }']
            continue
        prm = CATEGORY_PARAMS.get(cat, CATEGORY_PARAMS["structure"])
        extra = ['                float inputs:metallic_constant = %g' % prm["metallic"]]
        pbr_ok = USE_PBR and os.path.exists(os.path.join(tex_out, h + "_pn.dds")) and os.path.exists(os.path.join(tex_out, h + "_r.dds"))
        if pbr_ok:
            masked = os.path.exists(os.path.join(tex_out, h + "_m.dds")) and os.path.exists(os.path.join(tex_out, h + "_rm.dds"))
            extra += ['                asset inputs:reflectionroughness_texture = @./textures/%s%s.dds@ (' % (h, "_rm" if masked else "_r"),
                      '                    colorSpace = "raw"', '                )']
            if masked:
                extra += ['                asset inputs:metallic_texture = @./textures/%s_m.dds@ (' % h,
                          '                    colorSpace = "raw"', '                )']
        if prm["height"] and os.path.exists(os.path.join(tex_out, h + "_h.dds")):
            extra += ['                asset inputs:height_texture = @./textures/%s_h.dds@ (' % h,
                      '                    colorSpace = "raw"', '                )',
                      '                float inputs:displace_in = %g' % DISPLACE_IN,
                      '                float inputs:displace_out = 0']
        if h == SEABED and os.path.exists(os.path.join(tex_out, TERRAIN_MAP + ".dds")):
            extra = [x.replace(SEABED, GROUND) for x in extra] + [
                      '                asset inputs:metallic_texture = @./textures/%s.dds@ (' % TERRAIN_MAP,
                      '                    colorSpace = "raw"', '                )']
        if h in emis and os.path.exists(os.path.join(tex_out, h + "_e.dds")):
            extra += ['                bool inputs:enable_emission = 1',
                      '                asset inputs:emissive_mask_texture = @./textures/%s_e.dds@ (' % h,
                      '                    colorSpace = "%s"' % ("auto" if emis[h].get("color") else "raw"), '                )',
                      '                float inputs:emissive_intensity = %g' % emis[h].get("intensity", 20.0)]
        if h in sss:
            s = sss[h]
            extra += ['                float inputs:subsurface_measurement_distance = %g' % s.get("distance", 1.0),
                      '                asset inputs:subsurface_transmittance_texture = @./textures/%s_a.dds@ (' % h,
                      '                    colorSpace = "auto"', '                )',
                      '                color3f inputs:subsurface_single_scattering_albedo = (%g, %g, %g)' % tuple(s.get("albedo", [0.8, 0.8, 0.8])),
                      '                float inputs:subsurface_volumetric_anisotropy = %g' % s.get("anisotropy", 0.3)]
        t = GROUND if h == SEABED and os.path.exists(os.path.join(tex_out, TERRAIN_MAP + ".dds")) else h
        lines += [
            '        over "mat_%s"' % h, '        {', '            over "Shader"', '            {',
            '                asset inputs:diffuse_texture = @./textures/%s_a.dds@ (' % t,
            '                    colorSpace = "auto"', '                )',
            '                asset inputs:normalmap_texture = @./textures/%s%s.dds@ (' % (t, ("_pnm" if os.path.exists(os.path.join(tex_out, t + "_pnm.dds")) else "_pn") if pbr_ok else "_n"),
            '                    colorSpace = "raw"', '                )',
            '                int inputs:encoding = 2',
            '                float inputs:reflection_roughness_constant = %g' % prm["roughness"],
            ] + extra + ['            }', '        }']
    lines += ['    }', '}', '']
    with open(os.path.join(MOD_DIR, "mod.usda"), "w", newline="\n") as f:
        f.write("\n".join(lines))
    print("mod.usda with", len(hashes), "materials")

def preview(hashes):
    ims = []
    for h in hashes:
        im = decode(h).convert("RGB").resize((256, 256))
        ims.append(im)
    cols = 6
    sheet = Image.new("RGB", (256 * cols, 256 * ((len(ims) + cols - 1) // cols)))
    for i, im in enumerate(ims):
        sheet.paste(im, ((i % cols) * 256, (i // cols) * 256))
    sheet.save(os.path.join(WORK, "preview.jpg"), quality=85)
    print("preview", len(ims))

if __name__ == "__main__":
    mode, hashes = sys.argv[1], [h.replace("mat_", "").replace("0x", "").upper() for h in sys.argv[2:]]
    os.makedirs(WORK, exist_ok=True)
    {"preview": preview, "build": build, "heights": heights, "emissives": emissives, "pbr": pbr, "rough": rough, "fx": fx, "terrain": terrain, "terrainlift": terrainlift, "masks": masks, "fxtone": fxtone, "plants": plants, "mod": write_mod}[mode](hashes)
