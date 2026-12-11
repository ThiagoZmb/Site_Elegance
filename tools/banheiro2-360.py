"""Monta e renderiza o Banheiro 2 em 360° Elegance (Blender 5.2).

blender -b -Y --factory-startup --python-exit-code 1 --python tools/banheiro2-360.py -- --draft
Sem --draft gera os arquivos de entrega em dist/teste-360/.
--only montar | foto | pano | detalhes

Grava blender/banheiro2-360.blend. O espelho retangular fica na coleção própria
"Produto Elegance · Espelho retangular em alumínio bronze".

Medidas em metros. Interior de 1,98 x 3,95 m. Sul (-Y, y=0) é a porta para o
corredor, norte (+Y) é a parede externa com a janela do box, leste (+X) é a
parede do espelho.
"""
import argparse
import math
from pathlib import Path
import random
import re
import sys
import tempfile

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import biblioteca as lib
import coringas as co

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--draft', action='store_true')
parser.add_argument('--cpu', action='store_true')
parser.add_argument('--only', choices=('montar', 'foto', 'pano', 'detalhes'))
parser.add_argument('--samples', type=int)
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])

ROOT = lib.ROOT
LIBRARY = ROOT / 'blender' / 'biblioteca'
TAU = math.tau
sin, cos, pi = math.sin, math.cos, math.pi

bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
for leftover in list(bpy.data.collections):
    bpy.data.collections.remove(leftover)
scene = bpy.context.scene
scene.name = 'Banheiro 2 360°'

co.load_materials()
MAT = co.MAT
M = bpy.data.materials
wood = M['Nogueira acetinada']
black = M['Alumínio preto microtexturizado']
boucle = M['Bouclé creme']
plaster = M.get('Reboco cal quente') or M['Reboco fino']


# ---------------------------------------------------------------- materiais
def principled(mat):
    return next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')


def tinted(source, name, tint):
    """Cópia de um material da biblioteca com a cor multiplicada."""
    mat = source.copy()
    mat.asset_clear()
    mat.name = name
    socket = principled(mat).inputs['Base Color']
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    mix = nodes.new('ShaderNodeMixRGB')
    mix.blend_type = 'MULTIPLY'
    mix.inputs[0].default_value = 1
    mix.inputs[2].default_value = (*tint, 1)
    if socket.is_linked:
        links.new(socket.links[0].from_socket, mix.inputs[1])
    else:
        mix.inputs[1].default_value = socket.default_value
    links.new(mix.outputs[0], socket)
    return mat


def emissive(name, color, strength):
    mat = co.material(name, color, .4)
    p = principled(mat)
    p.inputs['Emission Color'].default_value = (*color, 1)
    p.inputs['Emission Strength'].default_value = strength
    return mat


