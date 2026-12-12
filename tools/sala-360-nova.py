"""Remonta a Sala 360° com as peças coringa da biblioteca (Blender 5.2).

Abre blender/sala-360.blend (sem sobrescrever), troca móveis e decoração e grava
blender/sala-360-nova.blend. Arquitetura, Estante Evidence, tapete, quadros,
cortinas, pendente, luzes e câmeras ficam como estavam; a nogueira passa
a ser a mesma da cozinha.

blender -b -Y --factory-startup --python-exit-code 1 --python tools/sala-360-nova.py -- --draft
Sem --draft gera os arquivos de entrega em dist/teste-360/.
"""
import argparse
import math
from pathlib import Path
import re
import sys
import tempfile

import bpy
from mathutils import Matrix, Vector
import numpy as np

parser = argparse.ArgumentParser()
parser.add_argument('--draft', action='store_true')
parser.add_argument('--cpu', action='store_true')
parser.add_argument('--only', choices=('foto', 'pano', 'montar', 'detalhes'))
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / 'blender' / 'biblioteca'

bpy.ops.wm.open_mainfile(filepath=str(ROOT / 'blender' / 'sala-360.blend'))
scene = bpy.context.scene

# 1. Remove os móveis e objetos genéricos. A mesa de apoio (Cube.168) permanece,
# pois a biblioteca nova não tem substituta.
OLD = {'Circle', 'Cube', 'Cylinder', 'HaworthiaScan_Model_2', 'Mesh', 'Plane', 'low',
       'wood_root_bowl_50k_uv', 'Folha de jiboia', 'Ramo', 'Manta sobre o braço'}
removed = [o for o in scene.collection.objects
           if o.name.split('.')[0] in OLD and o.name != 'Cube.168']
print('Removidos:', len(removed), flush=True)
bpy.data.batch_remove(removed)

new_room = bpy.data.collections.new('Coringas na sala')
scene.collection.children.link(new_room)
loaded = {}


def source(path):
    if path not in loaded:
        with bpy.data.libraries.load(str(LIBRARY / (path + '.blend'))) as (src, dst):
            dst.collections = list(src.collections[:1])
        loaded[path] = list(dst.collections[0].all_objects)
    return loaded[path]


def place(path, label, at, yaw=0, scale=1):
    """Coloca uma peça pelo centro da base (origem dos ativos)."""
    group = bpy.data.collections.new(label)
    new_room.children.link(group)
    transform = Matrix.Translation(at) @ Matrix.Rotation(yaw, 4, 'Z') @ Matrix.Scale(scale, 4)
    copies = []
    for original in source(path):
        obj = original.copy()
        group.objects.link(obj)
        obj.matrix_world = transform @ original.matrix_basis
        copies.append(obj)
    return copies


def hanging_plant(label, x, shelf_z, scale=1, yaw=0):
    """Jiboia apoiada na prateleira, com os ramos caindo à frente da borda."""
    front_edge, inset = 2.478, .125
    copies = place('decoracao/jiboia-pendente', label,
                   (x, front_edge + inset * scale, shelf_z), yaw, scale)
    pendant = ('Ramo pendente', 'Pecíolo', 'Folha cordiforme pendente', 'Nervura central')
    depsgraph = bpy.context.evaluated_depsgraph_get()
    bpy.context.view_layer.update()
    for obj in copies:
        if obj.name.split('.')[0] not in pendant:
            continue
        if obj.type == 'CURVE':
            data = bpy.data.meshes.new_from_object(obj.evaluated_get(depsgraph))
            flat = bpy.data.objects.new(obj.name + ' · malha', data)
            flat.matrix_world = obj.matrix_world.copy()
            obj.users_collection[0].objects.link(flat)
            bpy.data.objects.remove(obj)
            obj = flat
        else:
            obj.data = obj.data.copy()
        matrix = obj.matrix_world.copy()
        points = [matrix @ v.co for v in obj.data.vertices]
        # Só os ramos que de fato descem abaixo da prateleira.
        if not points or min(p.z for p in points) > shelf_z + .09 * scale:
            continue
        inverse = matrix.inverted()
        for vertex, point in zip(obj.data.vertices, points):
            height = (point.z - shelf_z) / scale
            weight = min(1, max(0, (.12 - height) / .10))
            weight = weight * weight * (3 - 2 * weight)
            # Comprime a profundidade para que tudo fique além da borda.
            limit = front_edge - .012
            if weight and point.y > limit - .12 * scale:
                spread = max(0, point.y - (limit - .12 * scale))
                target = limit - .12 * scale + spread * .32
                target = min(target, limit)
                point.y += (target - point.y) * weight
                vertex.co = inverse @ point


