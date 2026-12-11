"""Monta e renderiza o Quarto 2 em 360° Elegance (Blender 5.2).

blender -b -Y --factory-startup --python-exit-code 1 --python tools/quarto2-360.py -- --draft
Sem --draft gera os arquivos de entrega em dist/teste-360/.
--only montar | foto | pano | detalhes

Composição e paleta de dist/assets/visita/especial.webp. Usa os materiais e peças
de blender/biblioteca/. Grava blender/quarto2-360.blend. O painel de vidro canelado
fica numa coleção própria ("Produto Elegance · Painel de vidro canelado") para ser
trocado pelo produto real.

Medidas em metros. Norte (+Y) é a parede da bancada e do painel, oeste (-X) é a
janela e a cabeceira da cama, leste (+X) são os armários.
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
scene.name = 'Quarto 2 360°'

co.load_materials()
MAT = co.MAT
M = bpy.data.materials
wood = M['Nogueira acetinada']
black = M['Alumínio preto microtexturizado']
boucle = M['Bouclé creme']
plaster = M.get('Reboco cal quente') or M['Reboco fino']
floor_base = M['Porcelanato acetinado']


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


def glass(name, tint, reflect=.07, rough=.015, flute=None):
    """Vidro fino: transparência tingida + reflexo por ângulo (pouco ruído).

    Com `flute` (passo em metros) a transparência vira refração, que usa as
    normais da malha ondulada e distorce o fundo em faixas verticais.
    """
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    if flute:
        clear = nodes.new('ShaderNodeBsdfRefraction')
        clear.inputs['IOR'].default_value = 1.13
        clear.inputs['Roughness'].default_value = .045
        uv = nodes.new('ShaderNodeTexCoord')
        separate = nodes.new('ShaderNodeSeparateXYZ')
        links.new(uv.outputs['UV'], separate.inputs[0])
        phase = nodes.new('ShaderNodeMath')
        phase.operation = 'MULTIPLY'
        phase.inputs[1].default_value = TAU / flute
        links.new(separate.outputs['X'], phase.inputs[0])
        wave = nodes.new('ShaderNodeMath')
        wave.operation = 'COSINE'
        links.new(phase.outputs[0], wave.inputs[0])
        shade = nodes.new('ShaderNodeMapRange')
        shade.inputs['From Min'].default_value = -1
        shade.inputs['From Max'].default_value = 1
        shade.inputs['To Min'].default_value = 1.35
        shade.inputs['To Max'].default_value = .55
        links.new(wave.outputs[0], shade.inputs['Value'])
        color = nodes.new('ShaderNodeVectorMath')
        color.operation = 'SCALE'
        color.inputs[0].default_value = tint
        links.new(shade.outputs[0], color.inputs['Scale'])
        links.new(color.outputs[0], clear.inputs['Color'])
    else:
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
    albedo = np.clip(detail * np.array(color, dtype=np.float32), 0, 1)
    image = packed_image('Nogueira da referência · cor', albedo ** (1 / 2.2))
    mat = wood.copy()
    mat.asset_clear()
    mat.name = 'Nogueira do quarto'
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
floor = tinted(floor_base, 'Porcelanato areia', (.96, .88, .77))
ceiling = co.material('Teto marfim', (.74, .69, .61), .8)
frame = co.grain(co.material('Alumínio bronze escuro anodizado', (.030, .023, .017), .30, .85), 1500, .00003)
brass = co.grain(co.material('Latão envelhecido', (.40, .25, .095), .30, .95), 900, .00004)
steel = co.grain(co.material('Aço inox escovado', (.50, .48, .45), .30, 1.0), 1100, .00004)
fluted_glass = glass('Vidro canelado fumê bronze', (.56, .47, .38), .085, .09, flute=.022)
clear_glass = glass('Cristal incolor', (.95, .97, .94), .26, .03)
window_glass = glass('Vidro da esquadria', (.97, .98, .98), .006)
led = emissive('LED 2700 K', (1, .55, .22), 9)
led_vertical = emissive('LED 2700 K vertical', (1, .47, .13), 10)
led_soft = emissive('LED 2700 K difuso', (1, .60, .28), 4)
linen = tinted(boucle, 'Linho areia', (.78, .66, .51))
linen_light = tinted(boucle, 'Linho cru', (.98, .90, .77))
linen_head = tinted(boucle, 'Linho da cabeceira', (.66, .54, .40))
wool = co.tint_fabric(MAT['fabric'], 'Manta de tricô trigo', (.40, .28, .165))
rug = co.grain(co.material('Tapete de lã trançada', (.46, .37, .26), .95), 240, .007,
               [(.36, (.30, .23, .15)), (.64, (.56, .47, .34))])
rug_cord = co.grain(co.material('Cordão do tapete', (.48, .39, .27), .95), 400, .002)
leather = co.grain(co.material('Couro taupe', (.255, .185, .122), .46), 520, .00035)
ceramic = co.grain(co.material('Cerâmica creme', (.72, .62, .47), .26), 700, .00008)
ceramic_white = co.grain(co.material('Cerâmica branca', (.80, .76, .68), .20), 700, .00006)
stone_box = MAT['stone']
paper = co.material('Papel das páginas', (.72, .66, .54), .85)
ink = co.material('Capa grafite', (.030, .030, .028), .6)
cover_cream = co.material('Capa marfim', (.62, .54, .42), .65)
cover_taupe = co.material('Capa taupe', (.24, .17, .11), .65)
cover_olive = co.material('Capa verde escuro', (.055, .068, .040), .65)
aluminium = co.material('Alumínio do notebook', (.42, .41, .39), .35, 1.0)
screen_black = co.material('Tela apagada', (.006, .007, .009), .12)
door_paint = co.material('Porta marfim acetinada', (.66, .60, .51), .45)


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
    return obj


def point_light(name, at, power, color, size):
    data = bpy.data.lights.new(name, 'POINT')
    data.energy, data.color, data.shadow_soft_size = power, color, size
    obj = link(bpy.data.objects.new(name, data))
    obj.location = at
    return obj


def disc(name, at, radius, height, mat, edge=.002):
    r, h, e = radius, height, min(edge, radius * .4, height * .4)
    return co.lathe(name, [(0, 0), (r - e, 0), (r, e), (r, h - e), (r - e, h), (0, h)], mat, at)


def sphere(name, at, radius, mat, squash=1.0):
    profile = [(radius * sin(pi * i / 16), -radius * squash * cos(pi * i / 16)) for i in range(17)]
    return co.lathe(name, profile, mat, at)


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
CEIL = 2.70
WEST, EAST = -2.55, 2.75
SOUTH, NORTH = -.70, 4.17
FRONT = 3.57                        # plano da marcenaria (painel, armário)
WIN_Y, WIN_Z = (1.55, 3.55), (.72, 2.33)


def architecture():
    box('Contrapiso', (WEST - .2, EAST + .2), (SOUTH - .2, NORTH + .2), (-.2, -.02),
        co.material('Rejunte', (.33, .27, .20), .8), 0)
    tile = 1.2
    for i in range(5):
        for j in range(5):
            x0, y0 = WEST + i * tile, NORTH - (j + 1) * tile + .33
            x1, y1 = min(x0 + tile, EAST), min(y0 + tile, NORTH)
            y0 = max(y0, SOUTH)
            if x1 - x0 < .01 or y1 - y0 < .01:
                continue
            box('Porcelanato 120 cm', (x0 + .001, x1 - .001), (y0 + .001, y1 - .001), (-.02, 0), floor, .0008)
    box('Teto', (WEST - .2, EAST + .2), (SOUTH - .2, NORTH + .2), (CEIL, CEIL + .16), ceiling, 0)
    box('Parede norte', (WEST - .16, EAST + .16), (NORTH, NORTH + .16), (0, CEIL), plaster, 0)
    box('Parede leste', (EAST, EAST + .16), (SOUTH - .16, NORTH), (0, CEIL), plaster, 0)
    box('Parede sul', (WEST - .16, EAST), (SOUTH - .16, SOUTH), (0, CEIL), plaster, 0)
    # Parede oeste com o vão da janela.
    x = (WEST - .16, WEST)
    box('Parede oeste · antes da janela', x, (SOUTH, WIN_Y[0]), (0, CEIL), plaster, 0)
    box('Parede oeste · depois da janela', x, (WIN_Y[1], NORTH), (0, CEIL), plaster, 0)
    box('Parede oeste · peitoril', x, WIN_Y, (0, WIN_Z[0]), plaster, 0)
    box('Parede oeste · verga', x, WIN_Y, (WIN_Z[1], CEIL), plaster, 0)
    # Rodapés.
    box('Rodapé sul', (WEST, EAST), (SOUTH, SOUTH + .018), (0, .085), walnut)
    box('Rodapé oeste', (WEST, WEST + .018), (2.40, 3.99), (0, .085), walnut)
    box('Rodapé leste', (EAST - .018, EAST), (2.72, NORTH), (0, .085), walnut)
    # Spots quadrados embutidos.
    for x, y in SPOTS:
        box('Moldura do spot', (x - .062, x + .062), (y - .062, y + .062), (CEIL - .007, CEIL - .0004),
            ceramic_white, .002)
        box('Spot aceso', (x - .036, x + .036), (y - .036, y + .036), (CEIL - .0095, CEIL - .006), led_soft, 0)


SPOTS = ((-1.98, 3.28), (.35, 2.55), (1.85, 2.55), (-.6, .75), (1.35, .45))


def window():
    x = (WEST - .09, WEST - .03)
    y0, y1 = WIN_Y
    z0, z1 = WIN_Z
    for z in ((z0, z0 + .06), (z1 - .07, z1), (1.055, 1.11)):
        box('Janela · travessa', x, (y0, y1), z, frame, .003)
    for y, width in ((y0 + .025, .05), (2.30, .045), (2.93, .07), (y1 - .025, .05)):
        box('Janela · montante', x, (y - width / 2, y + width / 2), (z0, z1), frame, .003)
    box('Janela · puxador', (WEST - .03, WEST - .012), (2.955, 2.975), (1.12, 1.27), frame, .004)
    pane = co.mesh('Janela · vidro', [(WEST - .06, y0, z0), (WEST - .06, y1, z0), (WEST - .06, y1, z1),
                   (WEST - .06, y0, z1)], [(0, 1, 2, 3)], window_glass, flat=True)
    pane.visible_shadow = False
    box('Janela · soleira de pedra', (WEST - .09, WEST + .025), (y0 - .02, y1 + .02), (z0 - .03, z0 + .004),
        stone_box, .004)
    box('Cortineiro', (WEST, WEST + .17), (1.05, NORTH), (2.55, CEIL), ceiling, .002)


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
    # Mar até o horizonte.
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
            line = np.maximum(line, bottom + (height - bottom) * np.clip(1 - d ** 2.2, 0, 1))
        for cells, amp in ((70, .38), (230, .16), (900, .06)):
            line += (value_noise(rng, (1, W), (1, cells))[0] - .5) * amp * rough
        alpha = np.clip((line[None, :] - E) * ppd * .5, 0, 1) * np.clip((E - bottom + .4) * ppd * .3, 0, 1)
        shade = np.clip((forest - .5) * 2.6 + .5, 0, 1)[:, :, None]
        color = np.asarray(dark, np.float32) + (np.asarray(light, np.float32) - np.asarray(dark, np.float32)) * shade
        color = color + (np.array([.70, .78, .85], np.float32) - color) * haze
        img = img + (color - img) * alpha[:, :, None]

    hill(((-39.0, 4.0, 4.2), (-35.4, 2.4, 3.8), (-27, 1.2, 6)), -.9, (.12, .21, .17), (.27, .37, .27), .34)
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
            # Copas irregulares, com folhagem recortada na borda.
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
            # Os prédios altos ficam à esquerda do morro, como na foto.
            if tops[1] > 0:
                x = rng.uniform(-68, -45) if rng.random() < .65 else rng.uniform(-175, -68)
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
    emit.inputs['Strength'].default_value = 1.3
    links.new(tex.outputs['Color'], emit.inputs['Color'])
    links.new(emit.outputs[0], out.inputs[0])
    cols = 160
    verts, faces, uv = [], [], []
    for i in range(cols + 1):
        a = math.radians(phi0 + (phi1 - phi0) * i / cols)
        for z in (z0, z1):
            verts.append((radius * sin(a), 1 + radius * cos(a), z))
        if i:
            n = i * 2
            faces.append((n - 2, n, n + 1, n - 1))
            u0, u1 = (i - 1) / cols, i / cols
            uv.append(((u0, 0), (u1, 0), (u1, 1), (u0, 1)))
    backdrop = co.mesh('Vista panorâmica', verts, faces, mat, uv)
    backdrop.visible_diffuse = False
    backdrop.visible_shadow = False


def curtains():
    cloth = boucle.copy()
    cloth.asset_clear()
    cloth.name = 'Linho translúcido do quarto'
    nodes, links = cloth.node_tree.nodes, cloth.node_tree.links
    output = next(n for n in nodes if n.type == 'OUTPUT_MATERIAL')
    mix = nodes.new('ShaderNodeMixShader')
    mix.inputs[0].default_value = .55
    links.new(principled(cloth).outputs[0], mix.inputs[1])
    translucent = nodes.new('ShaderNodeBsdfTranslucent')
    translucent.inputs[0].default_value = (.93, .84, .69, 1)
    links.new(translucent.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], output.inputs[0])
    for start, end in ((2.10, 2.48), (3.47, 4.13)):
        def fold(u, v, a=start, b=end):
            y = a + (b - a) * u
            wave = sin((y - a) * 58 + (.3 + u) * sin(v * 4))
            return (WEST + .085 + (.032 + .014 * (1 - v)) * wave + .008 * sin(y * 23 + v * 2), y, .015 + 2.545 * v)
        co.surface('Cortina de linho', fold, cloth, 150, 24, (end - start, 2.55))


# ---------------------------------------------------------------- produto: painel de vidro canelado
CAB_X = (-.37, .91)
CAB_Z = (.085, 2.635)
SHELVES = (.585, 1.04, 1.545, 2.065)


def cabinet_body():
    x0, x1 = CAB_X
    z0, z1 = CAB_Z
    inner = (x0 + .022, x1 - .022)
    box('Painel · lateral esquerda', (x0 - .022, x0), (FRONT, NORTH), (0, CEIL), walnut, .002, 'v')
    box('Painel · lateral direita', (x1, x1 + .022), (FRONT, NORTH), (0, CEIL), walnut, .002, 'v')
    box('Painel · testeira', (x0, x1), (FRONT, NORTH), (z1 + .004, CEIL), walnut, .002)
    box('Painel · base', (x0, x1), (FRONT + .012, NORTH), (0, z0 - .004), walnut, .002)
    interior = tinted(walnut, 'Nogueira do interior', (1.12, 1.05, .95))
    width = (x1 - x0) / 2
    for i in range(2):
        box('Painel · fundo', (x0 + i * width, x0 + (i + 1) * width - .001), (4.10, NORTH), (z0, z1),
            interior, .001, 'v')
    for z in SHELVES:
        box('Painel · prateleira em alumínio', (x0, x1), (3.66, 4.10), (z - .028, z - .004), frame, .002)
        box('Painel · tampo da prateleira', (x0 + .004, x1 - .004), (3.665, 4.098), (z - .004, z),
            walnut, .001)
    for z in (*SHELVES, z1 + .026):
        area('Painel · luz da prateleira', ((x0 + x1) / 2, 3.98, z - .045), (0, .35, -1),
             1.25, (1, .60, .31), x1 - x0 - .16, .03)
    # Luz vertical: perfil com fita contínua nas duas laterais.
    for side, x in ((1, x0 + .004), (-1, x1 - .004)):
        box('Luz vertical · perfil', (min(x, x + side * .026), max(x, x + side * .026)), (3.655, 3.695),
            (z0, z1), frame, .002, 'v')
        face = x + side * .026
        box('Luz vertical · fita LED', (min(face, face + side * .007), max(face, face + side * .007)),
            (3.668, 3.688), (z0 + .03, z1 - .03), led_vertical, 0)
        area('Luz vertical · luz', (x + side * .05, 3.69, (z0 + z1) / 2), (side * .75, 1, 0), 4.0,
             (1, .57, .25), .025, z1 - z0 - .12)
        box('Luz vertical · fita do fundo', (min(face, face + side * .014), max(face, face + side * .014)),
            (4.078, 4.092), (z0 + .03, z1 - .03), led, 0)
        area('Luz vertical · banho do fundo', (x + side * .07, 3.99, (z0 + z1) / 2), (-side * .35, 1, 0), 2.6,
             (1, .55, .22), .03, z1 - z0 - .12)


def fluted_doors():
    """Duas folhas de giro: perfil fino de alumínio bronze e vidro canelado fumê."""
    x0, x1 = CAB_X
    z0, z1 = CAB_Z
    middle = (x0 + x1) / 2
    profile = .028
    pitch = .022
    for side, (a, b) in enumerate(((x0 + .003, middle - .002), (middle + .002, x1 - .003))):
        y = (FRONT - .008, FRONT + .018)
        box('Porta · perfil montante', (a, a + profile), y, (z0, z1), frame, .0022, 'v')
        box('Porta · perfil montante', (b - profile, b), y, (z0, z1), frame, .0022, 'v')
        box('Porta · perfil travessa', (a + profile, b - profile), y, (z0, z0 + profile + .006), frame, .0022)
        box('Porta · perfil travessa', (a + profile, b - profile), y, (z1 - profile, z1), frame, .0022)
        left, right = a + profile - .002, b - profile + .002
        count = int((right - left) / pitch * 10)

        def ribbed(u, v, left=left, right=right):
            x = left + (right - left) * u
            t = ((x - left) / pitch) % 1
            return (x, FRONT + .007 - .0058 * math.sqrt(max(0, 1 - (2 * t - 1) ** 2 * .9)),
                    z0 + profile + (z1 - z0 - 2 * profile) * v)

        pane = co.surface('Porta · vidro canelado', ribbed, fluted_glass, count, 1, (right - left, 2.5))
        pane.visible_shadow = False
        hx = b - .014 if side == 0 else a + .014
        box('Porta · puxador', (hx - .005, hx + .005), (FRONT - .032, FRONT - .022), (1.02, 1.30), frame, .003)
        for z in (1.045, 1.275):
            box('Porta · fixação do puxador', (hx - .004, hx + .004), (FRONT - .024, FRONT - .006),
                (z - .006, z + .006), frame, .001)
        hinge_x = a - .001 if side == 0 else b + .001
        for z in (.36, 1.36, 2.36):
            co.pipe('Porta · dobradiça', [(hinge_x, FRONT - .009, z - .035), (hinge_x, FRONT - .009, z + .035)],
                    .004, frame)


def flat_books(x, y, z, specs, seed=0):
    """Pilha de livros deitados: capas e miolo claro na frente."""
    rng = random.Random(seed)
    for width, height, depth, cover in specs:
        shift = rng.uniform(-.012, .012)
        a, b = x - width / 2 + shift, x + width / 2 + shift
        box('Livro · capa', (a, b), (y - depth / 2, y + depth / 2), (z, z + .004), cover, .001)
        box('Livro · miolo', (a + .004, b - .004), (y - depth / 2 + .004, y + depth / 2 - .002),
            (z + .004, z + height - .004), paper, .001)
        box('Livro · capa', (a, b), (y - depth / 2, y + depth / 2), (z + height - .004, z + height), cover, .001)
        box('Livro · lombada', (a, b), (y - depth / 2 - .003, y - depth / 2 + .004), (z, z + height), cover, .0015)
        z += height


def standing_books(x, y, z, specs):
    for width, height, cover in specs:
        box('Livro em pé', (x, x + width - .003), (y - .08, y + .08), (z, z + height), cover, .003)
        for level in (.18, .78):
            box('Livro em pé · filete', (x + .006, x + width - .009), (y - .0815, y - .0795),
                (z + height * level, z + height * level + .007), brass, 0)
        x += width


def vase(x, y, z, scale=1.0, mat=ceramic_white):
    profile = [(0, 0), (.062, 0), (.078, .008), (.112, .07), (.128, .15), (.118, .215), (.080, .262),
               (.048, .285), (.046, .31), (.060, .325), (.052, .328), (.040, .312), (0, .30)]
    co.soften(co.lathe('Vaso de cerâmica', [(r * scale, h * scale) for r, h in profile], mat, (x, y, z), ribs=.02))


def decanter(x, y, z, scale=1.0):
    outer = [(0, .004), (.068, .004), (.074, .02), (.074, .15), (.056, .19), (.019, .215), (.017, .30),
             (.030, .318)]
    co.lathe('Decanter · cristal', [(r * scale, h * scale) for r, h in outer], clear_glass, (x, y, z), ribs=.05)
    disc('Decanter · base', (x, y, z), .066 * scale, .012, clear_glass)
    sphere('Decanter · tampa', (x, y, z + .345 * scale), .027 * scale, clear_glass)
    co.pipe('Decanter · borda', [(x + .031 * scale * cos(i * TAU / 32), y + .031 * scale * sin(i * TAU / 32),
            z + .318 * scale) for i in range(32)], .0022, clear_glass, True)


def storage_box(x, y, z, width, depth, height, mat):
    box('Caixa organizadora', (x - width / 2, x + width / 2), (y - depth / 2, y + depth / 2),
        (z, z + height - .028), mat, .006)
    box('Caixa organizadora · tampa', (x - width / 2 - .006, x + width / 2 + .006),
        (y - depth / 2 - .006, y + depth / 2 + .006), (z + height - .028, z + height), mat, .005)


def cabinet_contents():
    """Objetos do painel, nas posições da foto de referência."""
    z = SHELVES
    y = 3.86
    flat_books(-.08, y, z[3], [(.34, .036, .22, ink), (.32, .032, .21, ink), (.24, .028, .18, cover_olive)], 1)
    flat_books(.58, y, z[3], [(.30, .042, .22, cover_cream), (.29, .038, .21, paper), (.27, .036, .2, cover_cream)], 2)
    flat_books(-.05, y, z[2], [(.34, .036, .23, cover_cream), (.31, .032, .21, cover_taupe),
                               (.33, .034, .22, cover_cream), (.27, .028, .2, paper)], 3)
    vase(.56, y, z[2], 1.04)
    co.soften(co.lathe('Fruteira com pé', [(0, 0), (.075, 0), (.07, .012), (.028, .035), (.03, .052),
              (.12, .07), (.19, .115), (.196, .128), (.17, .122), (.10, .088), (0, .078)],
              ceramic, (-.07, y, z[1])))
    decanter(.43, y - .02, z[1], 1.05)
    decanter(.64, y - .05, z[1], 1.05)
    flat_books(-.05, y, z[0], [(.33, .05, .23, cover_cream), (.31, .045, .22, paper), (.28, .026, .2, cover_cream)], 4)
    standing_books(.37, y, z[0], [(.05, .30, cover_taupe), (.075, .33, ink), (.06, .30, cover_cream),
                                  (.055, .31, paper), (.07, .29, cover_cream), (.05, .27, cover_cream)])
    base = CAB_Z[0]
    storage_box(-.05, y, base, .34, .27, .20, cover_cream)
    storage_box(.58, y, base, .32, .27, .17, cover_cream)


# ---------------------------------------------------------------- marcenaria à direita e porta
def joinery():
    box('Torre · caixa', (CAB_X[1] + .022, 1.50), (FRONT + .024, NORTH), (.09, CEIL), walnut, .001)
    box('Torre · porta inteira', (CAB_X[1] + .025, 1.497), (FRONT, FRONT + .022), (.093, CEIL - .004),
        walnut, .0022, 'v', offset=(.3, .2))
    box('Torre · rodapé', (CAB_X[1] + .022, 1.50), (FRONT + .03, NORTH), (0, .09), walnut, .002)
    box('Montante de nogueira', (1.503, 1.675), (FRONT - .045, NORTH), (0, CEIL), walnut, .003, 'v')
    box('Batente · base de pedra', (1.585, 1.70), (FRONT - .056, FRONT - .044), (0, .09), ceramic_white, .003)


def door():
    box('Porta · parede ao lado', (2.63, EAST), (FRONT, NORTH), (0, CEIL), plaster, 0)
    box('Porta · bandeira', (1.675, 2.63), (FRONT + .01, NORTH), (2.52, CEIL), plaster, 0)
    box('Porta · vão', (1.675, 2.63), (FRONT + .09, NORTH), (0, 2.52), door_paint, 0)
    for x in ((1.675, 1.715), (2.59, 2.63)):
        box('Porta · batente', x, (FRONT - .004, FRONT + .09), (0, 2.52), door_paint, .004)
    box('Porta · batente superior', (1.715, 2.59), (FRONT - .004, FRONT + .09), (2.48, 2.52), door_paint, .004)
    box('Porta · folha', (1.719, 2.586), (FRONT + .016, FRONT + .056), (.008, 2.476), door_paint, .003)
    co.pipe('Porta · roseta', [(1.80, FRONT + .017, 1.02), (1.80, FRONT - .003, 1.02)], .029, frame)
    co.pipe('Porta · maçaneta', [(1.80, FRONT, 1.02), (1.80, FRONT - .045, 1.02), (1.815, FRONT - .052, 1.02),
            (1.945, FRONT - .052, 1.02)], .010, frame)
    box('Porta · espelho da fechadura', (1.776, 1.824), (FRONT + .006, FRONT + .017), (.93, .975), frame, .004)


# ---------------------------------------------------------------- bancada, prateleiras e objetos
DESK_X = (-2.40, CAB_X[0] - .023)
DESK_TOP = .83


def work_wall():
    box('Painel de nogueira da bancada · esquerda', (DESK_X[0], -1.40), (4.145, NORTH), (0, CEIL),
        walnut, .001, 'v', offset=(.1, .2))
    box('Painel de nogueira da bancada · direita', (-1.399, DESK_X[1]), (4.145, NORTH), (0, CEIL),
        walnut, .001, 'v', offset=(1.2, .77))
    x0, x1 = DESK_X
    box('Bancada · tampo', (x0, x1), (3.55, 4.145), (DESK_TOP - .030, DESK_TOP), walnut, .003)
    box('Bancada · caixa do gaveteiro', (x0 + .01, x1 - .01), (3.585, 4.14), (.665, DESK_TOP - .031),
        walnut, .001)
    width = (x1 - x0 - .02) / 3
    for i in range(3):
        a = x0 + .01 + i * width
        box('Gaveteiro · frente', (a + .002, a + width - .002), (3.562, 3.584), (.665, DESK_TOP - .036),
            walnut, .0025, offset=(i * .71, .3 + i * .2))
    box('Bancada · lateral esquerda', (x0, x0 + .03), (3.57, 4.145), (0, DESK_TOP - .031), walnut, .002, 'v')
    # Prateleiras suspensas.
    for z in (1.525, 2.065):
        box('Prateleira de nogueira', (-2.34, DESK_X[1]), (3.88, 4.145), (z - .04, z), walnut, .003)
    box('Prateleira · fita LED', (-2.30, -.43), (4.115, 4.132), (2.017, 2.026), led, 0)
    area('Prateleira · luz', (-1.36, 4.08, 2.012), (0, .30, -1), 4.0, (1, .57, .26), 1.85, .04)
    box('Prateleira inferior · fita LED', (-2.30, -.43), (4.120, 4.134), (1.477, 1.486), led_soft, 0)
    area('Prateleira inferior · luz', (-1.36, 4.09, 1.472), (0, .25, -1), 1.3, (1, .57, .26), 1.85, .03)


def desk_lamp(x, y):
    z = DESK_TOP
    disc('Luminária · base', (x, y, z), .105, .022, brass, .006)
    disc('Luminária · haste', (x, y, z + .02), .011, .33, brass)
    dome = [(.170, .335), (.168, .365), (.150, .405), (.112, .438), (.062, .458), (.020, .465), (0, .466)]
    co.soften(co.lathe('Luminária · cúpula de latão', dome, brass, (x, y, z)))
    co.lathe('Luminária · aba', [(.158, .336), (.170, .335)], brass, (x, y, z))
    disc('Luminária · difusor', (x, y, z + .346), .085, .006, led_soft, .001)
    point_light('Luminária de mesa · luz', (x, y, z + .30), 5.5, (1, .55, .23), .06)


def laptop(x, y, yaw):
    z = DESK_TOP
    parts = []
    parts.append(box('Notebook · base', (-.175, .175), (-.12, .12), (0, .014), aluminium, .004))
    parts.append(box('Notebook · teclado', (-.15, .15), (-.015, .095), (.0141, .0152), screen_black, .0005))
    parts.append(box('Notebook · trackpad', (-.055, .055), (-.105, -.03), (.0141, .0148), steel, .0004))
    lid = [box('Notebook · tampa', (-.175, .175), (-.004, .004), (0, .235), aluminium, .003),
           box('Notebook · tela', (-.165, .165), (-.0052, -.0038), (.012, .224), screen_black, .0004)]
    bpy.context.view_layer.update()
    tilt = Matrix.Translation((0, .12, .012)) @ Matrix.Rotation(math.radians(-12), 4, 'X')
    for obj in lid:
        obj.matrix_world = tilt
    bpy.context.view_layer.update()
    place_at = Matrix.Translation((x, y, z)) @ Matrix.Rotation(yaw, 4, 'Z')
    for obj in parts + lid:
        obj.matrix_world = place_at @ obj.matrix_world


def pen_cup(x, y):
    z = DESK_TOP
    co.lathe('Porta-lápis', [(0, 0), (.043, 0), (.045, .004), (.045, .125), (.040, .125), (.039, .01), (0, .01)],
             ink, (x, y, z))
    for dx, dy, h, mat in ((-.02, .005, .19, steel), (.004, -.015, .205, ink), (.022, .01, .18, brass),
                           (-.004, .018, .17, steel)):
        co.pipe('Caneta', [(x + dx * .3, y + dy * .3, z + .02), (x + dx * 1.5, y + dy, z + h)], .0045, mat)


def desk_tray(x, y):
    z = DESK_TOP
    tray = tinted(walnut, 'Madeira clara da bandeja', (2.1, 1.85, 1.45))
    box('Bandeja · fundo', (x - .17, x + .17), (y - .11, y + .11), (z, z + .012), tray, .002)
    for a, b in ((x - .17, x - .155), (x + .155, x + .17)):
        box('Bandeja · lateral', (a, b), (y - .11, y + .11), (z + .012, z + .05), tray, .003)
    for a, b in ((y - .11, y - .095), (y + .095, y + .11)):
        box('Bandeja · borda', (x - .155, x + .155), (a, b), (z + .012, z + .05), tray, .003)
    box('Bandeja · estojo', (x - .08, x + .04), (y - .035, y + .025), (z + .012, z + .062), ink, .008)


def globe(x, y, z):
    sea_mat = co.grain(co.material('Globo envelhecido', (.62, .50, .32), .35), 22, .0004,
                       [(.46, (.66, .55, .37)), (.54, (.34, .24, .12))])
    disc('Globo · base', (x, y, z), .062, .018, brass, .005)
    disc('Globo · coluna', (x, y, z + .016), .008, .055, brass)
    sphere('Globo · esfera', (x, y, z + .178), .108, sea_mat)
    arc = [(x + .122 * cos(a), y, z + .178 + .122 * sin(a))
           for a in (math.radians(-90 + i * 7.5) for i in range(-1, 21))]
    co.pipe('Globo · meridiano', arc, .0048, brass)


def photo_frame(x, y, z):
    """Quadro com paisagem em preto e branco, apoiado na prateleira."""
    rng = np.random.default_rng(5)
    h, w = 384, 384
    v = np.linspace(0, 1, h, dtype=np.float32)[:, None] * np.ones((1, w), np.float32)
    u = np.linspace(0, 1, w, dtype=np.float32)[None, :]
    tone = .55 + .33 * v
    ridge = .40 + .20 * np.exp(-((u - .28) / .22) ** 2) + .12 * np.exp(-((u - .8) / .16) ** 2)
    ridge = ridge + (value_noise(rng, (1, w), (1, 24))[0] - .5) * .05
    tone = np.where(v < ridge, .24 + (value_noise(rng, (h, w), (40, 40)) - .5) * .12, tone)
    lake = .34 + .30 * np.clip((.36 - v) / .36, 0, 1) * 0 + (value_noise(rng, (h, w), (110, 8)) - .5) * .2
    tone = np.where(v < .38, lake + (.38 - v) * .1, tone)
    image = packed_image('Fotografia da paisagem', np.repeat(tone[:, :, None], 3, axis=2))
    art = co.material('Fotografia', (.5, .5, .5), .5)
    tex = art.node_tree.nodes.new('ShaderNodeTexImage')
    tex.image = image
    art.node_tree.links.new(tex.outputs['Color'], principled(art).inputs['Base Color'])
    size_w, size_h = .31, .35
    parts = [box('Porta-retrato · moldura', (-size_w / 2, size_w / 2), (-.011, .011), (0, size_h), frame, .004),
             box('Porta-retrato · passe-partout', (-size_w / 2 + .018, size_w / 2 - .018), (-.0125, -.011),
                 (.018, size_h - .018), ceramic_white, 0)]
    px, pz0, pz1 = size_w / 2 - .06, .075, size_h - .075
    parts.append(co.mesh('Porta-retrato · foto', [(-px, -.013, pz0), (px, -.013, pz0), (px, -.013, pz1),
                         (-px, -.013, pz1)], [(0, 1, 2, 3)], art, [((0, 0), (1, 0), (1, 1), (0, 1))], flat=True))
    bpy.context.view_layer.update()
    matrix = Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(-6), 4, 'X')
    for obj in parts:
        obj.matrix_world = matrix @ obj.matrix_world


def monstera(x, y, z):
    """Costela-de-adão em vaso de pedra: folhas largas recortadas."""
    co.soften(co.lathe('Monstera · vaso de pedra', [(0, 0), (.108, 0), (.125, .012), (.142, .10), (.146, .225),
                       (.136, .235), (.126, .225), (.12, .17), (0, .17)], MAT['speckle'], (x, y, z)))
    disc('Monstera · terra', (x, y, z + .195), .128, .012, MAT['soil'])
    greens = [co.leaf_material('Monstera · verde escuro', [(.3, (.008, .038, .008)), (.7, (.030, .095, .018))]),
              co.leaf_material('Monstera · verde novo', [(.3, (.020, .065, .008)), (.7, (.065, .145, .022))])]

    def blade(name, base, direction, length, width, mat):
        down = Vector(direction).normalized()
        side = down.cross(Vector((0, 0, 1))).normalized()
        up = side.cross(down).normalized()
        cols, rows = 24, 34

        def at(u, v):
            s = 2 * u - 1
            outline = math.sin(pi * min(1, v * .86 + .10)) ** .65
            t = v - .16 * (1 - v) ** 3 * abs(s) + .10 * abs(s) * v * (1 - v)
            lift = .16 * math.sin(pi * v) - .30 * v ** 2.5 + .10 * abs(s) ** 1.6 * outline
            return base + down * (t * length) + side * (s * outline * width * .5) + up * (lift * length * .8)

        verts = [at(i / cols, j / rows) for j in range(rows + 1) for i in range(cols + 1)]
        faces = []
        for j in range(rows):
            for i in range(cols):
                s = abs(2 * (i + .5) / cols - 1)
                v = (j + .5) / rows
                slit = (v - s * .17) % .19
                if s > .32 and .16 < v < .88 and slit < .040 + (s - .32) * .09:
                    continue
                a = j * (cols + 1) + i
                faces.append((a, a + 1, a + cols + 2, a + cols + 1))
        co.solidify(co.mesh(name, verts, faces, mat), .0008)
        co.pipe('Monstera · nervura', [at(.5, k / 20) + up * .0012 for k in range(20)], .0017, MAT['vein'])

    crown = Vector((x, y, z + .19))
    # ângulo, alcance, altura do pecíolo, comprimento, largura
    for i, (angle, reach, height, length, width) in enumerate((
            (-8, .13, .34, .27, .25), (-62, .14, .27, .24, .22), (-128, .09, .31, .22, .20),
            (38, .12, .22, .22, .19), (-95, .03, .45, .20, .17), (172, .02, .41, .13, .12),
            (-35, .05, .20, .19, .17), (15, .04, .47, .19, .17))):
        length, width, height = length * 1.22, width * 1.26, height * 1.06
        a = math.radians(angle)
        radial = Vector((cos(a), sin(a), 0))
        tip = crown + radial * reach + Vector((0, 0, height))
        co.pipe('Monstera · pecíolo', co.smooth_path([crown + radial * .02, crown + radial * reach * .35 +
                Vector((0, 0, height * .7)), tip]), .0045, MAT['stem'])
        blade('Monstera · folha', tip, radial + Vector((0, -.12, -.10 if i % 2 else .12)), length, width,
              greens[i % 3 == 2])


def desk_objects():
    monstera(-2.17, 3.82, DESK_TOP)
    desk_tray(-1.78, 3.77)
    laptop(-1.35, 3.84, math.radians(-4))
    pen_cup(-.93, 3.80)
    desk_lamp(-.64, 3.80)
    disc('Objeto de mesa', (-1.04, 3.70, DESK_TOP), .042, .016, steel, .005)


def shelf_objects():
    top, low = 2.065, 1.525
    storage_box(-.99, 4.00, top, .50, .22, .17, stone_box)
    standing_books(-1.80, 4.02, low, [(.040, .30, ink), (.052, .34, ink), (.045, .31, cover_taupe),
                                      (.036, .30, cover_cream), (.050, .28, paper), (.040, .29, cover_cream),
                                      (.055, .25, ink)])
    globe(-1.34, 4.00, low)
    flat_books(-.86, 3.99, low, [(.37, .032, .20, cover_cream), (.31, .030, .17, paper)], 7)
    photo_frame(-.76, 4.08, low + .062)


# ---------------------------------------------------------------- cadeira
def chair(x, y, yaw):
    """Cadeira giratória de concha estofada; o assento olha para +Y antes de girar."""
    before = set(bpy.context.collection.objects)
    profile = co.smooth_path([(0, .245, .452), (0, .19, .478), (0, .02, .462), (0, -.145, .475),
                              (0, -.220, .545), (0, -.250, .680), (0, -.268, .810), (0, -.262, .905)], 12)

    def shell(u, v):
        t = v * (len(profile) - 1)
        i = min(int(t), len(profile) - 2)
        p = profile[i].lerp(profile[i + 1], t - i)
        s = 2 * u - 1
        width = .250 - .020 * v - .085 * max(0, (v - .72) / .28) ** 2.4 - .030 * max(0, (.12 - v) / .12) ** 2
        bucket = math.exp(-((v - .46) / .22) ** 2)
        wrap = max(0, min(1, (v - .35) / .3))
        z = p.z + .135 * bucket * abs(s) ** 3 - .042 * max(0, (v - .72) / .28) ** 2 * abs(s) ** 2.5
        yy = p.y + .115 * wrap * abs(s) ** 2.2 * (1 - .35 * v)
        return Vector((s * width, yy, z))

    obj = co.surface('Cadeira · concha estofada', shell, leather, 40, 70, (.5, .9))
    solid = co.solidify(obj, .046).modifiers['Espessura']
    solid.offset = 0
    sub = obj.modifiers.new('Suavização', 'SUBSURF')
    sub.levels = sub.render_levels = 2
    # Costura central no encosto.
    co.pipe('Cadeira · costura', [shell(.5, .55 + .4 * k / 30) + Vector((0, -.026, 0)) for k in range(31)],
            .0016, MAT['leather_edge'])
    co.lathe('Cadeira · apoio do assento', [(0, .385), (.09, .39), (.15, .425), (.16, .445), (0, .445)], leather)
    disc('Cadeira · pistão', (0, 0, .13), .021, .27, brass)
    disc('Cadeira · capa do pistão', (0, 0, .10), .034, .13, frame, .008)
    for k in range(5):
        a = math.radians(18 + 72 * k)
        end = Vector((cos(a) * .31, sin(a) * .31, .070))
        co.leg('Cadeira · braço da base', (0, 0, .125), end, .027, .014, brass)
        co.pipe('Cadeira · eixo do rodízio', [end, end - Vector((0, 0, .028))], .008, frame)
        for s in (-.017, .017):
            wheel = Vector((-sin(a) * s, cos(a) * s, 0))
            co.pipe('Cadeira · rodízio', [end + wheel * .35 - Vector((0, 0, .040)),
                    end + wheel * 1.25 - Vector((0, 0, .040))], .029, black)
    bpy.context.view_layer.update()
    matrix = Matrix.Translation((x, y, 0)) @ Matrix.Rotation(yaw, 4, 'Z')
    for obj in set(bpy.context.collection.objects) - before:
        obj.matrix_world = matrix @ obj.matrix_world


# ---------------------------------------------------------------- cama, criado-mudo e painel ripado
BED_X = (-2.40, -.80)
BED_Y = (.58, 2.14)
BED_TOP = .61


def drape(name, rect, top, mat, hang, thickness, cols, rows, wrinkle=.006, ribs=0, seed=0, puff=0):
    """Tecido apoiado no colchão que cai pelas bordas. `rect` = (x0, x1, y0, y1) do tecido aberto."""
    rx0, rx1, ry0, ry1 = rect
    mx0, mx1 = BED_X[0] + .02, BED_X[1] - .03
    my0, my1 = BED_Y[0] + .03, BED_Y[1] - .03
    r = .065
    phase = seed * 1.7

    def at(u, v):
        px, py = rx0 + (rx1 - rx0) * u, ry0 + (ry1 - ry0) * v
        cx, cy = min(max(px, mx0), mx1), min(max(py, my0), my1)
        dx, dy = px - cx, py - cy
        d = min(math.hypot(dx, dy), hang)
        # A camada de cima se afasta da de baixo conforme desce pela borda.
        spread = puff * min(1, d / r)
        lift = wrinkle * (sin(px * 7.3 + py * 3.1 + phase) * .6 + sin(py * 11.7 - px * 4.2 + phase) * .4
                          + .35 * sin(px * 23 + 2 * sin(py * 9)) * sin(py * 19))
        if ribs:
            lift += ribs * (abs(sin(px * 70 + 1.3 * sin(py * 31))) - .5) + ribs * .45 * sin(py * 190 + 2.5 * sin(px * 70))
        if d <= 0:
            return Vector((px, py, top + lift))
        n = Vector((dx, dy, 0)).normalized()
        arc = r * pi / 2
        if d < arc:
            out, down = r * sin(d / r), r * (1 - cos(d / r))
        else:
            fold = .016 * sin((px + py) * 26) * min(1, (d - arc) * 6)
            out, down = r + (d - arc) * .06 + fold, r + (d - arc)
        return Vector((cx, cy, top - down + lift * .4)) + n * (out + spread + max(0, lift) * .6)

    obj = co.surface(name, at, mat, cols, rows, (rx1 - rx0, ry1 - ry0))
    co.solidify(obj, thickness).modifiers['Espessura'].offset = 1
    return obj


def bed():
    x0, x1 = BED_X
    y0, y1 = BED_Y
    box('Cama · base estofada', (x0 + .02, x1 - .03), (y0 + .03, y1 - .03), (.075, .33), linen_head, .035)
    for x in (x0 + .12, x1 - .14):
        for y in (y0 + .13, y1 - .13):
            box('Cama · pé', (x - .04, x + .04), (y - .04, y + .04), (0, .076), walnut, .004)
    co.cushion('Cama · colchão', ((x0 + x1) / 2, (y0 + y1) / 2, .45), (x1 - x0 - .05, y1 - y0 - .06, .26),
               (.07, .07, .07), linen_light, wrinkles=.001)
    drape('Cama · edredom de linho', (x0 + .43, x1 + .30, y0 - .30, y1 + .30), BED_TOP - .012, linen,
          .34, .012, 110, 100, .007, seed=1)
    drape('Cama · manta de tricô', (x1 - .50, x1 + .34, y0 - .34, y1 + .34), BED_TOP + .019, wool,
          .39, .014, 280, 240, .006, ribs=.010, seed=3, puff=.034)
    co.cushion('Cama · cabeceira estofada', (x0 - .045, (y0 + y1) / 2, .70), (.10, y1 - y0 + .06, .82),
               (.042, .07, .07), linen_head, wrinkles=.002)
    # Travesseiros: dois no fundo e um menor à frente.
    for i, y in enumerate((y0 + .41, y1 - .40)):
        co.cushion('Cama · travesseiro', (x0 + .17, y, .835), (.17, .68, .42), (.08, .13, .12),
                   linen, (0, math.radians(-24), (-1) ** i * .03), .012)
    co.cushion('Cama · almofada de linho', (x0 + .47, y1 - .30, .775), (.17, .54, .34), (.078, .10, .11),
               linen, (0, math.radians(-28), -.42), .016, MAT['thread'], 0, (.1,))


def slats():
    """Painel ripado atrás da cabeceira."""
    dark = tinted(walnut, 'Nogueira do fundo ripado', (.55, .52, .50))
    box('Ripado · fundo', (WEST, WEST + .012), (SOUTH, 1.40), (0, CEIL), dark, 0, 'v')
    y = SOUTH + .03
    while y < 1.38:
        box('Ripado · ripa de nogueira', (WEST + .012, WEST + .040), (y - .017, y + .017), (0, CEIL),
            walnut, .004, 'v')
        y += .062


def nightstand():
    x0, x1 = WEST + .06, WEST + .50
    y0, y1 = .03, .49
    box('Criado-mudo · corpo', (x0, x1), (y0, y1), (.14, .53), walnut, .008)
    box('Criado-mudo · tampo', (x0 - .005, x1 + .012), (y0 - .008, y1 + .008), (.53, .552), walnut, .004)
    for z0, z1 in ((.155, .33), (.342, .515)):
        box('Criado-mudo · gaveta', (x1, x1 + .018), (y0 + .012, y1 - .012), (z0, z1), walnut, .003)
        box('Criado-mudo · puxador', (x1 + .018, x1 + .032), (.19, .33), (z1 - .035, z1 - .024), frame, .003)
    for x in (x0 + .04, x1 - .04):
        for y in (y0 + .04, y1 - .04):
            box('Criado-mudo · pé de alumínio', (x - .013, x + .013), (y - .013, y + .013), (0, .141), frame, .003)
    x, y, z = x0 + .19, .30, .552
    disc('Abajur · base', (x, y, z), .075, .018, brass, .006)
    disc('Abajur · haste', (x, y, z + .016), .01, .22, brass)
    co.soften(co.lathe('Abajur · cúpula de linho', [(.150, .20), (.152, .215), (.115, .34), (.105, .35)],
                       emissive('Cúpula acesa', (1, .66, .36), 1.1), (x, y, z)))
    point_light('Abajur · luz', (x, y, z + .27), 7, (1, .58, .27), .07)
    flat_books(x0 + .25, .12, .552, [(.19, .025, .13, cover_olive), (.17, .022, .12, cover_cream)], 9)


def rug_piece():
    x0, x1, y0, y1 = -1.60, .72, .10, 3.30
    box('Tapete · base', (x0, x1), (y0, y1), (.001, .011), rug, .004, offset=(0, 0))
    count = int((y1 - y0) / .018)
    rng = random.Random(4)
    for i in range(count):
        y = y0 + .012 + i * .018
        points = [(x0 + .01 + (x1 - x0 - .02) * k / 90, y + .0022 * sin(k * 1.9 + i) + rng.uniform(-.0012, .0012),
                   .0115 + .0012 * sin(k * 3.1 + i * 2)) for k in range(91)]
        co.pipe('Tapete · trama', points, .0054, rug_cord if i % 3 else rug)


# ---------------------------------------------------------------- paredes leste e sul
def east_wall():
    """Guarda-roupa de nogueira com frentes lisas na parede leste."""
    x0 = EAST - .55
    box('Guarda-roupa · caixa', (x0 + .024, EAST), (SOUTH, 1.72), (.09, CEIL), walnut, .001, 'v')
    box('Guarda-roupa · rodapé', (x0 + .05, EAST), (SOUTH, 1.72), (0, .09), walnut, .002)
    width = (1.72 - SOUTH) / 4
    for i in range(4):
        a = SOUTH + i * width
        box('Guarda-roupa · porta', (x0, x0 + .023), (a + .002, a + width - .002), (.093, CEIL - .004),
            walnut, .0022, 'v', offset=(.4 + i * .37, .15 + i * .52))
        hy = a + width - .035 if i % 2 == 0 else a + .035
        box('Guarda-roupa · puxador', (x0 - .022, x0 - .008), (hy - .006, hy + .006), (.95, 1.45), frame, .003, 'v')
        for z in (.98, 1.42):
            box('Guarda-roupa · fixação', (x0 - .009, x0), (hy - .004, hy + .004), (z - .006, z + .006), frame, .001)


def south_wall():
    """Aparador baixo suspenso com quadro, na parede atrás da câmera."""
    x0, x1 = -.85, .95
    box('Cômoda · corpo', (x0, x1), (SOUTH, SOUTH + .43), (.24, .76), walnut, .004)
    width = (x1 - x0) / 3
    for i in range(3):
        a = x0 + i * width
        box('Cômoda · porta', (a + .002, a + width - .002), (SOUTH + .43, SOUTH + .452), (.243, .757),
            walnut, .0025, 'v', offset=(i * .6, .3))
    box('Cômoda · tampo de travertino', (x0 - .01, x1 + .01), (SOUTH, SOUTH + .465), (.76, .79), stone_box, .004)
    box('Cômoda · fita LED', (x0 + .05, x1 - .05), (SOUTH + .03, SOUTH + .045), (.231, .239), led, 0)
    area('Cômoda · luz', (.05, SOUTH + .12, .22), (0, 0, -1), 2.2, (1, .58, .27), 1.6, .05)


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


def framed_print(group, label, at, yaw):
    """Quadro da biblioteca: a gravura usa um vazio como referência, que precisa ir junto."""
    transform = Matrix.Translation(at) @ Matrix.Rotation(yaw, 4, 'Z')
    copies = place(group, 'decoracao/quadro-abstrato-vertical', label, at, yaw)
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


def hanging_plant(group, label, x, front_edge, shelf_z, scale=1, yaw=0):
    """Jiboia na prateleira, com os ramos caindo à frente da borda (de cozinha-360.py)."""
    inset = .115
    copies = place(group, 'decoracao/jiboia-pendente', label,
                   (x, front_edge + inset * scale, shelf_z), yaw, scale)
    pendant_parts = ('Ramo pendente', 'Pecíolo', 'Folha cordiforme pendente', 'Nervura central')
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for obj in copies:
        if obj.name.split('.')[0] not in pendant_parts:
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
        if not points or min(p.z for p in points) > shelf_z + .09 * scale:
            continue
        inverse = matrix.inverted()
        for vertex, point in zip(obj.data.vertices, points):
            height = (point.z - shelf_z) / scale
            weight = min(1, max(0, (.12 - height) / .10))
            weight = weight * weight * (3 - 2 * weight)
            limit = front_edge - .012
            if weight and point.y > limit - .12 * scale:
                spread = max(0, point.y - (limit - .12 * scale))
                target = min(limit - .12 * scale + spread * .32, limit)
                point.y += (target - point.y) * weight
                vertex.co = inverse @ point


def furnish():
    decor = collection('Decoração')
    hanging_plant(decor, 'Jiboia da prateleira', -1.86, 3.88, 2.065, 1.15)
    framed_print(decor, 'Quadro da cômoda', (.05, SOUTH + .028, 1.50), pi)
    place(decor, 'decoracao/vaso-de-gres-pintado', 'Cômoda · vaso', (-.52, SOUTH + .23, .79), 0, 1.35)
    place(decor, 'decoracao/arranjo-de-ramos', 'Cômoda · ramos', (.58, SOUTH + .23, .79), .8, .85)
    place(decor, 'decoracao/livros-em-azul-e-areia', 'Cômoda · livros', (.10, SOUTH + .23, .79), .15, .9)
    place(decor, 'decoracao/ficus-de-piso', 'Ficus do quarto', (-1.35, SOUTH + .45, 0), 2.1, .95)
    framed_print(decor, 'Quadro da parede leste', (EAST - .028, 2.22, 1.50), -pi / 2)
    place(decor, 'moveis/mesa-de-apoio-retangular', 'Aparador leste', (EAST - .30, 2.22, 0), pi / 2, .85)
    place(decor, 'decoracao/vaso-redondo-canelado', 'Aparador leste · vaso', (EAST - .30, 2.38, .392), 0, 1.2)
    place(decor, 'decoracao/livros-em-tons-terrosos', 'Aparador leste · livros', (EAST - .30, 2.05, .392), 1.45)
    bpy.data.batch_remove([o for group in loaded.values() for o in group])


# ---------------------------------------------------------------- montagem
shell = collection('Arquitetura')
build_into(shell, architecture)
build_into(shell, window)
build_into(shell, curtains)
build_into(shell, door)
build_into(collection('Vista da janela'), city_view)

work = collection('Bancada de trabalho')
build_into(work, work_wall)
build_into(work, desk_objects)
build_into(work, shelf_objects)
build_into(collection('Cadeira'), chair, -1.04, 3.20, math.radians(-42))

sleep = collection('Cama e criado-mudo')
build_into(sleep, bed)
build_into(sleep, slats)
build_into(sleep, nightstand)
build_into(collection('Tapete'), rug_piece)

product = collection('Produto Elegance · Painel de vidro canelado')
build_into(product, cabinet_body)
build_into(product, fluted_doors)
build_into(collection('Objetos do painel'), cabinet_contents)
storage = collection('Marcenaria')
build_into(storage, joinery)
build_into(storage, east_wall)
build_into(storage, south_wall)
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
lights = collection('Luzes')


def lighting():
    area('Janela · luz do fim da tarde', (WEST + .22, 2.75, 1.55), (1, -.08, -.18), 55, (1, .90, .76), 1.35, 1.6)
    area('Preenchimento da bancada', (-.7, 2.0, 2.62), (-.1, .55, -1), 13, (1, .80, .62), 1.5, .8)
    area('Preenchimento geral', (.2, 1.1, 2.66), (0, 0, -1), 26, (1, .84, .69), 2.0, 1.6)
    area('Rebatida quente', (1.9, .6, 1.8), (-1, .55, -.2), 9, (1, .73, .49), 1.2, 1.0)
    area('Preenchimento dos fundos', (.3, .5, 2.3), (0, -1, -.55), 9, (1, .76, .54), 1.2, .6)
    for (x, y), power in zip(SPOTS, (16, 12, 18, 12, 16)):
        data = bpy.data.lights.new('Spot de teto', 'SPOT')
        data.energy, data.color = power * 1.6, (1, .77, .55)
        data.spot_size, data.spot_blend, data.shadow_soft_size = math.radians(92), .85, .05
        obj = link(bpy.data.objects.new(data.name, data))
        obj.location = (x, y, CEIL - .035)
    sun = bpy.data.lights.new('Sol baixo', 'SUN')
    sun.energy, sun.angle, sun.color = 2.2, math.radians(3), (1, .74, .46)
    obj = link(bpy.data.objects.new(sun.name, sun))
    obj.rotation_euler = Vector((1, -.25, -.55)).to_track_quat('-Z', 'Y').to_euler()


for light in build_into(lights, lighting):
    # Luzes de apoio não aparecem como retângulos brancos no vidro.
    light.visible_glossy = False
world = bpy.data.worlds.new('Céu quente')
scene.world = world
world.use_nodes = True
background = world.node_tree.nodes['Background']
background.inputs[0].default_value = (.72, .74, .78, 1)
background.inputs[1].default_value = .75


def new_camera(name, position, group=None):
    data = bpy.data.cameras.new(name)
    obj = bpy.data.objects.new(name, data)
    (group or scene.collection).objects.link(obj)
    obj.location = position
    return obj


# Enquadramento calculado a partir da foto de referência (dist/assets/visita/especial.webp).
photo = new_camera('Foto', (0, 0, 1.18))
photo.rotation_euler = (pi / 2, 0, math.radians(9))
photo.data.lens, photo.data.sensor_width, photo.data.shift_y = 24, 36, .012
panorama = new_camera('Panorama', (.10, 1.50, 1.42))
panorama.rotation_euler = (pi / 2, 0, 0)
panorama.data.type = 'PANO'
panorama.data.panorama_type = 'EQUIRECTANGULAR'
scene.camera = photo

scene.unit_settings.system = 'METRIC'
scene.render.engine = 'CYCLES'
scene.cycles.max_bounces = 8
scene.cycles.diffuse_bounces = 4
scene.cycles.glossy_bounces = 4
scene.cycles.transparent_max_bounces = 16
scene.cycles.sample_clamp_indirect = 6
scene.cycles.use_denoising = True
scene.cycles.adaptive_threshold = .03
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Medium High Contrast'
scene.view_settings.exposure = .60
scene.render.resolution_percentage = 100
scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
scene.render.image_settings.file_format = 'WEBP'
scene.render.image_settings.color_mode = 'RGB'

bpy.context.preferences.filepaths.save_version = 0
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / 'blender' / 'quarto2-360.blend'), compress=True)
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

draft_dir = Path(tempfile.gettempdir()) / 'elegance-quarto2-360'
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
            ('painel', (.1, 1.9, 1.40), (.30, 3.7, 1.30), 28),
            ('bancada', (-.3, 2.0, 1.60), (-1.8, 4.0, 1.20), 24),
            ('cama', (.9, 2.9, 1.75), (-1.9, 1.0, .60), 20),
            ('fundos', (-.1, 2.6, 1.60), (.2, -.6, 1.05), 17),
            ('leste', (-1.3, 1.5, 1.60), (2.7, 2.2, 1.15), 18)]:
        camera = new_camera(name, at)
        camera.data.lens = lens
        camera.rotation_euler = (Vector(target) - Vector(at)).to_track_quat('-Z', 'Y').to_euler()
        render(camera, (900, 600), name + '.webp', 20)
    sys.exit(0)

if args.only in (None, 'foto'):
    render(photo, (960, 540) if args.draft else (1920, 1080), 'quarto2-foto.webp', 20 if args.draft else 48)
if args.only in (None, 'pano'):
    render(panorama, (1536, 768) if args.draft else (8192, 4096), 'quarto2.webp',
           12 if args.draft else 20, 6_000_000)
    if not args.draft:
        mobile = bpy.data.images.load(str(out / 'quarto2.webp'))
        mobile.scale(4096, 2048)
        mobile.filepath_raw = str(out / 'quarto2-4096.webp')
        mobile.file_format = 'WEBP'
        mobile.save()
