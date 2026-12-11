"""Monta e renderiza o Banheiro 1 360° Elegance (Blender 5.2).

blender -b -Y --factory-startup --python-exit-code 1 --python tools/banheiro1-360.py -- --draft
Sem --draft gera os arquivos de entrega em dist/teste-360/.
--only montar | foto | pano | detalhes

Usa os materiais de blender/biblioteca/. Grava blender/banheiro1-360.blend.
O espelho redondo iluminado fica numa coleção própria
("Produto Elegance · Espelho redondo iluminado") para ser trocado pelo produto real.

Medidas em metros. +Y é a parede do espelho, -X é o box com a janela e
-Y é a porta, que dá para o quarto.
"""
import argparse
import math
from pathlib import Path
import random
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
TAU = math.tau
sin, cos, pi = math.sin, math.cos, math.pi

bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
for leftover in list(bpy.data.collections):
    bpy.data.collections.remove(leftover)
scene = bpy.context.scene
scene.name = 'Banheiro 1 360°'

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
    gloss.inputs['Color'].default_value = (.92, .88, .82, 1)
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


def limestone(name, base, variation, rough, seed, size=2.4):
    """Calcário de grande formato: nuvens suaves, veios claros e grãos finos."""
    rng = np.random.default_rng(seed)
    n = 2048
    shape = (n, n)
    cloud = (value_noise(rng, shape, (5, 5)) * .45 + value_noise(rng, shape, (13, 11)) * .30 +
             value_noise(rng, shape, (37, 41)) * .17 + value_noise(rng, shape, (110, 120)) * .08)
    t = ((cloud - .5) * 2.2)[:, :, None]
    color = np.array(base, np.float32) + t * np.array(variation, np.float32)
    grain_a = value_noise(rng, shape, (900, 900))
    grain_b = value_noise(rng, shape, (420, 460))
    color += ((grain_a - .5) * .055)[:, :, None]
    color -= (np.clip((grain_b - .76) * 6, 0, 1) * .085)[:, :, None]
    color += (np.clip((.22 - grain_b) * 6, 0, 1) * .045)[:, :, None]
    image = packed_image(name + ' · cor', color)
    mat = co.material(name, base, rough)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    uv = nodes.new('ShaderNodeTexCoord')
    mapping = nodes.new('ShaderNodeMapping')
    mapping.inputs['Scale'].default_value = (1 / size, 1 / size, 1)
    links.new(uv.outputs['UV'], mapping.inputs['Vector'])
    tex = nodes.new('ShaderNodeTexImage')
    tex.image = image
    tex.extension = 'MIRROR'
    links.new(mapping.outputs[0], tex.inputs['Vector'])
    p = principled(mat)
    links.new(tex.outputs['Color'], p.inputs['Base Color'])
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Distance'].default_value = .0007
    bump.inputs['Strength'].default_value = .35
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
wall_stone = limestone('Calcário areia das paredes', (.775, .700, .590), (.055, .052, .046), .46, 31)
floor_stone = limestone('Calcário areia do piso', (.770, .700, .595), (.045, .042, .037), .34, 57)
counter_stone = limestone('Pedra creme da bancada', (.835, .765, .655), (.030, .028, .025), .26, 83, 1.2)
basin_stone = limestone('Pedra creme da cuba', (.855, .795, .695), (.022, .021, .019), .34, 91, .9)
grout = co.material('Rejunte areia', (.36, .29, .21), .85)
ceiling = co.material('Teto marfim', (.74, .70, .63), .8)
paint = co.material('Parede do quarto', (.56, .47, .36), .85)
frame = co.grain(co.material('Alumínio bronze escuro anodizado', (.030, .023, .017), .30, .85), 1500, .00003)
gunmetal = co.grain(co.material('Bronze grafite escovado', (.155, .122, .095), .30, .95), 1100, .00004)
steel = co.grain(co.material('Aço inox escovado', (.50, .48, .45), .30, 1.0), 1100, .00004)
porcelain = co.material('Louça sanitária branca', (.80, .775, .725), .10)
mirror_mat = co.material('Espelho', (.90, .90, .89), 0.0, 1.0)
shower_glass = glass('Vidro incolor do box', (.91, .945, .925), .075, .004)
window_glass = glass('Vidro da janela', (.97, .98, .98), .03)
clear_glass = glass('Vidro de decoração', (.94, .96, .93), .07)
led = emissive('LED 2700 K', (1, .55, .22), 9)
mirror_led = emissive('LED 2700 K do espelho', (1, .43, .095), 66)
led_soft = emissive('LED 2700 K difuso', (1, .62, .30), 5)
flame = emissive('Vela acesa', (1, .52, .16), 14)
candle_glass = emissive('Copo canelado da vela', (1, .55, .20), .55)
towel_mat = co.grain(co.material('Algodão felpudo creme', (.74, .66, .53), .98), 240, .0045,
                     [(.36, (.64, .56, .44)), (.64, (.80, .72, .59))])
principled(towel_mat).inputs['Sheen Weight'].default_value = .35
towel_band = co.grain(co.material('Barrado de algodão', (.62, .53, .41), .85), 1400, .0004)
rug_mat = co.grain(co.material('Tapete de algodão taupe', (.25, .19, .13), .95), 150, .008,
                   [(.38, (.16, .12, .08)), (.62, (.34, .27, .18))])
amber_glass = co.material('Frasco âmbar', (.105, .036, .008), .10)
soap = co.material('Sabonete líquido', (.52, .33, .055), .08)
label_paper = co.material('Rótulo de papel', (.55, .45, .30), .7)
paper = co.material('Papel de gravura', (.72, .65, .53), .8)
ink = co.material('Aquarela ocre', (.52, .37, .21), .75)
wash = co.material('Aquarela areia', (.60, .49, .35), .8)
umber = co.material('Aquarela sombra', (.33, .24, .16), .8)
linen = co.grain(co.material('Linho da cama', (.55, .47, .37), .92), 260, .0018)
charcoal = co.grain(co.material('Almofada grafite', (.07, .065, .06), .92), 260, .0018)
shade = emissive('Cúpula do abajur', (1, .66, .34), 3.2)
clay = co.grain(co.material('Cerâmica terrosa', (.30, .20, .12), .5), 600, .0002)
soil = co.material('Terra', (.03, .018, .008), .95)
stem_mat = co.material('Haste vegetal', (.075, .085, .025), .7)


# ---------------------------------------------------------------- geometria
def link(obj):
    bpy.context.collection.objects.link(obj)
    return obj


def box(name, x, y, z, mat, edge=.003, grain='h', offset=None):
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
        mod.width, mod.segments = edge, 3
        obj.modifiers.new('Normais ponderadas', 'WEIGHTED_NORMAL')
    return obj


