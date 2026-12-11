"""Monta e renderiza a Lavanderia em 360° Elegance (Blender 5.2).

blender -b -Y --factory-startup --python-exit-code 1 --python tools/lavanderia-360.py -- --draft
Sem --draft gera os arquivos de entrega em dist/teste-360/.
--only montar | foto | pano | detalhes

Composição e paleta de dist/assets/visita/lavanderia-uso.webp. Usa os materiais e
peças de blender/biblioteca/. Grava blender/lavanderia-360.blend. O armário aéreo
com porta basculante de alumínio e vidro, levantada, fica numa coleção própria
("Produto Elegance · Porta basculante") para ser trocado pelo produto real.

Medidas em metros. A câmera da foto fica na origem. Norte (+Y) é a parede do
armário aéreo e da bancada, oeste (-X) é a janela, leste (+X) é a porta de correr
de vidro que dá para a sala de jantar e sul (-Y) é a parede do armário alto.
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
LIBRARY = ROOT / 'blender' / 'biblioteca'
TAU = math.tau
sin, cos, pi = math.sin, math.cos, math.pi

bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
for leftover in list(bpy.data.collections):
    bpy.data.collections.remove(leftover)
scene = bpy.context.scene
scene.name = 'Lavanderia 360°'

co.load_materials()
MAT = co.MAT
M = bpy.data.materials
wood = M['Nogueira acetinada']
floor_base = M['Porcelanato acetinado']

PANO_AT = (.05, .30, 1.45)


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
    """Nogueira com o desenho dos veios das portas da foto da cozinha (cópia de cozinha-360.py).

    A textura é lida com tamanho de 1,80 x 1,02 m e espelhada nas bordas; por isso cada peça
    usa um deslocamento próprio de UV, para não repetir a mesma figura simétrica nas portas.
    """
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
    mat.name = 'Nogueira da lavanderia'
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
interior = tinted(walnut, 'Nogueira do interior do aéreo', (1.05, 1.0, .95))
wall_stone = limestone('Calcário areia das paredes', (.715, .640, .530), (.055, .052, .046), .46, 31)
floor_stone = limestone('Calcário areia do piso', (.560, .505, .430), (.050, .047, .042), .26, 57, 1.2)
counter_stone = limestone('Pedra creme da bancada', (.770, .700, .590), (.030, .028, .025), .24, 83, 1.2)
ceiling = co.material('Teto marfim', (.83, .79, .71), .8)
frame = co.grain(co.material('Alumínio bronze escuro anodizado', (.030, .023, .017), .30, .85), 1500, .00003)
inox = co.grain(co.material('Aço inox escovado', (.50, .48, .45), .30, 1.0), 1100, .00004)
nickel = co.grain(co.material('Níquel escovado da torneira', (.52, .46, .38), .26, 1.0), 900, .00003)
graphite = co.grain(co.material('Inox grafite da lavadora', (.36, .35, .34), .26, .95), 1200, .00004)
black = co.material('Preto fosco', (.012, .012, .012), .5)
rubber = co.material('Borracha da vedação', (.020, .019, .018), .6)
smoke_glass = glass('Vidro fumê bronze', (.56, .47, .38), .085, .012)
door_glass = glass('Vidro fumê da lavadora', (.22, .19, .16), .10, .01)
clear_glass = glass('Vidro incolor', (.95, .97, .94), .12, .02)
window_glass = glass('Vidro da esquadria', (.97, .98, .98), .02)
led = emissive('LED 2700 K', (1, .55, .22), 6.5)
led_soft = emissive('LED 2700 K difuso', (1, .66, .36), 6)
ceramic = co.grain(co.material('Cerâmica branca', (.80, .74, .64), .22), 700, .00006)
pot_stone = co.grain(co.material('Cachepô de pedra', (.72, .64, .52), .55), 500, .0008)
wicker = co.grain(co.material('Palha trançada', (.46, .30, .145), .75), 260, .0015,
                  [(.35, (.34, .21, .095)), (.65, (.56, .39, .20))])
rug_mat = co.grain(co.material('Juta natural', (.30, .205, .115), .97), 170, .008,
                   [(.36, (.22, .15, .08)), (.64, (.38, .27, .15))])
wicker_dark = co.grain(co.material('Palha tostada', (.40, .245, .105), .78), 260, .0015,
                       [(.35, (.30, .17, .07)), (.65, (.50, .33, .16))])
towel_mat = co.grain(co.material('Algodão felpudo creme', (.74, .66, .53), .98), 240, .0045,
                     [(.40, (.66, .58, .46)), (.60, (.80, .72, .59))])
towel_band = co.grain(co.material('Barrado de algodão', (.62, .53, .41), .85), 1400, .0004)
towel_waffle = co.grain(co.material('Toalha waffle', (.70, .62, .50), .95), 180, .0025)
amber_glass = co.material('Frasco âmbar', (.105, .036, .008), .10)
soap = co.material('Sabonete líquido', (.52, .33, .055), .08)
label_paper = co.material('Rótulo de papel', (.55, .45, .30), .7)
spray_black = co.material('Gatilho preto', (.012, .011, .010), .45)
clay = co.grain(co.material('Cerâmica terrosa', (.30, .20, .12), .5), 600, .0002)
soil = co.material('Terra', (.03, .018, .008), .95)
stem_mat = co.material('Haste vegetal', (.075, .085, .025), .7)
linen_beige = co.grain(co.material('Linho cru', (.62, .52, .40), .92), 300, .0015)
water_glass = glass('Água do tambor', (.96, .97, .95), .05)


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


def point_light(name, at, power, color, size):
    data = bpy.data.lights.new(name, 'POINT')
    data.energy, data.color, data.shadow_soft_size = power, color, size
    obj = link(bpy.data.objects.new(name, data))
    obj.location = at
    obj.visible_glossy = False
    return obj


def disc(name, at, radius, height, mat, edge=.002):
    r, h, e = radius, height, min(edge, radius * .4, height * .4)
    return co.lathe(name, [(0, 0), (r - e, 0), (r, e), (r, h - e), (r - e, h), (0, h)], mat, at)


def facing(obj, x, y, z):
    """Gira uma peça torneada em Z para sair da parede voltada para -Y, em (x, y, z)."""
    obj.location, obj.rotation_euler = (x, y, z), (pi / 2, 0, 0)
    return obj


def sphere(name, at, radius, mat, squash=1.0):
    profile = [(radius * sin(pi * i / 16), -radius * squash * cos(pi * i / 16)) for i in range(17)]
    return co.lathe(name, profile, mat, at)


def pane(name, corners, mat):
    obj = co.mesh(name, corners, [(0, 1, 2, 3)], mat, flat=True)
    obj.visible_shadow = False
    return obj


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


# ---------------------------------------------------------------- vista da janela
def city_view():
    """Pintura panorâmica a oeste: céu, morro, faixa de mar, prédios e arborização."""
    rng = np.random.default_rng(14)
    W, H = 6144, 1792
    radius, z0, z1, eye = 60.0, -32.0, 38.0, 1.25
    phi0, phi1 = -175.0, 5.0
    elevation = np.degrees(np.arctan((np.linspace(z0, z1, H) - eye) / radius)).astype(np.float32)
    phi = np.linspace(phi0, phi1, W).astype(np.float32)
    E = elevation[:, None]
    ppd = W / (phi1 - phi0)

    def mix(base, color, alpha):
        return base + (np.asarray(color, dtype=np.float32) - base) * alpha[:, :, None]

    t = np.clip(E / 24, 0, 1)
    low, high = np.array([.94, .90, .83], np.float32), np.array([.40, .60, .88], np.float32)
    img = np.repeat(low + (high - low) * (t ** .65)[:, :, None], W, axis=1)
    clouds = sum(value_noise(rng, (H, W), (c, c * 2)) * a for c, a in ((9, .55), (22, .28), (60, .12), (160, .05)))
    img = mix(img, (.98, .96, .93), np.clip((clouds - .56) * 3.2, 0, 1) * np.clip((E - 4) / 7, 0, 1) * .85)
    sea = np.clip((-.1 - E) * ppd * .5, 0, 1) * np.ones((H, W), np.float32)
    depth = np.clip((-.1 - E) / 3.5, 0, 1)
    water = np.array([.55, .70, .80], np.float32) + (np.array([.22, .40, .55], np.float32) -
                                                     np.array([.55, .70, .80], np.float32)) * depth[:, :, None]
    water = np.repeat(water, W, axis=1) + (value_noise(rng, (H, W), (600, 90)) - .5)[:, :, None] * .08
    img = img + (water - img) * sea[:, :, None]
    forest = sum(value_noise(rng, (H, W), (c, c * 3)) * a for c, a in ((40, .3), (130, .35), (340, .35)))

    def hill(peaks, bottom, dark, light, haze, rough=.5):
        nonlocal img
        line = np.full(W, -30, np.float32)
        for center, height, width in peaks:
            d = np.abs(phi - center) / width
            line = np.where(d < 1, np.maximum(line, bottom + (height - bottom) * np.clip(1 - d ** 2.2, 0, 1)), line)
        for cells, amp in ((70, .38), (230, .16), (900, .06)):
            line += (value_noise(rng, (1, W), (1, cells))[0] - .5) * amp * rough
        alpha = np.clip((line[None, :] - E) * ppd * .5, 0, 1) * np.clip((E - bottom + .4) * ppd * .3, 0, 1)
        shade = np.clip((forest - .5) * 2.6 + .5, 0, 1)[:, :, None]
        color = np.asarray(dark, np.float32) + (np.asarray(light, np.float32) - np.asarray(dark, np.float32)) * shade
        color = color + (np.array([.70, .78, .85], np.float32) - color) * haze
        img = img + (color - img) * alpha[:, :, None]

    hill(((-48.5, 3.4, 4.2), (-44.0, 2.0, 3.6), (-37, 1.2, 6)), -2.2, (.07, .15, .08), (.22, .33, .17), .20)
    hill(((-112, 3.4, 22), (-135, 2.2, 25)), -1.4, (.18, .27, .25), (.30, .40, .33), .50)

    def paint(x_a, x_b, e_a, e_b, color, alpha=1.0):
        c0, c1 = int((x_a - phi0) * ppd), int((x_b - phi0) * ppd)
        r0, r1 = np.searchsorted(elevation, (e_a, e_b))
        c0, c1 = max(c0, 0), min(c1, W)
        if c1 <= c0 or r1 <= r0:
            return
        region = img[r0:r1, c0:c1]
        region += (np.asarray(color, np.float32) - region) * alpha

    def trees(count, low_e, high_e, haze, size):
        for _ in range(count):
            cx, cy = rng.uniform(phi0, phi1), rng.uniform(low_e, high_e)
            r = rng.uniform(*size)
            c0, c1 = int((cx - r - phi0) * ppd), int((cx + r - phi0) * ppd) + 1
            r0, r1 = np.searchsorted(elevation, (cy - r, cy + r))
            c0, c1 = max(c0, 0), min(c1, W)
            if c1 - c0 < 2 or r1 - r0 < 2:
                continue
            dx = (phi[c0:c1] - cx)[None, :] / r
            dy = (elevation[r0:r1] - cy)[:, None] / (r * .8)
            ragged = value_noise(rng, (r1 - r0, c1 - c0), (6, 6)) + value_noise(rng, (r1 - r0, c1 - c0), (15, 15)) * .6
            alpha = np.clip((1 - dx * dx - dy * dy + (ragged - .8) * 1.5) * 2.4, 0, 1)
            alpha = alpha * np.clip((1.25 - np.abs(dx)) * 4, 0, 1) * np.clip((1.25 - np.abs(dy)) * 4, 0, 1)
            lit = np.clip((dy - dx) * .5 + .45 + (rng.random(alpha.shape) - .5) * .7, 0, 1)[:, :, None]
            tone = rng.uniform(.8, 1.15)
            color = np.array([.10, .17, .06], np.float32) * tone + np.array([.30, .32, .09], np.float32) * lit
            color = color + (np.array([.74, .78, .79], np.float32) - color) * haze
            region = img[r0:r1, c0:c1]
            region += (color - region) * alpha[:, :, None]

    palette = ((.90, .88, .83), (.94, .93, .90), (.84, .79, .70), (.80, .66, .53), (.86, .86, .86),
               (.70, .72, .73), (.92, .87, .76))
    for count, tops, base, widths, haze, step in (
            (230, (-3.6, -2.1), -9, (.6, 1.6), .45, .22),
            (130, (-6.0, -2.6), -14, (1.1, 2.6), .27, .34),
            (60, (-10.5, -4.5), -26, (1.8, 4.0), .12, .55),
            (24, (-22.0, -12.0), -40, (3.5, 7.0), .03, .85),
            (15, (-.8, 2.0), -12, (.8, 1.5), .16, .30)):
        trees(int(count * 8), base * .55 - 3, min(tops[0] + .8, -3), haze, (widths[0] * .12, widths[0] * .36))
        for _ in range(count):
            x = rng.uniform(phi0, phi1)
            if tops[1] > 0:
                x = rng.uniform(-46, -34) if rng.random() < .5 else rng.uniform(-110, -50)
            w = rng.uniform(*widths)
            top = rng.uniform(*tops)
            color = np.array(palette[rng.integers(len(palette))], np.float32)
            air = np.array([.74, .79, .83], np.float32)
            front = color + (air - color) * haze
            side = color * .70 + (air - color * .70) * haze
            glass_color = np.array([.24, .31, .36], np.float32)
            window_color = glass_color + (air - glass_color) * haze
            split = x + w * rng.uniform(.62, .8)
            paint(x, split, base, top, front)
            paint(split, x + w, base, top, side)
            paint(x + w * .2, x + w * .48, top, top + step * .9, side)
            columns = max(2, int(w / (step * 1.15)))
            style = rng.integers(3)
            level = top - step * 1.15
            while level > max(base, -29):
                if style == 0:
                    paint(x + w * .05, split - w * .05, level, level + step * .46, window_color, .88)
                else:
                    cell = (split - x) / columns
                    for i in range(columns):
                        paint(x + cell * (i + .24), x + cell * (i + (.80 if style == 1 else .62)),
                              level, level + step * .55, window_color, rng.uniform(.65, 1))
                paint(split + w * .04, x + w - w * .04, level, level + step * .40, window_color, .72)
                level -= step
    for x, w, top in ((-47.6, 1.9, 1.5), (-45.5, 1.2, .2), (-50.4, 1.5, -.3), (-43.6, 1.6, -.9),
                      (-41.6, 1.1, .5), (-52.8, 1.8, .6), (-40.0, 2.1, -.7), (-55.5, 1.4, -.4)):
        front = np.array((.93, .90, .83) if top > 0 else (.84, .72, .60), np.float32)
        split = x + w * .7
        paint(x, split, -14, top, front)
        paint(split, x + w, -14, top, front * .72)
        paint(x + w * .2, x + w * .5, top, top + .3, front * .8)
        level = top - .34
        while level > -8:
            for i in range(4):
                paint(x + w * .7 * (i + .2) / 4, x + w * .7 * (i + .75) / 4, level, level + .17, (.28, .32, .35), .85)
            paint(split + w * .04, x + w * .96, level, level + .13, (.28, .32, .35), .7)
            level -= .31
    trees(1600, -11, -6.5, .18, (.25, .75))
    trees(4200, -33, -11, .06, (.35, 1.1))

    image = packed_image('Vista da cidade, do mar e do morro', img)
    mat = bpy.data.materials.new('Vista da janela')
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    tex = nodes.new('ShaderNodeTexImage')
    tex.image, tex.extension = image, 'EXTEND'
    emit = nodes.new('ShaderNodeEmission')
    emit.inputs['Strength'].default_value = 1.15
    links.new(tex.outputs['Color'], emit.inputs['Color'])
    links.new(emit.outputs[0], out.inputs[0])
    cols = 160
    verts, faces, uv = [], [], []
    # Voltada para oeste: o centro (a = -90°) fica em -X, na frente da janela.
    for i in range(cols + 1):
        a = math.radians(phi0 + (phi1 - phi0) * i / cols)
        for z in (z0, z1):
            verts.append((radius * sin(a), 2.3 - radius * cos(a), z + 6.5))
        if i:
            n = i * 2
            faces.append((n - 2, n, n + 1, n - 1))
            u0, u1 = (i - 1) / cols, i / cols
            uv.append(((u0, 0), (u1, 0), (u1, 1), (u0, 1)))
    backdrop = co.mesh('Vista panorâmica', verts, faces, mat, uv)
    backdrop.visible_diffuse = False
    backdrop.visible_shadow = False


# ---------------------------------------------------------------- arquitetura
CEIL = 2.50
WEST, EAST = -1.10, 1.10
SOUTH, NORTH = -2.00, 2.90
WIN_Y, WIN_Z = (1.68, 2.74), (1.00, 2.22)
DOOR_Y, DOOR_Z = (1.90, 2.74), 2.15
SALA_X, SALA_Y = 5.0, (-2.0, 9.0)
SPOTS = ((-.45, 2.05), (.45, 2.05), (-.45, .55), (.45, .55), (-.45, -1.05), (.45, -1.05), (0, 1.3))


def architecture():
    box('Contrapiso', (WEST - .4, SALA_X + .1), (SALA_Y[0] - .2, SALA_Y[1] + .2), (-.2, -.02),
        co.material('Rejunte', (.34, .27, .20), .8), 0)
    tile = 1.2
    x = WEST - .3
    i = 0
    while x < SALA_X:
        y = SALA_Y[0] - .1
        j = 0
        while y < SALA_Y[1]:
            x0, x1 = max(x, WEST), min(x + tile, SALA_X)
            y0, y1 = max(y, SALA_Y[0]), min(y + tile, SALA_Y[1])
            if x1 - x0 > .01 and y1 - y0 > .01:
                box('Piso de pedra 120 cm', (x0 + .0012, x1 - .0012), (y0 + .0012, y1 - .0012), (-.02, 0),
                    floor_stone, .0008, offset=(i * .37, j * .53))
            y += tile
            j += 1
        x += tile
        i += 1
    box('Teto', (WEST - .3, SALA_X + .2), (SALA_Y[0] - .2, SALA_Y[1] + .2), (CEIL, CEIL + .16), ceiling, 0)
    box('Parede norte', (WEST - .16, EAST + .16), (NORTH, NORTH + .16), (0, CEIL), wall_stone, 0)
    box('Parede sul', (WEST - .16, EAST + .16), (SOUTH - .16, SOUTH), (0, CEIL), wall_stone, 0)
    # Parede oeste com o vão da janela.
    x = (WEST - .16, WEST)
    box('Parede oeste · sul da janela', x, (SOUTH, WIN_Y[0]), (0, CEIL), wall_stone, 0)
    box('Parede oeste · norte da janela', x, (WIN_Y[1], NORTH), (0, CEIL), wall_stone, 0)
    box('Parede oeste · peitoril', x, WIN_Y, (0, WIN_Z[0]), wall_stone, 0)
    box('Parede oeste · verga', x, WIN_Y, (WIN_Z[1], CEIL), wall_stone, 0)
    # Parede leste com o vão da porta de correr.
    x = (EAST, EAST + .12)
    box('Parede leste · sul da porta', x, (SOUTH, DOOR_Y[0]), (0, CEIL), wall_stone, 0)
    box('Parede leste · norte da porta', x, (DOOR_Y[1], NORTH), (0, CEIL), wall_stone, 0)
    box('Parede leste · verga', x, DOOR_Y, (DOOR_Z, CEIL), wall_stone, 0)
    box('Rodapé embutido sul', (WEST, WEST + .012), (SOUTH, WIN_Y[0]), (0, .07), floor_stone, .002)
    # Ressalto de pedra ao lado da porta (pilastra da referência).
    # Sala de jantar vista pela porta.
    box('Sala · parede norte', (EAST, SALA_X), (SALA_Y[1], SALA_Y[1] + .16), (0, CEIL), wall_stone, 0)
    box('Sala · parede sul', (EAST, SALA_X), (SALA_Y[0] - .16, SALA_Y[0]), (0, CEIL), wall_stone, 0)
    box('Sala · parede leste', (SALA_X, SALA_X + .16), (SALA_Y[0], SALA_Y[1]), (0, CEIL), wall_stone, 0)
    box('Sala · parede da porta (acima do vão)', (EAST + .12, EAST + .16), (NORTH, SALA_Y[1]), (0, CEIL),
        wall_stone, 0)
    # Painel ripado de nogueira no fundo da sala.
    i = 0
    y = 3.6
    while y < 8.9:
        w = .075 if i % 3 else .06
        box('Sala · ripa de nogueira', (SALA_X - .05, SALA_X), (y, y + w), (0, CEIL), walnut, .002, 'v',
            offset=(.3 + i * .41, .1 + i * .29))
        y += w + .02
        i += 1


    # Spots redondos embutidos.
    for x, y in SPOTS:
        disc('Spot · aro', (x, y, CEIL - .007), .050, .0065, ceramic, .002)
        disc('Spot · aceso', (x, y, CEIL - .0095), .029, .003, led_soft, .0005)


def west_window():
    x = (WEST - .12, WEST - .02)
    y0, y1 = WIN_Y
    z0, z1 = WIN_Z
    for z in ((z0, z0 + .075), (z1 - .075, z1)):
        box('Janela · travessa', x, (y0, y1), z, frame, .003)
    mid = (y0 + y1) / 2
    for y, width in ((y0 + .03, .06), (mid, .09), (y1 - .03, .06)):
        box('Janela · montante', x, (y - width / 2, y + width / 2), (z0, z1), frame, .003)
    # Duas folhas de correr: a de dentro é a da esquerda.
    for a, b, off in ((y0 + .03, mid + .02, -.045), (mid - .02, y1 - .03, -.015)):
        xs = (x[0] + .03 + off * .3, x[0] + .075 + off * .3)
        for yy in (a, b - .05):
            box('Janela · montante da folha', xs, (yy, yy + .05), (z0 + .02, z1 - .02), frame, .002)
        for zz in ((z0 + .02, z0 + .07), (z1 - .07, z1 - .02)):
            box('Janela · travessa da folha', xs, (a + .05, b - .05), zz, frame, .002)
        p = pane('Janela · vidro', [(xs[0] + .02, a + .05, z0 + .07), (xs[0] + .02, b - .05, z0 + .07),
                 (xs[0] + .02, b - .05, z1 - .07), (xs[0] + .02, a + .05, z1 - .07)], window_glass)
        p.visible_glossy = False
    box('Janela · soleira de pedra', (WEST - .16, WEST + .075), (y0 - .03, y1 + .03), (z0 - .03, z0 + .002),
        counter_stone, .004, offset=(.2, .4))
    box('Janela · requadro', (WEST - .003, WEST + .01), (y0 - .03, y1 + .03), (z1, z1 + .02), wall_stone, .002)


def sliding_door():
    """Porta de correr de vidro para a sala: perfis escuros finos, duas folhas sobrepostas."""
    y0, y1 = DOOR_Y
    x0, x1 = EAST + .005, EAST + .09
    box('Porta de correr · trilho inferior', (x0, x1), (y0, y1), (0, .022), frame, .002)
    box('Porta de correr · trilho superior', (x0, x1), (y0, y1), (DOOR_Z - .05, DOOR_Z), frame, .002)
    for y in (y0, y1 - .04):
        box('Porta de correr · batente', (x0, x1), (y, y + .04), (0, DOOR_Z), frame, .002, 'v')
    mid = (y0 + y1) / 2
    stile = .03
    for index, (a, b, x) in enumerate(((y0 + .04, mid + .04, EAST + .02), (mid - .04, y1 - .04, EAST + .055))):
        depth = (x, x + .03)
        for yy in (a, b - stile):
            box('Porta de correr · montante', depth, (yy, yy + stile), (.022, DOOR_Z - .05), frame, .0025, 'v')
        for zz in ((.022, .07), (DOOR_Z - .1, DOOR_Z - .05)):
            box('Porta de correr · travessa', depth, (a + stile, b - stile), zz, frame, .0025)
        pane('Porta de correr · vidro',
             [(x + .015, a + stile, .07), (x + .015, b - stile, .07), (x + .015, b - stile, DOOR_Z - .1),
              (x + .015, a + stile, DOOR_Z - .1)], clear_glass)
        hy = a + .06 if index == 0 else b - .06
        box('Porta de correr · puxador', (x - .014, x + .008), (hy - .014, hy + .014), (.85, 1.30), frame, .006, 'v')


def ledge():
    """Prateleira de reboco sobre o armário aéreo, como na referência."""
    box('Prateleira superior', (WEST, .98), (NORTH - .28, NORTH), (1.92, 1.97), wall_stone, .004)
    box('Prateleira superior · aba', (WEST, .98), (NORTH - .285, NORTH - .27), (1.90, 1.97), wall_stone, .003)


def curtain_box():
    """Tampa de gesso que fecha o forro junto à janela."""
    box('Sanca', (WEST, WEST + .18), (SOUTH, NORTH), (CEIL - .10, CEIL), ceiling, .002)


# ---------------------------------------------------------------- bancada
CAB_X = (-.93, .93)
FRONT, BACK = 2.30, NORTH - .002
COUNTER = .905
SINK_X, SINK_Y = (-.63, -.18), (2.42, 2.80)
WASH_X = (-.020, .545)


def base_cabinet():
    x0, x1 = CAB_X
    box('Gabinete · rodapé recuado', (x0 + .01, x1 - .01), (FRONT + .06, BACK), (0, .08), black, .002)
    box('Gabinete · caixa', (x0, x1), (FRONT + .02, BACK), (.08, .835), walnut, .002, offset=(1.7, .9))
    # Frentes: duas portas à esquerda, vão da lavadora e três gavetas à direita.
    doors = ((x0 + .004, -.485, (.3, .2)), (-.479, -.026, (1.4, .55)))
    for a, b, off in doors:
        box('Gabinete · porta', (a, b), (FRONT, FRONT + .02), (.088, .830), walnut, .0025, 'v', offset=off)
    drawers = ((.645, .830, (.2, .7)), (.412, .640, (.9, .15)), (.088, .407, (1.8, .4)))
    for z0, z1, off in drawers:
        box('Gabinete · gaveta', (WASH_X[1] + .01, x1 - .004), (FRONT, FRONT + .02), (z0, z1), walnut, .0025,
            offset=off)
    # Vão da lavadora, forrado.
    box('Gabinete · divisória esquerda', (WASH_X[0] - .02, WASH_X[0] - .003), (FRONT, BACK), (.08, .835),
        walnut, .002, 'v', offset=(2.2, .3))
    box('Gabinete · divisória direita', (WASH_X[1] + .003, WASH_X[1] + .01), (FRONT, BACK), (.08, .835),
        walnut, .002, 'v', offset=(.6, .8))
    # Canal de pegada: faixa escura fina junto ao tampo (a referência não tem puxadores).
    box('Gabinete · canal de pegada', (x0, x1), (FRONT - .002, FRONT + .02), (.832, .843), black, .001)
    # Tampo de pedra com o recorte da cuba.
    a0, a1 = SINK_X
    b0, b1 = SINK_Y
    top = (COUNTER - .062, COUNTER)
    ox, oy = x0 - .02, x1 + .02
    box('Bancada · lado esquerdo', (ox, a0), (FRONT - .035, NORTH - .0005), top, counter_stone, .003, offset=(.1, .3))
    box('Bancada · lado direito', (a1, oy), (FRONT - .035, NORTH - .0005), top, counter_stone, .003, offset=(.55, .1))
    box('Bancada · frente da cuba', (a0, a1), (FRONT - .035, b0), top, counter_stone, .003, offset=(.35, .7))
    box('Bancada · fundo da cuba', (a0, a1), (b1, NORTH - .0005), top, counter_stone, .003, offset=(.8, .2))


def sink():
    a0, a1 = SINK_X
    b0, b1 = SINK_Y
    depth = .19
    z0 = COUNTER - .062
    t = .003
    # Aro vazado em quatro tiras.
    for (xa, xb), (ya, yb) in (((a0 - .004, a1 + .004), (b0 - .004, b0 + .006)),
                               ((a0 - .004, a1 + .004), (b1 - .006, b1 + .004)),
                               ((a0 - .004, a0 + .006), (b0, b1)), ((a1 - .006, a1 + .004), (b0, b1))):
        box('Cuba · aro de inox', (xa, xb), (ya, yb), (COUNTER - .001, COUNTER + .002), inox, .0006)
    for xa, xb, ya, yb in ((a0, a0 + t, b0, b1), (a1 - t, a1, b0, b1), (a0, a1, b0, b0 + t), (a0, a1, b1 - t, b1)):
        box('Cuba · parede', (xa, xb), (ya, yb), (COUNTER - depth, COUNTER - .01), inox, .001)
    box('Cuba · fundo', (a0, a1), (b0, b1), (COUNTER - depth, COUNTER - depth + t), inox, .001)
    disc('Cuba · válvula', ((a0 + a1) / 2, (b0 + b1) / 2, COUNTER - depth + t), .026, .004, black)


def faucet():
    x, y, z = -.385, 2.845, COUNTER
    disc('Torneira · base', (x, y, z), .027, .014, nickel, .004)
    path = [(x, y, z + .01), (x, y, z + .20), (x, y, z + .32)]
    for k in range(1, 12):
        a = pi * k / 12 * .88
        path.append((x, y - .108 * (1 - cos(a)), z + .32 + .108 * sin(a)))
    path += [(x, y - .215, z + .30), (x, y - .222, z + .27)]
    co.pipe('Torneira · corpo em arco', co.smooth_path(path, 4), .0118, nickel)
    disc('Torneira · aerador', (x, y - .222, z + .235), .0125, .04, nickel, .003)
    co.pipe('Torneira · alavanca', [(x + .012, y + .004, z + .12), (x + .075, y + .02, z + .165)], .0062, nickel)


def folded_towel(name, cx, cy, z, half_x, half_y, height, mat=None):
    r = height / 2
    rings = []
    rng = random.Random(f'{name}{z}{cx}')
    for i in range(25):
        a = -pi / 2 + pi * i / 24
        grow = cos(a) ** .55 if abs(a) < pi / 2 - .01 else 0
        crease = .013 * math.exp(-(sin(a) / .13) ** 2)
        inset = .030 * (1 - grow) + crease
        ring_points = rounded_rect(cx, cy, half_x - inset, half_y - inset, .048 - inset * .6,
                                   z + r + r * math.copysign(abs(sin(a)) ** .75, a))
        rings.append([(x + rng.uniform(-.0012, .0012), y + rng.uniform(-.0012, .0012),
                       h + (rng.uniform(-.0012, .0012) if 0 < i < 24 else 0)) for x, y, h in ring_points])
    loft(name, rings, mat or towel_mat)
    for dz in (-.014, -.019, -.024):
        co.pipe(name + ' · barrado', [(cx - half_x + .045, cy - half_y + .0012, z + r + dz),
                                      (cx + half_x - .045, cy - half_y + .0012, z + r + dz)], .0017, towel_band)


def basket(x, y, z, width, depth, height, mat=None):
    """Cesto de palha: trama alternada nas quatro faces e borda trançada."""
    mat = mat or wicker

    def ring(t, inset=0):
        a = t * TAU
        c, s = cos(a), sin(a)
        return ((width / 2 - inset) * math.copysign(abs(c) ** .28, c),
                (depth / 2 - inset) * math.copysign(abs(s) ** .28, s))

    rows = max(8, int(height / .020))

    def wall_at(u, v):
        row = v * rows
        weave = .0050 * sin(u * 52 * pi + pi * (int(row) % 2)) + .0045 * abs(sin(row * pi))
        px, py = ring(u, .014 * (1 - v) - weave)
        return (x + px, y + py, z + .006 + (height - .012) * v)

    co.surface('Cesto de palha', wall_at, mat, 312, rows * 6, (2 * (width + depth), height))
    box('Cesto · fundo', (x - width / 2 + .02, x + width / 2 - .02), (y - depth / 2 + .02, y + depth / 2 - .02),
        (z, z + .014), mat, .004)
    co.pipe('Cesto · borda', [(x + ring(i / 120)[0] * 1.012, y + ring(i / 120)[1] * 1.012,
            z + height - .008 + .003 * sin(i * 2.1)) for i in range(120)], .011 * min(1, height / .25), mat, True)


def pump(x, y, z):
    disc('Frasco · gola', (x, y, z), .012, .018, black, .003)
    co.pipe('Frasco · haste', [(x, y, z + .016), (x, y, z + .044)], .004, black)
    box('Frasco · bico', (x - .040, x + .010), (y - .007, y + .007), (z + .040, z + .052), black, .003)


def amber_bottle(x, y, z, kind):
    """Frasco âmbar: de sabão com bomba ou borrifador com gatilho."""
    body = [(0, .002), (.030, .002), (.033, .008), (.034, .09 if kind == 'spray' else .10),
            (.030, .12 if kind == 'spray' else .13), (.014, .14 if kind == 'spray' else .145), (.0135, .152)]
    shell = co.lathe('Frasco âmbar', body, amber_glass, (x, y, z))
    box('Frasco · rótulo', (x - .022, x + .022), (y - .0345, y - .0325), (z + .03, z + .082), label_paper, .0008)
    if kind == 'spray':
        disc('Frasco · gola', (x, y, z + .150), .0145, .022, black, .003)
        box('Frasco · cabeça', (x - .042, x + .012), (y - .012, y + .012), (z + .165, z + .193), spray_black, .005)
        co.pipe('Frasco · gatilho', [(x - .030, y - .004, z + .165), (x - .040, y - .010, z + .140)], .0035,
                spray_black)
    else:
        pump(x, y, z + .150)
    return shell


def counter_props():
    z = COUNTER
    # Toalhas empilhadas à direita.
    for i, (dx, dy) in enumerate(((0, 0), (.004, .005), (-.003, .002))):
        folded_towel('Toalha de banho dobrada', .72 + dx, 2.62 + dy, z - .001 + i * .060, .16, .125, .06)
    # Cesto com toalha de rosto.
    basket(.30, 2.62, z, .33, .25, .135)
    folded_towel('Toalha no cesto', .30, 2.62, z + .09, .12, .085, .045)
    # Vaso com folhagem junto à janela.
    px, py = -.80, 2.66
    pot_body = co.lathe('Cachepô de pedra', [(0, 0), (.045, 0), (.054, .004), (.062, .05), (.066, .105),
                                              (.062, .11), (.058, .106), (.055, .09), (0, .09)], pot_stone,
                        (px, py, z))
    co.lathe('Substrato', [(0, .09), (.055, .09), (.052, .098), (0, .102)], soil, (px, py, z))
    greens = [co.leaf_material('Folhagem · verde', [(.3, (.030, .062, .018)), (.7, (.085, .135, .045))]),
              co.leaf_material('Folhagem · verde claro', [(.3, (.070, .105, .040)), (.7, (.150, .190, .085))])]
    rng = random.Random(9)
    for k in range(11):
        a = k * 2.3 + rng.uniform(-.2, .2)
        reach = rng.uniform(.06, .16)
        height = rng.uniform(.10, .21)
        path = co.smooth_path([(px, py, z + .095), (px + cos(a) * reach * .5, py + sin(a) * reach * .5, z + height),
                               (px + cos(a) * reach, py + sin(a) * reach, z + height - rng.uniform(0, .06))], 6)
        co.pipe('Folhagem · haste', path, .0017, stem_mat)
        for j in range(2, len(path), 2):
            direction = Vector((cos(a + rng.uniform(-.8, .8)), sin(a + rng.uniform(-.8, .8)), rng.uniform(-.5, .3)))
            co.leaf('Folhagem · folha', path[j], direction, Vector((rng.uniform(-.4, .4), -.5, .8)),
                    rng.uniform(.05, .075), .028, greens[(j + k) % 2], True)
    # Frasco de sabão com apoio de nogueira.
    box('Apoio de nogueira', (-.178, -.118), (2.765, 2.83), (z, z + .008), walnut, .003, offset=(.3, .6))
    amber_bottle(-.148, 2.797, z + .008, 'pump')


# ---------------------------------------------------------------- lavadora
def washer():
    x0, x1 = WASH_X
    cx = (x0 + x1) / 2
    face = FRONT - .006
    cz = .50
    box('Lavadora · gabinete', (x0, x1), (face, face + .58), (.045, .828), graphite, .006)
    box('Lavadora · frente', (x0 + .004, x1 - .004), (face - .008, face), (.052, .826), graphite, .004)
    # Faixa de comandos.
    box('Lavadora · painel superior', (x0 + .01, x1 - .01), (face - .010, face - .007), (.708, .820), graphite, .003)
    box('Lavadora · friso', (x0 + .004, x1 - .004), (face - .011, face - .007), (.7035, .7075), black, .001)
    # Gaveta de sabão.
    box('Lavadora · gaveta de sabão', (x0 + .034, x0 + .150), (face - .014, face - .008), (.738, .795), inox, .003)
    box('Lavadora · cava da gaveta', (x0 + .055, x0 + .130), (face - .018, face - .013), (.752, .762), black, .002)
    # Seletor e visor.
    facing(co.lathe('Lavadora · seletor', [(0, 0), (.022, 0), (.024, .004), (.024, .018), (.020, .020), (0, .020)],
                    inox, (0, 0, 0)), cx + .02, face - .008, .765)
    box('Lavadora · marca do seletor', (cx + .018, cx + .022), (face - .0285, face - .026), (.775, .795), black, .001)
    box('Lavadora · visor', (cx + .095, cx + .205), (face - .013, face - .0075), (.735, .800), black, .003)
    for i, h in enumerate((.011, .015, .011, .015)):
        box('Lavadora · dígito', (cx + .108 + i * .021, cx + .108 + i * .021 + .012),
            (face - .0136, face - .0132), (.768 - h / 2, .768 + h / 2), led, 0)
    for k in range(3):
        facing(disc('Lavadora · botão', (0, 0, 0), .0065, .004, inox, .001), cx + .115 + k * .035,
               face - .0105, .744)
    # Porta: aro de inox, vedação, vidro fumê e tambor.
    ring = [(.168, 0), (.168, -.004), (.178, -.010), (.200, -.017), (.214, -.019), (.217, -.014), (.217, -.004),
            (.2, 0), (.168, 0)]
    facing(co.lathe('Lavadora · aro da porta', [(r, -d) for r, d in ring], graphite, (0, 0, 0)),
           cx, face - .008, cz)
    facing(co.lathe('Lavadora · aro polido', [(.174, .0152), (.178, .0182), (.200, .0262), (.208, .0288),
                                               (.2105, .0268)], inox, (0, 0, 0)), cx, face - .008, cz)
    facing(co.lathe('Lavadora · vedação', [(.190, .0), (.178, -.014), (.160, -.038), (.150, -.075),
                                           (.158, -.078), (.168, -.040), (.182, -.012), (.196, 0)], rubber,
                    (0, 0, 0)), cx, face - .008, cz)
    glass_dome = facing(co.lathe('Lavadora · vidro da porta', [(.176, .004), (.150, .020), (.100, .033),
                                                              (.045, .039), (0, .041)], door_glass, (0, 0, 0)),
                        cx, face - .008, cz)
    glass_dome.visible_shadow = False
    facing(co.lathe('Lavadora · tambor', [(.150, -.075), (.150, -.30), (0, -.30)], inox, (0, 0, 0), ribs=0),
           cx, face - .008, cz)
    facing(co.lathe('Lavadora · fundo do tambor', [(0, -.298), (.052, -.296), (.06, -.285), (.15, -.285)],
                    graphite, (0, 0, 0)), cx, face - .008, cz)
    # Toalhas dentro do tambor, em pilha irregular.
    rng = random.Random(5)
    for k, (dx, dz, w, h) in enumerate(((-.02, -.095, .24, .06), (.03, -.075, .20, .07), (-.01, -.05, .17, .05),
                                        (.05, -.105, .14, .045))):
        rings = []
        for i in range(17):
            a = -pi / 2 + pi * i / 16
            grow = cos(a) ** .6 if abs(a) < pi / 2 - .01 else 0
            inset = .03 * (1 - grow)
            pts = rounded_rect(cx + dx, face + .12 + k * .03, w / 2 - inset, .085 - inset, .05,
                               cz + dz + h * .5 * (1 + math.copysign(abs(sin(a)) ** .8, a)))
            rings.append([(px + rng.uniform(-.002, .002), py + rng.uniform(-.002, .002), pz) for px, py, pz in pts])
        loft('Lavadora · toalha no tambor', rings, towel_mat)
    point_light('Lavadora · luz do tambor', (cx, face + .05, cz + .04), 1.6, (1, .72, .42), .03)


# ---------------------------------------------------------------- produto: aéreo com porta basculante
AIR_X = (-.39, .91)
AIR_Y = (2.55, NORTH - .002)
AIR_Z = (1.34, 1.76)
OPEN_DEG = 108


def aereo_body():
    x0, x1 = AIR_X
    y0, y1 = AIR_Y
    z0, z1 = AIR_Z
    t = .020
    box('Aéreo · lateral esquerda', (x0, x0 + t), (y0, y1), (z0, z1), walnut, .002, 'v', offset=(.4, .2))
    box('Aéreo · lateral direita', (x1 - t, x1), (y0, y1), (z0, z1), walnut, .002, 'v', offset=(1.7, .6))
    box('Aéreo · base', (x0, x1), (y0, y1), (z0, z0 + t), walnut, .002, offset=(.9, .3))
    box('Aéreo · teto', (x0, x1), (y0, y1), (z1 - t, z1), walnut, .002, offset=(.2, .9))
    box('Aéreo · fundo', (x0 + t, x1 - t), (y1 - .012, y1), (z0 + t, z1 - t), interior, .001, offset=(1.1, .5))
    # Prateleira de apoio escura (como na referência) e fita LED sob o aéreo.
    box('Aéreo · fundo escuro', (x0 + t + .004, x1 - t - .004), (y1 - .016, y1 - .012), (z0 + t, z1 - t),
        tinted(walnut, 'Fundo escuro do aéreo', (.72, .70, .68)), 0, offset=(.3, .3))
    box('Aéreo · fita LED', (x0 + .03, x1 - .03), (y0 + .035, y0 + .050), (z0 - .0075, z0 - .0005), led, 0)
    area('Aéreo · luz sob o armário', ((x0 + x1) / 2, y0 + .09, z0 - .03), (0, .55, -1), 6.5, (1, .60, .28),
         x1 - x0 - .06, .05)
    area('Aéreo · luz interna', ((x0 + x1) / 2, y0 + .15, z1 - .04), (0, .15, -1), 2.2, (1, .68, .38),
         x1 - x0 - .15, .12)
    for sx in (-.30, .26, .70):
        disc('Aéreo · spot interno', (sx, y0 + .20, z1 - t - .003), .020, .005, led_soft, .001)


def aereo_contents():
    x0, x1 = AIR_X
    y0, y1 = AIR_Y
    z = AIR_Z[0] + .020
    y = y0 + .19
    # Duas pilhas de toalhas à esquerda e uma waffle no meio.
    for i in range(2):
        folded_towel('Aéreo · toalha', -.225 + .003 * i, y, z + i * .050, .105, .115, .048)
    for i in range(2):
        folded_towel('Aéreo · toalha waffle', .06 + .002 * i, y - .005, z + i * .056, .125, .115, .054, towel_waffle)
    basket(.50, y, z, .38, .28, .135, wicker)
    amber_bottle(.765, y - .01, z, 'spray')
    amber_bottle(.855, y - .01, z, 'pump')


def basculante_leaf():
    """Porta basculante: perfis de alumínio bronze e vidro fumê, levantada, com os braços de apoio."""
    x0, x1 = AIR_X
    y_hinge, z_hinge = AIR_Y[0], AIR_Z[1]
    height = AIR_Z[1] - AIR_Z[0] + .03
    yf = (y_hinge - .030, y_hinge)
    z_top, z_bot = z_hinge, z_hinge - height
    stile = .030
    parts = []
    parts.append(box('Basculante · montante esquerdo', (x0 - .004, x0 - .004 + stile), yf, (z_bot, z_top), frame, .003, 'v'))
    parts.append(box('Basculante · montante direito', (x1 + .004 - stile, x1 + .004), yf, (z_bot, z_top), frame, .003, 'v'))
    parts.append(box('Basculante · travessa superior', (x0 - .004, x1 + .004), yf, (z_top - .034, z_top), frame, .003))
    parts.append(box('Basculante · travessa inferior', (x0 - .004, x1 + .004), yf, (z_bot, z_bot + .040), frame, .003))
    glass_part = pane('Basculante · vidro fumê',
                      [(x0 - .004 + stile - .003, yf[0] + .015, z_bot + .040 - .003),
                       (x1 + .004 - stile + .003, yf[0] + .015, z_bot + .040 - .003),
                       (x1 + .004 - stile + .003, yf[0] + .015, z_top - .034 + .003),
                       (x0 - .004 + stile - .003, yf[0] + .015, z_top - .034 + .003)], smoke_glass)
    parts.append(glass_part)
    mx = (x0 + x1) / 2
    parts.append(box('Basculante · puxador', (mx - .07, mx + .07), (yf[0] - .012, yf[0] + .004),
                     (z_bot + .007, z_bot + .028), frame, .004))
    parts.append(box('Basculante · cava do puxador', (mx - .055, mx + .055), (yf[0] - .0125, yf[0] - .011),
                     (z_bot + .014, z_bot + .021), nickel, .0005))
    bpy.context.view_layer.update()
    pivot = Vector((0, y_hinge, z_hinge))
    matrix = Matrix.Translation(pivot) @ Matrix.Rotation(-math.radians(OPEN_DEG), 4, 'X') @ Matrix.Translation(-pivot)
    for obj in parts:
        obj.matrix_world = matrix @ obj.matrix_world
    # Braços de apoio: articulação presa na lateral do corpo e na lateral da porta.
    for side in (-1, 1):
        xs = x0 + .026 if side < 0 else x1 - .026
        xf = x0 - .004 + stile + .0 if side < 0 else x1 + .004 - stile
        anchor = Vector((xs, y_hinge + .05, z_hinge - .09))
        leaf_point = matrix @ Vector((xf - side * .0, y_hinge - .015, z_hinge - .12))
        mid = Vector((xs, y_hinge - .05, z_hinge - .02))
        co.pipe('Basculante · braço', [anchor, mid, Vector((xs, leaf_point.y, leaf_point.z))], .0055, nickel)
        for p in (anchor, mid):
            disc('Basculante · pino', (p.x - .003, p.y, p.z), .009, .006, nickel, .001).rotation_euler = (0, pi / 2, 0)
        box('Basculante · base do braço', (xs - .011, xs + .011), (y_hinge + .02, y_hinge + .09),
            (z_hinge - .125, z_hinge - .06), nickel, .002)
    # Dobradiças no topo.
    for hx in (x0 + .09, x1 - .09):
        box('Basculante · dobradiça', (hx - .024, hx + .024), (y_hinge - .01, y_hinge + .02), (z_hinge - .03, z_hinge + .003),
            nickel, .002)


# ---------------------------------------------------------------- cesto com tampa
def laundry_basket(x, y):
    """Cesto de palha trançada alto, com tampa abaulada e alça arqueada."""
    h = .58
    rows = 34
    n = 72
    body_rings = []
    for j in range(rows + 1):
        v = j / rows
        r = .205 + .028 * v - .008 * math.sin(pi * v) * .0
        body_rings.append(r)

    def wall_at(u, v):
        a = u * TAU
        r = .205 + .030 * v + .0032 * sin(u * 64 * pi) * (1 if int(v * rows) % 2 else -1) + .003 * abs(sin(v * rows * pi))
        return (x + r * cos(a), y + r * sin(a), .008 + h * v)

    body = co.surface('Cesto alto · corpo', wall_at, wicker_dark, 360, rows * 4, (TAU * .22, h))
    # Anéis de trança saltados.
    for k in range(1, rows, 2):
        v = k / rows
        r = .205 + .030 * v + .0045
        co.pipe('Cesto alto · trança', [(x + r * cos(i * TAU / 96), y + r * sin(i * TAU / 96),
                .008 + h * v + .0025 * sin(i * 1.7)) for i in range(96)], .0048, wicker_dark, True)
    disc('Cesto alto · fundo', (x, y, .004), .205, .014, wicker_dark, .004)
    rim_r = .205 + .030
    co.pipe('Cesto alto · borda', [(x + rim_r * 1.01 * cos(i * TAU / 120), y + rim_r * 1.01 * sin(i * TAU / 120),
            .008 + h + .004) for i in range(120)], .013, wicker, True)
    # Tampa abaulada de trama radial.
    lid = [(.246, 0), (.250, .012), (.236, .026), (.200, .044), (.140, .060), (.070, .070), (0, .074)]
    lid_obj = co.lathe('Cesto alto · tampa', lid, wicker, (x, y, .008 + h + .008))
    for k in range(5):
        r = .235 - k * .042
        zr = .008 + h + .008 + (.012 + [0, .014, .030, .047, .060][k] + .003)
        co.pipe('Cesto alto · trança da tampa', [(x + r * cos(i * TAU / 80), y + r * sin(i * TAU / 80), zr)
                for i in range(80)], .0042, wicker, True)
    # Alça arqueada.
    top = .008 + h + .008 + .074
    arc = [(x - .085 * cos(pi * k / 14), y, top + .095 * sin(pi * k / 14) - .002) for k in range(15)]
    co.pipe('Cesto alto · alça', arc, .011, wicker)
    for sx in (-.085, .085):
        disc('Cesto alto · base da alça', (x + sx, y, top - .004), .016, .008, wicker, .003)


# ---------------------------------------------------------------- armário alto, sul
def tall_cabinet():
    x0, x1 = -.72, .30
    y0, y1 = SOUTH, SOUTH + .48
    box('Torre · caixa', (x0, x1), (y0, y1 - .02), (.08, 2.30), walnut, .003, 'v', offset=(.5, 1.0))
    box('Torre · rodapé recuado', (x0 + .01, x1 - .01), (y0, y1 - .06), (0, .08), black, .002)
    w = (x1 - x0) / 2
    for i in range(2):
        a = x0 + i * w
        box('Torre · porta alta', (a + .002, a + w - .002), (y1 - .02, y1), (.088, 1.30), walnut, .0025, 'v',
            offset=(.2 + i * .83, .1 + i * .57))
        box('Torre · porta baixa', (a + .002, a + w - .002), (y1 - .02, y1), (1.304, 2.292), walnut, .0025, 'v',
            offset=(1.1 + i * .61, .5 + i * .43))
    for i in range(2):
        px = x0 + w - .035 if i == 0 else x0 + w + .035
        box('Torre · puxador', (px - .008, px + .008), (y1 + .002, y1 + .026), (.95, 1.55), frame, .003, 'v')
    # Faixa de LED no topo.
    box('Torre · fita LED', (x0 + .02, x1 - .02), (y0 + .1, y0 + .115), (2.30, 2.306), led, 0)


def drying_rack():
    """Varal de parede articulado, em alumínio bronze, na parede leste, com uma toalha."""
    y0, y1 = -1.28, -.62
    x = EAST - .13
    for i in range(4):
        z = 1.42 + i * .07
        co.pipe('Varal · barra', [(x, y0, z), (x, y1, z)], .0062, frame)
    for y in (y0, y1):
        box('Varal · suporte', (EAST - .13, EAST), (y - .012, y + .012), (1.40, 1.70), frame, .003)
        box('Varal · travessa', (x - .012, x + .012), (y - .012, y + .012), (1.40, 1.70), frame, .003)
    for k, (yy, mat) in enumerate(((-1.10, towel_mat), (-.80, linen_beige))):
        rings = []
        for j in range(13):
            v = j / 12
            rings.append([(x + .02 * cos(a) - .004 * v, yy + .105 * sin(a) * (1 - .1 * v), 1.485 - .26 * v)
                          for a in [TAU * i / 24 for i in range(24)]])
        loft('Varal · pano pendurado', rings, mat)


def ironing_board():
    """Tábua de passar roupa encostada na parede, em pé, e ferro numa prateleira."""
    x, y = 1.0, SOUTH + .06
    board = [(.0, 0), (.14, 0), (.17, .08), (.17, 1.00), (.13, 1.22), (.07, 1.30), (0, 1.31)]
    obj = co.lathe('Tábua de passar · tampo', [(r, z) for r, z in board], linen_beige, (0, 0, 0))
    obj.scale = (1, .06 / .17, 1)
    obj.rotation_euler = (0, 0, 0)
    obj.location = (x, y, .35)
    for dx in (-.06, .06):
        co.pipe('Tábua de passar · perna', [(x + dx, y + .02, .35), (x + dx * 1.4, y + .03, .05)], .006, frame)


def west_details():
    """Prateleiras de nogueira, cabideiro e sacola na parede oeste, atrás da câmera."""
    for z, off in ((1.50, (.3, .2)), (1.88, (1.2, .7))):
        box('Prateleira · nogueira', (WEST, WEST + .26), (-1.75, -.50), (z, z + .030), walnut, .003, offset=off)
    box('Cabideiro · barra', (WEST, WEST + .03), (-.40, .50), (1.24, 1.27), walnut, .003, offset=(.7, .2))
    for y in (-.28, -.05, .18, .41):
        co.pipe('Cabideiro · gancho', [(WEST + .015, y, 1.255), (WEST + .06, y, 1.255), (WEST + .075, y, 1.22)],
                .0045, nickel)
    # Sacola de linho pendurada.
    rings = []
    for j in range(13):
        v = j / 12
        rings.append([(WEST + .075 + .045 * (sin(a) * .5 + .5) * (1 - .2 * v), .18 + .105 * cos(a) * (1 - .1 * v),
                       1.22 - .36 * v) for a in [TAU * i / 24 for i in range(24)]])
    loft('Sacola de linho', rings, linen_beige)


def west_shelf_items():
    z = 1.53
    folded_towel('Prateleira · toalha', WEST + .13, -1.55, z, .095, .12, .05)
    folded_towel('Prateleira · toalha', WEST + .13, -1.55, z + .048, .092, .115, .05, towel_waffle)
    basket(WEST + .13, -.95, z, .22, .34, .16, wicker_dark)
    amber_bottle(WEST + .10, -.62, z, 'spray')
    z = 1.91
    basket(WEST + .13, -1.45, z, .22, .38, .15, wicker)
    folded_towel('Prateleira · toalha', WEST + .13, -.95, z, .095, .12, .05)
    folded_towel('Prateleira · toalha', WEST + .13, -.95, z + .048, .092, .115, .05)
    amber_bottle(WEST + .09, -.66, z, 'pump')
    amber_bottle(WEST + .17, -.60, z, 'spray')


def rug():
    """Passadeira de juta diante da bancada."""
    x0, x1, y0, y1 = -.55, .55, .90, 1.80
    box('Passadeira · base', (x0, x1), (y0, y1), (.001, .010), rug_mat, .003, offset=(0, 0))
    rng = random.Random(6)
    for i in range(int((x1 - x0) / .02)):
        x = x0 + .012 + i * .02
        points = [(x + .0022 * sin(k * 1.9 + i), y0 + .01 + (y1 - y0 - .02) * k / 90, .0105 + .0012 * sin(k * 3.1 + i * 2))
                  for k in range(91)]
        co.pipe('Passadeira · trama', points, .0058, rug_mat)


# ---------------------------------------------------------------- sala de jantar (vista pela porta)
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


def dining():
    group = collection('Sala de jantar (vista pela porta)')
    place(group, 'moveis/mesa-de-jantar', 'Sala · mesa', (3.35, 6.60, 0), 0, 1.0)
    for i, (dx, dy, yaw) in enumerate(((-.05, -.92, 0), (.05, .92, pi), (-.95, .05, -pi / 2))):
        place(group, 'moveis/cadeira-de-jantar', 'Sala · cadeira', (3.35 + dx, 6.60 + dy, 0), yaw, 1.0)
    place(group, 'iluminacao/pendente-de-latao', 'Sala · pendente', (3.35, 6.60, 2.06), 0, 1.0)
    place(group, 'decoracao/vaso-redondo-canelado', 'Sala · vaso', (3.35, 6.60, .781), 0, 1.5)
    box('Sala · pendente · cabo', (3.345, 3.355), (6.595, 6.605), (2.30, CEIL), black, 0)


def framed_print(group, label, at, yaw, path):
    """Quadro da biblioteca: a gravura usa um vazio como referência, que precisa ir junto."""
    transform = Matrix.Translation(at) @ Matrix.Rotation(yaw, 4, 'Z')
    copies = place(group, path, label, at, yaw)
    remade = {}
    for obj in copies:
        for slot in obj.material_slots:
            mat = slot.material
            if not mat or not mat.use_nodes:
                continue
            if not any(n.type == 'TEX_COORD' and n.object for n in mat.node_tree.nodes):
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
    decor = collection('Decoração')
    framed_print(decor, 'Quadro da parede oeste', (WEST + .028, .20, 1.62), pi / 2, 'decoracao/quadro-abstrato-vertical')
    framed_print(decor, 'Quadro da parede leste', (EAST - .028, .15, 1.60), -pi / 2, 'decoracao/quadro-abstrato-vertical')
    # Jiboia pendente na prateleira, sobre o canto da janela.
    place(decor, 'decoracao/jiboia-pendente', 'Jiboia pendente', (-.70, NORTH - .12, 1.97), .9, 1.25)
    place(decor, 'decoracao/jiboia-pendente', 'Jiboia pendente 2', (-.58, NORTH - .10, 1.97), 3.6, 1.1)
    place(decor, 'decoracao/vaso-de-gres-pintado', 'Prateleira · vaso', (.62, NORTH - .13, 1.97), 0, .9)
    bpy.data.batch_remove([o for group in loaded.values() for o in group])


# ---------------------------------------------------------------- montagem
shell = collection('Arquitetura')
for builder in (architecture, west_window, sliding_door, ledge, curtain_box, west_details):
    build_into(shell, builder)
build_into(collection('Vista da janela'), city_view)

furniture = collection('Bancada e gabinete')
for builder in (base_cabinet, sink, faucet, washer, tall_cabinet, drying_rack, ironing_board):
    build_into(furniture, builder)

product = collection('Produto Elegance · Porta basculante')
build_into(product, aereo_body)
build_into(product, basculante_leaf)
build_into(collection('Objetos do aéreo'), aereo_contents)

props = collection('Toalhas e objetos')
build_into(props, counter_props)
build_into(props, laundry_basket, -.76, 1.62)
for builder in (west_shelf_items, rug):
    build_into(props, builder)
build_into(collection('Sala'), dining)
furnish()

for _ in range(3):
    bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

# ---------------------------------------------------------------- luz
lights = collection('Luzes')


def spot(name, at, direction, power, color, degrees):
    data = bpy.data.lights.new(name, 'SPOT')
    data.energy, data.color = power, color
    data.spot_size, data.spot_blend, data.shadow_soft_size = math.radians(degrees), .85, .045
    obj = link(bpy.data.objects.new(name, data))
    obj.location = at
    obj.rotation_euler = Vector(direction).to_track_quat('-Z', 'Y').to_euler()
    obj.visible_glossy = False
    return obj


def lighting():
    area('Janela · luz do fim da tarde', (WEST - .35, 2.2, 1.75), (1, .02, -.25), 34, (1, .88, .72), 1.0, 1.1)
    area('Preenchimento geral', (0, .6, CEIL - .05), (0, .2, -1), 28, (1, .80, .60), 1.6, 3.4)
    for fill in (area('Preenchimento da bancada', (0, .9, 2.25), (0, 1, -.7), 24, (1, .78, .55), 1.5, .8),
                 area('Preenchimento dos fundos', (0, 1.4, 2.25), (0, -1, -.7), 14, (1, .78, .56), 1.4, .8)):
        fill.data.spread = math.radians(62)
    for x, y, power in ((-.30, 2.55, 14), (.5, 2.55, 14)):
        spot('Spot da bancada', (x, y - .1, CEIL - .035), (0, .25, -1), power, (1, .72, .46), 80)
    area('Sala · luz de teto', (3.3, 6.6, CEIL - .04), (0, 0, -1), 150, (1, .72, .45), 2.4, 2.4)
    area('Sala · luz da parede ripada', (4.6, 6.0, 2.0), (1, 0, -.2), 60, (1, .70, .42), 1.0, 2.0)
    area('Porta de correr · luz', (EAST + .5, 2.1, 1.7), (-1, 0, -.1), 18, (1, .82, .62), .9, 1.4)
    sun = bpy.data.lights.new('Sol baixo', 'SUN')
    sun.energy, sun.angle, sun.color = 1.4, math.radians(3), (1, .74, .46)
    obj = link(bpy.data.objects.new(sun.name, sun))
    obj.rotation_euler = Vector((1, .1, -.45)).to_track_quat('-Z', 'Y').to_euler()


build_into(lights, lighting)
world = bpy.data.worlds.new('Céu quente')
scene.world = world
world.use_nodes = True
background = world.node_tree.nodes['Background']
background.inputs[0].default_value = (.76, .75, .76, 1)
background.inputs[1].default_value = .8


def new_camera(name, position, group=None):
    data = bpy.data.cameras.new(name)
    obj = bpy.data.objects.new(name, data)
    (group or scene.collection).objects.link(obj)
    obj.location = position
    data.clip_start = .02
    return obj


# Enquadramento calculado a partir da foto de referência (dist/assets/visita/lavanderia-uso.webp).
photo = new_camera('Foto', (0, -.15, 1.30))
photo.rotation_euler = (pi / 2, 0, 0)
photo.data.lens, photo.data.sensor_width, photo.data.shift_y = 30, 36, -.045
panorama = new_camera('Panorama', PANO_AT)
panorama.rotation_euler = (pi / 2, 0, 0)
panorama.data.type = 'PANO'
panorama.data.panorama_type = 'EQUIRECTANGULAR'
scene.camera = photo

scene.unit_settings.system = 'METRIC'
scene.render.engine = 'CYCLES'
scene.cycles.max_bounces = 8
scene.cycles.diffuse_bounces = 4
scene.cycles.glossy_bounces = 4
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
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / 'blender' / 'lavanderia-360.blend'), compress=True)
print('Cena montada:', len(scene.objects), 'objetos', flush=True)


def tour_angles(target):
    """Longitude e latitude (radianos) vistas da câmera do panorama."""
    d = Vector(target) - Vector(PANO_AT)
    return round(math.atan2(d.x, d.y), 2), round(math.atan2(d.z, math.hypot(d.x, d.y)), 2)


print('Passeio 360 · produto', tour_angles(((AIR_X[0] + AIR_X[1]) / 2, AIR_Y[0] - .2, AIR_Z[1] + .12)),
      '· porta', tour_angles((EAST, sum(DOOR_Y) / 2, 1.0)), flush=True)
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

draft_dir = Path(tempfile.gettempdir()) / 'elegance-lavanderia-360'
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
        if not limit or path.stat().st_size <= limit:
            break
        quality -= 5
        if quality < 5:
            raise RuntimeError('WebP acima do limite.')
        scene.render.image_settings.quality = quality
    print('Salvo', path, path.stat().st_size, 'qualidade', quality, flush=True)


if args.only == 'detalhes':
    for name, at, target, lens in [
            ('aereo', (0, 1.0, 1.2), (.26, 2.7, 1.7), 30),
            ('lavadora', (.25, 1.5, 1.0), (.26, 2.3, .6), 34),
            ('fundos', (.1, 1.0, 1.5), (.1, -2.0, 1.2), 22),
            ('porta', (-.5, 1.0, 1.4), (1.2, 2.0, 1.1), 24),
            ('janela', (.4, 1.2, 1.4), (-1.1, 2.2, 1.5), 24)]:
        camera = new_camera(name, at)
        camera.data.lens = lens
        camera.rotation_euler = (Vector(target) - Vector(at)).to_track_quat('-Z', 'Y').to_euler()
        render(camera, (900, 600), name + '.webp', 20)
    sys.exit(0)

if args.only in (None, 'foto'):
    render(photo, (960, 540) if args.draft else (1920, 1080), 'lavanderia-foto.webp', 24 if args.draft else 64)
if args.only in (None, 'pano'):
    render(panorama, (1536, 768) if args.draft else (8192, 4096), 'lavanderia.webp',
           12 if args.draft else 20, 6_000_000)
    if not args.draft:
        mobile = bpy.data.images.load(str(out / 'lavanderia.webp'))
        mobile.scale(4096, 2048)
        mobile.filepath_raw = str(out / 'lavanderia-4096.webp')
        mobile.file_format = 'WEBP'
        mobile.save()