# 2. Estar. O sofá (com almofadas e manta) olha para leste, de costas para a varanda.
sofa = place('moveis/sofa-de-boucle', 'Sofá de bouclé', (-2.25, -.56, .018), math.pi / 2)
# Troca as almofadas de lado: a caramelo fica na ponta que aparece na foto.
# (Os deslocamentos são ao longo do comprimento do sofá, que corre em Y.)
for obj in sofa:
    if 'Tricô caramelo' in obj.name:
        obj.matrix_world = Matrix.Translation((0, .94, 0)) @ obj.matrix_world
    elif 'Almofada creme' in obj.name:
        obj.matrix_world = Matrix.Translation((0, -1.19, 0)) @ obj.matrix_world
place('moveis/mesa-de-centro-redonda', 'Mesa de centro', (-.58, -.49, .018), .35)
TOP = .018 + .373
place('decoracao/arranjo-de-ramos', 'Centro · arranjo', (-.84, -.36, TOP), .6, .88)
place('decoracao/livros-em-tons-terrosos', 'Centro · livros', (-.57, -.70, TOP), .22)
place('decoracao/bandeja-de-travertino', 'Centro · bandeja', (-.29, -.43, TOP), -.35)

# 3. Jantar: cadeiras em diagonal sob o pendente, longe do sofá.
table = Vector((-1.80, 1.86, 0))
place('moveis/mesa-de-jantar', 'Mesa de jantar', table)
for index, (angle, distance, twist) in enumerate(
        ((45, .70, .04), (135, .70, -.05), (225, .73, .09), (315, .74, -.11))):
    a = math.radians(angle)
    at = table + Vector((math.cos(a), math.sin(a), 0)) * distance
    # O encosto do ativo fica em +Y, portanto aponta para fora da mesa.
    place('moveis/cadeira-de-jantar', f'Cadeira {index + 1}', at, a - math.pi / 2 + twist)
place('decoracao/arranjo-de-ramos', 'Jantar · arranjo', (-1.80, 1.86, .781), 2.4, .78)

# 4. Estante Evidence (inalterada), só com a nova decoração.
L0, L1, L2, L3 = .475, 1.030, 1.585, 2.140
hanging_plant('Estante · jiboia alta', .47, L3, 1.0)
place('decoracao/vaso-de-gres-pintado', 'Estante · vaso alto', (1.62, 2.70, L3), 0, 1.35)
place('decoracao/tigela-de-nogueira', 'Estante · tigela alta', (2.44, 2.69, L3), 0, 1.35)
place('decoracao/livros-em-azul-e-areia', 'Estante · livros altos', (2.87, 2.70, L3), -.12, 1.1)

place('decoracao/livros-em-tons-terrosos', 'Estante · livros 3a', (.82, 2.70, L2), .10, 1.2)
place('decoracao/livros-em-azul-e-areia', 'Estante · livros 3b', (1.40, 2.70, L2), -.08, 1.15)
place('decoracao/vaso-redondo-canelado', 'Estante · canelado pequeno', (1.87, 2.70, L2), 0, .95)
place('decoracao/vaso-de-gres-pintado', 'Estante · vaso 3', (2.40, 2.69, L2), 0, 1.35)
place('decoracao/livros-em-tons-terrosos', 'Estante · livros 3c', (2.84, 2.70, L2), -.1)
# Tigela apoiada sobre a pilha (altura da pilha: 79 mm).
place('decoracao/tigela-de-nogueira', 'Estante · tigela sobre livros', (2.84, 2.70, L2 + .079), 0, .65)

place('decoracao/vaso-redondo-canelado', 'Estante · canelado', (.65, 2.69, L1), 0, 1.45)
place('decoracao/livros-em-azul-e-areia', 'Estante · livros 2', (1.36, 2.70, L1), .12, 1.05)
hanging_plant('Estante · jiboia baixa', 1.84, L1, .74, .15)
place('decoracao/tigela-de-nogueira', 'Estante · tigela', (2.62, 2.69, L1), 0, 1.65)