def area(name, at, direction, power, color, width, height, camera=False):
    data = bpy.data.lights.new(name, 'AREA')
    data.energy, data.color = power, color
    data.shape, data.size, data.size_y = 'RECTANGLE', width, height
    obj = link(bpy.data.objects.new(name, data))
    obj.location = at
    obj.rotation_euler = Vector(direction).to_track_quat('-Z', 'Y').to_euler()
    obj.visible_camera = camera
    obj.visible_glossy = False
    return obj


def disc(name, at, radius, height, mat, edge=.002):
    r, h, e = radius, height, min(edge, radius * .4, height * .4)
    return co.lathe(name, [(0, 0), (r - e, 0), (r, e), (r, h - e), (r - e, h), (0, h)], mat, at)


def wall_disc(name, x, y, z, radius, depth, mat, edge=.002):
    """Disco preso numa parede voltada para -Y; sai `depth` a partir de y."""
    obj = disc(name, (0, 0, 0), radius, depth, mat, edge)
    obj.location, obj.rotation_euler = (x, y, z), (pi / 2, 0, 0)
    return obj


def sphere(name, at, radius, mat, squash=1.0):
    profile = [(radius * sin(pi * i / 16), -radius * squash * cos(pi * i / 16)) for i in range(17)]
    return co.lathe(name, profile, mat, at)


def loft(name, rings, mat, uv_scale=1.0):
    """Superfície fechada por anéis de mesmo número de pontos, com tampas."""
    n = len(rings[0])
    rings = [[Vector(p) for p in ring] for ring in rings]

    def inset(ring, amount):
        center = sum(ring, Vector()) / len(ring)
        return [p.lerp(center, amount) for p in ring]

    rings = [inset(rings[0], .5), inset(rings[0], .04)] + rings + [inset(rings[-1], .04), inset(rings[-1], .5)]
    verts = [p for ring in rings for p in ring]
    faces, uv = [], []
    for j in range(len(rings) - 1):
        for i in range(n):
            face = (j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i)
            faces.append(face)
            uv.append(tuple(((verts[k].x + verts[k].y * .7) * uv_scale, (verts[k].z + verts[k].y * .7) * uv_scale)
                            for k in face))
    for ring_index, order in ((0, range(n - 1, -1, -1)), (len(rings) - 1, range(n))):
        face = tuple(ring_index * n + i for i in order)
        faces.append(face)
        uv.append(tuple((verts[k].x * uv_scale, verts[k].y * uv_scale) for k in face))
    return co.mesh(name, verts, faces, mat, uv)


def rounded_rect(cx, cy, half_x, half_y, radius, z, steps=14):
    r = max(.001, min(radius, half_x, half_y))
    points = []
    for sx, sy, start in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        for i in range(steps + 1):
            a = math.radians(start + 90 * i / steps)
            points.append((cx + sx * (half_x - r) + r * cos(a), cy + sy * (half_y - r) + r * sin(a), z))
    return points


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


# ---------------------------------------------------------------- arquitetura
CEIL = 2.42
LEFT, RIGHT = -2.12, .71          # faces internas das paredes laterais
BACK, FRONT = 3.20, .56           # parede do espelho e face interna da parede da porta
DOOR_X = (-.44, .68)
DOOR_Z = 2.22


def tiled(axis, face, outward, span, height, mat=None, thickness=.16):
    """Parede revestida com placas de 120 cm e junta de 2 mm.

    axis é o eixo normal à parede ('x' ou 'y'), face é a coordenada da face
    visível e outward (+1/-1) indica para onde a parede tem espessura.
    """
    def cuts(a, b, step, origin):
        marks = [a]
        k = math.floor((a - origin) / step) + 1
        while origin + k * step < b - .004:
            if origin + k * step > a + .004:
                marks.append(origin + k * step)
            k += 1
        return marks + [b]

    along = cuts(*span, 1.20, -1.47 if axis == 'y' else .58)
    levels = cuts(*height, 1.20, 0)
    for a, b in zip(along, along[1:]):
        for c, d in zip(levels, levels[1:]):
            depth = sorted((face, face + outward * .014))
            u = (a + .0009 if a != span[0] else a, b - .0009 if b != span[1] else b)
            w = (c + .0009 if c != height[0] else c, d - .0009 if d != height[1] else d)
            x, y = (depth, u) if axis == 'x' else (u, depth)
            box('Revestimento 120 cm', x, y, w, mat or wall_stone, .0006, offset=(.31, .17))
    depth = sorted((face + outward * .012, face + outward * thickness))
    x, y = (depth, span) if axis == 'x' else (span, depth)
    box('Alvenaria', x, y, height, grout, 0)


