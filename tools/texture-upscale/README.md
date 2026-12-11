# Texture pipeline (how `mod/am3_upscaled` was made)

Not needed to play; here to rebuild or extend the mod. Needs Python 3 with torch (CUDA), spandrel, pillow,
numpy and usd-core, `texconv.exe` (DirectXTex) and the models: 4x-UltraSharp (Kim2091, CC BY-NC-SA 4.0),
Real-ESRGAN x4plus (effect sprites) and PBRify NormalV3 / RoughnessV2 (CC0).

- Input: the textures of a Remix capture of your game (`AM3_CAPTURE_TEXTURES`, default `rtx-remix\captures\textures`).
- `tex_pipeline.py build|pbr|rough|heights|emissives|fx HASH...` makes the upscaled albedo, normal, roughness,
  height and emissive maps; `tex_pipeline.py mod` writes `mod.usda`.
- `categories.json` (material type per texture: metallic/roughness), `emissive.json` (glowing textures),
  `sss.json` (leaves lit from behind).
