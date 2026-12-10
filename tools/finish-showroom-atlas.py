"""Filter baked light, add surface detail and pack the browser textures."""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt, gaussian_filter, median_filter

model_path, bake_dir, output_dir = map(Path, sys.argv[1:])
model = json.loads(model_path.read_text())
faces = model["faces"]
palette = model["palette"]
plaster = {palette["plaster"], palette["cap"], "#ebe4d9"}
wood = {palette[name] for name in ("oak", "wood", "lightWood")} | {model["roomFloors"][i] for i in (0,2,5,6)}
layout = json.loads((bake_dir / "showroom-uv.json").read_text())
output_dir.mkdir(parents=True, exist_ok=True)
tiled = len(layout["faces"][0]) == 5
modes = ("interior",) if tiled else tuple(mode for mode in ("planta", "interior") if (bake_dir / f"showroom-{mode}.png").is_file())
def material_detail(face, width, height):
    """Sample an independent, continuous material pattern in apartment coordinates."""
    kind = "madeira" if face["hex"] in wood else face.get("material")
    if kind not in {"madeira", "tecido", "tapete", "pedra"} or min(width, height) < 6:
        return 1
    u = ((np.arange(width, dtype=np.float32) + .5) / width)[None, :, None]
    v = ((np.arange(height, dtype=np.float32) + .5) / height)[:, None, None]
    a, b, c, d = np.array(face["points"], dtype=np.float32)
    if np.array_equal(a, d):
        points = a + (b-a)*u + (c-b)*v
    else:
        points = (a + (b-a)*u)*(1-v) + (d + (c-d)*u)*v
    x, y, z = np.moveaxis(points, -1, 0)
    nx, ny, nz = np.abs(face["normal"])
    across, along = (x, z) if ny > .65 else (z if nx > nz else x, y)
    if kind == "madeira":
        bends = .40*np.sin(along*4 + across*6) + .27*np.sin(along*10 - across*8)
        grain = .025*np.sin(across*115 + bends) + .022*np.sin(across*242 + bends*2)
        figure = .042*np.sin(across*28 + .75*np.sin(along*3 + across*7))
        variation = grain + figure
    elif kind == "pedra":
        vein = np.abs(np.sin((x*.71 + y*.52 + z*.84)*13 + .73*np.sin(z*4 + x*6)))
        variation = .015*np.sin(x*75 + y*41 + z*89) - .047*np.exp(-vein*15)
    else:
        rate = 50 if kind == "tecido" else 33
        thread = np.sin(across*rate*2*np.pi)*np.sin(along*rate*2*np.pi)
        variation = (.022 if kind == "tecido" else .04)*thread
    return (1 + variation)[...,None]

for mode in modes:
    if tiled:
        pages = [np.asarray(Image.open(bake_dir / f"showroom-interior-{i}.png").convert("RGB")) for i in range(4)]
        size = layout["size"]
        result = np.zeros((size*2, size*2, 3), dtype=np.uint8)
    else:
        pages = [np.asarray(Image.open(bake_dir / f"showroom-{mode}.png").convert("RGB"))]
        result = np.zeros_like(pages[0])
    merged = []
    for face, rect in zip(faces, layout["faces"]):
        x,y,w,h = rect[:4]
        page = rect[4] if tiled else 0
        dest_x,dest_y = (x + (page%2)*size, y + (page//2)*size) if tiled else (x,y)
        merged.append([dest_x,dest_y,w,h])
        if face.get("pane") or (mode == "planta" and face["group"] == 7):
            continue
        patch = pages[page][y:y+h, x:x+w].astype(np.float32)
        tint = np.array(face["tint"], dtype=np.float32) * 255
        # Intersecting geometry can fully occlude a lightmap texel. Those texels
        # can become visible when a door moves or at a texture filtering edge.
        dark = patch.max(axis=2) < max(8, tint.max() * .16)
        if dark.all():
            patch[:] = tint * .76
        elif dark.any():
            indices = distance_transform_edt(dark, return_distances=False, return_indices=True)
            patch[dark] = patch[indices[0, dark], indices[1, dark]]
        if min(w,h) >= 7:
            patch = median_filter(patch, size=(3,3,1))
            spread = 4.0 if face["hex"] in plaster else 1.15
            patch = gaussian_filter(patch, sigma=(spread, spread, 0))
        if face["hex"] in plaster:
            patch = patch * .69 + tint * .31
        elif face.get("material") == "tecido":
            # Contact shadows between layers of cloth stay soft at this scale.
            # Limit baked self-shadowing on thin folds and two-sided curtains.
            patch = np.maximum(patch * .85 + tint * .15, tint * .64)
        elif face["hex"] in wood or face.get("material") == "madeira":
            patch = patch * .87 + tint * .13
        else:
            patch = patch * .92 + tint * .08
        patch = np.clip(patch * material_detail(face, w, h), 0, 255).astype(np.uint8)
        result[dest_y-2:dest_y+h+2, dest_x-2:dest_x+w+2] = np.pad(patch, ((2,2),(2,2),(0,0)), mode="edge")
    Image.fromarray(result).save(output_dir / f"{mode}.webp", quality=91, method=5)
if tiled:
    (output_dir / "showroom-walk-uv.json").write_text(json.dumps(
        {"size": size*2, "faces": merged}, separators=(",",":")))
else:
    (output_dir / "showroom-uv.json").write_text(json.dumps(layout, separators=(",",":")))