def architecture():
    box('Contrapiso', (-2.35, .95), (.42, 3.40), (-.2, -.015), grout, 0)
    xs = (LEFT - .02, -1.51, -.61, .29, RIGHT + .02)
    ys = (.42, .95, 1.85, 2.75, BACK + .02)
    for x0, x1 in zip(xs, xs[1:]):
        for y0, y1 in zip(ys, ys[1:]):
            box('Piso 90 cm', (x0 + .001, x1 - .001), (y0 + .001, y1 - .001), (-.016, 0), floor_stone, .0006,
                offset=(.8, .35))
    box('Teto', (-2.35, .95), (.42, 3.40), (CEIL, CEIL + .16), ceiling, 0)
    tiled('y', BACK, 1, (-2.28, .87), (0, CEIL))
    tiled('x', RIGHT, 1, (FRONT, BACK), (0, CEIL))
    # Parede esquerda com os vãos do nicho e da janela.
    for span, heights in (
            ((FRONT, 2.45), ((0, CEIL),)),
            ((2.45, 2.55), ((0, 1.10), (1.40, CEIL))),
            ((2.55, 3.08), ((0, 1.10), (1.40, 1.52), (2.22, CEIL))),
            ((3.08, 3.14), ((0, 1.10), (1.40, CEIL))),
            ((3.14, BACK), ((0, CEIL),))):
        for height in heights:
            tiled('x', LEFT, -1, span, height)
    box('Nicho · fundo', (-2.30, -2.265), (2.45, 3.14), (1.10, 1.40), wall_stone, .001)
    box('Nicho · base de pedra', (-2.268, LEFT + .006), (2.451, 3.139), (1.088, 1.102), counter_stone, .002)
    box('Nicho · canal do LED', (-2.150, -2.128), (2.46, 3.13), (1.392, 1.399), frame, .001)
    box('Nicho · fita LED', (-2.146, -2.132), (2.47, 3.12), (1.389, 1.3925), led, 0)
    area('Nicho · luz', (-2.16, 2.795, 1.385), (-.25, 0, -1), 1.3, (1, .58, .27), .62, .04).rotation_euler = (0, math.radians(14), 0)
    box('Janela · peitoril', (-2.275, LEFT + .012), (2.551, 3.079), (1.508, 1.522), counter_stone, .002)
    # Esquadria de alumínio bronze.
    x = (-2.235, -2.185)
    for y in ((2.551, 2.592), (3.038, 3.079)):
        box('Janela · montante', x, y, (1.522, 2.219), frame, .003, 'v')
    for z in ((1.522, 1.565), (2.178, 2.219)):
        box('Janela · travessa', x, (2.592, 3.038), z, frame, .003)
    box('Janela · fecho', (-2.186, -2.170), (2.79, 2.86), (1.545, 1.562), gunmetal, .004)
    pane = co.mesh('Janela · vidro', [(-2.21, 2.59, 1.56), (-2.21, 3.04, 1.56), (-2.21, 3.04, 2.18),
                                      (-2.21, 2.59, 2.18)], [(0, 1, 2, 3)], window_glass, flat=True)
    pane.visible_shadow = False
    # Parede da porta.
    tiled('y', FRONT, -1, (-2.28, DOOR_X[0] - .06), (0, CEIL), thickness=.14)
    tiled('y', FRONT, -1, (DOOR_X[1] + .06, .87), (0, CEIL), thickness=.14)
    tiled('y', FRONT, -1, (DOOR_X[0] - .06, DOOR_X[1] + .06), (DOOR_Z + .07, CEIL), thickness=.14)
    # Batente e guarnição de nogueira.
    for x0, x1 in ((DOOR_X[0] - .075, DOOR_X[0]), (DOOR_X[1], DOOR_X[1] + .075)):
        box('Porta · batente', (x0, x1), (.40, FRONT + .006), (0, DOOR_Z + .075), walnut, .004, 'v')
    box('Porta · verga', (DOOR_X[0], DOOR_X[1]), (.40, FRONT + .006), (DOOR_Z, DOOR_Z + .075), walnut, .004)
    box('Porta · chapa-testa', (DOOR_X[0] - .001, DOOR_X[0] + .0025), (.49, .535), (.94, 1.14), steel, .001)
    for z in (.975, 1.105):
        co.pipe('Porta · parafuso', [(DOOR_X[0] + .002, .512, z), (DOOR_X[0] + .0045, .512, z)], .006, gunmetal)
    box('Porta · soleira de pedra', DOOR_X, (.42, FRONT), (-.005, .004), counter_stone, .001)
    # Teto: spots embutidos.
    for x, y in ((-1.80, 2.35), (-.95, 1.35), (-.80, 2.55), (.28, 2.60), (.05, 1.35)):
        disc('Aro do spot', (x, y, CEIL - .007), .048, .007, steel)
        disc('Spot aceso', (x, y, CEIL - .009), .028, .003, led_soft, .0008)


def door_leaf():
    """Folha aberta para dentro, com maçaneta de alavanca e roseta da chave."""
    hinge, tip = Vector((.672, .575, 0)), Vector((.405, 1.325, 0))
    along = tip - hinge
    width = along.length
    transform = Matrix.Translation(hinge) @ Matrix.Rotation(math.atan2(along.y, along.x), 4, 'Z')
    before = set(scene.collection.objects)
    # Local: x ao longo da folha, +y é a face voltada para a câmera da foto.
    box('Porta · folha de nogueira', (0, width), (-.02, .02), (.008, DOOR_Z - .006), walnut, .003, 'v',
        offset=(.4, .3))
    for side in (1, -1):
        x = width - .075
        for z, r in ((1.115, .034), (.985, .031)):
            obj = disc('Porta · roseta', (0, 0, 0), r, .012, gunmetal, .003)
            obj.location, obj.rotation_euler = (x, side * .02, z), (-side * pi / 2, 0, 0)
        co.pipe('Porta · pescoço da maçaneta', [(x, side * .03, 1.115), (x, side * .066, 1.115)], .0115, gunmetal)
        box('Porta · alavanca', (x - .135, x + .013), sorted((side * .054, side * .074)), (1.104, 1.126),
            gunmetal, .008)
        box('Porta · fenda da chave', (x - .0035, x + .0035), sorted((side * .031, side * .033)), (.970, 1.0),
            black, .001)
    for obj in [o for o in scene.collection.objects if o not in before]:
        obj.matrix_world = transform @ obj.matrix_basis


# ---------------------------------------------------------------- gabinete e bancada
COUNTER = .87
CAB_X = (-.80, RIGHT)


def vanity():
    x0, x1 = CAB_X
    box('Gabinete · caixa suspensa', (x0 + .004, x1 - .002), (2.71, BACK - .001), (.315, .815), walnut, .002)
    box('Gabinete · lateral', (x0, x0 + .02), (2.675, BACK - .001), (.315, .815), walnut, .002, 'h')
    # Uma gaveta inteira em cima e duas embaixo, com cava no lugar de puxador.
    box('Gabinete · gaveta superior', (x0 + .022, x1 - .004), (2.675, 2.70), (.578, .782), walnut, .0025,
        offset=(.21, .12))
    middle = x0 + .45
    for a, b, off in ((x0 + .022, middle - .0015, (.9, .55)), (middle + .0015, x1 - .004, (.05, .40))):
        box('Gabinete · gaveta inferior', (a, b), (2.675, 2.70), (.318, .547), walnut, .0025, offset=off)
    for z in ((.549, .576), (.784, .815)):
        box('Gabinete · cava de alumínio', (x0 + .02, x1 - .003), (2.697, 2.712), z, gunmetal, .001)
    box('Bancada de pedra', (x0 - .022, x1 - .001), (2.645, BACK - .001), (.815, COUNTER), counter_stone, .004,
        offset=(.15, .45))


def basin():
    cx, cy, z = -.065, 2.895, COUNTER
    rings = []
    for inset, h in ((.050, .001), (.022, .008), (.008, .028), (.001, .065), (0, .142), (.003, .149),
                     (.009, .152), (.016, .150), (.021, .143), (.034, .090), (.055, .055), (.095, .042)):
        rings.append(rounded_rect(cx, cy, .310 - inset, .175 - inset, .160 - inset * .75, z + h))
    loft('Cuba de apoio oval', rings, basin_stone, 1.0)
    disc('Cuba · válvula', (cx, cy + .02, z + .043), .026, .004, gunmetal)


