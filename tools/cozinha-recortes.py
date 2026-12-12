"""Recortes do panorama da cozinha sem as portas do armário (Blender 5.2).

O passeio 360° desenha as portas em 3D sobre estes recortes, um por estado da luz
interna. Parte de blender/cozinha-360.blend (gerado por cozinha-360.py), sem sobrescrever.

blender -b -Y --factory-startup --python-exit-code 1 --python tools/cozinha-recortes.py -- --draft
Sem --draft grava em dist/teste-360/.
"""
import argparse
from pathlib import Path
import sys
import tempfile

import bpy

parser = argparse.ArgumentParser()
parser.add_argument('--draft', action='store_true')
parser.add_argument('--only', choices=('desligada', 'quente', 'neutra'))
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])

ROOT = Path(__file__).resolve().parents[1]
# Retângulo no panorama 8192 x 4096, em pixels a partir do topo. Igual a RECT em portas-logica.js.
X0, Y0, X1, Y1 = 3744, 1564, 4528, 2740

bpy.ops.wm.open_mainfile(filepath=str(ROOT / 'blender' / 'cozinha-360.blend'))
scene = bpy.context.scene

doors = [o for o in scene.objects if o.name.startswith('Porta · ')]
if len(doors) != 30:
    raise RuntimeError(f'Esperava 30 peças das portas, achei {len(doors)}.')
for obj in doors:
    bpy.data.objects.remove(obj)

lights = [(o.data, o.data.energy) for o in scene.objects
          if o.type == 'LIGHT' and o.name.startswith('Armário · luz')]
strips = [o for o in scene.objects if o.name.startswith('Armário · fita LED')]
if len(lights) != 7 or len(strips) != 5:
    raise RuntimeError(f'Luzes do armário: {len(lights)} áreas e {len(strips)} fitas.')
# O material do LED é compartilhado com coifa e prateleira: as fitas do armário ganham cópia.
led = strips[0].data.materials[0].copy()
led.name = 'LED do armário'
for strip in strips:
    strip.data.materials[0] = led
emission = next(n for n in led.node_tree.nodes if n.type in ('EMISSION', 'BSDF_PRINCIPLED'))
color_input = emission.inputs['Color' if emission.type == 'EMISSION' else 'Emission Color']
power_input = emission.inputs['Strength' if emission.type == 'EMISSION' else 'Emission Strength']
warm_power, warm_color = power_input.default_value, tuple(color_input.default_value)
warm_lights = [tuple(data.color) for data, _ in lights]

STATES = {
    'desligada': (0, None),
    'quente': (1, None),                 # 2700 K, como na cena
    'neutra': (1, (1, .78, .58)),        # 4000 K
}

scene.render.engine = 'CYCLES'
scene.cycles.use_denoising = True
scene.cycles.samples = 12 if args.draft else 20
scene.cycles.device = 'CPU'
prefs = bpy.context.preferences.addons['cycles'].preferences
try:
    prefs.compute_device_type = 'HIP'
    for device in prefs.get_devices_for_type('HIP'):
        device.use = device.type == 'HIP'
    if any(d.use for d in prefs.devices if d.type == 'HIP'):
        scene.cycles.device = 'GPU'
except (TypeError, RuntimeError) as error:
    print('HIP indisponível:', error, flush=True)

scene.camera = bpy.data.objects['Panorama']
render = scene.render
render.resolution_x, render.resolution_y, render.resolution_percentage = 8192, 4096, 100
render.use_border = render.use_crop_to_border = True
render.border_min_x, render.border_max_x = X0 / 8192, X1 / 8192
render.border_min_y, render.border_max_y = 1 - Y1 / 4096, 1 - Y0 / 4096
render.image_settings.file_format = 'WEBP'
render.image_settings.color_mode = 'RGB'
render.image_settings.quality = 90

out = Path(tempfile.gettempdir()) / 'elegance-recortes' if args.draft else ROOT / 'dist' / 'teste-360'
out.mkdir(parents=True, exist_ok=True)

for name, (on, color) in STATES.items():
    if args.only and name != args.only:
        continue
    power_input.default_value = warm_power * on
    color_input.default_value = (*color, 1) if color else warm_color
    for (data, energy), warm in zip(lights, warm_lights):
        data.energy = energy * on
        data.color = color or warm
    path = out / f'cozinha-armario-{name}.webp'
    render.filepath = str(path)
    print('Rendering', name, scene.cycles.device, flush=True)
    bpy.ops.render.render(write_still=True)
    print('Salvo', path, path.stat().st_size, flush=True)
