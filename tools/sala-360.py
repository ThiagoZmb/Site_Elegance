"""Build and render the Elegance living room with Blender 5.2.
blender -b -Y --factory-startup --python-exit-code 1 --python tools/sala-360.py -- --draft
Omit --draft for delivery. Pass --assets to point at the scratchpad.
"""
import argparse
import base64
import math
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile

import bpy
import numpy as np
from mathutils import Matrix, Vector

parser = argparse.ArgumentParser()
parser.add_argument('--assets', type=Path, default=Path.home() /
                    'AppData/Local/Temp/claude/s/653321769814/scratchpad')
parser.add_argument('--draft', action='store_true')
parser.add_argument('--cpu', action='store_true')
parser.add_argument('--only', choices=('foto', 'pano', 'texturas', 'prancha'))
parser.add_argument('--tag', default='preview')
args = parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
CROP_LABELS = (
    'Painel de nogueira · lâminas espelhadas',
    'Nogueira · prateleira e frente de gaveta',
    'Nogueira · tampo da mesa de centro',
    'Sofá e almofada · trama e brilho difuso',
    'Tapete de juta · tranças e fibras',
    'Porcelanato acetinado',
    'Couro da cadeira de jantar',
    'Reboco fino',
    'Cerâmica esmaltada',
    'Alumínio preto microtexturizado',
    'Impressão abstrata em papel de algodão',
    'Jiboia · nervuras e translucidez',
)


def contact_sheet():
    """Compose unscaled 600 × 400 crops and Portuguese labels on Windows."""
    drawing = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$folder = $env:SALA_SHEET_WORK