def faucet():
    x, y, z = -.062, 3.135, COUNTER
    disc('Torneira · base', (x, y, z), .030, .010, gunmetal)
    disc('Torneira · corpo alto', (x, y, z + .008), .022, .315, gunmetal, .005)
    disc('Torneira · junta', (x, y, z + .255), .0232, .004, black)
    co.pipe('Torneira · bica', [(x, y - .015, z + .285), (x, y - .150, z + .272)], .0125, gunmetal)
    disc('Torneira · aerador', (x, y - .140, z + .252), .0095, .012, black)
    co.pipe('Torneira · alavanca', [(x, y, z + .322), (x, y, z + .338)], .017, gunmetal)
    co.pipe('Torneira · pino', [(x, y, z + .336), (x + .052, y - .02, z + .350)], .0052, gunmetal)


def folded_towel(name, cx, cy, z, half_x, half_y, height):
    r = height / 2
    rings = []
    rng = random.Random(f'{name}{z}')
    for i in range(25):
        a = -pi / 2 + pi * i / 24
        grow = cos(a) ** .55 if abs(a) < pi / 2 - .01 else 0
        # Vinco no meio: a toalha dobrada mostra duas camadas.
        crease = .013 * math.exp(-(sin(a) / .13) ** 2)
        inset = .030 * (1 - grow) + crease
        ring_points = rounded_rect(cx, cy, half_x - inset, half_y - inset, .048 - inset * .6,
                                   z + r + r * math.copysign(abs(sin(a)) ** .75, a))
        rings.append([(x + rng.uniform(-.0012, .0012), y + rng.uniform(-.0012, .0012),
                       h + (rng.uniform(-.0012, .0012) if 0 < i < 24 else 0)) for x, y, h in ring_points])
    loft(name, rings, towel_mat)
    # Barrado trançado.
    for dz in (-.014, -.019, -.024):
        co.pipe(name + ' · barrado', [(cx - half_x + .045, cy - half_y + .0012, z + r + dz),
                                      (cx + half_x - .045, cy - half_y + .0012, z + r + dz)], .0017, towel_band)


def counter_towels():
    folded_towel('Toalha de rosto dobrada', .475, 2.885, COUNTER - .001, .165, .135, .088)
    folded_towel('Toalha de rosto dobrada', .472, 2.89, COUNTER + .083, .160, .130, .084)


def pump(x, y, z):
    disc('Frasco · gola', (x, y, z), .014, .022, black, .003)
    co.pipe('Frasco · haste', [(x, y, z + .02), (x, y, z + .052)], .0045, black)
    box('Frasco · bico', (x - .047, x + .012), (y - .008, y + .008), (z + .048, z + .062), black, .004)


def tray_set():
    z = COUNTER
    box('Bandeja de nogueira', (-.752, -.430), (2.775, 3.045), (z, z + .014), walnut, .005)
    for a, b in (((-.752, -.430), (2.775, 2.787)), ((-.752, -.430), (3.033, 3.045)),
                 ((-.752, -.740), (2.787, 3.033)), ((-.442, -.430), (2.787, 3.033))):
        box('Bandeja · borda', a, b, (z + .012, z + .030), walnut, .004)
    top = z + .0145
    # Vaso de vidro com eucalipto.
    vx, vy = -.655, 2.955
    shell = co.lathe('Vaso de vidro', [(0, .004), (.052, .004), (.062, .018), (.064, .095), (.055, .135),
                                       (.029, .160), (.027, .182), (.034, .190)], clear_glass, (vx, vy, top))
    shell.visible_shadow = False
    co.pipe('Vaso · borda', [(vx + .034 * cos(i * TAU / 40), vy + .034 * sin(i * TAU / 40), top + .190)
                             for i in range(40)], .0018, clear_glass, True)
    greens = [co.leaf_material('Eucalipto · verde acinzentado', [(.3, (.060, .095, .045)), (.7, (.15, .20, .10))]),
              co.leaf_material('Eucalipto · verde oliva', [(.3, (.075, .095, .022)), (.7, (.19, .21, .065))])]
    rng = random.Random(41)
    tips = ((-.10, .00, .46), (-.04, .04, .40), (.03, -.02, .50), (.14, -.03, .37), (.23, -.06, .36),
            (-.12, -.05, .30), (.08, .05, .31), (.02, -.08, .27))
    for dx, dy, h in tips:
        base = Vector((vx - dx * .12, vy - dy * .12, top + .012))
        neck = Vector((vx + dx * .08, vy + dy * .08, top + .180))
        tip = Vector((vx + dx, vy + dy, top + h))
        path = co.smooth_path([base, neck, neck.lerp(tip, .55) + Vector((0, 0, .025)), tip], 12)
        co.pipe('Eucalipto · haste', path, .0019, stem_mat)
        for k in range(15, len(path), 3):
            direction = (path[k] - path[k - 1]).normalized()
            side = direction.cross(Vector((0, 1, 0))).normalized()
            for s in (-1, 1):
                if rng.random() < .15:
                    continue
                leaf_dir = side * s + direction * .55 + Vector((0, rng.uniform(-.35, .35), 0))
                normal = Vector((rng.uniform(-.45, .45), -1, rng.uniform(-.1, .7)))
                length = rng.uniform(.040, .058)
                co.leaf('Eucalipto · folha', path[k], leaf_dir, normal, length, length * .78,
                        rng.choice(greens))
    # Vela em copo canelado.
    cx, cy = -.575, 2.845
    co.lathe('Vela · copo canelado', [(0, 0), (.036, 0), (.039, .004), (.039, .090), (.035, .090), (.034, .070),
                                      (0, .068)], candle_glass, (cx, cy, top), ribs=.045)
    sphere('Vela · chama', (cx, cy, top + .092), .007, flame, 1.7)
    data = bpy.data.lights.new('Vela · luz', 'POINT')
    data.energy, data.color, data.shadow_soft_size = .35, (1, .50, .18), .02
    light = link(bpy.data.objects.new(data.name, data))
    light.location = (cx, cy, top + .125)
    # Saboneteira.
    sx, sy = -.490, 2.915
    co.lathe('Saboneteira · líquido', [(0, .004), (.033, .004), (.036, .012), (.036, .105), (.032, .115),
                                       (0, .116)], soap, (sx, sy, top))
    shell = co.lathe('Saboneteira · vidro', [(0, 0), (.037, 0), (.040, .008), (.040, .130), (.030, .147),
                                             (.015, .152), (.015, .160)], clear_glass, (sx, sy, top))
    shell.visible_shadow = False
    box('Saboneteira · rótulo', (sx - .024, sx + .024), (sy - .0425, sy - .0400), (top + .035, top + .092),
        label_paper, .0008)
    pump(sx, sy, top + .156)


def waste_bin():
    co.lathe('Lixeira', [(0, 0), (.070, 0), (.076, .006), (.076, .285), (.073, .292), (.069, .285),
                         (.068, .02), (0, .02)], gunmetal, (-.885, 2.80, .001))