place('decoracao/livros-em-tons-terrosos', 'Estante · livros base', (.55, 2.70, L0), -.06, 1.2)
place('decoracao/bandeja-de-travertino', 'Estante · bandeja', (.92, 2.68, L0), .1, .85)
place('decoracao/vaso-de-gres-pintado', 'Estante · vaso base', (1.47, 2.69, L0), 0, 1.5)
place('decoracao/livros-em-azul-e-areia', 'Estante · livros base 2', (2.38, 2.70, L0), .07, 1.2)
lamp = (2.82, 2.69, L0)
place('iluminacao/abajur-cogumelo-de-bronze', 'Estante · abajur', lamp)
glow = bpy.data.lights.new('Abajur · luz', 'AREA')
glow.shape, glow.size, glow.energy, glow.color = 'DISK', .20, 1.4, (1, .58, .28)
glow_object = bpy.data.objects.new(glow.name, glow)
glow_object.location = (lamp[0], lamp[1], L0 + .205)
new_room.objects.link(glow_object)

# 5. Plantas de piso e aparador do hall.
place('decoracao/ficus-de-piso', 'Ficus do jantar', (-.43, 2.43, 0), -.5, .96)
place('decoracao/ficus-de-piso', 'Ficus do hall', (2.58, -2.30, 0), 2.2, .90)
place('decoracao/vaso-de-gres-pintado', 'Aparador · vaso', (1.42, -2.68, .46), 0, 1.3)
place('decoracao/livros-em-tons-terrosos', 'Aparador · livros', (1.86, -2.67, .46), .15)

# Remove os originais importados e unifica texturas repetidas (economiza memória).
bpy.data.batch_remove([o for group in loaded.values() for o in group])
first = {}
for image in sorted(bpy.data.images, key=lambda item: item.name):
    if not image.packed_file:
        continue
    key = (re.sub(r'\.\d{3}$', '', image.name), tuple(image.size), image.packed_file.size,
           image.colorspace_settings.name)
    if key in first:
        image.user_remap(first[key])
    else:
        first[key] = image
for _ in range(3):
    bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

# A foto abre um pouco mais à esquerda para mostrar o sofá com as almofadas.
photo = bpy.data.objects['Foto']
photo.data.lens = 23
photo.rotation_euler = (Vector((-.68, 2.87, 1.08)) - photo.location).to_track_quat('-Z', 'Y').to_euler()

# 6. Mesma nogueira da cozinha em toda a marcenaria e tapete sem o alaranjado.
def box_blur(a, radius, axis):
    """Média móvel num eixo, com bordas espelhadas (de cozinha-360.py)."""
    pad = [(0, 0)] * a.ndim
    pad[axis] = (radius + 1, radius)
    total = np.cumsum(np.pad(a, pad, mode='reflect'), axis=axis, dtype=np.float64)
    size = 2 * radius + 1
    n = a.shape[axis]
    upper = np.take(total, range(size, size + n), axis=axis)
    lower = np.take(total, range(0, n), axis=axis)
    return ((upper - lower) / size).astype(np.float32)


def reference_walnut(color):
    """Nogueira com o desenho dos veios das portas da foto da cozinha (cópia de cozinha-360.py)."""
    photo = bpy.data.images.load(str(ROOT / 'dist' / 'assets' / 'visita' / 'cozinha.webp'))
    w, h = photo.size
    pixels = np.empty(w * h * 4, dtype=np.float32)
    photo.pixels.foreach_get(pixels)
    pixels = pixels.reshape(h, w, 4)[::-1, :, :3]
    strips = []
    for x0, x1 in ((.807, .903), (.916, .990)):
        crop = pixels[int(.015 * h):int(.555 * h), int(x0 * w):int(x1 * w)] ** 2.2
        light = box_blur(box_blur(crop, 45, 0), 28, 1)
        strips.append(crop / np.maximum(light, 1e-4))
    detail = np.rot90(np.concatenate(strips, axis=1))
    albedo = np.clip(detail * np.array(color, dtype=np.float32), 0, 1) ** (1 / 2.2)
    image = bpy.data.images.new('Nogueira da referência · cor', albedo.shape[1], albedo.shape[0], alpha=True)
    rgba = np.ones((*albedo.shape[:2], 4), dtype=np.float32)
    rgba[:, :, :3] = albedo
    image.pixels.foreach_set(rgba.ravel())
    image.update()
    image.pack()
    mat = bpy.data.materials['Nogueira acetinada'].copy()
    mat.name = 'Nogueira da cozinha'
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    uv = nodes.new('ShaderNodeTexCoord')
    mapping = nodes.new('ShaderNodeMapping')
    mapping.inputs['Scale'].default_value = (1 / 1.80, 1 / 1.02, 1)
    links.new(uv.outputs['UV'], mapping.inputs['Vector'])
    tex = nodes.new('ShaderNodeTexImage')
    tex.image = image
    tex.extension = 'MIRROR'
    links.new(mapping.outputs[0], tex.inputs['Vector'])
    bsdf = next(n for n in nodes if n.type == 'BSDF_PRINCIPLED')
    links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
    return mat