def glass(name, tint, reflect=.07, rough=.015):
    """Vidro fino: transparência tingida + reflexo por ângulo (pouco ruído)."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    clear = nodes.new('ShaderNodeBsdfTransparent')
    clear.inputs[0].default_value = (*tint, 1)
    gloss = nodes.new('ShaderNodeBsdfGlossy')
    gloss.inputs['Color'].default_value = (.92, .84, .74, 1)
    gloss.inputs['Roughness'].default_value = rough
    weight = nodes.new('ShaderNodeLayerWeight')
    weight.inputs['Blend'].default_value = .5
    curve = nodes.new('ShaderNodeMapRange')
    curve.inputs['From Min'].default_value = 0
    curve.inputs['From Max'].default_value = 1
    curve.inputs['To Min'].default_value = reflect
    curve.inputs['To Max'].default_value = .55
    power = nodes.new('ShaderNodeMath')
    power.operation = 'POWER'
    power.inputs[1].default_value = 2.5
    links.new(weight.outputs['Facing'], power.inputs[0])
    links.new(power.outputs[0], curve.inputs['Value'])
    mix = nodes.new('ShaderNodeMixShader')
    links.new(curve.outputs[0], mix.inputs[0])
    links.new(clear.outputs[0], mix.inputs[1])
    links.new(gloss.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], out.inputs[0])
    return mat


def value_noise(rng, shape, cells):
    """Ruído suave (cells = divisões em y, x)."""
    h, w = shape
    cy, cx = cells
    grid = rng.random((cy + 2, cx + 2)).astype(np.float32)
    y = np.linspace(0, cy, h, endpoint=False, dtype=np.float32)
    x = np.linspace(0, cx, w, endpoint=False, dtype=np.float32)
    iy, ix = y.astype(int), x.astype(int)
    fy, fx = y - iy, x - ix
    fy = (fy * fy * (3 - 2 * fy))[:, None]
    fx = (fx * fx * (3 - 2 * fx))[None, :]
    a = grid[iy][:, ix]
    b = grid[iy][:, ix + 1]
    c = grid[iy + 1][:, ix]
    d = grid[iy + 1][:, ix + 1]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def packed_image(name, rgb):
    h, w = rgb.shape[:2]
    image = bpy.data.images.new(name, w, h, alpha=True)
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(rgb, 0, 1)
    image.pixels.foreach_set(rgba.ravel())
    image.update()
    image.pack()
    return image


def limestone(name, base, roughness, seed, contrast=1.0):
    """Porcelanato com desenho de pedra calcária: nuvens, veios suaves e grãos."""
    rng = np.random.default_rng(seed)
    n = 2048
    shape = (n, n)
    cloud = sum(value_noise(rng, shape, (c, c)) * a for c, a in ((4, .45), (11, .30), (29, .17), (73, .08)))
    warp = value_noise(rng, shape, (6, 6)) * 3 + value_noise(rng, shape, (19, 19))
    y = np.linspace(0, 1, n, endpoint=False, dtype=np.float32)[:, None]
    x = np.linspace(0, 1, n, endpoint=False, dtype=np.float32)[None, :]
    vein = np.abs(np.sin((x * 2.1 + y * 3.4 + warp * .9) * pi))
    vein = np.clip((.16 - vein) * 6, 0, 1) * np.clip((value_noise(rng, shape, (9, 9)) - .42) * 3, 0, 1)
    patch = np.clip((value_noise(rng, shape, (95, 95)) - .60) * 4, 0, 1)
    fine = value_noise(rng, shape, (700, 700))
    speck = np.clip((value_noise(rng, shape, (420, 420)) - .76) * 7, 0, 1)
    shade = (cloud - .5) * .34 * contrast + (fine - .5) * .07 + patch * .035 - speck * .12 + vein * .07
    color = np.array(base, dtype=np.float32) * (1 + shade[:, :, None])
    image = packed_image(name + ' · cor', color)
    mat = co.material(name, base, roughness)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    uv = nodes.new('ShaderNodeTexCoord')
    mapping = nodes.new('ShaderNodeMapping')
    mapping.inputs['Scale'].default_value = (1 / 1.4, 1 / 1.4, 1)
    links.new(uv.outputs['UV'], mapping.inputs['Vector'])
    tex = nodes.new('ShaderNodeTexImage')
    tex.image = image
    links.new(mapping.outputs[0], tex.inputs['Vector'])
    p = principled(mat)
    links.new(tex.outputs['Color'], p.inputs['Base Color'])
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Distance'].default_value = .0009
    bump.inputs['Strength'].default_value = .30
    links.new(tex.outputs['Color'], bump.inputs['Height'])
    links.new(bump.outputs[0], p.inputs['Normal'])
    return mat


def box_blur(a, radius, axis):
    """Média móvel num eixo, com bordas espelhadas."""
    pad = [(0, 0)] * a.ndim
    pad[axis] = (radius + 1, radius)
    total = np.cumsum(np.pad(a, pad, mode='reflect'), axis=axis, dtype=np.float64)
    size = 2 * radius + 1
    n = a.shape[axis]
    upper = np.take(total, range(size, size + n), axis=axis)
    lower = np.take(total, range(0, n), axis=axis)
    return ((upper - lower) / size).astype(np.float32)


def reference_walnut(color):
    """Nogueira com o desenho dos veios das portas da foto da cozinha."""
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
    albedo = np.clip(detail * np.array(color, dtype=np.float32), 0, 1)
    image = packed_image('Nogueira da referência · cor', albedo ** (1 / 2.2))
    bpy.data.images.remove(photo)
    mat = wood.copy()
    mat.asset_clear()
    mat.name = 'Nogueira do banheiro'
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    uv = nodes.new('ShaderNodeTexCoord')
    mapping = nodes.new('ShaderNodeMapping')
    mapping.inputs['Scale'].default_value = (1 / 1.80, 1 / 1.02, 1)
    links.new(uv.outputs['UV'], mapping.inputs['Vector'])
    tex = nodes.new('ShaderNodeTexImage')
    tex.image = image
    tex.extension = 'MIRROR'
    links.new(mapping.outputs[0], tex.inputs['Vector'])
    links.new(tex.outputs['Color'], principled(mat).inputs['Base Color'])
    return mat


walnut = reference_walnut((.210, .127, .092))
tile = limestone('Porcelanato calcário bege', (.74, .64, .50), .36, 31)
floor_tile = limestone('Porcelanato calcário do piso', (.66, .565, .44), .42, 47)
counter = limestone('Quartzo marfim do tampo', (.84, .77, .65), .16, 5, .45)
grout = co.material('Rejunte bege', (.36, .29, .20), .85)
ceiling = co.material('Teto marfim', (.78, .74, .67), .8)
frame = co.grain(co.material('Alumínio bronze escuro anodizado', (.050, .036, .025), .28, .88), 1500, .00003)
bronze = co.grain(co.material('Bronze escovado dos metais', (.20, .135, .080), .30, .95), 1100, .00005)
shower_glass = glass('Vidro incolor do box', (.93, .955, .94), .055, .004)
window_glass = glass('Vidro da janela', (.97, .98, .98), .025)
clear_glass = glass('Vidro de decoração', (.93, .96, .93), .07)
mirror_mat = co.material('Espelho prata', (.86, .875, .865), .004, 1.0)
porcelain = co.material('Louça branca esmaltada', (.80, .775, .72), .09)
basin_mat = co.material('Cerâmica branca acetinada da cuba', (.83, .80, .73), .17)
led = emissive('LED 2700 K', (1, .55, .22), 9)
led_soft = emissive('LED 2700 K difuso', (1, .66, .36), 6)
towel = co.grain(co.material('Toalha felpuda marfim', (.70, .62, .50), .95), 330, .0035)
towel_dark = co.grain(co.material('Toalha felpuda castanha', (.23, .145, .088), .95), 330, .0035)
towel_band = co.grain(co.material('Barrado da toalha', (.52, .43, .31), .75), 600, .0008)
mat_rug = co.grain(co.material('Tapete de banho em algodão', (.30, .235, .165), .97), 150, .012,
                   [(.38, (.22, .17, .115)), (.62, (.40, .32, .23))])
amber = co.material('Frasco de vidro âmbar', (.085, .028, .004), .07)
label_paper = MAT['paper']
soap = co.grain(co.material('Sabonete de aveia', (.62, .46, .27), .55), 300, .0006)
wax = emissive('Vela acesa', (1, .62, .28), 1.1)
flame = emissive('Chama', (1, .55, .15), 22)


# ---------------------------------------------------------------- geometria
def link(obj):
    bpy.context.collection.objects.link(obj)
    return obj


def box(name, x, y, z, mat, edge=.003, grain='h', offset=None, segments=3):
    """Caixa entre os limites x=(a,b), y=(a,b), z=(a,b), com UV em metros."""
    points = [(i, j, k) for i in x for j in y for k in z]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    data = bpy.data.meshes.new(name)
    data.from_pydata(points, [], faces)
    data.update()
    layer = data.uv_layers.new()
    if offset is None:
        seed = random.Random(f'{name}{x}{y}{z}')
        offset = (seed.uniform(0, 3), seed.uniform(0, 2))
    for poly in data.polygons:
        axis = max(range(3), key=lambda i: abs(poly.normal[i]))
        u, v = ((1, 2), (0, 2), (0, 1))[axis]
        if grain == 'v' and axis != 2:
            u, v = v, u
        for index in poly.loop_indices:
            point = data.vertices[data.loops[index].vertex_index].co
            layer.data[index].uv = (point[u] + offset[0], point[v] + offset[1])
    data.materials.append(mat)
    obj = link(bpy.data.objects.new(name, data))
    if edge:
        mod = obj.modifiers.new('Raios de fabricação', 'BEVEL')
        mod.width, mod.segments = edge, segments
        for poly in data.polygons:
            poly.use_smooth = True
        obj.modifiers.new('Normais ponderadas', 'WEIGHTED_NORMAL')
    return obj


def area(name, at, direction, power, color, width, height, glossy=False):
    data = bpy.data.lights.new(name, 'AREA')
    data.energy, data.color = power, color
    data.shape, data.size, data.size_y = 'RECTANGLE', width, height
    obj = link(bpy.data.objects.new(name, data))
    obj.location = at
    obj.rotation_euler = Vector(direction).to_track_quat('-Z', 'Y').to_euler()
    obj.visible_camera = False
    # Luzes de apoio não aparecem como retângulos brancos no espelho e no vidro.
    obj.visible_glossy = glossy
    return obj


def disc(name, at, radius, height, mat, edge=.002):
    r, h, e = radius, height, min(edge, radius * .4, height * .4)
    return co.lathe(name, [(0, 0), (r - e, 0), (r, e), (r, h - e), (r - e, h), (0, h)], mat, at)


def rod(name, a, b, radius, mat):
    """Cilindro com pontas chanfradas entre dois pontos."""
    axis = Vector(b) - Vector(a)
    obj = disc(name, (0, 0, 0), radius, axis.length, mat, radius * .25)
    obj.rotation_euler = axis.to_track_quat('Z', 'Y').to_euler()
    obj.location = a
    return obj


def loft(name, rings, mat, cap_start=True, cap_end=True):
    """Superfície que liga anéis com o mesmo número de pontos."""
    n = len(rings[0])
    verts = [p for ring in rings for p in ring]
    faces = [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i)
             for j in range(len(rings) - 1) for i in range(n)]
    smooth = len(faces)
    if cap_start:
        faces.append(tuple(range(n - 1, -1, -1)))
    if cap_end:
        faces.append(tuple((len(rings) - 1) * n + i for i in range(n)))
    obj = co.mesh(name, verts, faces, mat)
    for index, poly in enumerate(obj.data.polygons):
        poly.use_smooth = index < smooth
    return obj


def superellipse(cx, cy, a, b, z, front=4.0, back=None, n=96):
    """Anel arredondado; `front` vale para +X local e `back` para -X."""
    ring = []
    for i in range(n):
        t = i * TAU / n
        c, s = cos(t), sin(t)
        e = front if c > 0 or back is None else back
        ring.append((cx + a * math.copysign(abs(c) ** (2 / e), c),
                     cy + b * math.copysign(abs(s) ** (2 / e), s), z))
    return ring


def collection(name, parent=None):
    group = bpy.data.collections.new(name)
    (parent or scene.collection).children.link(group)
    return group


def build_into(group, function, *a, **k):
    """Executa um construtor e move os objetos criados para a coleção dada."""
    before = set(scene.collection.objects)
    function(*a, **k)
    created = [o for o in scene.collection.objects if o not in before]
    for obj in created:
        scene.collection.objects.unlink(obj)
        group.objects.link(obj)
    return created


# ---------------------------------------------------------------- medidas
W, E, S, N = -.99, .99, 0.0, 3.95          # faces internas das paredes
CEIL = 2.62
DOOR = (-.55, .33, 2.16)                    # vão da porta: x0, x1, altura
WIN = (-.72, .30, 1.42, 2.22)               # janela do box: x0, x1, z0, z1
NICHE = (3.22, 3.78, 1.06, 1.46)            # nicho na parede leste: y0, y1, z0, z1
GLASS_Y = 3.00                              # divisória do box
VY = (.93, 2.31)                            # gabinete ao longo de Y
VX = .45                                    # frente do gabinete
SINK_Y = 1.60
TOILET_Y = 2.665


def cut(rect, hole):
    """Subtrai um retângulo (a0, a1, z0, z1) de outro."""
    a0, a1, z0, z1 = rect
    h0, h1, k0, k1 = hole
    if h0 >= a1 or h1 <= a0 or k0 >= z1 or k1 <= z0:
        return [rect]
    parts = []
    if h0 > a0:
        parts.append((a0, h0, z0, z1))
    if h1 < a1:
        parts.append((h1, a1, z0, z1))
    if k0 > z0:
        parts.append((max(a0, h0), min(a1, h1), z0, k0))
    if k1 < z1:
        parts.append((max(a0, h0), min(a1, h1), k1, z1))
    return parts


def tiled_wall(name, axis, face, outward, span, holes=()):
    """Parede revestida com placas 60 x 120 cm. `axis` é o eixo normal à parede."""
    a_start, a_end = span
    rng = random.Random(name)
    columns = int(math.ceil((a_end - a_start) / .60))
    for i in range(columns):
        for j in range(3):
            rect = (a_start + i * .60, min(a_start + (i + 1) * .60, a_end), j * 1.20, min((j + 1) * 1.20, CEIL))
            if rect[3] <= rect[2] or rect[1] - rect[0] < .005:
                continue
            offset = (rng.uniform(0, 3), rng.uniform(0, 3))
            pieces = [rect]
            for hole in holes:
                pieces = [part for piece in pieces for part in cut(piece, hole)]
            for a0, a1, z0, z1 in pieces:
                g0 = .0009 if abs(a0 - rect[0]) < 1e-6 else 0
                g1 = .0009 if abs(a1 - rect[1]) < 1e-6 else 0
                h0 = .0009 if abs(z0 - rect[2]) < 1e-6 else 0
                h1 = .0009 if abs(z1 - rect[3]) < 1e-6 else 0
                a, z = (a0 + g0, a1 - g1), (z0 + h0, z1 - h1)
                depth = tuple(sorted((face, face + outward * .012)))
                if axis == 'x':
                    box(name, depth, a, z, tile, .0006, offset=offset, segments=1)
                else:
                    box(name, a, depth, z, tile, .0006, offset=offset, segments=1)
    # Fundo de rejunte logo atrás das placas.
    back = [(a_start - .05, a_end + .05, 0, CEIL)]
    for hole in holes:
        back = [part for piece in back for part in cut(piece, hole)]
    for a0, a1, z0, z1 in back:
        depth = tuple(sorted((face + outward * .003, face + outward * .05)))
        if axis == 'x':
            box(name + ' · base', depth, (a0, a1), (z0, z1), grout, 0)
        else:
            box(name + ' · base', (a0, a1), depth, (z0, z1), grout, 0)


# ---------------------------------------------------------------- arquitetura
SPOTS = ((.56, 1.12), (.56, 2.08), (.30, 2.70), (-.45, .65), (-.45, 1.95), (-.40, 3.48), (.52, 3.48))


def architecture():
    box('Contrapiso', (W - .1, E + .2), (S - .1, N + .1), (-.15, -.014), grout, 0)
    for i in range(4):
        for j in range(7):
            x0, y0 = W + i * .60, S - .012 + j * .60
            if x0 >= E or y0 >= N:
                continue
            box('Piso 60 x 60', (x0 + .001, min(x0 + .599, E)), (y0 + .001, min(y0 + .599, N)), (-.014, 0),
                floor_tile, .0007, segments=1)
    box('Teto', (W - .1, E + .2), (S - .12, N + .1), (CEIL, CEIL + .12), ceiling, 0)
    tiled_wall('Parede oeste', 'x', W, -1, (S, N))
    tiled_wall('Parede do espelho', 'x', E, 1, (S, N), (NICHE,))
    tiled_wall('Parede da janela', 'y', N, 1, (W, E), (WIN,))
    tiled_wall('Parede da porta', 'y', S, -1, (W, E), ((DOOR[0], DOOR[1], 0, DOOR[2]),))
    for x, y in SPOTS:
        disc('Aro do spot', (x, y, CEIL - .009), .055, .009, frame)
        disc('Spot aceso', (x, y, CEIL - .011), .031, .003, led_soft, .001)
    # Rasgo de luz no forro, rente à parede do espelho.
    box('Rasgo de luz · aba', (E - .125, E - .11), (VY[0] - .08, VY[1] + .08), (CEIL - .035, CEIL), ceiling, .002)
    box('Rasgo de luz · fita LED', (E - .035, E - .012), (VY[0] - .05, VY[1] + .05), (CEIL - .008, CEIL - .002),
        led, 0)
    area('Rasgo de luz · lavagem da parede', (E - .06, (VY[0] + VY[1]) / 2, CEIL - .02), (.22, 0, -1),
         4.5, (1, .66, .36), .05, VY[1] - VY[0])
    # Ralo linear do box.
    box('Ralo linear', (-.62, .62), (N - .13, N - .075), (-.002, .003), black, .001)
    for k in range(36):
        x = -.60 + k * .0343
        box('Ralo · fresta', (x, x + .016), (N - .122, N - .083), (.003, .0042), frame, 0)


def window():
    x0, x1, z0, z1 = WIN
    y = N + .075
    for x in (x0, x1 - .03, (x0 + x1) / 2 - .015):
        box('Janela · montante', (x, x + .03), (y, y + .04), (z0, z1), frame, .003)
    for z in (z0, z1 - .032):
        box('Janela · travessa', (x0, x1), (y - .002, y + .042), (z, z + .032), frame, .003)
    pane = co.mesh('Janela · vidro', [(x0, y + .02, z0), (x1, y + .02, z0), (x1, y + .02, z1), (x0, y + .02, z1)],
                   [(0, 1, 2, 3)], window_glass, flat=True)
    pane.visible_shadow = False
    # Requadro em pedra.
    for x in ((x0 - .001, x0 + .012), (x1 - .012, x1 + .001)):
        box('Janela · requadro', x, (N + .001, y), (z0, z1), counter, .001)
    box('Janela · peitoril', (x0, x1), (N - .02, y), (z0 - .012, z0 + .006), counter, .003)
    box('Janela · verga', (x0, x1), (N + .001, y), (z1 - .006, z1 + .012), counter, .001)


def city_backdrop():
    """Céu de fim de tarde com prédios ao fundo, visto pela janela."""
    rng = np.random.default_rng(12)
    w, h = 1024, 768
    t = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    low = np.array([.95, .86, .72], np.float32)
    high = np.array([.42, .61, .86], np.float32)
    img = np.repeat(low + (high - low) * np.clip((t - .30) * 1.6, 0, 1), w, axis=1)
    palette = ((.88, .84, .76), (.93, .91, .86), (.74, .62, .50), (.80, .80, .80), (.66, .69, .72))
    for count, top_range, haze in ((26, (.30, .46), .5), (14, (.22, .52), .2), (7, (.12, .34), .05)):
        for _ in range(count):
            x0 = int(rng.uniform(-40, w))
            bw = int(rng.uniform(55, 130))
            top = int(rng.uniform(*top_range) * h)
            color = np.array(palette[rng.integers(len(palette))], np.float32)
            color = color + (low - color) * haze
            a, b = max(0, x0), min(w, x0 + bw)
            if b - a < 8:
                continue
            img[:top, a:b] = color
            img[:top, a + int((b - a) * .72):b] = color * .78
            glass_color = np.array([.28, .34, .40], np.float32)
            glass_color = glass_color + (low - glass_color) * haze
            for row in range(8, top - 12, 17):
                for col in range(a + 8, b - 10, 18):
                    img[row:row + 8, col:col + 9] = glass_color * rng.uniform(.85, 1.15)
    image = packed_image('Vista da janela do banheiro', img)
    mat = bpy.data.materials.new('Vista da janela')
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    tex = nodes.new('ShaderNodeTexImage')
    tex.image, tex.extension = image, 'EXTEND'
    emit = nodes.new('ShaderNodeEmission')
    emit.inputs['Strength'].default_value = .85
    links.new(tex.outputs['Color'], emit.inputs['Color'])
    links.new(emit.outputs[0], out.inputs[0])
    y = N + 1.3
    backdrop = co.mesh('Paisagem', [(-3.2, y, -.2), (2.8, y, -.2), (2.8, y, 4.0), (-3.2, y, 4.0)],
                       [(0, 1, 2, 3)], mat, [((0, 0), (1, 0), (1, 1), (0, 1))], flat=True)
    backdrop.visible_diffuse = False
    backdrop.visible_shadow = False


def door():
    """Batente, folha aberta para dentro e um trecho do corredor."""
    x0, x1, top = DOOR
    for x in ((x0 - .055, x0 + .012), (x1 - .012, x1 + .055)):
        box('Porta · batente', x, (-.135, .014), (0, top), walnut, .004, 'v')
    box('Porta · batente superior', (x0 - .055, x1 + .055), (-.135, .014), (top, top + .067), walnut, .004)
    before = set(scene.collection.objects)
    # Folha modelada ao longo de +X a partir da dobradiça e depois girada.
    width = x1 - x0 - .03
    box('Porta · folha', (0, width), (-.021, .021), (.008, top - .008), walnut, .004, 'v', offset=(.3, .2))
    for side in (-1, 1):
        y = side * .021
        rod('Porta · roseta', (width - .075, y, 1.03), (width - .075, y + side * .012, 1.03), .029, bronze)
        rod('Porta · roseta da chave', (width - .075, y, .90), (width - .075, y + side * .01, .90), .026, bronze)
        rod('Porta · eixo', (width - .075, y, 1.03), (width - .075, y + side * .055, 1.03), .009, bronze)
        box('Porta · maçaneta', (width - .20, width - .065), tuple(sorted((y + side * .046, y + side * .064))),
            (1.019, 1.041), bronze, .007)
    parts = [o for o in scene.collection.objects if o not in before]
    hinge = Matrix.Translation((x1 - .018, .035, 0)) @ Matrix.Rotation(math.radians(83), 4, 'Z')
    bpy.context.view_layer.update()
    for obj in parts:
        obj.matrix_world = hinge @ obj.matrix_basis
    # Corredor.
    floor = tinted(walnut, 'Assoalho do corredor', (1.45, 1.35, 1.2))
    for i in range(8):
        box('Corredor · réguas', (-1.6, 1.6), (-1.32 + i * .15, -1.32 + i * .15 + .148), (-.02, 0), floor, .001)
    box('Corredor · parede', (-1.7, 1.7), (-1.45, -1.30), (0, CEIL), plaster, 0)
    for x in ((-1.75, -1.60), (1.60, 1.75)):
        box('Corredor · parede lateral', x, (-1.35, -.06), (0, CEIL), plaster, 0)
    for x in ((-1.65, W - .04), (E + .04, 1.65)):
        box('Corredor · parede da porta', x, (-.12, -.055), (0, CEIL), plaster, 0)
    for x in ((W - .05, x0 - .05), (x1 + .05, E + .05)):
        box('Corredor · reboco', x, (-.075, -.052), (0, CEIL), plaster, 0)
    box('Corredor · reboco superior', (x0 - .05, x1 + .05), (-.075, -.052), (top + .06, CEIL), plaster, 0)
    box('Corredor · teto', (-1.75, 1.75), (-1.45, -.10), (CEIL, CEIL + .1), ceiling, 0)
    box('Corredor · rodapé', (-1.6, 1.6), (-1.30, -1.28), (0, .085), walnut, .002)
    disc('Corredor · spot', (-.15, -.65, CEIL - .01), .035, .004, led_soft, .001)
    area('Corredor · luz', (-.15, -.65, CEIL - .05), (0, 0, -1), 17, (1, .74, .50), .5, .5)


# ---------------------------------------------------------------- gabinete e cuba
def vanity():
    y0, y1 = VY
    box('Gabinete · caixa suspensa', (VX + .024, E), (y0 + .004, y1 - .004), (.42, .828), walnut, .002)
    # Frentes ripadas em duas gavetas largas.
    middle = (y0 + y1) / 2
    for a, b in ((y0, middle - .002), (middle + .002, y1)):
        box('Gabinete · fundo da gaveta', (VX + .012, VX + .024), (a, b), (.42, .805), walnut, .001, 'v')
        count = int(round((b - a) / .0285))
        step = (b - a) / count
        for i in range(count):
            box('Gabinete · ripa', (VX - .004, VX + .014), (a + i * step + .0028, a + (i + 1) * step - .0028),
                (.42, .804), walnut, .0065, 'v')
    box('Gabinete · perfil puxador', (VX + .018, VX + .03), (y0 + .004, y1 - .004), (.806, .828), frame, .001)
    for y in ((y0 - .016, y0 + .004), (y1 - .004, y1 + .016)):
        box('Gabinete · lateral', (VX - .006, E), y, (.405, .830), walnut, .002)
    box('Gabinete · base', (VX - .004, E), (y0 + .004, y1 - .004), (.405, .418), walnut, .001)
    box('Tampo de quartzo', (VX - .022, E), (y0 - .028, y1 + .028), (.830, .875), counter, .004, offset=(.2, .4))
    box('Frontão do tampo', (E - .018, E - .001), (y0 - .028, y1 + .028), (.875, .945), counter, .003,
        offset=(.9, .1))
    box('Gabinete · fita LED inferior', (E - .09, E - .07), (y0 + .06, y1 - .06), (.399, .405), led, 0)
    area('Gabinete · luz inferior', (E - .17, middle, .39), (0, 0, -1), 2.2, (1, .60, .30), .22, y1 - y0 - .1)


def basin():
    """Cuba de apoio retangular de cantos suaves."""
    cx, cy, z = .665, SINK_Y, .875
    a, b = .190, .290

    def ring(da, db, height, e):
        return superellipse(cx, cy, a + da, b + db, z + height, e)

    rings = [ring(-.030, -.030, .000, 5), ring(-.012, -.012, .006, 5.5), ring(-.004, -.004, .040, 6),
             ring(.000, .000, .118, 6), ring(-.0015, -.0015, .126, 6), ring(-.006, -.006, .128, 6),
             ring(-.0115, -.0115, .126, 6), ring(-.014, -.014, .118, 6), ring(-.022, -.022, .062, 5.5),
             ring(-.040, -.040, .038, 4.5), ring(-.085, -.095, .029, 3), ring(-.155, -.240, .027, 2)]
    loft('Cuba retangular de apoio', rings, basin_mat)
    disc('Cuba · válvula', (cx + .03, cy, z + .027), .027, .006, bronze)


def wall_tap():
    """Torneira de parede em bronze, acima da cuba."""
    z, y = 1.095, SINK_Y
    rod('Torneira · canopla da bica', (E, y, z), (E - .012, y, z), .031, bronze)
    rod('Torneira · bica', (E - .008, y, z), (E - .235, y, z), .0125, bronze)
    rod('Torneira · aerador', (E - .218, y, z - .027), (E - .218, y, z - .006), .010, bronze)
    rod('Torneira · canopla do registro', (E, y - .15, z), (E - .012, y - .15, z), .031, bronze)
    rod('Torneira · registro', (E - .01, y - .15, z), (E - .055, y - .15, z), .019, bronze)
    rod('Torneira · alavanca', (E - .045, y - .15, z), (E - .052, y - .15, z + .075), .0055, bronze)


# ---------------------------------------------------------------- produto: espelho
MIRROR_Y = (SINK_Y - .57, SINK_Y + .57)
MIRROR_Z = (1.185, 2.235)


def mirror():
    """Espelho retangular com moldura fina de alumínio bronze escuro, sem luz própria."""
    y0, y1 = MIRROR_Y
    z0, z1 = MIRROR_Z
    p = .020
    x = (E - .042, E - .004)
    box('Espelho · moldura esquerda', x, (y1 - p, y1), (z0, z1), frame, .0025, 'v')
    box('Espelho · moldura direita', x, (y0, y0 + p), (z0, z1), frame, .0025, 'v')
    box('Espelho · moldura inferior', x, (y0 + p, y1 - p), (z0, z0 + p), frame, .0025)
    box('Espelho · moldura superior', x, (y0 + p, y1 - p), (z1 - p, z1), frame, .0025)
    box('Espelho · fundo', (E - .022, E - .003), (y0 + p, y1 - p), (z0 + p, z1 - p), black, 0)
    face = E - .0255
    co.mesh('Espelho · lâmina 4 mm', [(face, y0 + p, z0 + p), (face, y0 + p, z1 - p), (face, y1 - p, z1 - p),
            (face, y1 - p, z0 + p)], [(0, 1, 2, 3)], mirror_mat, flat=True)


# ---------------------------------------------------------------- vaso sanitário
def toilet():
    cy = TOILET_Y

    def ring(u0, u1, half, z, front=2.3, back=5.0):
        # u = distância da parede leste.
        points = superellipse((u0 + u1) / 2, 0, (u1 - u0) / 2, half, z, front, back)
        return [(E - u, cy + v, h) for u, v, h in points]

    body = [ring(.030, .520, .118, .000, 2.6), ring(.020, .535, .130, .012, 2.6), ring(.020, .530, .128, .075, 2.5),
            ring(.018, .545, .132, .16, 2.4), ring(.015, .590, .152, .25), ring(.012, .632, .174, .32),
            ring(.012, .650, .184, .375), ring(.012, .653, .186, .398), ring(.018, .645, .180, .405)]
    loft('Vaso · bacia', body, porcelain)
    seat = [ring(.165, .648, .180, .406, 2.2, 4), ring(.160, .660, .188, .411, 2.2, 4),
            ring(.160, .660, .188, .424, 2.2, 4), ring(.166, .652, .182, .429, 2.2, 4)]
    loft('Vaso · assento', seat, porcelain)
    lid = [ring(.166, .652, .182, .431, 2.2, 4), ring(.160, .662, .189, .436, 2.2, 4),
           ring(.160, .660, .188, .447, 2.2, 4), ring(.178, .640, .172, .455, 2.2, 4),
           ring(.25, .56, .11, .458, 2.2, 4)]
    loft('Vaso · tampa', lid, porcelain)
    tank = [ring(.014, .160, .180, .402, 7, 8), ring(.010, .172, .192, .425, 8, 8),
            ring(.010, .176, .196, .745, 8, 8), ring(.016, .170, .190, .750, 8, 8)]
    loft('Vaso · caixa acoplada', tank, porcelain)
    top = [ring(.008, .180, .199, .752, 8, 8), ring(.004, .186, .204, .758, 8, 8),
           ring(.004, .186, .204, .778, 8, 8), ring(.012, .176, .196, .785, 8, 8)]
    loft('Vaso · tampa da caixa', top, porcelain)
    disc('Vaso · botão de descarga', (E - .095, cy, .784), .026, .007, bronze)


def paper_holder():
    y = VY[1] + .028
    x, z = .62, .66
    rod('Papeleira · suporte', (x, y - .012, z + .07), (x, y + .055, z + .07), .007, bronze)
    rod('Papeleira · haste', (x - .075, y + .055, z + .07), (x + .075, y + .055, z + .07), .006, bronze)
    roll = [(0, 0), (.020, 0), (.052, 0), (.055, .004), (.055, .096), (.052, .10), (.020, .10), (.019, .092), (0, .092)]
    obj = co.lathe('Papel higiênico', roll, co.material('Papel branco', (.84, .81, .76), .9))
    obj.rotation_euler = (0, pi / 2, 0)
    obj.location = (x - .05, y + .055, z + .03)


# ---------------------------------------------------------------- box e chuveiro
def shower():
    top = 2.05
    y = GLASS_Y
    # Trilho superior, soleira e perfis de parede.
    box('Box · trilho superior', (W, E), (y - .022, y + .030), (top, top + .045), frame, .004)
    box('Box · soleira de pedra', (W, E), (y - .035, y + .045), (0, .022), counter, .004)
    for x in ((W, W + .018), (E - .018, E)):
        box('Box · perfil de parede', x, (y - .01, y + .012), (.022, top), frame, .002, 'v')

    def pane(label, x0, x1, depth):
        obj = co.mesh(label, [(x0, depth, .03), (x1, depth, .03), (x1, depth, top), (x0, depth, top)],
                      [(0, 1, 2, 3)], shower_glass, flat=True)
        obj.visible_shadow = False
        for x in (x0, x1 - .012):
            box(label + ' · perfil', (x, x + .012), (depth - .007, depth + .007), (.024, top), frame, .002, 'v')
        box(label + ' · perfil inferior', (x0, x1), (depth - .007, depth + .007), (.022, .038), frame, .002)

    pane('Box · vidro fixo', .02, E - .016, y + .014)
    # Folha de correr deslocada, deixando a entrada livre junto à parede oeste.
    pane('Box · porta de correr', -.34, .64, y - .010)
    rod('Box · puxador', (-.275, y - .045, .95), (-.275, y - .045, 1.25), .009, bronze)
    for z in (.98, 1.22):
        rod('Box · fixação do puxador', (-.275, y - .045, z), (-.275, y - .010, z), .006, bronze)
    for x in (-.24, .54):
        rod('Box · roldana', (x, y - .034, top + .022), (x, y - .022, top + .022), .019, bronze)
    # Chuveiro de teto quadrado.
    cx, cy = -.05, 3.50
    disc('Chuveiro · canopla', (cx, cy, CEIL - .014), .036, .014, bronze)
    rod('Chuveiro · tubo', (cx, cy, CEIL - .012), (cx, cy, 2.215), .012, bronze)
    box('Chuveiro · ducha quadrada', (cx - .15, cx + .15), (cy - .15, cy + .15), (2.198, 2.218), bronze, .006)
    nozzle = co.material('Bicos do chuveiro', (.025, .022, .019), .5)
    for i in range(9):
        for j in range(9):
            disc('Chuveiro · bico', (cx - .12 + i * .03, cy - .12 + j * .03, 2.1955), .0045, .003, nozzle, .001)
    # Registros e ducha manual na parede oeste.
    for z, r in ((1.12, .048), (1.30, .030)):
        rod('Registro · canopla', (W, 3.45, z), (W + .012, 3.45, z), r, bronze)
        rod('Registro · manopla', (W + .01, 3.45, z), (W + .05, 3.45, z), .018, bronze)
        rod('Registro · alavanca', (W + .044, 3.45, z), (W + .048, 3.38, z), .0055, bronze)


def niche():
    y0, y1, z0, z1 = NICHE
    back = E + .115
    box('Nicho · fundo', (back, back + .02), (y0, y1), (z0, z1), tile, .001)
    for y in ((y0 - .012, y0 + .001), (y1 - .001, y1 + .012)):
        box('Nicho · lateral', (E + .001, back), y, (z0, z1), tile, .001)
    box('Nicho · prateleira de quartzo', (E - .012, back), (y0 - .012, y1 + .012), (z0 - .02, z0 + .004),
        counter, .003)
    box('Nicho · teto', (E + .001, back), (y0 - .012, y1 + .012), (z1, z1 + .014), tile, .001)
    box('Nicho · fita LED', (E + .018, E + .034), (y0 + .015, y1 - .015), (z1 - .006, z1), led, 0)
    area('Nicho · luz', (E + .05, (y0 + y1) / 2, z1 - .012), (.25, 0, -1), .9, (1, .58, .27), .06, y1 - y0 - .04)
    for y, h, r in ((y1 - .085, .19, .032), (y1 - .17, .165, .030), (y1 - .245, .125, .027)):
        pump_bottle(E + .055, y, z0 + .004, h, r)


def pump_bottle(x, y, z, h, r, mat=None):
    co.soften(co.lathe('Frasco', [(0, 0), (r * .92, 0), (r, .007), (r, h * .74), (r * .80, h * .82),
                       (r * .38, h * .86), (r * .38, h * .93), (0, h * .93)], mat or amber, (x, y, z)))
    co.lathe('Frasco · rótulo', [(r * 1.015, h * .24), (r * 1.015, h * .56)], label_paper, (x, y, z))
    disc('Frasco · gargalo', (x, y, z + h * .92), r * .46, .018, frame)
    rod('Frasco · haste', (x, y, z + h * .93), (x, y, z + h * 1.10), .0045, frame)
    rod('Frasco · bico', (x + .006, y, z + h * 1.10), (x - .042, y, z + h * 1.095), .0055, frame)


# ---------------------------------------------------------------- toalhas e objetos
def hanging_towel(name, y_center, width, rail_z, drop_front, drop_back, mat):
    """Toalha dobrada sobre uma barra presa na parede oeste."""
    rail_x = W + .075
    r = .020
    path = [(rail_x - r, rail_z - drop_back * (1 - i / 10)) for i in range(10)]
    path += [(rail_x - r * cos(pi * i / 10), rail_z + r * sin(pi * i / 10)) for i in range(11)]
    path += [(rail_x + r, rail_z - drop_front * i / 24) for i in range(1, 25)]

    def cloth(u, v):
        index = v * (len(path) - 1)
        j = min(int(index), len(path) - 2)
        f = index - j
        x = path[j][0] * (1 - f) + path[j + 1][0] * f
        z = path[j][1] * (1 - f) + path[j + 1][1] * f
        fall = max(0, min(1, (rail_z - z) / .35))
        wave = (.007 * sin(u * 17 + 1.3) + .004 * sin(u * 37 + z * 5)) * fall
        side = 1 if x > rail_x else -.3
        y = y_center + (u - .5) * width * (1 + .025 * fall)
        return (x + wave * side + .006 * fall * (x > rail_x), y, z + .004 * sin(u * 9) * (v in (0, 1)))

    obj = co.surface(name, cloth, mat, 60, len(path) - 1, (width, drop_front + drop_back))
    solid = co.solidify(obj, .013)
    solid.modifiers['Espessura'].offset = 0
    sub = solid.modifiers.new('Borda macia', 'SUBSURF')
    sub.levels = sub.render_levels = 1
    # Barrado perto da bainha.
    for drop in (drop_front - .10, drop_front - .125):
        v = 1 - (drop_front - drop) / drop_front * (24 / (len(path) - 1))
        points = [Vector(cloth(k / 40, v)) + Vector((.0085, 0, 0)) for k in range(41)]
        co.pipe(name + ' · barrado', points, .0028, towel_band)


def towel_rail(y0, y1, z):
    rail_x = W + .075
    rod('Porta-toalhas · barra', (rail_x, y0, z), (rail_x, y1, z), .0095, bronze)
    for y in (y0 + .02, y1 - .02):
        rod('Porta-toalhas · braço', (W, y, z), (rail_x, y, z), .008, bronze)
        rod('Porta-toalhas · canopla', (W, y, z), (W + .01, y, z), .024, bronze)


def towels_west():
    towel_rail(1.78, 2.64, 1.50)
    hanging_towel('Toalha de banho marfim', 2.01, .36, 1.50, .74, .52, towel)
    hanging_towel('Toalha de banho castanha', 2.42, .34, 1.50, .66, .48, towel_dark)


def rolled_towel(x, y, z, radius, length, mat):
    """Toalha enrolada, deitada ao longo de X, com a espiral aparente."""
    profile = [(0, 0), (radius * .72, 0), (radius * .94, .008), (radius, .022), (radius, length - .022),
               (radius * .94, length - .008), (radius * .72, length), (0, length)]
    obj = co.lathe('Toalha enrolada', profile, mat, organic=.012)
    obj.rotation_euler = (0, pi / 2, 0)
    obj.location = (x - length / 2, y, z + radius)
    for end in (x - length / 2 - .001, x + length / 2 + .001):
        spiral = []
        for i in range(90):
            a = i / 89 * TAU * 2.4
            r = radius * .08 + radius * .74 * i / 89
            spiral.append((end, y + r * cos(a), z + radius + r * sin(a)))
        co.pipe('Toalha enrolada · dobra', spiral, .0022, towel_band)


def folded_towel(x, y, z, sx, sy, height, mat):
    box('Toalha dobrada', (x - sx / 2, x + sx / 2), (y - sy / 2, y + sy / 2), (z, z + height), mat,
        height * .46, segments=5)
    for dy in (.31, .37):
        co.pipe('Toalha dobrada · barrado', [(x - sx / 2 - .001, y + sy * dy, z + height * .5),
                (x - sx / 2 + .004, y + sy * dy, z + height * .98), (x + sx / 2 - .02, y + sy * dy, z + height + .0005)],
                .0025, towel_band)


def counter_objects():
    z = .875
    # Bandeja de nogueira com frascos e vela, à direita da cuba.
    box('Bandeja de nogueira', (.60, .86), (.945, 1.235), (z, z + .016), walnut, .006)
    for x in ((.60, .612), (.848, .86)):
        box('Bandeja · borda', x, (.945, 1.235), (z + .014, z + .033), walnut, .004)
    for y in ((.945, .957), (1.223, 1.235)):
        box('Bandeja · borda', (.612, .848), y, (z + .014, z + .033), walnut, .004)
    pump_bottle(.765, 1.18, z + .016, .17, .033)
    pump_bottle(.78, 1.095, z + .016, .135, .029, co.material('Frasco de grés claro', (.66, .55, .39), .3))
    co.lathe('Vela · copo canelado', [(0, 0), (.038, 0), (.041, .004), (.042, .082), (.039, .082), (.037, .008),
             (0, .008)], clear_glass, (.69, 1.01, z + .016), ribs=.045)
    disc('Vela · cera', (.69, 1.01, z + .022), .034, .048, wax)
    flame_obj = co.lathe('Vela · chama', [(0, 0), (.004, .006), (.0028, .015), (0, .024)], flame,
                         (.69, 1.01, z + .074))
    flame_obj.visible_shadow = False
    data = bpy.data.lights.new('Vela · luz', 'POINT')
    data.energy, data.color, data.shadow_soft_size = .35, (1, .50, .18), .03
    lamp = link(bpy.data.objects.new(data.name, data))
    lamp.location = (.67, 1.01, z + .13)
    disc('Saboneteira', (.58, 1.285, z), .048, .012, counter, .004)
    box('Sabonete', (.552, .608), (1.268, 1.303), (z + .012, z + .036), soap, .012, segments=5)
    # Toalhas de rosto enroladas à esquerda da cuba.
    rolled_towel(.72, 2.235, z, .047, .27, towel)
    rolled_towel(.72, 2.14, z, .047, .27, towel)
    rolled_towel(.72, 2.188, z + .080, .045, .26, towel)


def floor_objects():
    box('Tapete de banho', (-.12, .34), (1.18, 2.02), (.001, .019), mat_rug, .009, segments=4)
    box('Tapete do box', (-.64, .06), (GLASS_Y - .50, GLASS_Y - .09), (.001, .018), mat_rug, .008, segments=4)
    disc('Lixeira', (.82, 2.39, .005), .095, .29, frame, .008)
    disc('Lixeira · tampa', (.82, 2.39, .297), .097, .018, bronze, .007)
    # Cesto de roupa em nogueira ripada, na parede oeste.
    cx, cy = W + .22, 1.30
    disc('Cesto · base', (cx, cy, 0), .165, .03, walnut, .006)
    co.lathe('Cesto · saco de linho', [(0, .03), (.150, .03), (.158, .52), (.148, .525), (.143, .06), (0, .06)],
             co.tint_fabric(MAT['fabric'], 'Linho do cesto', (.80, .68, .50)), (cx, cy, 0))
    for i in range(34):
        a = i * TAU / 34
        rod('Cesto · ripa', (cx + .170 * cos(a), cy + .170 * sin(a), .012),
            (cx + .180 * cos(a), cy + .180 * sin(a), .47), .0095, walnut)
    co.pipe('Cesto · aro', [(cx + .182 * cos(i * TAU / 64), cy + .182 * sin(i * TAU / 64), .47)
                            for i in range(64)], .009, bronze, True)
    disc('Cesto · tampa', (cx, cy, .518), .188, .026, walnut, .008)
    disc('Cesto · puxador', (cx, cy, .543), .028, .018, bronze, .007)


def wall_shelves():
    """Prateleiras de nogueira acima do vaso, com toalhas, frascos e planta."""
    y0, y1 = 2.43, 2.91
    for z in (1.30, 1.68):
        box('Prateleira de nogueira', (E - .17, E), (y0, y1), (z, z + .032), walnut, .004)
        for y in (y0 + .06, y1 - .06):
            box('Prateleira · mão francesa', (E - .13, E), (y - .005, y + .005), (z - .008, z), frame, .001)
    folded_towel(E - .09, 2.775, 1.332, .15, .21, .046, towel)
    folded_towel(E - .09, 2.775, 1.378, .145, .20, .044, towel_dark)
    pump_bottle(E - .085, 2.54, 1.332, .16, .031)
    pump_bottle(E - .095, 2.625, 1.332, .12, .027)


# ---------------------------------------------------------------- peças da biblioteca
loaded = {}


def source(path):
    if path not in loaded:
        with bpy.data.libraries.load(str(LIBRARY / (path + '.blend'))) as (src, dst):
            dst.collections = list(src.collections[:1])
        loaded[path] = list(dst.collections[0].all_objects)
    return loaded[path]


def place(group, path, label, at, yaw=0, scale=1):
    sub = collection(label, group)
    transform = Matrix.Translation(at) @ Matrix.Rotation(yaw, 4, 'Z') @ Matrix.Scale(scale, 4)
    copies = []
    for original in source(path):
        obj = original.copy()
        sub.objects.link(obj)
        obj.matrix_world = transform @ original.matrix_basis
        copies.append(obj)
    return copies


def framed_print(group, label, at, yaw, scale=1):
    """Quadro da biblioteca: a gravura usa um vazio como referência, que precisa ir junto."""
    transform = Matrix.Translation(at) @ Matrix.Rotation(yaw, 4, 'Z') @ Matrix.Scale(scale, 4)
    copies = place(group, 'decoracao/quadro-abstrato-vertical', label, at, yaw, scale)
    remade = {}
    for obj in copies:
        for slot in obj.material_slots:
            mat = slot.material
            if not mat or not mat.use_nodes:
                continue
            nodes = [n for n in mat.node_tree.nodes if n.type == 'TEX_COORD' and n.object]
            if not nodes:
                continue
            if mat not in remade:
                clone = mat.copy()
                for node in clone.node_tree.nodes:
                    if node.type == 'TEX_COORD' and node.object:
                        anchor = bpy.data.objects.new(label + ' · coordenadas', None)
                        obj.users_collection[0].objects.link(anchor)
                        anchor.matrix_world = transform @ node.object.matrix_basis
                        node.object = anchor
                remade[mat] = clone
            slot.link = 'OBJECT'
            slot.material = remade[mat]


def furnish():
    decor = collection('Plantas e quadros')
    # Vaso com ramos no tampo, entre a cuba e as toalhas.
    place(decor, 'decoracao/vaso-redondo-canelado', 'Tampo · vaso', (.77, 2.00, .875), 0, .55)
    place(decor, 'decoracao/arranjo-de-ramos', 'Tampo · ramos', (.77, 2.00, .93), 1.9, .46)
    place(decor, 'decoracao/jiboia-pendente', 'Prateleira · jiboia', (E - .085, 2.62, 1.712), -pi / 2, .50)
    place(decor, 'decoracao/vaso-de-gres-pintado', 'Prateleira · vaso', (E - .085, 2.83, 1.712), 0, .55)
    place(decor, 'decoracao/ficus-de-piso', 'Ficus do banheiro', (W + .27, .36, 0), .9, .62)
    framed_print(decor, 'Quadro do banheiro', (W + .022, 1.30, 1.58), pi / 2, .66)
    bpy.data.batch_remove([o for group in loaded.values() for o in group])


# ---------------------------------------------------------------- montagem
shell = collection('Arquitetura')
build_into(shell, architecture)
build_into(shell, window)
build_into(shell, door)
build_into(collection('Vista da janela'), city_backdrop)

bath = collection('Banheiro')
build_into(bath, vanity)
build_into(bath, basin)
build_into(bath, wall_tap)
build_into(bath, toilet)
build_into(bath, paper_holder)
build_into(bath, shower)
build_into(bath, niche)

product = collection('Produto Elegance · Espelho retangular em alumínio bronze')
build_into(product, mirror)

props = collection('Objetos do banheiro')
build_into(props, towels_west)
build_into(props, counter_objects)
build_into(props, floor_objects)
build_into(props, wall_shelves)
furnish()

# Unifica texturas repetidas vindas das peças da biblioteca.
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


# ---------------------------------------------------------------- luz
def lighting():
    x0, x1, z0, z1 = WIN
    area('Janela · luz do entardecer', ((x0 + x1) / 2, N + .04, (z0 + z1) / 2), (0, -1, -.28), 24,
         (.96, .96, .95), x1 - x0 - .08, z1 - z0 - .08)
    area('Preenchimento do teto', (-.22, 1.65, CEIL - .03), (0, 0, -1), 22, (1, .87, .73), .85, 1.9)
    area('Preenchimento do box', (0, 3.48, CEIL - .03), (0, 0, -1), 10, (1, .89, .76), 1.2, .6)
    area('Rebatida do espelho', (W + .05, 1.7, 1.65), (1, 0, -.12), 8, (1, .86, .70), 1.5, 1.2)
    for (x, y), power in zip(SPOTS, (13, 13, 10, 12, 12, 10, 10)):
        data = bpy.data.lights.new('Spot de teto', 'SPOT')
        data.energy, data.color = power * 1.2, (1, .78, .56)
        data.spot_size, data.spot_blend, data.shadow_soft_size = math.radians(96), .85, .04
        obj = link(bpy.data.objects.new(data.name, data))
        obj.location = (x, y, CEIL - .03)


build_into(collection('Luzes'), lighting)
world = bpy.data.worlds.new('Céu quente')
scene.world = world
world.use_nodes = True
background = world.node_tree.nodes['Background']
background.inputs[0].default_value = (.72, .74, .78, 1)
background.inputs[1].default_value = .6


def new_camera(name, position):
    data = bpy.data.cameras.new(name)
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = position
    data.clip_start = .03
    return obj


# Foto: da parede oeste, olhando o espelho, com o box à esquerda e a porta à direita.
photo = new_camera('Foto', (-.965, 1.12, 1.45))
photo.rotation_euler = (pi / 2, 0, math.radians(-67))
photo.data.lens, photo.data.sensor_width, photo.data.shift_y = 17.5, 36, -.085
panorama = new_camera('Panorama', (-.30, 1.65, 1.55))
panorama.rotation_euler = (pi / 2, 0, 0)
panorama.data.type = 'PANO'
panorama.data.panorama_type = 'EQUIRECTANGULAR'
scene.camera = photo

scene.unit_settings.system = 'METRIC'
scene.render.engine = 'CYCLES'
scene.cycles.max_bounces = 10
scene.cycles.diffuse_bounces = 4
scene.cycles.glossy_bounces = 7
scene.cycles.transparent_max_bounces = 20
scene.cycles.sample_clamp_indirect = 6
scene.cycles.use_denoising = True
scene.cycles.adaptive_threshold = .03
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Medium High Contrast'
scene.view_settings.exposure = .62
scene.render.resolution_percentage = 100
scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
scene.render.image_settings.file_format = 'WEBP'
scene.render.image_settings.color_mode = 'RGB'

bpy.context.preferences.filepaths.save_version = 0
bpy.ops.file.pack_all()
draft_dir = Path(tempfile.gettempdir()) / 'elegance-banheiro2-360'
draft_dir.mkdir(parents=True, exist_ok=True)
blend = ROOT / 'blender' / 'banheiro2-360.blend'
bpy.ops.wm.save_as_mainfile(filepath=str(blend), compress=True)
print('Cena montada:', len(scene.objects), 'objetos', flush=True)
if args.only == 'montar':
    sys.exit(0)

# ---------------------------------------------------------------- render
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

out = draft_dir if args.draft or args.only == 'detalhes' else ROOT / 'dist' / 'teste-360'
out.mkdir(parents=True, exist_ok=True)


def render(camera, size, filename, samples, limit=None):
    scene.camera = camera
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.cycles.samples = args.samples or samples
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
            ('bancada', (-.55, 1.55, 1.50), (.75, 1.65, .95), 28),
            ('box', (-.55, 1.45, 1.55), (.30, 3.4, 1.05), 24),
            ('porta', (.15, 2.80, 1.55), (-.45, .4, 1.05), 20),
            ('oeste', (.40, 2.55, 1.55), (-.95, 1.5, 1.05), 20)]:
        camera = new_camera(name, at)
        camera.data.lens = lens
        camera.rotation_euler = (Vector(target) - Vector(at)).to_track_quat('-Z', 'Y').to_euler()
        render(camera, (900, 600), name + '.webp', 24)
    sys.exit(0)

if args.only in (None, 'foto'):
    render(photo, (960, 540) if args.draft else (1920, 1080), 'banheiro2-foto.webp', 24 if args.draft else 64)
if args.only in (None, 'pano'):
    render(panorama, (1536, 768) if args.draft else (8192, 4096), 'banheiro2.webp',
           16 if args.draft else 24, 6_000_000)
    if not args.draft:
        mobile = bpy.data.images.load(str(out / 'banheiro2.webp'))
        mobile.scale(4096, 2048)
        mobile.filepath_raw = str(out / 'banheiro2-4096.webp')
        mobile.file_format = 'WEBP'
        mobile.save()