def rug():
    box('Tapete', (-.62, .30), (2.02, 2.52), (.001, .016), rug_mat, .006, offset=(0, 0))


# ---------------------------------------------------------------- bacia sanitária
def toilet():
    cx, back = -1.19, BACK - .004

    def outline(half, front, z):
        """Planta em D: fundo reto e frente arredondada."""
        mid = front + .24 if front + .24 < back - .1 else back - .1
        points = []
        for i in range(9):
            points.append((cx - half, back - .012 - (back - .012 - mid) * i / 8, z))
        for i in range(1, 48):
            t = pi * i / 48
            points.append((cx - half * math.copysign(abs(cos(t)) ** .82, cos(t)),
                           mid - (mid - front) * sin(t) ** .82, z))
        for i in range(9):
            points.append((cx + half, mid + (back - .012 - mid) * i / 8, z))
        for i in range(1, 12):
            points.append((cx + half - 2 * half * i / 12, back, z))
        return points

    body = [outline(h, f, z) for h, f, z in (
        (.122, 2.700, .001), (.132, 2.682, .016), (.134, 2.676, .10), (.146, 2.640, .19), (.166, 2.575, .29),
        (.179, 2.535, .36), (.181, 2.528, .398), (.176, 2.533, .405))]
    loft('Bacia sanitária', body, porcelain)
    seat = [outline(h, f, z) for h, f, z in ((.176, 2.532, .410), (.183, 2.524, .414), (.184, 2.522, .424),
                                              (.181, 2.526, .427))]
    loft('Bacia · assento', seat, porcelain)
    lid = [outline(h, f, z) for h, f, z in ((.180, 2.527, .429), (.183, 2.524, .434), (.180, 2.528, .446),
                                             (.165, 2.545, .452))]
    loft('Bacia · tampa', lid, porcelain)
    tank = [rounded_rect(cx, back - .092, .178 - i, .090 - i, .045 - i, z)
            for i, z in ((.012, .452), (.002, .462), (0, .50), (0, .815), (.003, .822))]
    loft('Caixa acoplada', tank, porcelain)
    cover = [rounded_rect(cx, back - .093, .183 - i, .093 - i, .048 - i, z)
             for i, z in ((.004, .826), (0, .830), (0, .855), (.006, .862))]
    loft('Caixa acoplada · tampa', cover, porcelain)
    disc('Caixa acoplada · botão', (cx, back - .095, .861), .028, .006, steel)


# ---------------------------------------------------------------- toalha de banho pendurada
def towel_rail():
    z, y = 1.70, 3.125
    x0, x1 = -1.36, -.90
    co.pipe('Porta-toalha · barra', [(x0, y, z), (x1, y, z)], .010, gunmetal)
    for x in (x0 + .012, x1 - .012):
        co.pipe('Porta-toalha · braço', [(x, y, z), (x, BACK - .008, z)], .009, gunmetal)
        wall_disc('Porta-toalha · base', x, BACK, z, .022, .012, gunmetal)


def bath_towel():
    z, y = 1.70, 3.125
    x0, x1 = -1.285, -.975
    front, behind, r = .56, .40, .019

    def drape(u, v, lift=0.0):
        length = front + behind + pi * r
        s = v * length
        x = x0 + (x1 - x0) * u
        if s < front:                       # caimento da frente, de baixo para cima
            h = z - front + s
            fall = (front - s) / front
            yy = y - r - lift - .006 * fall * sin(u * 11 + .7) * (.4 + fall) - .004 * sin(u * 23) * fall
            xx = x + .006 * fall * sin(s * 9) * (u - .5) * 2
            return (xx, yy, h)
        if s < front + pi * r:
            a = (s - front) / r
            return (x, y - (r + lift) * cos(a), z + (r + lift) * sin(a))
        s -= front + pi * r
        return (x, y + r + lift, z - s)

    obj = co.surface('Toalha de banho', lambda u, v: drape(u, v), towel_mat, 60, 110, (.31, 1.02))
    co.solidify(obj, .011).modifiers[-1].offset = 0
    total = front + behind + pi * r
    for h in (.045, .062, .105, .122, .139):
        co.pipe('Toalha · barrado', [drape(i / 60, h / total, .0062) for i in range(61)], .0026, towel_band)


# ---------------------------------------------------------------- box e chuveiro
GLASS_X = -1.51


def pane(name, x, y0, y1, z0, z1):
    points = [(x, y0, z0), (x, y1, z0), (x, y1, z1), (x, y0, z1)]
    obj = co.mesh(name, points, [(0, 1, 2, 3)], shower_glass, flat=True)
    obj.visible_shadow = False
    for y in (y0, y1):
        box(name + ' · perfil', (x - .008, x + .008), (y - .007, y + .007), (z0, z1), frame, .002, 'v')
    for z in (z0, z1):
        box(name + ' · travessa', (x - .007, x + .007), (y0, y1), (z - .007, z + .007), frame, .002)


def shower_enclosure():
    box('Box · soleira de pedra', (GLASS_X - .045, GLASS_X + .035), (FRONT, BACK), (0, .035), counter_stone, .005)
    box('Box · trilho superior', (GLASS_X - .028, GLASS_X + .022), (FRONT, BACK - .001), (2.055, 2.098), frame, .004)
    box('Box · trilho inferior', (GLASS_X - .026, GLASS_X + .018), (FRONT, BACK - .001), (.035, .052), frame, .002)
    pane('Box · folha fixa', GLASS_X - .016, 2.31, BACK - .008, .058, 2.058)
    pane('Box · folha de correr', GLASS_X + .006, 1.50, 2.40, .062, 2.054)
    for y in (1.72, 2.28):
        disc('Box · roldana', (GLASS_X + .006, y, 2.096), .012, .008, gunmetal)
    co.pipe('Box · puxador', [(GLASS_X + .035, 1.60, .98), (GLASS_X + .035, 1.60, 1.24)], .008, gunmetal)
    for z in (1.0, 1.22):
        co.pipe('Box · fixação', [(GLASS_X + .035, 1.60, z), (GLASS_X + .008, 1.60, z)], .006, gunmetal)


