"""Monta e renderiza o Quarto 1 em 360° Elegance (Blender 5.2).

blender -b -Y --factory-startup --python-exit-code 1 --python tools/quarto1-360.py -- --draft
Sem --draft gera os arquivos de entrega em dist/teste-360/.
--only montar | foto | pano | detalhes

Composição e paleta de dist/assets/visita/quarto.webp. Usa os materiais e peças
de blender/biblioteca/. Grava blender/quarto1-360.blend. O roupeiro com portas de
correr fica numa coleção própria ("Produto Elegance · Roupeiro com portas de
correr") para ser trocado pelo produto real.

Medidas em metros. A câmera da foto fica na origem. Norte (+Y) é a parede do
roupeiro, leste (+X) é a janela e a cabeceira, oeste (-X) é a porta do quarto.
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
scene.name = 'Quarto 1 360°'

co.load_materials()
MAT = co.MAT
M = bpy.data.materials
wood = M['Nogueira acetinada']
boucle = M['Bouclé creme']
floor_base = M['Porcelanato acetinado']

PANO_AT = (.45, 2.55, 1.42)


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
    mat.name = 'Nogueira do quarto 1'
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


# ---------------------------------------------------------------- vista da janela
def city_view():
    """Pintura panorâmica a leste: céu, morro, faixa de mar, prédios e arborização."""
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
            (15, (-.8, 2.0), -12, (.8, 1.5), .16, .30),
            (0, (0, 1), -12, (1, 2), 0, .3)):
        trees(int(count * 8), base * .55 - 3, min(tops[0] + .8, -3), haze, (widths[0] * .12, widths[0] * .36))
        for _ in range(count):
            x = rng.uniform(phi0, phi1)
            # Os prédios altos ficam à esquerda do morro, como na foto.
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
    # Prédios em destaque no trecho visto pela janela.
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
    for i in range(cols + 1):
        a = math.radians(phi0 + (phi1 - phi0) * i / cols)
        for z in (z0, z1):
            verts.append((-radius * sin(a), 1 + radius * cos(a), z + 6.5))
        if i:
            n = i * 2
            faces.append((n - 2, n, n + 1, n - 1))
            u0, u1 = (i - 1) / cols, i / cols
            uv.append(((u0, 0), (u1, 0), (u1, 1), (u0, 1)))
    backdrop = co.mesh('Vista panorâmica', verts, faces, mat, uv)
    backdrop.visible_diffuse = False
    backdrop.visible_shadow = False


# ---------------------------------------------------------------- tecidos e livros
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


# ---------------------------------------------------------------- materiais do quarto
walnut = reference_walnut((.210, .127, .092))
interior = tinted(walnut, 'Nogueira do interior do roupeiro', (1.45, 1.35, 1.18))
floor = tinted(floor_base, 'Porcelanato areia', (.93, .83, .70))
ceiling = co.material('Teto marfim', (.74, .68, .59), .8)
wall = co.grain(co.material('Reboco areia', (.50, .40, .29), .85), 380, .0008,
                [(.35, (.47, .375, .27)), (.65, (.53, .425, .31))])
wall_stone = co.grain(co.material('Reboco mineral do batente', (.30, .23, .16), .75), 120, .0022,
                      [(.30, (.23, .175, .12)), (.70, (.36, .28, .195))])
frame = co.grain(co.material('Alumínio bronze escuro anodizado', (.022, .017, .013), .32, .85), 1500, .00003)
nickel = co.grain(co.material('Bronze acetinado da luminária', (.36, .27, .17), .28, 1.0), 900, .00003)
door_glass = glass('Vidro fumê bronze', (.56, .47, .38), .085, .012)
clear_glass = glass('Cristal incolor', (.95, .97, .94), .16, .02)
window_glass = glass('Vidro da esquadria', (.97, .98, .98), .006)
led = emissive('LED 2700 K', (1, .55, .22), 6.5)
led_soft = emissive('LED 2700 K difuso', (1, .66, .36), 6)
bed_linen = tinted(boucle, 'Bouclé areia da cama', (.84, .72, .56))
sheet = co.grain(co.material('Colcha de algodão cru', (.66, .55, .41), .9), 260, .0025)
pillow_white = co.grain(co.material('Fronha de linho claro', (.70, .60, .47), .9), 420, .0012)
pillow_taupe = co.grain(co.material('Linho caramelo', (.27, .160, .088), .9), 380, .0016)
pillow_knit = co.grain(co.material('Tricô mesclado', (.50, .39, .27), .95), 95, .008,
                       [(.40, (.45, .34, .23)), (.60, (.62, .50, .36))])
throw_wool = co.grain(co.material('Manta trançada castanha', (.24, .155, .092), .95), 70, .009,
                      [(.38, (.22, .145, .088)), (.62, (.33, .23, .145))])
rug = co.grain(co.material('Tapete de juta', (.42, .31, .19), .97), 170, .008,
               [(.36, (.30, .215, .13)), (.64, (.54, .41, .26))])
rug_cord = co.grain(co.material('Cordão de juta', (.47, .35, .215), .97), 300, .002)
wicker = co.grain(co.material('Palha trançada', (.46, .30, .145), .75), 260, .0015,
                  [(.35, (.34, .21, .095)), (.65, (.56, .39, .20))])
ceramic_white = co.grain(co.material('Cerâmica branca', (.80, .74, .64), .22), 700, .00006)
paper = co.material('Papel das páginas', (.72, .66, .54), .85)
ink = co.material('Capa grafite', (.030, .030, .028), .6)
cover_cream = co.material('Capa marfim', (.62, .54, .42), .65)
cover_olive = co.material('Capa verde escuro', (.055, .068, .040), .65)


def cloth(name, color):
    return co.grain(co.material(name, color, .92), 620, .0006)


shirts = [cloth('Camisa off-white', (.76, .69, .57)), cloth('Camisa areia', (.34, .235, .14)),
          cloth('Camisa grafite', (.060, .053, .047)), cloth('Camisa caqui', (.17, .125, .075)),
          cloth('Camisa fendi', (.48, .36, .23))]
towel_light = co.grain(co.material('Toalha creme', (.62, .50, .35), .97), 300, .004)
towel_dark = co.grain(co.material('Malha castanha', (.17, .115, .070), .97), 300, .003)
hanger_wood = tinted(walnut, 'Madeira dos cabides', (1.8, 1.5, 1.15))


def pane(name, corners, mat):
    obj = co.mesh(name, corners, [(0, 1, 2, 3)], mat, flat=True)
    obj.visible_shadow = False
    return obj


# ---------------------------------------------------------------- arquitetura
CEIL = 2.75
WEST, EAST = -1.05, 3.40
SOUTH, NORTH = -.45, 6.20
FRONT = 5.03                      # plano das portas do roupeiro
BACK = 5.66
WARD_X = (-.32, 2.05)
LEFT_X = -.50                     # face do volume à esquerda do roupeiro
DOOR_Y = (.26, 1.16)              # vão da porta do quarto, na parede oeste
WIN_Y, WIN_Z = (1.55, 5.35), (1.33, 2.47)
SPOTS = ((-.28, 4.05), (3.00, 5.55), (1.55, 3.25), (2.25, 1.15), (.35, .55), (.55, 4.45))


def architecture():
    box('Contrapiso', (WEST - 1.6, EAST + .1), (SOUTH - .2, NORTH + .2), (-.2, -.02),
        co.material('Rejunte', (.30, .23, .16), .8), 0)
    tile = 1.2
    for i in range(6):
        for j in range(7):
            x0, y0 = -2.47 + i * tile, -.87 + j * tile
            x1, y1 = min(x0 + tile, EAST), min(y0 + tile, NORTH)
            x0, y0 = max(x0, WEST - 1.4), max(y0, SOUTH)
            if x1 - x0 < .01 or y1 - y0 < .01:
                continue
            box('Porcelanato 120 cm', (x0 + .0012, x1 - .0012), (y0 + .0012, y1 - .0012), (-.02, 0), floor, .0008)
    box('Teto', (WEST - 1.6, EAST + .2), (SOUTH - .2, NORTH + .2), (CEIL, CEIL + .16), ceiling, 0)
    box('Parede norte', (WEST - .16, EAST + .16), (NORTH, NORTH + .16), (0, CEIL), wall, 0)
    box('Parede sul', (WEST - .16, EAST + .16), (SOUTH - .16, SOUTH), (0, CEIL), wall, 0)
    # Parede leste com o vão da janela.
    x = (EAST, EAST + .16)
    box('Parede leste · antes da janela', x, (SOUTH, WIN_Y[0]), (0, CEIL), wall, 0)
    box('Parede leste · depois da janela', x, (WIN_Y[1], NORTH), (0, CEIL), wall, 0)
    box('Parede leste · peitoril', x, WIN_Y, (0, WIN_Z[0]), wall, 0)
    box('Parede leste · verga', x, WIN_Y, (WIN_Z[1], CEIL), wall, 0)
    # Parede oeste com o vão da porta e um hall curto atrás.
    x = (WEST - .12, WEST)
    box('Parede oeste · antes da porta', x, (SOUTH, DOOR_Y[0]), (0, CEIL), wall, 0)
    box('Parede oeste · depois da porta', x, (DOOR_Y[1], 3.16), (0, CEIL), wall, 0)
    box('Parede oeste · verga da porta', x, DOOR_Y, (2.42, CEIL), wall, 0)
    box('Hall · fundo', (WEST - 1.55, WEST - 1.45), (SOUTH, 1.9), (0, CEIL), wall, 0)
    box('Hall · parede norte', (WEST - 1.45, WEST - .12), (1.75, 1.9), (0, CEIL), wall, 0)
    box('Hall · parede sul', (WEST - 1.45, WEST - .12), (SOUTH, SOUTH + .1), (0, CEIL), wall, 0)
    # Volume à esquerda do roupeiro, com a quina em reboco mineral.
    box('Volume esquerdo', (WEST - .12, LEFT_X), (3.16, NORTH), (0, CEIL), wall, .004)
    box('Volume esquerdo · quina mineral', (WEST, LEFT_X - .002), (3.148, 3.162), (0, CEIL), wall_stone, .003)
    box('Montante claro do roupeiro', (LEFT_X, WARD_X[0] - .028), (FRONT - .004, BACK), (.09, CEIL),
        tinted(walnut, 'Madeira acinzentada', (1.55, 1.55, 1.50)), .003, 'v')
    box('Montante claro · rodapé', (LEFT_X, WARD_X[0] - .028), (FRONT - .006, BACK), (0, .088), wall_stone, .003)
    box('Fecho atrás do roupeiro', (LEFT_X, WARD_X[1] + .07), (BACK + .012, NORTH), (0, CEIL), wall, 0)
    # Rodapés.
    box('Rodapé norte', (WARD_X[1] + .07, EAST), (NORTH - .014, NORTH), (0, .085), wall_stone, .002)
    box('Rodapé sul', (WEST, EAST), (SOUTH, SOUTH + .016), (0, .085), walnut, .002)
    box('Rodapé oeste', (WEST, WEST + .016), (DOOR_Y[1] + .05, 3.15), (0, .085), walnut, .002)
    box('Rodapé do volume', (LEFT_X, LEFT_X + .014), (3.17, FRONT - .01), (0, .085), wall_stone, .002)
    # Spots redondos embutidos.
    for x, y in SPOTS:
        disc('Spot · aro', (x, y, CEIL - .007), .052, .0065, ceramic_white, .002)
        disc('Spot · aceso', (x, y, CEIL - .0095), .030, .003, led_soft, .0005)


def entrance_door():
    """Batente na parede oeste e folha de nogueira aberta para dentro do quarto."""
    for y in (DOOR_Y[0] - .045, DOOR_Y[1]):
        box('Porta · batente', (WEST - .125, WEST + .012), (y, y + .045), (0, 2.465), walnut, .003, 'v')
    box('Porta · batente superior', (WEST - .125, WEST + .012), DOOR_Y, (2.42, 2.465), walnut, .003)
    hinge = Vector((WEST + .022, DOOR_Y[1] - .005, 0))
    tip = Vector((-.292, 1.545, 0))
    span = tip - hinge
    length, angle = span.length, math.atan2(span.y, span.x)
    parts = [box('Porta · folha de nogueira', (0, length), (0, .042), (.008, 2.415), walnut, .003, 'v', offset=(.2, .1))]
    # Ferragens nas duas faces (a face -Y local olha para a câmera da foto).
    for side, face in ((-1, 0), (1, .042)):
        hx = length - .062
        parts.append(box('Porta · espelho da maçaneta', (hx - .027, hx + .027),
                         sorted((face, face + side * .012)), (.945, 1.06), frame, .004))
        parts.append(co.pipe('Porta · pescoço da maçaneta', [(hx, face, 1.012), (hx, face + side * .052, 1.012)],
                             .011, frame))
        parts.append(box('Porta · maçaneta', (hx - .012, hx + .118), sorted((face + side * .045, face + side * .068)),
                         (.998, 1.026), frame, .006))
        parts.append(box('Porta · espelho da chave', (hx - .018, hx + .018),
                         sorted((face, face + side * .009)), (.835, .905), frame, .004))
    bpy.context.view_layer.update()
    matrix = Matrix.Translation(hinge) @ Matrix.Rotation(angle, 4, 'Z')
    for obj in parts:
        obj.matrix_world = matrix @ obj.matrix_world


def window():
    x = (EAST + .02, EAST + .085)
    y0, y1 = WIN_Y
    z0, z1 = WIN_Z
    for z in ((z0, z0 + .085), (z1 - .085, z1)):
        box('Janela · travessa', x, (y0, y1), z, frame, .003)
    for y, width in ((y0 + .03, .06), (2.75, .05), (y1 - .03, .06)):
        box('Janela · montante', x, (y - width / 2, y + width / 2), (z0, z1), frame, .003)
    p = pane('Janela · vidro', [(EAST + .055, y0, z0), (EAST + .055, y1, z0), (EAST + .055, y1, z1),
             (EAST + .055, y0, z1)], window_glass)
    p.visible_glossy = False
    box('Janela · soleira', (EAST - .02, EAST + .09), (y0 - .02, y1 + .02), (z0 - .025, z0 + .004), frame, .003)
    box('Cortineiro', (EAST - .26, EAST - .235), (SOUTH, NORTH), (2.645, CEIL), ceiling, .002)


def wainscot():
    """Painel de nogueira atrás da cabeceira."""
    y = 1.0
    i = 0
    while y < 5.40:
        top = min(y + .92, 5.40)
        box('Painel de nogueira da cabeceira', (EAST - .035, EAST), (y + .0008, top - .0008), (0, 1.265),
            walnut, .0015, 'v', offset=(.3 + i * .53, .1 + i * .37))
        y, i = top, i + 1
    box('Painel de nogueira · arremate', (EAST - .045, EAST), (1.0, 5.40), (1.265, 1.285), walnut, .003)


def curtain_material(name, opacity, color):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    coord = nodes.new('ShaderNodeTexCoord')
    weave = None
    for scale in ((900, 14, 1), (18, 800, 1)):
        mapping = nodes.new('ShaderNodeMapping')
        mapping.inputs['Scale'].default_value = scale
        links.new(coord.outputs['UV'], mapping.inputs['Vector'])
        noise = nodes.new('ShaderNodeTexNoise')
        noise.inputs['Scale'].default_value = 1
        links.new(mapping.outputs[0], noise.inputs['Vector'])
        if weave is None:
            weave = noise.outputs['Fac']
        else:
            add = nodes.new('ShaderNodeMath')
            links.new(weave, add.inputs[0])
            links.new(noise.outputs['Fac'], add.inputs[1])
            weave = add.outputs[0]
    ramp = nodes.new('ShaderNodeMapRange')
    ramp.inputs['From Min'].default_value, ramp.inputs['From Max'].default_value = .78, 1.22
    ramp.inputs['To Min'].default_value, ramp.inputs['To Max'].default_value = .62, 1.12
    links.new(weave, ramp.inputs['Value'])
    tone = nodes.new('ShaderNodeVectorMath')
    tone.operation = 'SCALE'
    tone.inputs[0].default_value = color
    links.new(ramp.outputs[0], tone.inputs['Scale'])
    diffuse = nodes.new('ShaderNodeBsdfDiffuse')
    links.new(tone.outputs[0], diffuse.inputs['Color'])
    through = nodes.new('ShaderNodeBsdfTranslucent')
    links.new(tone.outputs[0], through.inputs['Color'])
    body = nodes.new('ShaderNodeMixShader')
    body.inputs[0].default_value = .48
    links.new(diffuse.outputs[0], body.inputs[1])
    links.new(through.outputs[0], body.inputs[2])
    clear = nodes.new('ShaderNodeBsdfTransparent')
    mix = nodes.new('ShaderNodeMixShader')
    mix.inputs[0].default_value = opacity
    links.new(clear.outputs[0], mix.inputs[1])
    links.new(body.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], out.inputs[0])
    return mat


def curtains():
    sheer = curtain_material('Voil de linho', .80, (.66, .54, .39))
    heavy = curtain_material('Linho encorpado', .985, (.52, .41, .29))

    def hang(name, y0, y1, bottom, x, mat, depth, seed):
        waves = max(2, round((y1 - y0) / .125))

        def fold(u, v):
            y = y0 + (y1 - y0) * u
            phase = u * waves * TAU + .7 * sin(u * 13 + seed) + .35 * sin(v * 3 + u * 9)
            amp = depth * (.75 + .25 * sin(u * 31 + seed)) * (1.15 - .35 * v)
            return (x + amp * sin(phase) + .006 * sin(u * 83 + v * 5), y + .012 * sin(phase * 2),
                    bottom + (2.70 - bottom) * v)

        co.surface(name, fold, mat, waves * 22, 26, (y1 - y0, 2.70 - bottom))

    hang('Cortina · voil sobre a janela', 4.00, 5.50, 1.33, EAST - .135, sheer, .045, 1)
    hang('Cortina · linho do canto', 5.46, 6.14, .02, EAST - .17, heavy, .055, 4)
    hang('Cortina · linho junto à entrada', .62, 1.62, .02, EAST - .15, heavy, .055, 7)


# ---------------------------------------------------------------- produto: roupeiro de correr
MID = (WARD_X[0] + WARD_X[1]) / 2
TOP = 2.715


def shelf(name, x, z, strip=True, power=2.2):
    box(name, x, (FRONT + .085, BACK - .02), (z - .038, z), interior, .002)
    if strip:
        box('Roupeiro · fita LED', (x[0] + .025, x[1] - .025), (BACK - .075, BACK - .060),
            (z - .046, z - .039), led, 0)
        area('Roupeiro · luz da prateleira', ((x[0] + x[1]) / 2, BACK - .12, z - .052), (0, .42, -1),
             power, (1, .56, .24), x[1] - x[0] - .10, .03)


def wardrobe_body():
    x0, x1 = WARD_X
    box('Roupeiro · lateral esquerda', (x0 - .028, x0), (FRONT + .004, BACK), (0, CEIL), interior, .002, 'v')
    box('Roupeiro · lateral direita', (x1, x1 + .07), (FRONT + .004, BACK + .012), (0, CEIL),
        tinted(walnut, 'Madeira clara do roupeiro', (1.6, 1.5, 1.35)), .003, 'v')
    box('Roupeiro · teto', (x0, x1), (FRONT + .02, BACK), (TOP - .03, CEIL), interior, .002)
    box('Roupeiro · base', (x0, x1), (FRONT + .075, BACK), (0, .085), interior, .002)
    width = (x1 - x0) / 4
    for i in range(4):
        box('Roupeiro · fundo', (x0 + i * width + .0006, x0 + (i + 1) * width - .0006), (BACK - .02, BACK),
            (.085, TOP - .03), interior, .001, 'v', offset=(i * .47, .2 + i * .31))
    box('Roupeiro · divisória', (MID - .014, MID + .014), (FRONT + .085, BACK - .02), (.085, TOP - .03),
        interior, .002, 'v')
    left, right = (x0, MID - .014), (MID + .014, x1)
    shelf('Roupeiro · prateleira alta', left, 2.17, True, 3.6)
    shelf('Roupeiro · prateleira do meio', left, .94, True, 1.6)
    shelf('Roupeiro · prateleira baixa', left, .56, False)
    shelf('Roupeiro · prateleira alta direita', right, 2.17, True, 2.8)
    shelf('Roupeiro · prateleira 2', right, 1.72, True, 2.8)
    shelf('Roupeiro · prateleira 3', right, 1.24, False)
    shelf('Roupeiro · prateleira 4', right, .90, False)
    # Gaveteiro.
    for i, (a, b) in enumerate(((.09, .30), (.305, .575), (.58, .855))):
        box('Roupeiro · frente de gaveta', (right[0] + .004, right[1] - .004), (FRONT + .095, FRONT + .115),
            (a, b - .022), interior, .0025, offset=(i * .8, .4 + i * .23))
        box('Roupeiro · puxador da gaveta', (right[0] + .09, right[1] - .09), (FRONT + .10, FRONT + .13),
            (b - .021, b - .009), frame, .002)
    for a, b in ((x0, MID), (MID, x1)):
        area('Roupeiro · luz do teto', ((a + b) / 2, FRONT + .24, TOP - .045), (0, .2, -1), 2.2,
             (1, .62, .30), .25, .08)
        disc('Roupeiro · spot', ((a + b) / 2, FRONT + .24, TOP - .036), .024, .006, led_soft, .001)
    # Luz suave que revela as roupas penduradas.
    area('Roupeiro · luz das roupas', ((x0 + MID) / 2, FRONT + .10, 2.10), (0, .55, -1), 2.4,
         (1, .70, .42), .9, .05)
    # Perfil de luz sobre a prateleira baixa (a moldura acesa da referência).
    cx = (left[0] + left[1]) / 2
    for a, b in (((cx - .40, cx + .40), (FRONT + .34, FRONT + .352)), ((cx - .40, cx + .40), (FRONT + .46, FRONT + .472)),
                 ((cx - .40, cx - .388), (FRONT + .352, FRONT + .46)), ((cx + .388, cx + .40), (FRONT + .352, FRONT + .46))):
        box('Roupeiro · moldura de luz', a, b, (.561, .570), led, 0)
    area('Roupeiro · luz do nicho baixo', (cx, BACK - .15, .52), (0, .3, -1), 1.6, (1, .56, .24), .9, .05)


def sliding_doors():
    """Duas folhas de correr: perfis escuros finos e vidro fumê bronze."""
    x0, x1 = WARD_X
    for z in ((0, .022), (TOP - .012, TOP + .022)):
        box('Roupeiro · trilho', (x0 - .006, x1 + .006), (FRONT - .006, FRONT + .068), z, frame, .002)
    for x in (x0 - .012, x1 - .006):
        box('Roupeiro · batente de alumínio', (x, x + .018), (FRONT - .007, FRONT + .068), (0, TOP + .022),
            frame, .002, 'v')
    stile = .028
    for index, (a, b, y) in enumerate(((x0 + .006, MID + .020, FRONT + .030),
                                      (MID - .020, x1 - .006, FRONT - .001))):
        depth = (y, y + .028)
        for x in (a, b - stile):
            box('Porta de correr · montante', (x, x + stile), depth, (.024, TOP - .014), frame, .0025, 'v')
        for z in ((.024, .064), (TOP - .048, TOP - .014)):
            box('Porta de correr · travessa', (a + stile, b - stile), depth, z, frame, .0025)
        pane('Porta de correr · vidro fumê', [(a + stile - .003, y + .014, .06), (b - stile + .003, y + .014, .06),
             (b - stile + .003, y + .014, TOP - .045), (a + stile - .003, y + .014, TOP - .045)], door_glass)
        hx = a + .058 if index == 0 else b - .058
        box('Porta de correr · puxador', (hx - .019, hx + .019), (y - .016, y + .012), (.90, 1.34), frame, .007, 'v')
        box('Porta de correr · cava do puxador', (hx - .006, hx + .006), (y - .018, y - .015), (.94, 1.30), nickel, .001, 'v')


def garment(x, y, z_rod, mat, yaw, length, seed):
    """Camisa no cabide: corpo com ombros e pregas, mangas, gola e gancho."""
    rng = random.Random(seed)
    top = z_rod - .075
    phase = rng.uniform(0, TAU)
    before = set(bpy.context.collection.objects)

    def body(u, v):
        a = u * TAU
        shoulder = min(1, v / .13)
        half_w = .035 + .185 * math.sin(shoulder * pi / 2) ** .7 - .022 * sin(pi * min(1, v * 1.3)) + .014 * v
        half_t = .012 + .022 * min(1, v * 5) + .006 * sin(v * 5 + phase)
        folds = 1 + (.26 * sin(a * 7 + phase + v * 2.2) + .12 * sin(a * 13 - v * 5)) * min(1, v * 2.2)
        c, s = cos(a), sin(a)
        px = half_t * math.copysign(abs(s) ** .8, s) * folds
        py = half_w * math.copysign(abs(c) ** .6, c)
        drop = .018 * sin(a * 3 + phase) * v ** 4
        return (px, py, top - length * v + drop - .05 * (abs(py) / .22) ** 2 * (1 - shoulder) * .5)

    co.surface('Roupa · camisa', body, mat, 56, 34, (.9, length))
    sleeve_len = length * rng.uniform(.66, .76)
    for side in (-1, 1):
        def sleeve(u, v, side=side):
            a = u * TAU
            r = .052 - .020 * v + .006 * sin(v * 17 + phase + a * 2) * sin(pi * v)
            if v > .90:
                r = .040
            cy = side * (.150 + .075 * min(1, v * 4) + .010 * sin(v * 4 + phase))
            return (r * .55 * sin(a) + .012 * sin(v * 6 + phase), cy + r * .85 * cos(a),
                    top - .075 - sleeve_len * v)

        co.surface('Roupa · manga', sleeve, mat, 24, 26, (.3, sleeve_len))
    for side in (-1, 1):
        co.pipe('Roupa · gola', [(.016, 0, top + .004), (.034, side * .045, top - .018),
                (.036, side * .012, top - .075)], .008, mat)
    co.pipe('Cabide · ombro', [(0, -.195, top - .035), (0, -.09, top - .004), (0, 0, top + .014),
            (0, .09, top - .004), (0, .195, top - .035)], .0085, hanger_wood)
    hook = [(0, 0, top + .012), (0, 0, z_rod - .012)]
    hook += [(0, .02 * math.sin(k * pi / 8), z_rod - .012 + .018 * (1 - cos(k * pi / 8))) for k in range(1, 8)]
    co.pipe('Cabide · gancho', hook, .0028, nickel)
    bpy.context.view_layer.update()
    matrix = Matrix.Translation((x, y, 0)) @ Matrix.Rotation(yaw, 4, 'Z')
    for obj in set(bpy.context.collection.objects) - before:
        obj.matrix_world = matrix @ obj.matrix_world


def basket(x, y, z, width, depth, height):
    """Cesto de palha: trama alternada nas quatro faces e borda trançada."""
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

    co.surface('Cesto de palha', wall_at, wicker, 312, rows * 6, (2 * (width + depth), height))
    box('Cesto · fundo', (x - width / 2 + .02, x + width / 2 - .02), (y - depth / 2 + .02, y + depth / 2 - .02),
        (z, z + .014), wicker, .004)
    co.pipe('Cesto · borda', [(x + ring(i / 120)[0] * 1.012, y + ring(i / 120)[1] * 1.012,
            z + height - .008 + .003 * sin(i * 2.1)) for i in range(120)], .011, wicker, True)


def folded(x, y, z, width, depth, count, mat, seed):
    rng = random.Random(seed)
    for _ in range(count):
        h = rng.uniform(.042, .056)
        co.cushion('Peça dobrada', (x + rng.uniform(-.012, .012), y + rng.uniform(-.01, .01), z + h / 2),
                   (width * rng.uniform(.94, 1.03), depth, h), (.020, .022, .020), mat, wrinkles=.0025)
        z += h - .004


def wardrobe_contents():
    x0, x1 = WARD_X
    y = FRONT + .36
    rod_z = 2.035
    co.pipe('Roupeiro · cabideiro', [(x0, y, rod_z), (MID - .014, y, rod_z)], .010, nickel)
    order = (0, 1, 2, 3, 2, 0, 4, 1, 3)
    lengths = (.84, .86, .82, .88, .80, .85, .83, .87, .80)
    for i, (color, length) in enumerate(zip(order, lengths)):
        garment(x0 + .17 + i * .106, y, rod_z, shirts[color], math.radians(-36 + 7 * sin(i * 2.3)), length, 20 + i)
    left = (x0 + MID) / 2
    right = (MID + x1) / 2
    basket(left + .24, y, 2.171, .42, .36, .30)
    box('Caixa de couro', (left - .46, left - .06), (y - .16, y + .16), (2.171, 2.43),
        co.material('Caixa de couro castanho', (.14, .085, .048), .55), .012)
    basket(left + .22, y - .04, .086, .46, .36, .36)
    basket(right - .24, y, 2.171, .42, .36, .27)
    basket(right + .26, y, 2.171, .40, .36, .26)
    folded(right - .25, y, 1.721, .44, .34, 3, towel_dark, 1)
    folded(right + .27, y, 1.721, .38, .34, 2, towel_dark, 2)
    folded(right + .26, y, 1.241, .42, .34, 5, towel_light, 3)
    box('Caixa organizadora', (right - .47, right - .05), (y - .15, y + .15), (1.241, 1.40), ink, .014)
    box('Caixa organizadora · fecho', (right - .29, right - .23), (y - .158, y - .15), (1.31, 1.345), nickel, .004)
    folded(right - .26, y, .901, .43, .34, 2, towel_light, 4)
    folded(right + .27, y, .901, .38, .34, 3, towel_dark, 5)


# ---------------------------------------------------------------- cama
BED_X = (1.30, 3.30)
BED_Y = (2.06, 3.98)
BED_TOP = .575


def bed():
    x0, x1 = BED_X
    y0, y1 = BED_Y
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    co.cushion('Cama · base estofada', (cx, cy, .215), (x1 - x0 + .05, y1 - y0 + .07, .35),
               (.10, .10, .085), bed_linen, wrinkles=.0015)
    box('Cama · sapata', (x0 + .10, x1 - .06), (y0 + .08, y1 - .08), (0, .06), frame, .004)
    co.cushion('Cama · colchão', (cx, cy, .455), (x1 - x0 - .06, y1 - y0 - .07, .23),
               (.075, .075, .07), pillow_white, wrinkles=.001)
    drape('Cama · colcha', (x0 - .10, x1 - .04, y0 - .10, y1 + .10), BED_TOP, sheet,
          .17, .012, 190, 180, .0045, ribs=.0022, seed=1)
    drape('Cama · virada da colcha', (x1 - .98, x1 - .62, y0 - .17, y1 + .17), BED_TOP + .018, pillow_white,
          .24, .010, 60, 190, .004, seed=2, puff=.016)
    thrown = (x0 - .17, x0 + .58, y0 - .22, y1 + .22)
    obj = drape('Cama · manta trançada', thrown, BED_TOP + .030, throw_wool,
                .23, .014, 170, 300, .006, ribs=.011, seed=3, puff=.030)
    # Listras tecidas ao longo da manta.
    stripe = co.material('Fio claro da manta', (.50, .39, .27), .95)
    for u in (.10, .14, .80, .86):
        points = [obj.data.vertices[j * 171 + int(u * 170)].co + Vector((0, 0, .019)) for j in range(70, 231, 2)]
        co.pipe('Cama · listra da manta', points, .0045, stripe)
    # Franjas nas duas pontas caídas.
    bpy.context.view_layer.update()
    data = obj.data
    cols, rows = 170, 300
    rng = random.Random(8)
    for row, side in ((0, -1), (rows, 1)):
        for i in range(0, cols + 1, 3):
            p = data.vertices[row * (cols + 1) + i].co
            length = rng.uniform(.085, .12)
            sway = rng.uniform(-.012, .012)
            co.pipe('Cama · franja', [p, p + Vector((sway * .5, side * .012, -length * .55)),
                    p + Vector((sway, side * .010, -length))], .0036, throw_wool)
    co.cushion('Cama · cabeceira estofada', (x1 + .005, cy, .765), (.115, y1 - y0 + .13, .90),
               (.050, .10, .11), bed_linen, wrinkles=.002)
    for i, y in enumerate((y0 + .53, y1 - .49)):
        co.cushion('Cama · travesseiro alto', (x1 - .17, y, .865), (.17, .88, .46), (.075, .09, .085),
                   pillow_white, (0, math.radians(17), (-1) ** i * .025), .020, MAT['cream_thread'], 0, (0,))
        co.cushion('Cama · almofada caramelo', (x1 - .34, y - .02, .825), (.17, .70, .43), (.075, .085, .08),
                   pillow_taupe, (0, math.radians(23), (-1) ** i * -.06), .024, MAT['thread'], 0, (0,))
    co.cushion('Cama · almofada de tricô', (x1 - .56, cy - .08, .735), (.15, .74, .29), (.068, .09, .09),
               pillow_knit, (0, math.radians(28), .07), .008, MAT['cream_thread'], 0, (.1,))


def nightstand():
    x0, x1 = EAST - .50, EAST - .045
    y0, y1 = 4.26, 4.86
    top = .60
    box('Criado-mudo · tampo', (x0 - .012, x1), (y0 - .012, y1 + .012), (top - .028, top), walnut, .004)
    box('Criado-mudo · corpo', (x0, x1), (y0, y1), (.30, top - .029), walnut, .006)
    box('Criado-mudo · gaveta', (x0 - .016, x0), (y0 + .012, y1 - .012), (.315, top - .045), walnut, .003)
    box('Criado-mudo · puxador', (x0 - .030, x0 - .016), (4.46, 4.66), (.51, .522), frame, .003)
    for x in (x0 + .04, x1 - .04):
        for y in (y0 + .04, y1 - .04):
            box('Criado-mudo · pé', (x - .012, x + .012), (y - .012, y + .012), (0, .301), frame, .003)
    x, y, z = x0 + .20, 4.38, top
    disc('Abajur · base', (x, y, z), .082, .016, nickel, .005)
    disc('Abajur · haste', (x, y, z + .014), .0095, .37, nickel)
    dome = [(.168, .345), (.166, .375), (.148, .418), (.110, .452), (.062, .474), (.020, .482), (0, .483)]
    co.soften(co.lathe('Abajur · cúpula de metal', dome, nickel, (x, y, z)))
    disc('Abajur · difusor', (x, y, z + .350), .135, .005, led_soft, .001)
    point_light('Abajur · luz', (x, y, z + .30), 9, (1, .55, .22), .08)
    # Jarro de vidro com ramos de oliveira.
    vx, vy = x0 + .16, 4.72
    profile = [(0, 0), (.055, 0), (.060, .01), (.060, .15), (.044, .18), (.024, .195), (.024, .23), (.029, .235)]
    co.lathe('Jarro de vidro', profile, clear_glass, (vx, vy, z))
    greens = [co.leaf_material('Oliveira · verde', [(.3, (.030, .062, .018)), (.7, (.085, .135, .045))]),
              co.leaf_material('Oliveira · verde claro', [(.3, (.070, .105, .040)), (.7, (.150, .190, .085))])]
    rng = random.Random(3)
    for k in range(7):
        a = k * 2.4
        reach = rng.uniform(.06, .17)
        height = rng.uniform(.30, .47)
        path = co.smooth_path([(vx, vy, z + .02), (vx + cos(a) * .012, vy + sin(a) * .012, z + .23),
                               (vx + cos(a) * reach, vy + sin(a) * reach, z + height)])
        co.pipe('Oliveira · ramo', path, .0022, MAT['stem'])
        for j in range(len(path) // 2, len(path), 1):
            for side in (-1, 1):
                direction = Vector((cos(a + side * 1.3), sin(a + side * 1.3), rng.uniform(.1, .8)))
                co.leaf('Oliveira · folha', path[j], direction, Vector((rng.uniform(-.4, .4), -.5, .8)),
                        rng.uniform(.045, .065), .018, greens[(j + k) % 2])
    box('Relógio de mesa', (x0 + .06, x0 + .13), (4.51, 4.60), (z, z + .028), ink, .006)


def rug_piece():
    x0, x1, y0, y1 = .40, 2.75, 1.30, 4.50
    box('Tapete · base', (x0, x1), (y0, y1), (.001, .009), rug, .003, offset=(0, 0))
    count = int((x1 - x0) / .018)
    rng = random.Random(4)
    for i in range(count):
        x = x0 + .012 + i * .018
        points = [(x + .0022 * sin(k * 1.9 + i) + rng.uniform(-.0012, .0012), y0 + .01 + (y1 - y0 - .02) * k / 140,
                   .0095 + .0012 * sin(k * 3.1 + i * 2)) for k in range(141)]
        co.pipe('Tapete · trama', points, .0052, rug_cord if i % 3 else rug)


# ---------------------------------------------------------------- paredes atrás da câmera
def dresser():
    """Cômoda suspensa de nogueira na parede sul."""
    x0, x1 = .35, 2.35
    box('Cômoda · corpo', (x0, x1), (SOUTH, SOUTH + .43), (.26, .78), walnut, .004)
    width = (x1 - x0) / 3
    for i in range(3):
        a = x0 + i * width
        box('Cômoda · porta', (a + .002, a + width - .002), (SOUTH + .43, SOUTH + .452), (.263, .777),
            walnut, .0025, 'v', offset=(i * .6, .3))
    box('Cômoda · tampo de travertino', (x0 - .01, x1 + .01), (SOUTH, SOUTH + .465), (.78, .81), MAT['stone'], .004)
    box('Cômoda · fita LED', (x0 + .05, x1 - .05), (SOUTH + .03, SOUTH + .045), (.251, .259), led, 0)
    area('Cômoda · luz', ((x0 + x1) / 2, SOUTH + .12, .24), (0, 0, -1), 2.0, (1, .58, .27), 1.7, .05)


def hall_details():
    """Aparador estreito no hall, visto pela porta."""
    x = (WEST - 1.45, WEST - 1.17)
    box('Hall · aparador', x, (.35, 1.35), (.72, .76), walnut, .004)
    for y in (.39, 1.31):
        box('Hall · pé do aparador', (x[1] - .04, x[1] - .015), (y - .012, y + .012), (0, .72), frame, .003)
        box('Hall · pé do aparador', (x[0] + .015, x[0] + .04), (y - .012, y + .012), (0, .72), frame, .003)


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


def furnish():
    decor = collection('Decoração')
    framed_print(decor, 'Quadro da cômoda', (1.35, SOUTH + .028, 1.52), pi)
    place(decor, 'decoracao/vaso-de-gres-pintado', 'Cômoda · vaso', (.68, SOUTH + .23, .81), 0, 1.35)
    place(decor, 'decoracao/arranjo-de-ramos', 'Cômoda · ramos', (1.98, SOUTH + .23, .81), .8, .85)
    place(decor, 'decoracao/livros-em-azul-e-areia', 'Cômoda · livros', (1.38, SOUTH + .23, .81), .15, .9)
    place(decor, 'decoracao/ficus-de-piso', 'Ficus do quarto', (2.95, SOUTH + .42, 0), 2.1, .95)
    framed_print(decor, 'Quadro da parede oeste', (WEST + .028, 2.28, 1.50), pi / 2)
    place(decor, 'moveis/mesa-de-apoio-retangular', 'Aparador oeste', (WEST + .27, 2.28, 0), pi / 2, .85)
    place(decor, 'decoracao/vaso-redondo-canelado', 'Aparador oeste · vaso', (WEST + .27, 2.44, .392), 0, 1.2)
    place(decor, 'decoracao/livros-em-tons-terrosos', 'Aparador oeste · livros', (WEST + .27, 2.12, .392), 1.45)
    place(decor, 'decoracao/vaso-de-gres-pintado', 'Hall · vaso', (WEST - 1.31, .62, .76), 0, 1.1)
    bpy.data.batch_remove([o for group in loaded.values() for o in group])


# ---------------------------------------------------------------- montagem
shell = collection('Arquitetura')
for builder in (architecture, entrance_door, window, wainscot, curtains, hall_details):
    build_into(shell, builder)
build_into(collection('Vista da janela'), city_view)

product = collection('Produto Elegance · Roupeiro com portas de correr')
build_into(product, wardrobe_body)
build_into(product, sliding_doors)
build_into(collection('Objetos do roupeiro'), wardrobe_contents)

room = collection('05 · Quarto 1')
build_into(room, bed)
build_into(room, nightstand)
build_into(collection('Tapete'), rug_piece)
build_into(collection('Cômoda'), dresser)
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


def spot(name, at, direction, power, color, degrees):
    data = bpy.data.lights.new(name, 'SPOT')
    data.energy, data.color = power, color
    data.spot_size, data.spot_blend, data.shadow_soft_size = math.radians(degrees), .85, .045
    obj = link(bpy.data.objects.new(name, data))
    obj.location = at
    obj.rotation_euler = Vector(direction).to_track_quat('-Z', 'Y').to_euler()
    return obj


def lighting():
    area('Janela · luz do fim da tarde', (EAST - .30, 3.0, 1.95), (-1, .05, -.35), 34, (1, .88, .72), 2.0, .9)
    area('Cortina · contraluz', (EAST - .04, 4.75, 1.95), (-1, 0, 0), 9, (1, .90, .76), 1.3, 1.1)
    area('Preenchimento geral', (1.0, 2.7, 2.69), (0, .15, -1), 36, (1, .81, .62), 1.8, 1.8)
    # Abertura reduzida: sem isso o preenchimento deixa uma mancha no teto.
    for fill in (area('Preenchimento da entrada', (.7, .45, 2.35), (.15, .8, -.6), 17, (1, .79, .59), 1.1, .7),
                 area('Preenchimento dos fundos', (1.3, 1.5, 2.35), (0, -1, -.75), 9, (1, .78, .57), 1.3, .6)):
        fill.data.spread = math.radians(110)
    area('Hall · luz', (WEST - .75, .7, 2.65), (0, 0, -1), 11, (1, .76, .52), .6, .6)
    for (x, y), power in zip(SPOTS, (30, 34, 34, 36, 20, 20)):
        spot('Spot de teto', (x, y, CEIL - .035), (0, 0, -1), power, (1, .74, .49), 88)
    # Facho que desenha a parede e a quina da entrada.
    spot('Facho da quina', (-.30, 3.35, CEIL - .05), (-.22, .25, -1), 26, (1, .70, .42), 70)
    sun = bpy.data.lights.new('Sol baixo', 'SUN')
    sun.energy, sun.angle, sun.color = 1.3, math.radians(3), (1, .74, .46)
    obj = link(bpy.data.objects.new(sun.name, sun))
    obj.rotation_euler = Vector((-1, -.2, -.6)).to_track_quat('-Z', 'Y').to_euler()


for light in build_into(lights, lighting):
    # Luzes de apoio não aparecem como retângulos brancos no vidro.
    light.visible_glossy = False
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
    return obj


# Enquadramento calculado a partir da foto de referência (dist/assets/visita/quarto.webp).
photo = new_camera('Foto', (0, 0, 1.06))
photo.rotation_euler = (pi / 2, 0, math.radians(-15.3))
photo.data.lens, photo.data.sensor_width, photo.data.shift_y = 30, 36, .0165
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
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / 'blender' / 'quarto1-360.blend'), compress=True)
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

draft_dir = Path(tempfile.gettempdir()) / 'elegance-quarto1-360'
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
            ('roupeiro', (.65, 3.0, 1.45), (.87, 5.2, 1.35), 24),
            ('cama', (.1, 1.6, 1.7), (2.8, 3.8, .6), 24),
            ('fundos', (.8, 3.4, 1.6), (1.4, -.4, 1.0), 17),
            ('entrada', (1.1, 2.7, 1.5), (-1.2, 1.0, 1.1), 18),
            ('janela', (.2, 3.0, 1.5), (3.4, 4.8, 1.4), 22)]:
        camera = new_camera(name, at)
        camera.data.lens = lens
        camera.rotation_euler = (Vector(target) - Vector(at)).to_track_quat('-Z', 'Y').to_euler()
        render(camera, (900, 600), name + '.webp', 20)
    sys.exit(0)

if args.only in (None, 'foto'):
    render(photo, (960, 540) if args.draft else (1920, 1080), 'quarto1-foto.webp', 24 if args.draft else 64)
if args.only in (None, 'pano'):
    render(panorama, (1536, 768) if args.draft else (8192, 4096), 'quarto1.webp',
           12 if args.draft else 20, 6_000_000)
    if not args.draft:
        mobile = bpy.data.images.load(str(out / 'quarto1.webp'))
        mobile.scale(4096, 2048)
        mobile.filepath_raw = str(out / 'quarto1-4096.webp')
        mobile.file_format = 'WEBP'
        mobile.save()