$labels = Get-Content -Encoding UTF8 (Join-Path $folder 'labels.txt')
$bitmap = [Drawing.Bitmap]::new(2496, 1520)
$canvas = [Drawing.Graphics]::FromImage($bitmap)
$canvas.Clear([Drawing.Color]::FromArgb(32, 26, 22))
$canvas.TextRenderingHint = [Drawing.Text.TextRenderingHint]::AntiAliasGridFit
$ink = [Drawing.SolidBrush]::new([Drawing.Color]::FromArgb(247, 235, 219))
$card = [Drawing.SolidBrush]::new([Drawing.Color]::FromArgb(51, 41, 34))
$title = [Drawing.Font]::new('Georgia', 27)
$font = [Drawing.Font]::new('Segoe UI', 16)
$canvas.DrawString('Sala 360° · Detalhes dos materiais', $title, $ink, 24, 19)
for ($i = 0; $i -lt $labels.Count; $i++) {
    $x = [int](24 + 616 * ($i % 4))
    $y = [int](84 + 472 * [Math]::Floor($i / 4))
    $file = Join-Path $folder ('{0:00}.png' -f ($i + 1))
    $crop = [Drawing.Image]::FromFile($file)
    $bounds = [Drawing.Rectangle]::new($x, $y, 600, 400)
    $canvas.DrawImage($crop, $bounds, 0, 0, 600, 400, [Drawing.GraphicsUnit]::Pixel)
    $canvas.FillRectangle($card, $x, ($y + 400), 600, 48)
    $canvas.DrawString($labels[$i], $font, $ink, ($x + 14), ($y + 409))
    $crop.Dispose()
}
$bitmap.Save((Join-Path $folder 'sheet.png'), [Drawing.Imaging.ImageFormat]::Png)
$canvas.Dispose()
$bitmap.Dispose()
"""
    source = Path(tempfile.gettempdir())/'elegance-sala-360'/'texturas'
    with tempfile.TemporaryDirectory(prefix='sala360-sheet-') as scratch:
        work = Path(scratch)
        for index in range(1, len(CROP_LABELS) + 1):
            key = f'{index:02}'
            img = bpy.data.images.load(str(source/f'{key}.webp'))
            if tuple(img.size) != (600, 400):
                raise ValueError(f'Recorte inválido: {key}.webp')
            img.filepath_raw = str(work/f'{key}.png')
            img.file_format = 'PNG'
            img.save()
            bpy.data.images.remove(img)
        (work/'labels.txt').write_text('\n'.join(CROP_LABELS), encoding='utf-8')
        env = {**os.environ, 'SALA_SHEET_WORK': scratch}
        encoded = base64.b64encode(drawing.encode('utf-16-le')).decode('ascii')
        subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-EncodedCommand',
                        encoded], env=env, check=True)
        sheet = bpy.data.images.load(str(work/'sheet.png'))
        if tuple(sheet.size) != (2496, 1520):
            raise ValueError('Dimensões incorretas na prancha de materiais.')
        sheet.filepath_raw = str(Path(__file__).resolve().parents[1]/'dist'/'teste-360'/'texturas.webp')
        sheet.file_format = 'WEBP'
        sheet.save()
        bpy.data.images.remove(sheet)


if args.only == 'prancha':
    contact_sheet()
    sys.exit(0)

if bpy.app.autoexec_fail:
    print('Embedded scripts were blocked.')
bpy.context.preferences.filepaths.use_scripts_auto_execute = False
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
scene = bpy.context.scene
assets = args.assets / 'assets360'
rng = random.Random(95)


def surface(name, color, rough=.55, metallic=0, emission=0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    p = mat.node_tree.nodes.get('Principled BSDF')
    for key, value in [('Base Color', (*color, 1)), ('Roughness', rough),
                       ('Metallic', metallic), ('Emission Color', (*color, 1)),
                       ('Emission Strength', emission)]:
        p.inputs[key].default_value = value
    return mat


def shader(mat):
    return next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')


def node(mat, kind, inputs=()):
    n = mat.node_tree.nodes.new(kind)
    for key, value in inputs:
        if isinstance(value, bpy.types.NodeSocket):
            mat.node_tree.links.new(value, n.inputs[key])
        else:
            n.inputs[key].default_value = value
    return n


def math_node(mat, operation, a, b=0):
    n = node(mat, 'ShaderNodeMath', [(0, a), (1, b)])
    n.operation = operation
    return n.outputs[0]


def mix_color(mat, factor, a, b, mode='MIX'):
    n = node(mat, 'ShaderNodeMixRGB', [(0, factor), (1, a), (2, b)])
    n.blend_type = mode
    return n.outputs[0]


def noise(mat, coords, scale, detail=2):
    return node(mat, 'ShaderNodeTexNoise', [('Vector', coords), ('Scale', scale),
                                           ('Detail', detail)]).outputs['Fac']


def pbr(name, package, tint, size, strength=.5, roughness=(.25, .65), offset=(0, 0)):
    mat = surface(name, tint)
    uv = node(mat, 'ShaderNodeTexCoord').outputs['UV']
    coords = node(mat, 'ShaderNodeMapping', [('Vector', uv),
                  ('Scale', (1 / size[0], 1 / size[1], 1)), ('Location', (*offset, 0))])
    maps = {}
    for channel in ('Color', 'Roughness', 'NormalGL'):
        path = args.assets / 'tex2' / package / f'{package}_4K-JPG_{channel}.jpg'
        tex = node(mat, 'ShaderNodeTexImage', [('Vector', coords.outputs[0])])
        tex.image = bpy.data.images.load(str(path), check_existing=True)
        if channel != 'Color':
            tex.image.colorspace_settings.name = 'Non-Color'
        maps[channel] = tex.outputs['Color']
    color = mix_color(mat, 1, maps['Color'], (*tint, 1), 'MULTIPLY')
    rough = math_node(mat, 'MULTIPLY', maps['Roughness'], roughness[1] - roughness[0])
    normal = node(mat, 'ShaderNodeNormalMap', [('Strength', strength), ('Color', maps['NormalGL'])])
    for key, value in [('Base Color', color), ('Roughness', math_node(mat, 'ADD', rough, roughness[0])),
                       ('Normal', normal.outputs[0])]:
        mat.node_tree.links.new(value, shader(mat).inputs[key])
    return mat


def bump(mat, height, distance, strength=1):
    pin = shader(mat).inputs['Normal']
    inputs = [('Height', height), ('Distance', distance), ('Strength', strength)]
    if pin.is_linked:
        inputs.append(('Normal', pin.links[0].from_socket))
    mat.node_tree.links.new(node(mat, 'ShaderNodeBump', inputs).outputs[0], pin)


def rough_variation(mat, signal, low, high):
    scaled = math_node(mat, 'MULTIPLY', signal, high - low)
    mat.node_tree.links.new(math_node(mat, 'ADD', scaled, low), shader(mat).inputs['Roughness'])


def weave(mat, coords):
    uv = node(mat, 'ShaderNodeSeparateXYZ', [(0, coords)])
    drift = math_node(mat, 'MULTIPLY', noise(mat, coords, 37, 3), .84)
    across = math_node(mat, 'ADD', math_node(mat, 'MULTIPLY', uv.outputs['Y'], math.tau / .010), drift)
    along = math_node(mat, 'MULTIPLY', uv.outputs['X'], math.tau / .021)
    course = math_node(mat, 'FLOOR', math_node(mat, 'DIVIDE', across, math.tau))
    phase = math_node(mat, 'ADD', along, math_node(mat, 'MULTIPLY', course, math.pi))
    warp = math_node(mat, 'MULTIPLY', math_node(mat, 'SINE', phase), .75)
    plait = math_node(mat, 'COSINE', math_node(mat, 'ADD', across, warp))
    twist = math_node(mat, 'COSINE', math_node(mat, 'ADD', phase, across))
    fiber = noise(mat, coords, 1250, 3)
    return math_node(mat, 'ADD', math_node(mat, 'MULTIPLY', plait, .27),
                     math_node(mat, 'ADD', math_node(mat, 'MULTIPLY', twist, .19),
                               math_node(mat, 'MULTIPLY', fiber, .26)))


plaster = pbr('Reboco cal quente', 'Plaster001', (.78,.70,.60), (3.1,2.9), .42, (.63,.91))
ceiling = surface('Teto marfim', (.72,.67,.59))
stone = pbr('Porcelanato acetinado', 'Concrete034', (.80,.76,.69), (2.7,2.45), .13, (.23,.50))
stone_base = shader(stone).inputs['Base Color']
stone_color = mix_color(stone, .28, stone_base.links[0].from_socket, (.43,.39,.33,1))
stone.node_tree.links.new(stone_color, stone_base)
shader(stone).inputs['Coat Weight'].default_value = .29
shader(stone).inputs['Coat Roughness'].default_value = .31
walnut = pbr('Nogueira acetinada', 'Wood027', (1.49,1.34,1.24),
             (2.3,1.41), .13, (.30,.59), offset=(.46,.43))
wallwood = pbr('Nogueira vertical', 'Wood027', (1.62,1.43,1.32),
               (3.08,2.1), .11, (.33,.59))
black = surface('Alumínio preto microtexturizado', (.026,.022,.018), .29, .73)
bronze = surface('Latão escovado', (.31,.148,.056), .30, .72)
for metal in (black, bronze):
    finish_noise = noise(metal, node(metal,'ShaderNodeTexCoord').outputs['Object'], 1800)
    rough_variation(metal, finish_noise, .23, .46)
    bump(metal, finish_noise, .000045)
led = surface('Difusor LED 2700 K', (1,.54,.22), .35, emission=5)
rug = pbr('Trama de juta', 'Carpet016', (.76,.52,.28), (.49,.41), .52, (.58,.88))
rug_uv = node(rug, 'ShaderNodeTexCoord').outputs['UV']
braid = weave(rug, rug_uv)
bump(rug, braid, .00125)
rug_base = shader(rug).inputs['Base Color']
rug_color = mix_color(rug, 1, rug_base.links[0].from_socket,
                      math_node(rug, 'ADD', braid, .70), 'MULTIPLY')
rug.node_tree.links.new(rug_color, rug_base)
linen = pbr('Bouclé creme', 'Fabric062', (1.04,.94,.78), (.24,.23), .71, (.51,.78))
shader(linen).inputs['Sheen Weight'].default_value = .45
ochre = pbr('Almofada em linho caramelo', 'Fabric062', (.85,.45,.22), (.19,.17), .65, (.51,.78))
shader(ochre).inputs['Sheen Weight'].default_value = .31


def finish(obj, mat, edge=0):
    obj.data.materials.append(mat)
    if edge:
        mod = obj.modifiers.new('Raios de fabricação', 'BEVEL')
        mod.width, mod.segments = edge, 3
        obj.modifiers.new('Normais ponderadas', 'WEIGHTED_NORMAL')
    return obj


def metric_uv(obj, transform=None, vertical=False, mirror=1, offset=(0,0)):
    data = obj.data
    layer = data.uv_layers.active or data.uv_layers.new()
    transform = transform if transform is not None else Matrix.Identity(4)
    points = [transform @ vertex.co for vertex in data.vertices]
    for poly in data.polygons:
        normal = (transform.to_3x3() @ poly.normal)
        axis = max(range(3), key=lambda index: abs(normal[index]))
        # Match the grain direction on the two large faces and on the edge band.
        u_axis, v_axis = ((1, 2), (0, 2), (0, 1))[axis]
        if vertical and axis != 2:
            u_axis, v_axis = v_axis, u_axis
        if obj.name == 'Rodapé Leste' and axis == 2:
            u_axis, v_axis = v_axis, u_axis
        for index in poly.loop_indices:
            co = points[data.loops[index].vertex_index]
            layer.data[index].uv = (co[u_axis] + offset[0], mirror * co[v_axis] + offset[1])


def textile_uv(obj):
    # Preserve the fabric islands and their warp direction while converting UV
    # density to the physical area of this resized asset.
    data = obj.data
    uv = data.uv_layers.active.data
    data.calc_loop_triangles()
    uv_area = 0
    surface_area = 0
    for tri in data.loop_triangles:
        a, b, c = (uv[i].uv for i in tri.loops)
        u, v, w = (obj.matrix_world @ data.vertices[i].co for i in tri.vertices)
        uv_area += abs((b-a).cross(c-a))
        surface_area += (v-u).cross(w-u).length
    if uv_area > 0:
        scale = math.sqrt(surface_area / uv_area)
        for loop in uv:
            loop.uv *= scale


def upholstery_mask(data, transform):
    # The supplied chair packs the back, seat and four separate legs into one slot.
    if 'Couro' in data.attributes:
        return
    parent = list(range(len(data.vertices)))

    def root(index):
        while index != parent[index]:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    for edge in data.edges:
        a, b = edge.vertices
        parent[root(a)] = root(b)
    leg_roots = {root(v.index) for v in data.vertices if (transform @ v.co).z < .10}
    attr = data.attributes.new('Couro', 'FLOAT', 'POINT')
    attr.data.foreach_set('value', [float(root(v.index) not in leg_roots) for v in data.vertices])


def slab(name, center, size, mat, edge=.004):
    bpy.ops.mesh.primitive_cube_add(size=1, location=center)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if name == 'Painel do jantar':
        panel = round((center[0] + 2.92) / .461)
        metric_uv(obj, vertical=True, mirror=-1 if panel % 2 else 1,
                  offset=(1.46 + .039 * (panel // 2), .28 + .461 * (panel // 2)))
    elif mat in (wallwood, walnut, stone, plaster, rug):
        vertical = mat == wallwood or name.startswith(('Ripas', 'Batente', 'Moldura'))
        offset = (0,0) if mat == rug else (center[0] * .23 + center[1] * .29, center[2] * .41)
        metric_uv(obj, vertical=vertical, offset=offset)
    return finish(obj, mat, edge)


def mesh(name, points, faces, mat, uv=None):
    data = bpy.data.meshes.new(name)
    data.from_pydata(points, [], faces)
    data.update()
    if uv:
        layer = data.uv_layers.new()
        for loop in data.loops:
            layer.data[loop.index].uv = uv[loop.vertex_index]
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    return finish(obj, mat)


def area(name, at, direction, power, color, width, height):
    data = bpy.data.lights.new(name, 'AREA')
    data.energy, data.color = power, color
    data.shape, data.size, data.size_y = 'RECTANGLE', width, height
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = at
    obj.rotation_euler = Vector(direction).to_track_quat('-Z', 'Y').to_euler()
    return obj


prototypes = {}
material_variants = {}


def imported_finish(key, original):
    variant = (key, original.name)
    if variant in material_variants:
        return material_variants[variant]
    mat = original.copy()
    material_variants[variant] = mat
    p = next((n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if p is None:
        return mat
    position = node(mat, 'ShaderNodeNewGeometry').outputs['Position']
    if key == 'dining_chair_02':
        leather_mask = node(mat, 'ShaderNodeAttribute')
        leather_mask.attribute_name = 'Couro'
        upper = leather_mask.outputs['Fac']
        base = p.inputs['Base Color']
        original_color = base.links[0].from_socket if base.is_linked else tuple(base.default_value)
        pores = noise(mat, position, 970, 3)
        grain = mix_color(mat, pores, (.115,.049,.026,1), (.21,.111,.060,1))
        mat.node_tree.links.new(mix_color(mat, upper, original_color, grain), base)
        roughness = p.inputs['Roughness']
        original_roughness = roughness.links[0].from_socket if roughness.is_linked else roughness.default_value
        leather = math_node(mat, 'ADD', .30, math_node(mat, 'MULTIPLY', pores, .26))
        blend = node(mat, 'ShaderNodeMix', [(0, upper), (2, original_roughness), (3, leather)])
        blend.data_type = 'FLOAT'
        mat.node_tree.links.new(blend.outputs[0], roughness)
        bump(mat, math_node(mat, 'MULTIPLY', upper, pores), .00019)
    else:
        glaze = noise(mat, position, 47, 3)
        roughness = p.inputs['Roughness']
        original_roughness = roughness.links[0].from_socket if roughness.is_linked else roughness.default_value
        variation = math_node(mat, 'MULTIPLY', glaze, .16)
        original_roughness = math_node(mat, 'MULTIPLY', original_roughness, .79)
        mat.node_tree.links.new(math_node(mat, 'ADD', original_roughness, variation), roughness)
        bump(mat, noise(mat, position, 830), .000095, .5)
    return mat


def model(key, at, size=None, yaw=0, tilt=0, match='', material=None):
    if (key, match) not in prototypes:
        with bpy.data.libraries.load(str(assets / key / (key+'.blend'))) as (src, dst):
            dst.objects = [name for name in src.objects if match in name]
        objects = [obj for obj in dst.objects if obj and obj.type == 'MESH']
        transforms = [(obj.data, obj.matrix_basis.copy()) for obj in objects]
        prototypes[key, match] = transforms
    transforms = prototypes[key, match]
    rotation = Matrix.Rotation(yaw, 4, 'Z') @ Matrix.Rotation(tilt, 4, 'Y')
    points = [rotation @ matrix @ v.co for data, matrix in transforms for v in data.vertices]
    lo = Vector(map(min, zip(*points)))
    hi = Vector(map(max, zip(*points)))
    center = (lo + hi) / 2
    center.z = lo.z
    if isinstance(size, tuple):
        # Dimensions refer to the asset before yaw.
        raw = [matrix @ v.co for data, matrix in transforms for v in data.vertices]
        ext = [max(axis)-min(axis) for axis in zip(*raw)]
        scale = [target/span for target, span in zip(size, ext)]
        rotation = rotation @ Matrix.Diagonal((*scale, 1))
        points = [rotation @ matrix @ v.co for data, matrix in transforms for v in data.vertices]
        lo, hi = Vector(map(min, zip(*points))), Vector(map(max, zip(*points)))
        center = (lo + hi) / 2
        center.z = lo.z
    else:
        scale = size/(hi.z-lo.z) if size is not None else 1
        rotation = Matrix.Scale(scale, 4) @ rotation
        center *= scale
    transform = Matrix.Translation(Vector(at)-center) @ rotation
    for data, matrix in transforms:
        obj = bpy.data.objects.new(data.name, data)
        scene.collection.objects.link(obj)
        obj.matrix_world = transform @ matrix
        if material:
            obj.data = data.copy()
            if material in (linen, ochre) and obj.data.uv_layers.active:
                textile_uv(obj)
            else:
                metric_uv(obj, Matrix.Rotation(-yaw, 4, 'Z') @ obj.matrix_world)
            for slot in obj.material_slots:
                if 'fringe' not in slot.material.name:
                    slot.link = 'OBJECT'
                    slot.material = material
        elif key.startswith('ceramic_vase') or key == 'dining_chair_02':
            if key == 'dining_chair_02':
                upholstery_mask(data, obj.matrix_world)
            for slot in obj.material_slots:
                if slot.material and slot.material.use_nodes:
                    original = slot.material
                    slot.link = 'OBJECT'
                    slot.material = imported_finish(key, original)


# The balcony is on the west wall. All measurements are in metres.
slab('Contrapiso', (0,0,-.108), (6.8,6.5,.19), surface('Rejunte',(.31,.26,.20)))
for row in range(7):
    for col in range(7):
        slab('Porcelanato 95 cm',((col-3)*.95,(row-3)*.95,-.009),
             (.948,.948,.018),stone,.001)
slab('Teto', (0,0,2.87), (6.8,6.5,.16), ceiling)
slab('Parede estante', (0,3.09,1.4), (6.7,.18,2.8), plaster)
slab('Parede leste', (3.26,0,1.4), (.16,6.3,2.8), plaster)
slab('Parede sul', (0,-3.09,1.4), (6.7,.18,2.8), plaster)
slab('Ombreira sul', (-3.26,-2.61,1.4), (.17,.98,2.8), plaster)
slab('Ombreira norte', (-3.26,2.77,1.4), (.17,.63,2.8), plaster)
slab('Verga varanda', (-3.26,.17,2.70), (.17,4.62,.20), plaster)
for y in (-2.12,-.99,.16,1.31,2.46):
    slab('Montante da esquadria', (-3.235,y,1.31), (.075,.056,2.61), black)
for z in (.028,2.59):
    slab('Trilho da esquadria', (-3.235,.17,z), (.11,4.65,.047), black)
slab('Laje da varanda', (-4,.15,-.095), (1.55,4.72,.18), stone)
slab('Corrimão', (-4.74,.15,1.035), (.065,4.70,.055), black)
for y in (-2.15,-1.02,.15,1.32,2.47):
    slab('Montante guarda-corpo', (-4.74,y,.51), (.036,.039,1.04), black)

for i in range(7):
    slab('Painel do jantar', (-3.15+i*.461+.23,2.975,1.395), (.457,.045,2.79), wallwood)
area('Rasgo âmbar no painel', (-1.6,2.83,2.754), (0,.35,-1), 30, (1,.61,.34), 2.98,.04)
for x,y,n in [(3.159,0,'Leste'),(0,-2.985,'Sul')]:
    dims = (.023,6,.086) if n == 'Leste' else (6.3,.023,.086)
    slab('Rodapé '+n,(x,y,.043),dims,walnut)

# Full-height textile, with open central spans.
curtain = pbr('Linho translúcido', 'Fabric062', (.95,.84,.68), (.17,.19), .42)
nodes, links = curtain.node_tree.nodes, curtain.node_tree.links
mix = nodes.new('ShaderNodeMixShader')
mix.inputs[0].default_value = .34
links.new(nodes.get('Principled BSDF').outputs[0], mix.inputs[1])
translucent = nodes.new('ShaderNodeBsdfTranslucent')
translucent.inputs[0].default_value = (.81,.68,.51,1)
links.new(translucent.outputs[0], mix.inputs[2])
links.new(mix.outputs[0], nodes.get('Material Output').inputs[0])
for start,end in [(-2.22,-1.81),(1.49,2.68)]:
    rows, cols = 28, 152
    points, uv, faces = [], [], []
    for j in range(rows+1):
        v = j/rows
        for i in range(cols+1):
            u = i/cols
            y = start+(end-start)*u
            wave = math.sin(y*105 + (.3+u)*math.sin(v*4))
            x = -3.105 + (.028 + .018*(1-v))*wave + .025*math.sin(y*28+v*2)
            points.append((x,y,.024+2.722*v+.008*math.cos(y*105)*(1-v)**10))
            uv.append(((end-start)*u, 2.722*v))
            if i and j:
                n = j*(cols+1)+i
                faces.append((n-cols-2,n-cols-1,n,n-1))
    obj = mesh('Cortina wave', points, faces, curtain, uv)
    for face in obj.data.polygons:
        face.use_smooth = True

# Evidence, three bays with continuous front/back extrusions and recessed diffusers.
left, bay, front, back = .13,.994,2.48,2.935
levels = (.475,1.030,1.585,2.140,2.695)
for i in range(4):
    x = left + i*bay
    for y in (front, back):
        slab('Evidence · perfil 28 × 32 mm', (x,y,1.383), (.028,.032,2.762), black,.0022)
        slab('Evidence · sapata', (x,y,.012), (.03,.036,.023),black,.001)
    for z in levels:
        slab('Evidence · travessa lateral', (x,(front+back)/2,z-.024),(.025,.45,.024), black,.0015)
for i in range(3):
    x = left+(i+.5)*bay
    slab('Evidence · caixa inferior', (x,2.727,.257),(.956,.427,.414),walnut,.009)
    slab('Evidence · frente de gaveta', (x,2.49,.269),(.955,.025,.379),walnut,.004)
    slab('Evidence · rodapé recuado', (x,2.73,.055),(.93,.374,.072),black,.003)
    for j,z in enumerate(levels):
        slab('Evidence · prateleira', (x,2.709,z-.020),(.963,.463,.04),walnut,.004)
        if j:
            slab('Evidence · canal LED', (x,2.846,z-.041),(.914,.024,.011),black,.0015)
            slab('Evidence · difusor LED', (x,2.846,z-.047),(.894,.012,.003),led,.0007)
            area('Evidence · luz linear', (x,2.846,z-.050), (0,.22,-1),
                 2.22, (1,.52,.23),.895,.024)


def books(x, y, z, upright=False):
    for n, cover in enumerate(('02','13','15','35','47') if upright else ('36','37','51')):
        match = 'book_hardcover_01_cover'+cover
        if upright:
            model('decorative_book_set_01',(x+n*.042,y,z),.215+n*.012,
                  yaw=.04*(n-2),match=match)
        else:
            model('decorative_book_set_01',(x+.008*n,y,z+n*.024),
                  size=(.024,.158,.238),yaw=.05*n,tilt=math.pi/2,match=match)


def leaf_finish(color):
    mat = surface('Folha viva · jiboia', color, .43)
    uv = node(mat, 'ShaderNodeTexCoord').outputs['UV']
    xy = node(mat, 'ShaderNodeSeparateXYZ', [(0, uv)])
    u, v = xy.outputs['X'], xy.outputs['Y']
    center = math_node(mat, 'ABSOLUTE', math_node(mat, 'SUBTRACT', v, .5))
    rib = math_node(mat, 'LESS_THAN', center, .024)
    branch = math_node(mat, 'SUBTRACT', u, math_node(mat, 'MULTIPLY', center, .61))
    branch = math_node(mat, 'MULTIPLY', branch, math.tau * 7)
    veins = math_node(mat, 'GREATER_THAN', math_node(mat, 'COSINE', branch), .974)
    veins = math_node(mat, 'MAXIMUM', rib, math_node(mat, 'MULTIPLY', veins, .32))
    fine = noise(mat, uv, 96, 3)
    patches = noise(mat, uv, 5.7, 3)
    ground = mix_color(mat, patches, (*(value * .55 for value in color), 1),
                       (*(value * 1.53 for value in color), 1))
    pigment = mix_color(mat, veins, ground, (.19,.25,.066,1))
    mat.node_tree.links.new(pigment, shader(mat).inputs['Base Color'])
    rough_variation(mat, fine, .32, .57)
    bump(mat, veins, .00022)
    shader(mat).inputs['Coat Weight'].default_value = .16
    trans = node(mat, 'ShaderNodeBsdfTranslucent', [('Color', pigment)])
    mix = node(mat, 'ShaderNodeMixShader', [(0, .19), (1, shader(mat).outputs[0]), (2, trans.outputs[0])])
    mat.node_tree.links.new(mix.outputs[0], mat.node_tree.nodes['Material Output'].inputs[0])
    return mat


def vine(x, y, z, length):
    model('ceramic_vase_02',(x,y,z),.145)
    leaf = [leaf_finish(c) for c in
            ((.073,.126,.023),(.105,.169,.032),(.047,.085,.017))]
    for branch in range(7):
        reach = length*rng.uniform(.40,1)
        drift = rng.uniform(-.16,.16)
        pts = [(x+drift*t+.035*math.sin(branch+7*t), y-.27*t,
                z+.14+.09*math.sin(math.pi*t)-reach*t*t)
               for t in [j/11 for j in range(12)]]
        stem = bpy.data.curves.new('Ramo','CURVE')
        stem.dimensions, stem.bevel_depth = '3D',.0015
        spline = stem.splines.new('POLY')
        spline.points.add(len(pts)-1)
        for point, co in zip(spline.points,pts):
            point.co = (*co,1)
        obj = bpy.data.objects.new('Ramo',stem)
        scene.collection.objects.link(obj)
        obj.data.materials.append(leaf[1])
        for n,(px,py,pz) in enumerate(pts[1:]):
            s = rng.uniform(.045,.087)
            dx = (-1)**n*s*rng.uniform(.68,1)
            mesh('Folha de jiboia', [(px,py,pz),(px+.32*dx,py-.024,pz-.02),
                 (px+.63*dx,py-.026,pz-.002),(px+dx,py-.051,pz-.041),
                 (px+.54*dx,py-.013,pz-.056),(px+.29*dx,py+.004,pz-.034)],
                 [(0,1,2),(1,3,2),(1,4,3),(0,5,1),(1,5,4)],rng.choice(leaf),
                 [(0,.5),(.38,.5),(.62,.98),(1,.5),(.64,0),(.24,.10)])


vine(.40,2.61,levels[3],.73)
vine(1.84,2.63,levels[1],.43)
books(.68,2.72,levels[2],True)
books(1.57,2.72,levels[2])
books(1.37,2.70,levels[1])
model('ceramic_vase_04',(2.91,2.73,levels[2]),.19)
model('wooden_bowl_01',(.98,2.72,levels[2]),.065)
books(.63,2.72,levels[0])
books(2.79,2.70,levels[0])
books(2.91,2.71,levels[3])
for key,x,z,h in [('ceramic_vase_01',.66,levels[1],.35),
                  ('ceramic_vase_02',1.65,levels[3],.34),
                  ('ceramic_vase_04',1.67,levels[0],.30),
                  ('ceramic_vase_03',2.66,levels[2],.28),
                  ('wooden_bowl_01',2.60,levels[1],.104),
                  ('wooden_bowl_01',2.58,levels[3],.082)]:
    model(key,(x,2.704,z),h)

# A woven throw crosses the outside arm and falls under its own weight.
throw = pbr('Manta de linho', 'Fabric062', (.69,.53,.37), (.18,.22), .63)
profile = [(-1.31,.56),(-1.43,.70),(-1.54,.765),(-1.63,.752),
           (-1.70,.694),(-1.731,.56),(-1.737,.38),(-1.76,.19)]
points, uv, faces = [], [], []
rows, cols = 70, 42
for j in range(rows+1):
    v = j/rows
    pos = v*(len(profile)-1)
    k = min(int(pos),len(profile)-2)
    t = pos-k
    a,b,c,d = (Vector(profile[max(0,k-1)]),Vector(profile[k]),
               Vector(profile[k+1]),Vector(profile[min(len(profile)-1,k+2)]))
    y,z = .5*(2*b+(-a+c)*t+(2*a-5*b+4*c-d)*t*t+(-a+3*b-3*c+d)*t**3)
    for i in range(cols+1):
        u = i/cols
        folds = math.sin(u*33+v*3)*(.005+.012*v)
        points.append((-2.12 + (u-.5)*(.48+.07*v),y-folds*v,z+folds*(1-.68*v)))
        uv.append((.52*u, 1.08*v))
        if i and j:
            n = j*(cols+1)+i
            faces.append((n-cols-2,n-cols-1,n,n-1))
cloth = mesh('Manta sobre o braço',points,faces,throw,uv)
for face in cloth.data.polygons:
    face.use_smooth = True
cloth.modifiers.new('Espessura do tecido','SOLIDIFY').thickness = .0025

model('sofa_03',(-2.33,-.36,.011),(2.70,.98,.93),yaw=math.pi/2,material=linen)
model('throw_pillows_01',(-2.245,-.61,.445),(.43,.44,.205),yaw=-.10,
      tilt=1.32,match='pillow01',material=ochre)
slab('Tapete de juta',(-.91,-.65,.009),(3.83,2.98,.017),rug,.008)
model('coffee_table_round_01',(-.51,-.49,.018),(1.28,1.28,.395),material=walnut)
model('potted_plant_04',(-.72,-.37,.413),.29)
books(-.31,-.58,.413)
model('wooden_bowl_01',(-.18,-.29,.413),.055)
model('round_wooden_table_01',(-1.80,1.86,0),(1.26,1.26,.76),material=walnut)
for x,y,a in [(-2.59,1.83,-math.pi/2),(-.99,1.83,math.pi/2),(-1.8,1.04,0),(-1.8,2.63,math.pi)]:
    model('dining_chair_02',(x,y,0),.88,yaw=a)
model('potted_plant_04',(-1.80,1.86,.76),.30)
model('potted_plant_02',(2.53,-2.24,0),.93)
model('modern_coffee_table_01',(1.72,-2.67,0),(1.20,.50,.46),material=walnut)
model('ceramic_vase_03',(1.58,-2.67,.46),.34)


def cylinder(name, at, radius, depth, mat):
    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=radius, depth=depth, location=at)
    obj = bpy.context.object
    obj.name = name
    return finish(obj,mat,.0015)


def print_texture(index):
    # Ink shapes are authored in paper coordinates. Grain perturbs the boundaries
    # so the overlapping pigment reads as printed ink at close range.
    size = 1024
    y, x = np.mgrid[0:1:complex(size), 0:1:complex(size)].astype(np.float32)
    generator = np.random.default_rng(79 + index)
    grain = generator.normal(0, .012, (size, size)).astype(np.float32)
    paper = np.empty((size, size, 4), dtype=np.float32)
    paper[:,:,:3] = np.array([.76,.66,.51]) + grain[:,:,None]
    paper[:,:,3] = 1
    if index:
        x = 1 - x
    x = x + .006*np.sin(38*y) + .003*np.cos(79*y)
    y = y + .006*np.cos(33*x)
    shapes = [
        (((x-.40)/.27)**2 + ((y-.60)/.29)**2 - 1, (.48,.22,.11), .92),
        (np.maximum(np.abs(x-.63)-.115, np.abs(y-.48)-.31), (.21,.17,.13), .88),
        (np.abs(((x-.58)/.30)**2 + ((y-.52)/.25)**2 - 1)-.053, (.81,.54,.28), .92),
        (np.maximum(np.abs(y-.28-.13*np.sin(5*x))-.040, np.abs(x-.46)-.34), (.28,.35,.25), .89),
    ]
    for field, pigment, opacity in shapes:
        ink = (np.clip(.5 - 82*(field + grain*.22), 0, 1) * opacity)[:,:,None]
        paper[:,:,:3] = paper[:,:,:3]*(1-ink) + (np.array(pigment) + grain[:,:,None])*ink
    img = bpy.data.images.new(f'Pigmento sobre papel {index + 1}', size, size, alpha=True)
    img.pixels.foreach_set(paper.ravel())
    img.update()
    return img


# Retain the existing paper, frame and raised shapes. All surfaces share print coordinates.
for index, (x,z,width,height) in enumerate([(-1.35,1.59,.70,.96),(.55,1.61,1.10,.80)]):
    y = 2.935 if x < 0 else -2.975
    side = -1 if x < 0 else 1
    paper = surface('Impressão abstrata em papel de algodão', (.76,.66,.51), .79)
    anchor = bpy.data.objects.new('Coordenadas da impressão', None)
    anchor.location = (x-(width-.044)/2, y, z-(height-.044)/2)
    anchor.scale = (width-.044, 1, height-.044)
    scene.collection.objects.link(anchor)
    tc = node(paper, 'ShaderNodeTexCoord')
    tc.object = anchor
    axes = node(paper, 'ShaderNodeSeparateXYZ', [(0, tc.outputs['Object'])])
    uv = node(paper, 'ShaderNodeCombineXYZ', [('X', axes.outputs['X']), ('Y', axes.outputs['Z'])])
    print_map = node(paper, 'ShaderNodeTexImage', [('Vector', uv.outputs[0])])
    print_map.image = print_texture(index)
    print_map.extension = 'EXTEND'
    paper.node_tree.links.new(print_map.outputs['Color'], shader(paper).inputs['Base Color'])
    bump(paper, noise(paper, uv.outputs[0], 680), .00012)
    slab('Moldura de nogueira',(x,y,z),(width,.035,height),walnut)
    slab('Papel',(x,y+side*.021,z),(width-.044,.006,height-.044),paper,.001)
    for k in range(3):
        h = height*(.19+.108*k)
        line = [(x+width*(i/40-.5)*.825,y+side*(.026+.001*k),
                 z-height*.37) for i in (0,40)]
        line += [(x+width*(i/40-.5)*.825,y+side*(.026+.001*k),
                  z+h-height*.22+.028*math.sin(i*.19+k)+.011*math.cos(i*.69+k))
                 for i in range(40,-1,-1)]
        mesh('Relevo pigmentado',line,[tuple(range(len(line)))],paper)
slab('Batente da entrada',(-2.06,-2.966,1.177),(1.06,.05,2.354),walnut)
slab('Porta de entrada',(-2.06,-2.936,1.153),(.976,.047,2.293),wallwood)
slab('Espelho da maçaneta',(-1.657,-2.900,1.06),(.053,.021,.137),bronze,.003)
slab('Maçaneta',(-1.709,-2.879,1.08),(.14,.041,.021),bronze,.004)
for i in range(13):
    slab('Ripas do hall',(3.153,-2.86+i*.075,1.39),(.061,.031,2.78),walnut,.003)

cylinder('Canopla',(-1.8,1.86,2.775),.065,.035,bronze)
cylinder('Haste',(-1.8,1.86,2.343),.008,.86,bronze)
cylinder('Pendente',(-1.8,1.86,1.905),.254,.072,bronze)
cylinder('Difusor',(-1.8,1.86,1.868),.236,.008,led)
area('Luz sobre jantar',(-1.8,1.86,1.854),(0,0,-1),33,(1,.62,.36),.36,.36)

# Distant residential blocks sit below the apartment. Windows are instanced
# from one recessed facade mesh per building, with varied glass reflectance.
city_rng = random.Random(17)
glass_colors = [surface('Vidro urbano',c,.27,.23) for c in
                ((.15,.19,.21),(.22,.26,.29),(.32,.37,.41),(.08,.11,.13))]
facades = [surface('Concreto urbano',c,.76, emission=.20) for c in
           ((.66,.62,.54),(.72,.72,.68),(.49,.48,.43),(.61,.57,.49))]
for row, dx in enumerate((26,42,65,96)):
    for by in range(-5,6):
        x = -dx+city_rng.uniform(-5,3)
        y = by*(7+2*row)+city_rng.uniform(-2,2)
        top = city_rng.uniform(-9,2.2)+.3*row
        h, w, depth = city_rng.uniform(14,23), city_rng.uniform(4,9), city_rng.uniform(5,9)
        wall = city_rng.choice(facades)
        slab('Bloco residencial',(x,y,top-h/2),(depth,w,h),wall,0)
        slab('Platibanda',(x,y,top+.08),(depth+.16,w+.14,.18),wall,0)
        vertices, faces, indices = [], [], []
        for floor in range(int(h/2.4)):
            z = top-1.4-floor*2.4
            for col in range(int(w/1.45)):
                yy = y-w/2+.85+col*1.45
                xx = x+depth/2+.012
                start = len(vertices)
                vertices += [(xx,yy-.4,z-.46),(xx,yy+.4,z-.46),
                             (xx,yy+.4,z+.46),(xx,yy-.4,z+.46)]
                faces.append(tuple(range(start,start+4)))
                indices.append(city_rng.randrange(len(glass_colors)))
        windows = mesh('Janelas residenciais',vertices,faces,glass_colors[0])
        for glass in glass_colors[1:]:
            windows.data.materials.append(glass)
        for face,index in zip(windows.data.polygons,indices):
            face.material_index = index
slab('Terreno da cidade',(-70,0,-25),(180,175,.10),
     surface('Solo urbano',(.26,.27,.22)),0)

# The HDRI supplies sky and exterior fill. The area models
# the broad, sun-warmed opening and remains invisible to camera rays.
world = bpy.data.worlds.new('Varanda · Kloofendal')
scene.world = world
world.use_nodes = True
nodes, links = world.node_tree.nodes, world.node_tree.links
env = nodes.new('ShaderNodeTexEnvironment')
env.image = bpy.data.images.load(str(assets/'hdri/kloofendal_48d_partly_cloudy_puresky.hdr'))
coords = nodes.new('ShaderNodeTexCoord')
rotate = nodes.new('ShaderNodeVectorRotate')
rotate.rotation_type = 'Z_AXIS'
rotate.inputs['Angle'].default_value = 1.7
links.new(coords.outputs['Generated'], rotate.inputs['Vector'])
links.new(rotate.outputs[0], env.inputs[0])
bg = nodes.get('Background')
links.new(env.outputs[0], bg.inputs[0])
bg.inputs[1].default_value = .44
area('Varanda · luz difusa',(-3.47,.16,1.49),(1,.15,-.22),440,(1,.84,.67),4.48,2.39)
sun = bpy.data.lights.new('Sol baixo', 'SUN')
sun.energy, sun.angle, sun.color = 1.2, math.radians(5), (1,.76,.49)
obj = bpy.data.objects.new(sun.name,sun)
scene.collection.objects.link(obj)
obj.rotation_euler = Vector((1,.40,-.49)).to_track_quat('-Z','Y').to_euler()

scene.render.engine = 'CYCLES'
scene.cycles.max_bounces = 8
scene.cycles.diffuse_bounces = 5
scene.cycles.transparent_max_bounces = 8
scene.cycles.use_denoising = True
scene.cycles.adaptive_threshold = .036
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Medium High Contrast'
scene.view_settings.exposure = .42
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'WEBP'
scene.render.image_settings.color_mode = 'RGB'
scene.cycles.tile_size = 1024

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
        print('HIP unavailable:', error, flush=True)

out = (Path(tempfile.gettempdir())/'elegance-sala-360' if args.draft else
       Path(__file__).resolve().parents[1]/'dist'/'teste-360')
out.mkdir(parents=True, exist_ok=True)


def render(kind, pos, size, filename, target=None, lens=24, samples=None):
    camera = bpy.data.cameras.new(kind)
    obj = bpy.data.objects.new(kind, camera)
    scene.collection.objects.link(obj)
    obj.location = pos
    if target:
        obj.rotation_euler = (Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()
        camera.lens = lens
    else:
        obj.rotation_euler = (math.pi/2,0,0)
        camera.type = 'PANO'
        camera.panorama_type = 'EQUIRECTANGULAR'
    scene.camera = obj
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.cycles.samples = samples or (10 if args.draft else (36 if target else 24))
    quality = 90
    path = out/filename
    scene.render.filepath = str(path)
    scene.render.image_settings.quality = quality
    print('Rendering', kind, size, scene.cycles.device, flush=True)
    try:
        bpy.ops.render.render()
    except RuntimeError:
        if scene.cycles.device != 'GPU':
            raise
        print('HIP render failed, retrying on CPU.', flush=True)
        scene.cycles.device = 'CPU'
        bpy.ops.render.render()
    while True:
        bpy.data.images['Render Result'].save_render(str(path), scene=scene)
        if target or path.stat().st_size < 6_000_000:
            break
        if quality <= 5:
            raise RuntimeError('WebP exceeded the 6 MB panorama budget.')
        quality -= 5
        scene.render.image_settings.quality = quality


if args.only in (None, 'foto'):
    render('Foto',(.10,-2.90,1.25),(768,432) if args.draft else (1920,1080),
           args.tag+'-foto.webp' if args.draft else 'sala-foto.webp',(-.41,2.87,1.13))
if args.only in (None, 'pano'):
    render('Panorama',(.63,-.09,1.62),(1152,576) if args.draft else (8192,4096),
           args.tag+'-pano.webp' if args.draft else 'sala.webp',
           samples=10 if args.draft else 20)





    if not args.draft:
        mobile = bpy.data.images.load(str(out/'sala.webp'))
        mobile.scale(4096, 2048)
        mobile.filepath_raw = str(out/'sala-4096.webp')
        mobile.file_format = 'WEBP'
        mobile.save()
        bpy.data.images.remove(mobile)

if args.only == 'texturas':
    crops = [
        ('01', (-2.20,2.34,1.91), (-2.22,2.95,1.91), 42),
        ('02', (1.60,1.54,.81), (1.60,2.50,.37), 68),
        ('03', (.37,-.99,.67), (-.51,-.49,.39), 49),
        ('04', (-1.12,-.68,.80), (-2.21,-.65,.60), 60),
        ('05', (-.89,-1.04,.58), (-1.28,-1.31,.018), 50),
        ('06', (1.55,-.89,.60), (1.49,-1.42,.0), 46),
        ('07', (-.40,1.24,.79), (-1.02,1.79,.55), 43),
        ('08', (2.65,.15,1.55), (3.18,.17,1.56), 54),
        ('09', (2.48,1.91,1.74), (2.85,2.67,1.72), 62),
        ('10', (1.14,1.80,1.55), (1.124,2.48,1.57), 66),
        ('11', (.55,-1.10,1.60), (.55,-2.95,1.61), 51),
        ('12', (.47,1.84,2.00), (.41,2.42,1.96), 60),
    ]
    out = Path(tempfile.gettempdir())/'elegance-sala-360'/'texturas'
    out.mkdir(parents=True, exist_ok=True)
    for key, pos, target, lens in crops:
        render('Detalhe '+key, pos, (600, 400), key+'.webp', target, lens, 12 if args.draft else 30)
    if not args.draft:
        contact_sheet()