def shower():
    x = -1.76
    wall_disc('Chuveiro · canopla', x, BACK, 2.12, .034, .014, gunmetal)
    path = co.smooth_path([(x, BACK - .012, 2.12), (x, 3.02, 2.12), (x, 2.80, 2.105), (x, 2.755, 2.075),
                           (x, 2.75, 2.04)], 12)
    co.pipe('Chuveiro · braço', path, .012, gunmetal)
    disc('Chuveiro · junta', (x, 2.75, 2.018), .022, .028, gunmetal, .005)
    disc('Chuveiro · ducha', (x, 2.75, 1.995), .125, .024, steel, .008)
    disc('Chuveiro · face', (x, 2.75, 1.992), .113, .004, gunmetal, .001)
    for ring, count in ((.025, 6), (.052, 12), (.078, 18), (.099, 24)):
        for i in range(count):
            a = i * TAU / count
            disc('Chuveiro · bico', (x + ring * cos(a), 2.75 + ring * sin(a), 1.9895), .0032, .003, steel, .001)
    wall_disc('Registro · canopla', x, BACK, 1.13, .068, .012, gunmetal, .004)
    wall_disc('Registro · corpo', x, BACK - .01, 1.13, .027, .045, gunmetal, .005)
    co.pipe('Registro · alavanca', [(x, BACK - .048, 1.128), (x + .012, BACK - .052, 1.035)], .0095, gunmetal)
    box('Ralo linear', (-2.05, -1.65), (3.06, 3.12), (0, .003), steel, .001)


def niche_items():
    z = 1.1025
    for y, h in ((2.845, .160), (2.935, .165)):
        x = -2.19
        co.soften(co.lathe('Frasco âmbar', [(0, 0), (.036, 0), (.040, .006), (.040, h * .80), (.030, h * .93),
                                            (.015, h), (0, h)], amber_glass, (x, y, z)))
        box('Frasco · rótulo', (x + .0390, x + .0415), (y - .022, y + .022), (z + .03, z + .095), label_paper, .0008)
        disc('Frasco · gola', (x, y, z + h - .004), .014, .022, black, .003)
        co.pipe('Frasco · haste', [(x, y, z + h + .016), (x, y, z + h + .046)], .0045, black)
        box('Frasco · bico', (x - .010, x + .045), (y - .008, y + .008), (z + h + .042, z + h + .056), black, .004)
    px, py = -2.17, 3.062
    co.soften(co.lathe('Vaso do nicho', [(0, 0), (.048, 0), (.058, .008), (.070, .092), (.063, .095),
                                         (.058, .082), (0, .080)], clay, (px, py, z)))
    disc('Terra do vaso', (px, py, z + .074), .058, .008, soil)
    greens = [co.leaf_material('Jiboia do box · verde', [(.3, (.040, .095, .012)), (.7, (.13, .23, .045))]),
              co.leaf_material('Jiboia do box · claro', [(.3, (.080, .15, .018)), (.7, (.23, .31, .07))])]
    rng = random.Random(9)
    for i in range(70):
        a = rng.uniform(0, TAU)
        r = rng.uniform(.005, .075)
        root = Vector((px + r * cos(a) * .7, py + r * sin(a), z + .09 + rng.uniform(0, .075)))
        direction = Vector((cos(a) * .7 + .3, sin(a), rng.uniform(-.4, .5)))
        normal = Vector((rng.uniform(0, 1), rng.uniform(-.7, .2), rng.uniform(.4, 1)))
        length = rng.uniform(.042, .062)
        co.leaf('Folha da jiboia', root, direction, normal, length, length * .75, rng.choice(greens), True)
    for offset, drop in ((-.035, .40), (.025, .30), (.065, .17)):
        path = co.smooth_path([(px, py + offset * .5, z + .09), (LEFT + .035, py + offset, z + .095),
                               (LEFT + .055, py + offset * 1.1, z - .04),
                               (LEFT + .035, py + offset * .8, z - drop * .6),
                               (LEFT + .048, py + offset * 1.3, z - drop)], 12)
        co.pipe('Ramo pendente', path, .002, stem_mat)
        for k in range(14, len(path), 3):
            side = -1 if k % 2 else 1
            direction = Vector((.45, side * .8, -.35))
            normal = Vector((1, rng.uniform(-.4, .4), rng.uniform(0, .7)))
            length = rng.uniform(.036, .052)
            co.leaf('Folha pendente', path[k], direction, normal, length, length * .75, rng.choice(greens), True)


def artwork():
    """Gravura abstrata emoldurada na parede direita."""
    x = RIGHT
    y0, y1, z0, z1 = 2.20, 2.56, 1.33, 2.12
    box('Quadro · papel', (x - .014, x - .001), (y0, y1), (z0, z1), paper, .001)
    for a, b in (((y0 - .012, y0), (z0 - .012, z1 + .012)), ((y1, y1 + .012), (z0 - .012, z1 + .012))):
        box('Quadro · moldura', (x - .028, x - .001), a, b, frame, .002)
    for b in ((z0 - .012, z0), (z1, z1 + .012)):
        box('Quadro · moldura', (x - .028, x - .001), (y0, y1), b, frame, .002)
    rng = random.Random(3)
    for cy, cz, ry, rz, mat, depth in ((2.39, 1.79, .125, .20, wash, .0146), (2.34, 1.65, .085, .13, ink, .0149),
                                       (2.43, 1.58, .035, .17, umber, .0152)):
        outline = []
        for i in range(40):
            a = i * TAU / 40
            wob = 1 + .16 * sin(3 * a + rng.uniform(0, .5)) + .07 * sin(5 * a)
            outline.append((x - depth, cy + ry * wob * cos(a), cz + rz * wob * sin(a)))
        co.mesh('Quadro · mancha', outline, [tuple(range(40))], mat, flat=True)


# ---------------------------------------------------------------- produto: espelho redondo iluminado
MIRROR = Vector((-.048, 3.128, 1.705))
RADIUS = .622


def ring(name, outer, inner, y_front, y_back, mat):
    obj = co.lathe(name, [(inner, .0015), (inner + .0015, 0), (outer - .002, 0), (outer, .002),
                          (outer, y_back - y_front - .002), (outer - .002, y_back - y_front),
                          (inner, y_back - y_front), (inner, .0015)], mat)
    # O torno gira em Z; deitado, a espessura corre em +Y a partir da face.
    obj.location = (MIRROR.x, y_front, MIRROR.z)
    obj.rotation_euler = (-pi / 2, 0, 0)
    return obj


def circle(radius, y, count=192):
    return [(MIRROR.x + radius * cos(i * TAU / count), y, MIRROR.z + radius * sin(i * TAU / count))
            for i in range(count)]