old_wood = [m for m in bpy.data.materials if m.name.startswith('Nogueira')]
new_wood = reference_walnut((.210, .127, .092))
print('Nogueira trocada em:', sorted(m.name for m in old_wood), flush=True)
for mat in old_wood:
    mat.user_remap(new_wood)

rug = bpy.data.materials['Trama de juta'].node_tree
base = next(n for n in rug.nodes if n.type == 'BSDF_PRINCIPLED').inputs['Base Color']
tone = rug.nodes.new('ShaderNodeHueSaturation')
tone.inputs['Saturation'].default_value = .55
tone.inputs['Value'].default_value = 1.08
rug.links.new(base.links[0].from_socket, tone.inputs['Color'])
rug.links.new(tone.outputs['Color'], base)

bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / 'blender' / 'sala-360-nova.blend'),
                            compress=True)
if args.only == 'montar':
    sys.exit(0)

# 7. Render, com os mesmos ajustes de imagem da sala aprovada.
scene.render.engine = 'CYCLES'
scene.cycles.use_denoising = True
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'WEBP'
scene.render.image_settings.color_mode = 'RGB'
scene.cycles.device = 'CPU'
if not args.cpu:
    prefs = bpy.context.preferences.addons['cycles'].preferences
    try:
        prefs.compute_device_type = 'HIP'
        devices = prefs.get_devices_for_type('HIP')
        for device in devices:
            device.use = device.type == 'HIP'
        if any(device.use for device in devices):
            scene.cycles.device = 'GPU'
    except (TypeError, RuntimeError) as error:
        print('HIP indisponível:', error, flush=True)

draft_dir = Path(tempfile.gettempdir()) / 'elegance-sala-360-nova'
out = draft_dir if args.draft else ROOT / 'dist' / 'teste-360'
out.mkdir(parents=True, exist_ok=True)


def render(camera, size, filename, samples, limit=None):
    scene.camera = camera
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.cycles.samples = samples
    quality = 90
    path = out / filename
    scene.render.filepath = str(path)
    scene.render.image_settings.quality = quality
    print('Rendering', filename, size, scene.cycles.device, flush=True)
    try:
        bpy.ops.render.render()
    except RuntimeError:
        if scene.cycles.device != 'GPU':
            raise
        print('Falha no HIP, repetindo na CPU.', flush=True)
        scene.cycles.device = 'CPU'
        bpy.ops.render.render()
    while True:
        bpy.data.images['Render Result'].save_render(str(path), scene=scene)
        if not limit or path.stat().st_size < limit:
            break
        quality -= 5
        if quality < 5:
            raise RuntimeError('WebP acima do limite.')
        scene.render.image_settings.quality = quality
    print('Salvo', path, path.stat().st_size, flush=True)


if args.only == 'detalhes':
    for name, at, target, lens in [
            ('estante', (1.62, .15, 1.45), (1.62, 2.7, 1.3), 30),
            ('centro', (.35, -1.65, 1.15), (-.65, -.45, .45), 35),
            ('jantar', (-.25, -.15, 1.55), (-1.6, 1.95, .6), 28),
            ('sofa', (.45, -.35, 1.35), (-2.3, -.6, .5), 26),
            ('hall', (.9, -.35, 1.45), (2.0, -2.65, .65), 26)]:
        data = bpy.data.cameras.new(name)
        data.lens = lens
        camera = bpy.data.objects.new(name, data)
        scene.collection.objects.link(camera)
        camera.location = at
        camera.rotation_euler = (Vector(target) - Vector(at)).to_track_quat('-Z', 'Y').to_euler()
        out = draft_dir
        out.mkdir(parents=True, exist_ok=True)
        render(camera, (900, 600), name + '.webp', 16)
    sys.exit(0)

if args.only in (None, 'foto'):
    render(bpy.data.objects['Foto'], (960, 540) if args.draft else (1920, 1080),
           'sala-foto.webp', 16 if args.draft else 40)
if args.only in (None, 'pano'):
    render(bpy.data.objects['Panorama'], (1536, 768) if args.draft else (8192, 4096),
           'sala.webp', 12 if args.draft else 20, 6_000_000)
    if not args.draft:
        mobile = bpy.data.images.load(str(out / 'sala.webp'))
        mobile.scale(4096, 2048)
        mobile.filepath_raw = str(out / 'sala-4096.webp')
        mobile.file_format = 'WEBP'
        mobile.save()