def round_mirror():
    front = MIRROR.y
    ring('Espelho · moldura de alumínio', RADIUS, RADIUS - .011, front, front + .030, frame)
    face = circle(RADIUS - .009, front + .006)
    co.mesh('Espelho · lâmina 5 mm', face, [tuple(range(len(face)))], mirror_mat, flat=True)
    back = disc('Espelho · caixa traseira', (0, 0, 0), RADIUS - .085, .022, frame)
    back.location, back.rotation_euler = (MIRROR.x, front + .008, MIRROR.z), (-pi / 2, 0, 0)
    co.pipe('Espelho · fita LED 2700 K', circle(RADIUS - .045, front + .030), .0055, mirror_led, True)
    # Distanciadores até a parede.
    for a in (math.radians(55), math.radians(125), math.radians(270)):
        x, z = MIRROR.x + .30 * cos(a), MIRROR.z + .30 * sin(a)
        co.pipe('Espelho · fixação', [(x, front + .02, z), (x, BACK, z)], .012, frame)


# ---------------------------------------------------------------- quarto visto pela porta
def bedroom():
    floor = limestone('Piso do quarto', (.50, .38, .26), (.03, .025, .02), .42, 7)
    box('Quarto · piso', (-2.6, 2.4), (-3.7, .42), (-.12, -.002), floor, 0)
    box('Quarto · teto', (-2.6, 2.4), (-3.7, .42), (CEIL, CEIL + .12), ceiling, 0)
    box('Quarto · parede esquerda', (-2.72, -2.6), (-3.7, .42), (0, CEIL), paint, 0)
    box('Quarto · parede direita', (1.65, 1.77), (-3.7, .42), (0, CEIL), paint, 0)
    box('Quarto · fundo', (-2.6, 1.65), (-3.82, -3.7), (0, CEIL), paint, 0)
    box('Quarto · parede ao lado da porta', (-2.6, -2.28), (.30, .42), (0, CEIL), paint, 0)
    box('Quarto · parede ao lado da porta', (.87, 1.65), (.30, .42), (0, CEIL), paint, 0)
    box('Quarto · janela acesa', (-.45, .95), (-3.699, -3.69), (.55, 2.18),
        emissive('Céu da janela do quarto', (.72, .81, .95), .85), 0)
    for x in (-.45, .25, .95):
        box('Quarto · montante', (x - .018, x + .018), (-3.69, -3.665), (.55, 2.18), frame, .002)
    sheer = boucle.copy()
    sheer.asset_clear()
    sheer.name = 'Voil do quarto'
    nodes, links = sheer.node_tree.nodes, sheer.node_tree.links
    output = next(n for n in nodes if n.type == 'OUTPUT_MATERIAL')
    mix = nodes.new('ShaderNodeMixShader')
    mix.inputs[0].default_value = .45
    through = nodes.new('ShaderNodeBsdfTransparent')
    through.inputs[0].default_value = (.95, .90, .82, 1)
    links.new(principled(sheer).outputs[0], mix.inputs[1])
    links.new(through.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], output.inputs[0])
    heavy = co.grain(co.material('Cortina areia', (.36, .27, .17), .9), 300, .001)
    for a, b, mat, y, amp in ((-.55, 1.0, sheer, -3.60, .022), (-.95, -.12, heavy, -3.52, .05),
                              (.66, 1.30, heavy, -3.52, .05)):
        def fold(u, v, a=a, b=b, y=y, amp=amp):
            x = a + (b - a) * u
            return (x, y + amp * sin(x * 55 + sin(v * 3)), .02 + 2.30 * v)
        co.surface('Quarto · cortina', fold, mat, 120, 12, (b - a, 2.3))
    # Cama com a cabeceira junto à janela, à vista pelo reflexo do espelho.
    box('Quarto · cabeceira', (-1.35, .22), (-3.45, -3.36), (.0, 1.02), walnut, .006, 'v')
    box('Quarto · base da cama', (-1.30, .18), (-3.36, -1.45), (.10, .38), walnut, .01)
    box('Quarto · colchão', (-1.28, .16), (-3.34, -1.47), (.38, .66), linen, .08)
    box('Quarto · manta', (-1.31, .19), (-2.10, -1.44), (.58, .69), towel_band, .045)
    for x in (-.92, -.20):
        box('Quarto · travesseiro', (x - .30, x + .30), (-3.33, -3.05), (.64, .92), linen, .10)
    box('Quarto · almofada', (-.38, .08), (-3.05, -2.89), (.66, .96), charcoal, .065)
    box('Quarto · criado-mudo', (.28, .76), (-3.40, -2.98), (.20, .66), walnut, .006)
    disc('Abajur · base', (.50, -3.16, .66), .07, .02, gunmetal)
    co.pipe('Abajur · haste', [(.50, -3.16, .67), (.50, -3.16, 1.10)], .012, gunmetal)
    co.lathe('Abajur · cúpula', [(.17, .0), (.125, .24)], shade, (.50, -3.16, 1.06))
    box('Quarto · quadro', (1.62, 1.649), (-2.3, -1.6), (1.15, 1.95), frame, .003)
    box('Quarto · gravura', (1.615, 1.621), (-2.25, -1.65), (1.20, 1.90), paper, .001)
    box('Quarto · tapete', (-1.6, .5), (-2.6, -.5), (-.002, .012), rug_mat, .005)
    for x, y in ((.1, -.9), (.1, -2.3), (-1.4, -1.6)):
        disc('Quarto · aro do spot', (x, y, CEIL - .007), .048, .007, steel)
        disc('Quarto · spot', (x, y, CEIL - .009), .028, .003, led_soft, .0008)


# ---------------------------------------------------------------- vista da janela do box
def window_view():
    """Céu de fim de tarde com um prédio claro e telhados, pintado numa tela."""
    rng = np.random.default_rng(12)
    w, h = 1024, 1024
    t = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    low, high = np.array([.93, .86, .76], np.float32), np.array([.46, .64, .90], np.float32)
    img = np.repeat(low + (high - low) * np.clip((t - .38) * 1.9, 0, 1), w, axis=1)

    def rect(x0, x1, y0, y1, color):
        img[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)] = color

    for x0, width, top in ((.02, .17, .44), (.17, .12, .37), (.52, .21, .60), (.73, .10, .50), (.80, .18, .42)):
        rect(x0, x0 + width, 0, top, (.86, .79, .68))
        rect(x0 + width * .72, x0 + width, 0, top, (.68, .60, .50))
        level = top - .025
        while level > .05:
            for i in range(5):
                a = x0 + width * (.08 + i * .13)
                rect(a, a + width * .07, level, level + .012, (.36, .37, .39))
            level -= .028
    green = value_noise(rng, (h, w), (60, 90))
    line = (value_noise(rng, (1, w), (1, 22))[0] * .09 + .25)[None, :]
    mask = np.linspace(0, 1, h)[:, None] < line
    img[mask] = (np.array([.17, .23, .11]) + (green[mask] - .5)[:, None] * .18).astype(np.float32)
    image = packed_image('Vista do box', img)
    mat = bpy.data.materials.new('Vista do box')
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    tex = nodes.new('ShaderNodeTexImage')
    tex.image = image
    glow = nodes.new('ShaderNodeEmission')
    glow.inputs['Strength'].default_value = .72
    links.new(tex.outputs[0], glow.inputs[0])
    links.new(glow.outputs[0], out.inputs[0])
    points = [(-3.30, 1.7, .55), (-3.30, 5.0, .55), (-3.30, 5.0, 3.35), (-3.30, 1.7, 3.35)]
    obj = co.mesh('Paisagem da janela', points, [(0, 1, 2, 3)], mat, [((0, 0), (1, 0), (1, 1), (0, 1))], flat=True)
    obj.visible_diffuse = False
    obj.visible_shadow = False


# ---------------------------------------------------------------- montagem
shell = collection('Arquitetura')
build_into(shell, architecture)
build_into(shell, door_leaf)
build_into(collection('Vista da janela'), window_view)

furniture = collection('Gabinete e bancada')
build_into(furniture, vanity)
build_into(furniture, basin)
build_into(furniture, faucet)

bath = collection('Louças e box')
build_into(bath, toilet)
build_into(bath, shower_enclosure)
build_into(bath, shower)

product = collection('Produto Elegance · Espelho redondo iluminado')
build_into(product, round_mirror)

props = collection('Toalhas e decoração')
for function in (counter_towels, tray_set, towel_rail, bath_towel, niche_items, artwork, waste_bin, rug):
    build_into(props, function)

build_into(collection('Quarto (visto pela porta)'), bedroom)

for _ in range(3):
    bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

# ---------------------------------------------------------------- luz
lights = collection('Luzes')


def spot(at, power, size=96, color=(1, .79, .58)):
    data = bpy.data.lights.new('Spot de teto', 'SPOT')
    data.energy, data.color = power, color
    data.spot_size, data.spot_blend, data.shadow_soft_size = math.radians(size), .9, .06
    obj = link(bpy.data.objects.new(data.name, data))
    obj.location = at
    obj.visible_glossy = False
    return obj


def lighting():
    area('Preenchimento do teto', (-.55, 1.75, CEIL - .04), (0, .1, -1), 15.5, (1, .83, .66), 1.1, 1.0)
    for x, y, power in ((-1.80, 2.35, 12), (-.95, 1.35, 8), (-.80, 2.55, 7), (.28, 2.60, 9), (.05, 1.35, 8)):
        spot((x, y, CEIL - .03), power)
    area('Janela do box · luz', (-2.17, 2.815, 1.87), (1, -.1, -.2), 5, (.96, .93, .90), .45, .62)
    area('Luz vinda da porta', (.05, .30, 1.75), (-.25, 1, -.15), 5, (1, .84, .68), .7, 1.1)
    # Quarto
    area('Quarto · janela', (.25, -3.45, 1.45), (-.2, 1, -.1), 22, (.95, .92, .90), 1.3, 1.5)
    area('Quarto · teto', (-.5, -1.4, CEIL - .04), (0, 0, -1), 22, (1, .76, .54), 1.8, 1.8)
    data = bpy.data.lights.new('Abajur · luz', 'POINT')
    data.energy, data.color, data.shadow_soft_size = 9, (1, .58, .26), .08
    obj = link(bpy.data.objects.new(data.name, data))
    obj.location = (.50, -3.16, 1.16)


build_into(lights, lighting)
world = bpy.data.worlds.new('Céu quente')
scene.world = world
world.use_nodes = True
background = world.node_tree.nodes['Background']
background.inputs[0].default_value = (.72, .74, .78, 1)
background.inputs[1].default_value = .5


def new_camera(name, position):
    data = bpy.data.cameras.new(name)
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = position
    data.clip_start = .02
    return obj


# Enquadramento calculado a partir da foto de referência (dist/assets/visita/banheiro.webp).
photo = new_camera('Foto', (0, 0, 1.38))
photo.rotation_euler = (pi / 2, 0, math.radians(7.3))
photo.data.lens, photo.data.sensor_width, photo.data.shift_y = 27.5, 36, -.042
PANO_AT = (-.55, 1.62, 1.50)
panorama = new_camera('Panorama', PANO_AT)
panorama.rotation_euler = (pi / 2, 0, 0)
panorama.data.type = 'PANO'
panorama.data.panorama_type = 'EQUIRECTANGULAR'
scene.camera = photo

scene.unit_settings.system = 'METRIC'
scene.render.engine = 'CYCLES'
scene.cycles.max_bounces = 8
scene.cycles.diffuse_bounces = 4
scene.cycles.glossy_bounces = 5
scene.cycles.transparent_max_bounces = 16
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
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / 'blender' / 'banheiro1-360.blend'), compress=True)
print('Cena montada:', len(scene.objects), 'objetos', flush=True)


def tour_angles(target):
    """Longitude e latitude (radianos) vistas da câmera do panorama."""
    d = Vector(target) - Vector(PANO_AT)
    return round(math.atan2(d.x, d.y), 2), round(math.atan2(d.z, math.hypot(d.x, d.y)), 2)


print('Passeio 360 · produto', tour_angles(MIRROR), '· porta', tour_angles((.12, .56, 1.0)), flush=True)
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

draft_dir = Path(tempfile.gettempdir()) / 'elegance-banheiro1-360'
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
            ('bancada', (-.15, 1.75, 1.45), (-.2, 3.0, 1.05), 35),
            ('box', (-.30, 1.15, 1.55), (-1.9, 2.85, 1.20), 24),
            ('porta', (-1.0, 2.75, 1.55), (.2, .5, 1.1), 20)]:
        camera = new_camera(name, at)
        camera.data.lens = lens
        camera.rotation_euler = (Vector(target) - Vector(at)).to_track_quat('-Z', 'Y').to_euler()
        render(camera, (900, 600), name + '.webp', 24)
    sys.exit(0)

if args.only in (None, 'foto'):
    render(photo, (960, 540) if args.draft else (1920, 1080), 'banheiro1-foto.webp', 24 if args.draft else 64)
if args.only in (None, 'pano'):
    render(panorama, (1536, 768) if args.draft else (8192, 4096), 'banheiro1.webp',
           16 if args.draft else 24, 6_000_000)
    # Versão reduzida para celulares (na prévia serve para testar a exportação).
    mobile = bpy.data.images.load(str(out / 'banheiro1.webp'), check_existing=False)
    mobile.scale(4096, 2048)
    mobile.filepath_raw = str(out / 'banheiro1-4096.webp')
    mobile.file_format = 'WEBP'
    mobile.save()
    print('Salvo', out / 'banheiro1-4096.webp', (out / 'banheiro1-4096.webp').stat().st_size, flush=True)
