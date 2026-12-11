"""Monta e renderiza a Varanda 360° Elegance (Blender 5.2).

blender -b -Y --factory-startup --python-exit-code 1 --python tools/varanda-360.py -- --draft
Sem --draft gera os arquivos de entrega em dist/teste-360/.
--only montar | foto | pano | detalhes

Usa as peças de blender/biblioteca/ e o céu (HDRI) incorporado em blender/sala-360.blend.
Grava blender/varanda-360.blend. A esquadria de correr entre a varanda e a sala fica
na coleção "Produto Elegance · Esquadria de correr" para ser trocada pelo produto real.

Medidas em metros. Leste (+X) é a sala, oeste (-X) é a vista da cidade.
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
scene.name = 'Varanda 360°'

co.load_materials()
MAT = co.MAT
M = bpy.data.materials
wood = M['Nogueira acetinada']
black = M['Alumínio preto microtexturizado']
boucle = M['Bouclé creme']
plaster = M.get('Reboco cal quente') or M.get('Reboco fino')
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
    gloss.inputs['Color'].default_value = (.90, .92, .92, 1)
    gloss.inputs['Roughness'].default_value = rough
    weight = nodes.new('ShaderNodeLayerWeight')
    weight.inputs['Blend'].default_value = .5
    curve = nodes.new('ShaderNodeMapRange')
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


def packed_image(name, rgb, alpha=None):
    h, w = rgb.shape[:2]
    image = bpy.data.images.new(name, w, h, alpha=True)
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(rgb, 0, 1)
    if alpha is not None:
        rgba[:, :, 3] = np.clip(alpha, 0, 1)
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
    """Nogueira com o desenho dos veios das portas da foto da cozinha (veio ao longo de U)."""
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
    mat.name = 'Nogueira da varanda'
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
if plaster is None:
    plaster = co.grain(co.material('Reboco fino', (.66, .58, .47), .82), 420, .0006)
rug = co.grain(co.material('Tapete de juta natural', (.50, .38, .24), .92), 190, .006,
               [(.38, (.27, .19, .11)), (.62, (.52, .40, .26))])
floor = tinted(floor_base, 'Porcelanato areia', (.96, .87, .75))
deck_floor = tinted(floor_base, 'Porcelanato da varanda', (.80, .71, .60))
grout = co.material('Rejunte', (.20, .16, .12), .85)
ceiling = co.material('Teto marfim', (.74, .69, .61), .8)
frame = co.grain(co.material('Alumínio bronze escuro anodizado', (.050, .036, .025), .31, .88), 1500, .00003)
frame_light = co.grain(co.material('Alumínio bronze do trilho', (.16, .115, .075), .27, .92), 1100, .00003)
gasket = co.material('Borracha de vedação', (.006, .006, .006), .65)
steel = co.grain(co.material('Aço inox escovado', (.50, .48, .45), .30, 1.0), 1100, .00004)
window_glass = glass('Vidro da esquadria', (.95, .975, .965), .045)
rail_glass = glass('Vidro do guarda-corpo', (.93, .975, .955), .035)
led = emissive('LED 2700 K', (1, .55, .22), 9)
led_soft = emissive('LED 2700 K difuso', (1, .60, .28), 4)
cushion_fabric = tinted(boucle, 'Linho areia das almofadas', (.93, .84, .72))
stoneware = MAT['speckle']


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


def area(name, at, direction, power, color, width, height, glossy=False):
    data = bpy.data.lights.new(name, 'AREA')
    data.energy, data.color = power, color
    data.shape, data.size, data.size_y = 'RECTANGLE', width, height
    obj = link(bpy.data.objects.new(name, data))
    obj.location = at
    obj.rotation_euler = Vector(direction).to_track_quat('-Z', 'Y').to_euler()
    obj.visible_camera = False
    obj.visible_glossy = glossy
    obj.visible_transmission = False
    return obj


def disc(name, at, radius, height, mat, edge=.002):
    r, h, e = radius, height, min(edge, radius * .4, height * .4)
    return co.lathe(name, [(0, 0), (r - e, 0), (r, e), (r, h - e), (r - e, h), (0, h)], mat, at)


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
    scaling = Matrix.Diagonal((*scale, 1)) if isinstance(scale, tuple) else Matrix.Scale(scale, 4)
    transform = Matrix.Translation(at) @ Matrix.Rotation(yaw, 4, 'Z') @ scaling
    copies = []
    for original in source(path):
        obj = original.copy()
        sub.objects.link(obj)
        obj.matrix_world = transform @ original.matrix_basis
        copies.append(obj)
    return copies


def override(objects, mat, match=''):
    for obj in objects:
        for slot in obj.material_slots:
            if slot.material and slot.material.name.startswith(match):
                slot.link = 'OBJECT'
                slot.material = mat


def framed_print(group, label, at, yaw, path='decoracao/quadro-abstrato-vertical'):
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


# ---------------------------------------------------------------- medidas
CEIL = 2.78
EDGE = -1.22            # borda oeste da varanda (guarda-corpo em -1.17)
DOOR_X = 1.20           # eixo da esquadria
NORTH, SOUTH = 2.45, -2.45
BACK = 7.30             # parede leste da sala
ROOM_N, ROOM_S = 2.95, -2.95
GROUND = -25.0


# ---------------------------------------------------------------- varanda
def tiles(x0, x1, y0, y1, size_x, size_y, mat):
    nx, ny = math.ceil((x1 - x0) / size_x - 1e-6), math.ceil((y1 - y0) / size_y - 1e-6)
    for i in range(nx):
        for j in range(ny):
            a, b = x0 + i * size_x, y0 + j * size_y
            box('Porcelanato', (a + .0015, min(a + size_x, x1) - .0015),
                (b + .0015, min(b + size_y, y1) - .0015), (-.02, 0), mat, .0008)


def balcony_shell():
    box('Rejunte da varanda', (EDGE, DOOR_X - .05), (SOUTH, NORTH), (-.03, -.006), grout, 0)
    tiles(EDGE, DOOR_X - .056, SOUTH, NORTH, .59, 1.22, deck_floor)
    # Testeira da laje, vista por fora.
    box('Pingadeira oeste', (EDGE - .035, EDGE), (SOUTH - .035, NORTH), (-.215, .004), frame, .003)
    box('Pingadeira sul', (EDGE, DOOR_X), (SOUTH - .035, SOUTH), (-.215, .004), frame, .003)
    # Forro: laje do andar de cima, com sanca de luz junto à esquadria.
    box('Teto da varanda', (EDGE, .93), (SOUTH, NORTH), (CEIL, CEIL + .22), ceiling, .004)
    box('Teto da varanda · fundo da sanca', (.93, 1.14), (SOUTH, NORTH), (CEIL + .07, CEIL + .22), ceiling, 0)
    box('Sanca · aba', (.93, .955), (SOUTH + .02, NORTH - .02), (CEIL - .001, CEIL + .012), frame, .001)
    box('Sanca · fita LED', (.985, 1.01), (SOUTH + .1, NORTH - .1), (CEIL + .058, CEIL + .069), led, 0)
    area('Sanca · luz', (1.06, 0, CEIL + .045), (.25, 0, -1), 8, (1, .58, .28), .09, 4.6)
    box('Testeira do teto', (EDGE - .05, EDGE), (SOUTH - .05, NORTH), (CEIL - .02, CEIL + .22), plaster, .004)
    for x, y in ((-.15, -1.5), (-.15, .15), (-.15, 1.72)):
        disc('Aro do spot', (x, y, CEIL - .008), .055, .008, frame)
        disc('Spot aceso', (x, y, CEIL - .011), .032, .004, led_soft, .001)
    # Parede da esquadria (verga e ombreiras).
    box('Verga da esquadria', (1.14, 1.31), (-2.33, 2.33), (2.618, CEIL + .22), plaster, .003)
    box('Ombreira sul', (1.14, 1.31), (SOUTH, -2.327), (0, CEIL + .22), plaster, .004)
    box('Ombreira norte', (1.14, 1.31), (2.327, NORTH), (0, CEIL + .22), plaster, .004)
    # Fachada do prédio ao sul e abaixo da varanda.
    box('Fachada vizinha', (1.16, 1.36), (-3.3, SOUTH), (GROUND, 6), plaster, .004)
    box('Corpo do prédio', (-.9, 7.5), (-3.2, 3.2), (GROUND, -.24), plaster, 0)
    # Parede norte: reboco, ripado de nogueira e rasgo de luz.
    box('Parede norte', (EDGE + .02, 1.14), (NORTH, NORTH + .2), (0, CEIL + .22), plaster, .004)
    box('Ripado · fundo', (-.76, .98), (NORTH - .012, NORTH), (0, CEIL), gasket, 0)
    for i in range(27):
        x = -.745 + i * .0645
        box('Ripa de nogueira', (x, x + .046), (NORTH - .046, NORTH - .01), (.004, CEIL - .002), walnut,
            .004, 'v')


def guard_rail():
    """Guarda-corpo da biblioteca (corrimão e montantes), com vidro laminado."""
    group = bpy.context.collection
    created = place(group, 'arquitetura/guarda-corpo', 'Guarda-corpo', (EDGE + .06, 0, 0), 0, (1, 1.03, 1))
    override(created, frame)
    side = place(group, 'arquitetura/guarda-corpo', 'Guarda-corpo sul', (-.02, SOUTH + .045, 0), pi / 2,
                 (1, .485, 1))
    override(side, frame)
    for name, points in (
            ('oeste', [(EDGE + .06, SOUTH + .06, .075), (EDGE + .06, NORTH - .02, .075),
                       (EDGE + .06, NORTH - .02, .99), (EDGE + .06, SOUTH + .06, .99)]),
            ('sul', [(EDGE + .06, SOUTH + .045, .075), (1.14, SOUTH + .045, .075),
                     (1.14, SOUTH + .045, .99), (EDGE + .06, SOUTH + .045, .99)])):
        pane = co.mesh('Guarda-corpo · vidro ' + name, points, [(0, 1, 2, 3)], rail_glass, flat=True)
        pane.visible_shadow = False
    box('Guarda-corpo · perfil inferior', (EDGE + .04, EDGE + .08), (SOUTH + .03, NORTH), (.045, .085), frame)
    box('Guarda-corpo · perfil inferior sul', (EDGE + .06, 1.14), (SOUTH + .025, SOUTH + .065), (.045, .085),
        frame)


# ---------------------------------------------------------------- produto: esquadria de correr
TRACK_OUT, TRACK_IN = DOOR_X - .026, DOOR_X + .026
Z0, Z1 = .050, 2.568


def leaf_panel(label, y0, y1, x, handle=None):
    """Folha de correr: montantes, travessas, baguetes, gaxetas, vidro e puxador."""
    stile, bottom, top = .058, .092, .060
    d = (x - .019, x + .019)
    box(label + ' · montante', d, (y0, y0 + stile), (Z0, Z1), frame, .0035, 'v')
    box(label + ' · montante', d, (y1 - stile, y1), (Z0, Z1), frame, .0035, 'v')
    box(label + ' · travessa inferior', d, (y0 + stile, y1 - stile), (Z0, Z0 + bottom), frame, .0035)
    box(label + ' · travessa superior', d, (y0 + stile, y1 - stile), (Z1 - top, Z1), frame, .0035)
    a, b, c, e = y0 + stile, y1 - stile, Z0 + bottom, Z1 - top
    for face in (-1, 1):
        # Baguete e friso: relevo que desenha o perfil de alumínio.
        bx = tuple(sorted((x + face * .010, x + face * .0165)))
        for ya, yb in ((a, a + .014), (b - .014, b)):
            box(label + ' · baguete', bx, (ya, yb), (c, e), frame, .0018, 'v')
        for za, zb in ((c, c + .014), (e - .014, e)):
            box(label + ' · baguete', bx, (a + .014, b - .014), (za, zb), frame, .0018)
        gx = tuple(sorted((x + face * .0042, x + face * .010)))
        for ya, yb in ((a, a + .017), (b - .017, b)):
            box(label + ' · gaxeta', gx, (ya, yb), (c, e), gasket, 0)
        for za, zb in ((c, c + .017), (e - .017, e)):
            box(label + ' · gaxeta', gx, (a + .017, b - .017), (za, zb), gasket, 0)
        # Fio de brilho ao longo dos montantes.
        sx = x + face * .0192
        for yy in (y0 + .012, y1 - .012):
            box(label + ' · friso', (sx - .001, sx + .001), (yy - .002, yy + .002), (Z0 + .01, Z1 - .01),
                frame_light, 0)
        box(label + ' · friso inferior', (sx - .001, sx + .001), (y0 + .06, y1 - .06),
            (Z0 + .034, Z0 + .039), frame_light, 0)
    pane = co.mesh(label + ' · vidro laminado', [(x, a, c), (x, b, c), (x, b, e), (x, a, e)], [(0, 1, 2, 3)],
                   window_glass, flat=True)
    pane.visible_shadow = False
    if handle:
        hy = y0 + stile / 2 if handle == 'start' else y1 - stile / 2
        for face in (-1, 1):
            hx = x + face * .052
            box(label + ' · puxador', (hx - .008, hx + .008), (hy - .011, hy + .011), (.86, 1.36),
                steel, .006)
            for z in (.91, 1.31):
                co.pipe(label + ' · fixação do puxador', [(x + face * .018, hy, z), (hx, hy, z)], .007, steel)
            px = x + face * .0205
            box(label + ' · espelho da fechadura', (px - .0025, px + .0025), (hy - .014, hy + .014),
                (.745, .825), steel, .002)
            disc(label + ' · cilindro', (px + face * .002, hy, .778), .006, .008, gasket)


def sliding_door():
    # Marco: peça "Esquadria da varanda" da biblioteca, sem os montantes fixos intermediários.
    group = bpy.context.collection
    created = place(group, 'arquitetura/esquadria-da-varanda', 'Marco da esquadria', (DOOR_X, 0, 0))
    bpy.context.view_layer.update()
    for obj in created:
        ys = [(obj.matrix_world @ Vector(p)).y for p in obj.bound_box]
        if max(ys) - min(ys) < .2 and abs(sum(ys) / 8) < 1.8:
            bpy.data.objects.remove(obj)
        else:
            override([obj], frame)
    # Soleira com dois trilhos aparentes e guias superiores.
    box('Esquadria · soleira', (DOOR_X - .068, DOOR_X + .068), (-2.325, 2.325), (-.004, .016), frame_light,
        .003)
    for x in (TRACK_OUT, TRACK_IN):
        box('Esquadria · trilho de rolamento', (x - .004, x + .004), (-2.29, 2.29), (.044, .063), steel, .0025)
        for dx in (-.023, .023):
            box('Esquadria · guia superior', (x + dx - .003, x + dx + .003), (-2.29, 2.29), (2.535, 2.575),
                frame, .001)
    for x in (DOOR_X - .060, DOOR_X, DOOR_X + .060):
        box('Esquadria · friso da soleira', (x - .003, x + .003), (-2.32, 2.32), (.014, .022), steel, .0015)
    # Quatro folhas; a segunda está recolhida atrás da primeira, deixando a passagem aberta.
    leaf_panel('Folha 1', -2.292, -1.118, TRACK_OUT)
    leaf_panel('Folha 2', -2.215, -1.041, TRACK_IN, 'end')
    leaf_panel('Folha 3', -.030, 1.162, TRACK_IN, 'start')
    leaf_panel('Folha 4', 1.118, 2.292, TRACK_OUT, 'start')


# ---------------------------------------------------------------- mobiliário da varanda
def bistro_table(x, y):
    co.soften(co.lathe('Mesa bistrô · tampo de nogueira', [(0, .700), (.30, .700), (.325, .708), (.332, .722),
                       (.326, .736), (.31, .740), (0, .740)], walnut, (x, y, 0), planar=True))
    co.lathe('Mesa bistrô · coluna', [(0, .02), (.032, .02), (.028, .09), (.024, .66), (.075, .70), (0, .70)],
             frame, (x, y, 0))
    disc('Mesa bistrô · base', (x, y, .004), .21, .022, frame, .008)


def cup(x, y, z):
    disc('Pires', (x, y, z), .062, .008, MAT['clay'], .003)
    co.lathe('Xícara', [(0, .008), (.027, .008), (.037, .022), (.041, .070), (.037, .071), (.033, .026),
             (0, .018)], MAT['clay'], (x, y, z))
    disc('Café', (x, y, z + .050), .035, .003, co.material('Café', (.045, .018, .006), .15), .001)
    co.pipe('Xícara · asa', co.smooth_path([(x + .037, y, z + .060), (x + .062, y, z + .054),
            (x + .056, y, z + .030), (x + .034, y, z + .026)]), .0045, MAT['clay'])


def bench():
    """Banco de nogueira sob o ripado, com assento estofado."""
    x0, x1, y0, y1 = -.70, .92, 1.93, 2.40
    box('Banco · caixa', (x0, x1), (y0 + .02, y1), (.09, .36), walnut, .006)
    box('Banco · rodapé recuado', (x0 + .05, x1 - .05), (y0 + .08, y1 - .02), (0, .09), gasket, .002)
    for i in range(2):
        a = x0 + i * (x1 - x0) / 2
        box('Banco · frente', (a + .003, a + (x1 - x0) / 2 - .003), (y0, y0 + .02), (.095, .355), walnut, .003)
    for i in range(2):
        a = x0 + i * (x1 - x0) / 2
        seat = box('Banco · assento estofado', (a + .006, a + (x1 - x0) / 2 - .006), (y0 + .005, y1 - .005),
                   (.362, .465), cushion_fabric, .038)
        seat.modifiers['Raios de fabricação'].segments = 6


def planter(x, y, radius, height):
    r, h = radius, height
    co.soften(co.lathe('Vaso de piso', [(0, 0), (r * .72, 0), (r * .82, .02), (r, h * .86), (r * 1.01, h),
                       (r * .9, h), (r * .86, h * .9), (0, h * .9)], stoneware, (x, y, 0)))
    disc('Terra do vaso', (x, y, h * .88), r * .87, .02, MAT['soil'])


def grass(x, y, z, count, length, seed):
    """Capim ornamental em touceira."""
    rng = random.Random(seed)
    greens = [co.leaf_material('Capim · oliva', [(.3, (.10, .15, .030)), (.7, (.24, .30, .08))]),
              co.leaf_material('Capim · palha', [(.3, (.22, .22, .07)), (.7, (.45, .38, .15))])]
    for _ in range(count):
        a = rng.uniform(0, TAU)
        reach = rng.uniform(.04, .24)
        high = length * rng.uniform(.65, 1.15)
        base = Vector((x + cos(a) * rng.uniform(0, .07), y + sin(a) * rng.uniform(0, .07), z))
        out = Vector((cos(a), sin(a), 0))
        side = Vector((-sin(a), cos(a), 0))
        points, faces = [], []
        for k in range(9):
            t = k / 8
            p = base + out * reach * t * t + Vector((0, 0, high * (t - .22 * t ** 3 * reach / .24)))
            width = .0055 * (1 - t ** 2) + .0003
            points += [p - side * width, p + side * width]
            if k:
                n = k * 2
                faces.append((n - 2, n - 1, n + 1, n))
        co.mesh('Folha de capim', points, faces, rng.choice(greens))


def floor_lantern(x, y):
    disc('Lanterna · base', (x, y, 0), .105, .025, frame, .006)
    glow = emissive('Vidro opalino aceso', (1, .56, .24), 2.2)
    co.soften(co.lathe('Lanterna · cúpula', [(0, .025), (.072, .025), (.082, .06), (.080, .27), (.06, .30),
                       (0, .305)], glow, (x, y, 0)))
    disc('Lanterna · tampa', (x, y, .30), .095, .022, frame, .006)


def balcony_furniture():
    group = bpy.context.collection
    table = (-.36, 1.28)
    box('Tapete da varanda', (-.98, .60), (.50, 1.90), (.001, .013), rug, .005, offset=(.2, .4))
    bistro_table(*table)
    top = .74
    place(group, 'decoracao/vaso-redondo-canelado', 'Varanda · vaso', (-.45, 1.36, top), 0, .66)
    place(group, 'decoracao/arranjo-de-ramos', 'Varanda · ramos', (-.45, 1.36, top + .02), .7, .60)
    cup(-.22, 1.15, top)
    place(group, 'decoracao/livros-em-tons-terrosos', 'Varanda · livros', (-.24, 1.43, top), .5, .62)
    chair_fabric = tinted(boucle, 'Bouclé das cadeiras da varanda', (.96, .88, .76))
    for index, (x, y) in enumerate(((-.62, .70), (.36, 1.12))):
        yaw = math.atan2(table[1] - y, table[0] - x) + pi / 2
        # A cadeira da biblioteca olha para -Y quando yaw = 0.
        created = place(group, 'moveis/cadeira-de-jantar', f'Cadeira da varanda {index + 1}', (x, y, .012),
                        yaw, 1.0)
        override(created, chair_fabric, 'Couro')
    bench()
    place(group, 'decoracao/almofada-caramelo', 'Banco · almofada caramelo', (-.40, 2.22, .46), .12, .82)
    place(group, 'decoracao/almofada-creme', 'Banco · almofada creme', (.55, 2.23, .46), -.10, .82)
    place(group, 'decoracao/jiboia-pendente', 'Jiboia do ripado', (.12, 2.27, 1.88), 0, .95)
    box('Prateleira da jiboia', (-.20, .46), (2.17, 2.41), (1.852, 1.882), walnut, .003)
    place(group, 'decoracao/livros-em-azul-e-areia', 'Prateleira · livros', (.34, 2.28, 1.882), .1, .62)
    # Canto verde junto ao guarda-corpo, ao sul e ao norte.
    place(group, 'decoracao/ficus-de-piso', 'Ficus da varanda', (.80, -2.08, 0), .7, .76)
    planter(-.12, -2.17, .15, .40)
    grass(-.12, -2.17, .36, 150, .52, 4)
    planter(-.88, 2.12, .16, .50)
    grass(-.88, 2.12, .46, 150, .58, 9)
    planter(-.88, -.86, .12, .26)
    grass(-.88, -.86, .23, 90, .32, 15)
    floor_lantern(.86, 1.72)
    floor_lantern(.88, -1.62)


# ---------------------------------------------------------------- sala atrás do vidro
def living_shell():
    box('Rejunte da sala', (DOOR_X + .05, BACK), (ROOM_S, ROOM_N), (-.03, -.006), grout, 0)
    tiles(DOOR_X + .06, BACK, ROOM_S, ROOM_N, 1.2, 1.2, floor)
    box('Teto da sala', (1.31, BACK + .15), (ROOM_S - .15, ROOM_N + .15), (CEIL, CEIL + .22), ceiling, 0)
    box('Parede leste da sala', (BACK, BACK + .16), (ROOM_S - .15, ROOM_N + .15), (0, CEIL), plaster, 0)
    box('Parede norte da sala', (1.31, BACK), (ROOM_N, ROOM_N + .16), (0, CEIL), plaster, 0)
    box('Parede sul da sala', (1.31, BACK), (ROOM_S - .16, ROOM_S), (0, CEIL), plaster, 0)
    for y in ((ROOM_S, SOUTH), (NORTH, ROOM_N)):
        box('Retorno da parede', (1.18, 1.31), y, (0, CEIL), plaster, 0)
    for i in range(8):
        a = 1.5 + i * .47
        box('Painel de nogueira do jantar', (a + .002, a + .468), (ROOM_N - .045, ROOM_N), (0, CEIL), walnut,
            .002, 'v')
    box('Rodapé sul da sala', (1.31, BACK), (ROOM_S, ROOM_S + .022), (0, .085), walnut)
    box('Rodapé leste da sala', (BACK - .022, BACK), (ROOM_S, ROOM_N), (0, .085), walnut)
    for x, y in ((2.2, -1.6), (2.2, .4), (4.2, -2.0), (4.2, .2), (6.2, -1.6), (6.2, .4), (6.2, 2.0)):
        disc('Aro do spot da sala', (x, y, CEIL - .008), .052, .008, frame)
        disc('Spot da sala aceso', (x, y, CEIL - .011), .032, .004, led_soft, .001)


def curtain_rail():
    box('Trilho da cortina', (1.37, 1.50), (-2.42, 2.42), (2.752, CEIL), frame, .002)


def living_furniture():
    group = bpy.context.collection
    created = place(group, 'arquitetura/cortina-wave-estreita', 'Cortina sul', (1.44, -2.16, 2.755), 0,
                    (1, 1.45, 1))
    created += place(group, 'arquitetura/cortina-wave-larga', 'Cortina norte', (1.44, 1.90, 2.755), 0,
                     (1, .88, 1))
    del created
    box('Tapete da sala', (2.15, 5.55), (-2.30, .75), (.001, .016), tinted(rug, 'Juta da sala', (.74, .66, .56)), .006, offset=(0, 0))
    place(group, 'moveis/sofa-de-boucle', 'Sofá de bouclé', (3.75, -1.92, .016), pi)
    place(group, 'moveis/mesa-de-centro-redonda', 'Mesa de centro', (3.65, -.62, .016), .35)
    place(group, 'decoracao/vaso-redondo-canelado', 'Centro · vaso', (3.45, -.50, .389), 0, .9)
    place(group, 'decoracao/arranjo-de-ramos', 'Centro · ramos', (3.45, -.50, .41), .6, .8)
    place(group, 'decoracao/livros-em-tons-terrosos', 'Centro · livros', (3.72, -.82, .389), .22)
    place(group, 'decoracao/bandeja-de-travertino', 'Centro · bandeja', (3.92, -.50, .389), -.35)
    shelf = Vector((BACK - .27, -.55, 0))
    place(group, 'produtos-elegance/estante-evidence', 'Estante Evidence', shelf, -pi / 2)
    turn = Matrix.Rotation(-pi / 2, 3, 'Z')
    levels = (.475, 1.030, 1.585, 2.140)
    for path, dx, level, scale in (
            ('decoracao/livros-em-tons-terrosos', -1.12, 0, 1.2), ('decoracao/vaso-de-gres-pintado', -.15, 0, 1.45),
            ('decoracao/livros-em-azul-e-areia', .92, 0, 1.15), ('decoracao/vaso-redondo-canelado', -1.0, 1, 1.4),
            ('decoracao/livros-em-azul-e-areia', .05, 1, 1.05), ('decoracao/tigela-de-nogueira', 1.0, 1, 1.6),
            ('decoracao/livros-em-tons-terrosos', -.75, 2, 1.2), ('decoracao/vaso-de-gres-pintado', .75, 2, 1.3),
            ('decoracao/vaso-de-gres-pintado', .02, 3, 1.35), ('decoracao/tigela-de-nogueira', .98, 3, 1.3),
            ('decoracao/livros-em-azul-e-areia', -.98, 3, 1.1)):
        place(group, path, 'Estante · objeto', shelf + turn @ Vector((dx, 0, levels[level])), -pi / 2, scale)
    # Jantar.
    table = Vector((3.35, 1.75, 0))
    place(group, 'moveis/mesa-de-jantar', 'Mesa de jantar', table, 0, .95)
    for index, angle in enumerate((20, 155, 230, 320)):
        a = math.radians(angle)
        at = table + Vector((cos(a), sin(a), 0)) * .74
        place(group, 'moveis/cadeira-de-jantar', f'Cadeira de jantar {index + 1}', at, a - pi / 2)
    top = .95 * .781
    place(group, 'decoracao/vaso-redondo-canelado', 'Jantar · vaso', (3.35, 1.75, top), 0, .85)
    place(group, 'decoracao/arranjo-de-ramos', 'Jantar · ramos', (3.35, 1.75, top + .02), 1.1, .75)
    place(group, 'iluminacao/pendente-de-latao', 'Pendente do jantar', (3.35, 1.75, CEIL))
    place(group, 'decoracao/ficus-de-piso', 'Ficus da sala', (6.65, 2.25, 0), 2.2, 1.1)
    place(group, 'decoracao/ficus-de-piso', 'Ficus do canto', (6.65, -2.45, 0), -.6, .95)
    framed_print(group, 'Quadro da sala', (3.75, ROOM_S + .008, 1.62), 0, 'decoracao/quadro-abstrato-horizontal')
    place(group, 'moveis/mesa-de-apoio-retangular', 'Aparador', (5.85, ROOM_N - .32, 0), 0)
    place(group, 'iluminacao/abajur-cogumelo-de-bronze', 'Aparador · abajur', (6.2, ROOM_N - .32, .46))
    place(group, 'decoracao/livros-em-azul-e-areia', 'Aparador · livros', (5.55, ROOM_N - .32, .46), .1)
    framed_print(group, 'Quadro do jantar', (5.85, ROOM_N - .047, 1.52), 0)


# ---------------------------------------------------------------- cidade
def distant_ring():
    """Serra e cidade distante em volta, com céu transparente (o HDRI aparece acima)."""
    rng = np.random.default_rng(8)
    W, H = 8192, 1024
    radius, z0, z1, eye = 170.0, GROUND, 34.0, 1.5
    phi0, phi1 = -270.0, 90.0      # a emenda fica a leste, escondida pela sala
    elevation = np.degrees(np.arctan((np.linspace(z0, z1, H) - eye) / radius)).astype(np.float32)
    phi = np.linspace(phi0, phi1, W).astype(np.float32)
    E = elevation[:, None]
    ppd = H / (elevation[-1] - elevation[0])
    img = np.zeros((H, W, 3), np.float32) + np.array([.66, .72, .78], np.float32)
    alpha = np.zeros((H, W), np.float32)
    air = np.array([.69, .76, .83], np.float32)

    def profile(base, peaks, rough):
        line = np.full(W, base, np.float32)
        for center, height, width in peaks:
            d = (phi - center + 180) % 360 - 180
            line += height * np.exp(-(d / width) ** 2)
        for cells, amp in ((30, 1.0), (95, .40), (310, .15), (1200, .06)):
            line += (value_noise(rng, (1, W), (1, cells))[0] - .5) * amp * rough
        return line

    forest = sum(value_noise(rng, (H, W), (c, c * 6)) * a for c, a in ((30, .25), (90, .35), (260, .40)))

    def mountain(line, dark, light, haze, rock=None):
        nonlocal img, alpha
        cover = np.clip((line[None, :] - E) * ppd + .5, 0, 1)
        depth = np.clip((line[None, :] - E) / 6, 0, 1)
        slope = value_noise(rng, (H, W), (22, 190))
        shade = np.clip((forest - .5) * 3.0 + (slope - .5) * 1.6 + .5, 0, 1)[:, :, None]
        color = np.asarray(dark, np.float32) + (np.asarray(light, np.float32) - np.asarray(dark, np.float32)) * shade
        if rock:
            center, width = rock
            d = (phi - center)[None, :] / width
            below = (line[None, :] - E)
            streak = value_noise(rng, (H, W), (14, 700))
            patch = np.clip((1 - d * d - ((below - 1.6) / 1.8) ** 2
                             + (value_noise(rng, (H, W), (40, 260)) - .5) * 1.1) * 3, 0, 1)
            stone_color = np.array([.52, .43, .34], np.float32) + (streak[:, :, None] - .5) * .30
            color = color + (stone_color - color) * patch[:, :, None]
        mist = np.clip(haze + depth * .14, 0, 1)[:, :, None]
        color = color + (air - color) * mist
        img = img + (color - img) * cover[:, :, None]
        alpha = np.maximum(alpha, cover)

    mountain(profile(.2, ((-150, 2.2, 22), (-52, 1.9, 18), (-195, 1.4, 25), (25, 1.5, 20)), 1.0),
             (.27, .37, .40), (.38, .48, .48), .60)
    mountain(profile(-1.4, ((-86, 7.6, 11), (-104, 4.2, 9), (-62, 2.6, 10), (-175, 4.0, 16), (-5, 4, 22)), 1.1),
             (.085, .155, .085), (.27, .36, .17), .20, rock=(-84, 7.5))

    def paint(x_a, x_b, e_a, e_b, color, strength=1.0):
        c0, c1 = max(int((x_a - phi0) / 360 * W), 0), min(int((x_b - phi0) / 360 * W), W)
        r0, r1 = np.searchsorted(elevation, (e_a, e_b))
        if c1 <= c0 or r1 <= r0:
            return
        region = img[r0:r1, c0:c1]
        region += (np.asarray(color, np.float32) - region) * strength
        alpha[r0:r1, c0:c1] = 1

    def trees(count, low, high, haze, size):
        for _ in range(count):
            cx, cy = rng.uniform(phi0, phi1), rng.uniform(low, high)
            r = rng.uniform(*size)
            c0, c1 = max(int((cx - r - phi0) / 360 * W), 0), min(int((cx + r - phi0) / 360 * W) + 1, W)
            r0, r1 = np.searchsorted(elevation, (cy - r, cy + r))
            if c1 - c0 < 2 or r1 - r0 < 2:
                continue
            dx = (phi[c0:c1] - cx)[None, :] / r
            dy = (elevation[r0:r1] - cy)[:, None] / (r * .8)
            cover = np.clip((1 - dx * dx - dy * dy) * 3, 0, 1)
            lit = np.clip((dy - dx) * .5 + .45 + (rng.random(cover.shape) - .5) * .7, 0, 1)[:, :, None]
            color = np.array([.08, .15, .06], np.float32) * rng.uniform(.8, 1.2) + np.array([.22, .27, .10],
                                                                                             np.float32) * lit
            color = color + (air - color) * haze
            region = img[r0:r1, c0:c1]
            region += (color - region) * cover[:, :, None]
            alpha[r0:r1, c0:c1] = np.maximum(alpha[r0:r1, c0:c1], cover)

    palette = ((.90, .88, .83), (.95, .93, .90), (.85, .79, .69), (.78, .62, .50), (.86, .86, .86),
               (.70, .72, .73), (.93, .87, .75))
    for count, tops, widths, haze, step in ((520, (-3.6, -.9), (.5, 1.5), .46, .20),
                                            (340, (-5.0, -1.4), (.8, 2.1), .30, .30),
                                            (190, (-7.2, -3.0), (1.0, 2.6), .18, .38)):
        trees(count * 5, -10, tops[0] + .7, haze, (widths[0] * .4, widths[0] * 1.2))
        for _ in range(count):
            x = rng.uniform(phi0, phi1)
            w = rng.uniform(*widths)
            top = rng.uniform(*tops) - (rng.uniform(0, 1.6) if rng.random() < .6 else 0)
            color = np.array(palette[rng.integers(len(palette))], np.float32)
            front = color + (air - color) * haze
            side = color * .68 + (air - color * .68) * haze
            glass_color = np.array([.22, .29, .35], np.float32)
            window = glass_color + (air - glass_color) * haze
            split = x + w * rng.uniform(.62, .8)
            paint(x, split, -10, top, front)
            paint(split, x + w, -10, top, side)
            paint(x + w * .2, x + w * .48, top, top + step * .8, side)
            level = top - step * 1.15
            columns = max(2, int(w / (step * 1.0)))
            style = rng.integers(3)
            while level > -9.6:
                if style == 0:
                    paint(x + w * .05, split - w * .05, level, level + step * .45, window, .85)
                else:
                    cell = (split - x) / columns
                    for i in range(columns):
                        paint(x + cell * (i + .25), x + cell * (i + (.80 if style == 1 else .62)),
                              level, level + step * .52, window, rng.uniform(.65, 1))
                paint(split + w * .04, x + w - w * .04, level, level + step * .4, window, .7)
                level -= step
    trees(3200, -10, -6.2, .12, (.45, 1.2))

    image = packed_image('Serra e cidade distante', img, alpha)
    mat = bpy.data.materials.new('Horizonte distante')
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    tex = nodes.new('ShaderNodeTexImage')
    tex.image, tex.extension = image, 'EXTEND'
    emit = nodes.new('ShaderNodeEmission')
    emit.inputs['Strength'].default_value = .92
    links.new(tex.outputs['Color'], emit.inputs['Color'])
    clear = nodes.new('ShaderNodeBsdfTransparent')
    mix = nodes.new('ShaderNodeMixShader')
    links.new(tex.outputs['Alpha'], mix.inputs[0])
    links.new(clear.outputs[0], mix.inputs[1])
    links.new(emit.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], out.inputs[0])
    cols = 240
    verts, faces, uv = [], [], []
    for i in range(cols + 1):
        a = math.radians(phi0 + (phi1 - phi0) * i / cols)
        for z in (z0, z1):
            verts.append((radius * sin(a), radius * cos(a), z))
        if i:
            n = i * 2
            faces.append((n - 2, n, n + 1, n - 1))
            u0, u1 = (i - 1) / cols, i / cols
            uv.append(((u0, 0), (u1, 0), (u1, 1), (u0, 1)))
    ring = co.mesh('Horizonte em volta', verts, faces, mat, uv)
    ring.visible_diffuse = False
    ring.visible_shadow = False


def haze_material(name, color, roughness=.8, glow=.16):
    """Material externo: um pouco de luz própria e névoa azulada conforme a distância."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    p = principled(mat)
    p.inputs['Base Color'].default_value = (*color, 1)
    p.inputs['Roughness'].default_value = roughness
    p.inputs['Emission Color'].default_value = (*color, 1)
    p.inputs['Emission Strength'].default_value = glow
    return add_haze(mat)


def add_haze(mat):
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    output = next(n for n in nodes if n.type == 'OUTPUT_MATERIAL')
    shader = output.inputs[0].links[0].from_socket
    view = nodes.new('ShaderNodeCameraData')
    ramp = nodes.new('ShaderNodeMapRange')
    ramp.inputs['From Min'].default_value = 25
    ramp.inputs['From Max'].default_value = 190
    ramp.inputs['To Min'].default_value = 0
    ramp.inputs['To Max'].default_value = .62
    links.new(view.outputs['View Distance'], ramp.inputs['Value'])
    fog = nodes.new('ShaderNodeEmission')
    fog.inputs['Color'].default_value = (.44, .54, .66, 1)
    fog.inputs['Strength'].default_value = .85
    mix = nodes.new('ShaderNodeMixShader')
    links.new(ramp.outputs[0], mix.inputs[0])
    links.new(shader, mix.inputs[1])
    links.new(fog.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], output.inputs[0])
    return mat


def city():
    """Paisagem urbana e terreno da biblioteca, com casas, árvores e sacadas nos prédios."""
    group = bpy.context.collection
    ground = place(group, 'arquitetura/terreno-da-cidade', 'Terreno da cidade', (-40, 0, GROUND - .1), 0,
                   (2.4, 4.4, 1))
    soil = haze_material('Solo urbano com ruas', (.20, .20, .17), .9, .08)
    nodes, links = soil.node_tree.nodes, soil.node_tree.links
    coords = nodes.new('ShaderNodeNewGeometry')
    cells = nodes.new('ShaderNodeTexVoronoi')
    cells.inputs['Scale'].default_value = .16
    links.new(coords.outputs['Position'], cells.inputs['Vector'])
    ramp = nodes.new('ShaderNodeValToRGB')
    split = nodes.new('ShaderNodeSeparateColor')
    links.new(cells.outputs['Color'], split.inputs[0])
    links.new(split.outputs[0], ramp.inputs[0])
    ramp.color_ramp.interpolation = 'CONSTANT'
    elements = ramp.color_ramp.elements
    elements[0].position, elements[0].color = 0, (.07, .12, .035, 1)
    elements[1].position, elements[1].color = .38, (.19, .18, .16, 1)
    for position, color in ((.55, (.33, .27, .19, 1)), (.70, (.10, .15, .05, 1)), (.88, (.38, .37, .34, 1))):
        item = elements.new(position)
        item.color = color
    links.new(ramp.outputs[0], principled(soil).inputs['Base Color'])
    links.new(ramp.outputs[0], principled(soil).inputs['Emission Color'])
    override(ground, soil)

    # Quadras de prédios: o conjunto da biblioteca a oeste, ao sul e ao norte.
    buildings = []
    for label, at, yaw, scale in (('Prédios a oeste', (-72, -4, GROUND - 6.5), 0, 1),
                                  ('Prédios ao sul', (-24, -92, GROUND - 10), pi / 2, .94),
                                  ('Prédios ao norte', (-34, 108, GROUND - 9), -pi / 2, 1)):
        buildings += place(group, 'arquitetura/paisagem-urbana', label, at, yaw, scale)
    colors = {}
    tones = ((.66, .55, .40), (.82, .80, .74), (.52, .30, .20), (.50, .53, .54))
    for obj in buildings:
        for slot in obj.material_slots:
            old = slot.material
            if not old:
                continue
            if old not in colors:
                index = int(old.name.split('.')[-1]) if old.name[-3:].isdigit() else 0
                if old.name.startswith('Concreto'):
                    colors[old] = haze_material('Fachada ' + old.name, tones[index % 4], .75, .20)
                else:
                    shade = (.055, .085, .11) if index % 2 else (.10, .14, .17)
                    colors[old] = haze_material('Janela ' + old.name, shade, .12, .20)
            slot.link = 'OBJECT'
            slot.material = colors[old]
    bpy.context.view_layer.update()
    # Lajes de sacada em cada pavimento, para as fachadas ganharem relevo.
    trim = haze_material('Sacadas dos prédios', (.84, .82, .76), .7, .22)
    rng = random.Random(31)
    for obj in list(buildings):
        if not obj.name.startswith('Bloco residencial'):
            continue
        points = [obj.matrix_world @ Vector(p) for p in obj.bound_box]
        lo = Vector(map(min, zip(*points)))
        hi = Vector(map(max, zip(*points)))
        if lo.z > GROUND:
            # Embasamento: nenhum bloco do conjunto fica suspenso sobre o terreno.
            box('Embasamento do prédio', (lo.x + .02, hi.x - .02), (lo.y + .02, hi.y - .02),
                (GROUND - .2, lo.z + .05), obj.material_slots[0].material, 0)
        z = hi.z - .25
        full = rng.random() < .65
        while z > GROUND + 2:
            if full:
                box('Sacada', (lo.x - .22, hi.x + .22), (lo.y - .22, hi.y + .22), (z - .16, z), trim, 0)
            z -= 2.4 if obj.matrix_world.to_scale().x > .97 else 2.256
        box('Casa de máquinas', ((lo.x + hi.x) / 2 - 1.1, (lo.x + hi.x) / 2 + 1.1),
            ((lo.y + hi.y) / 2 - 1.3, (lo.y + hi.y) / 2 + 1.3), (hi.z, hi.z + 1.5), trim, 0)

    # Casario baixo e arborização.
    def blob(name, mat, seed):
        import bmesh
        data = bpy.data.meshes.new(name)
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=4, radius=1)
        noise = random.Random(seed)
        for v in bm.verts:
            v.co *= 1 + noise.uniform(-.22, .22)
        bm.to_mesh(data)
        bm.free()
        data.materials.append(mat)
        return data

    crowns = [blob(f'Copa {i}', haze_material(f'Arborização {i}', color, .95, .07), i)
              for i, color in enumerate(((.045, .095, .022), (.085, .14, .030), (.13, .18, .055)))]
    house_walls = [haze_material(f'Casa {i}', c, .8, .16) for i, c in
                   enumerate(((.78, .72, .62), (.84, .83, .80), (.62, .50, .38), (.55, .60, .62)))]
    roofs = [haze_material(f'Telhado {i}', c, .8, .10) for i, c in
             enumerate(((.40, .14, .070), (.50, .22, .10), (.30, .29, .28), (.46, .43, .38)))]
    glazing = haze_material('Janela das casas', (.05, .07, .09), .2, .1)

    def outside():
        while True:
            r = 14 + 150 * rng.random() ** 1.25
            a = rng.uniform(0, TAU)
            x, y = r * cos(a), r * sin(a)
            if x < -9 or abs(y) > 11:
                return x, y

    for _ in range(620):
        x, y = outside()
        w, d, h = rng.uniform(2.5, 7), rng.uniform(2.5, 7), rng.uniform(2.2, 5.5)
        top = GROUND + h
        box('Casa', (x - w / 2, x + w / 2), (y - d / 2, y + d / 2), (GROUND, top), rng.choice(house_walls), 0)
        roof = rng.choice(roofs)
        verts = [(x - w / 2 - .2, y - d / 2 - .2, top), (x + w / 2 + .2, y - d / 2 - .2, top),
                 (x + w / 2 + .2, y + d / 2 + .2, top), (x - w / 2 - .2, y + d / 2 + .2, top),
                 (x - w / 4, y, top + 1.1), (x + w / 4, y, top + 1.1)]
        co.mesh('Telhado', verts, [(0, 1, 5, 4), (2, 3, 4, 5), (1, 2, 5), (3, 0, 4)], roof, flat=True)
        for k in range(int(w / 1.4)):
            a = x - w / 2 + .5 + k * 1.4
            box('Janela de casa', (a, a + .6), (y - d / 2 - .03, y + d / 2 + .03), (top - 1.6, top - .8), glazing, 0)
    for _ in range(1500):
        x, y = outside()
        for _ in range(rng.randint(2, 5)):
            tree = link(bpy.data.objects.new('Árvore', rng.choice(crowns)))
            s = rng.uniform(.8, 2.1)
            tree.location = (x + rng.uniform(-2.6, 2.6), y + rng.uniform(-2.6, 2.6), GROUND + s * rng.uniform(.8, 1.5))
            tree.scale = (s, s, s * rng.uniform(.7, 1.0))
            tree.rotation_euler.z = rng.uniform(0, TAU)


# ---------------------------------------------------------------- montagem
shell = collection('Arquitetura')
build_into(shell, balcony_shell)


def into(group, function):
    """Construtor que cria coleções filhas: ativa a coleção durante a montagem."""
    layer = bpy.context.view_layer.layer_collection.children[group.name]
    previous = bpy.context.view_layer.active_layer_collection
    bpy.context.view_layer.active_layer_collection = layer
    function()
    bpy.context.view_layer.active_layer_collection = previous


into(collection('Guarda-corpo e laje'), guard_rail)
into(collection('Laje da biblioteca'),
     lambda: place(bpy.context.collection, 'arquitetura/laje-da-varanda', 'Laje da varanda', (-.04, 0, -.215), 0,
                   (1.52, 1.035, 1)))
into(collection('Produto Elegance · Esquadria de correr'), sliding_door)
into(collection('Varanda · mobiliário e plantas'), balcony_furniture)
living = collection('Sala vista pela esquadria')
into(living, living_shell)
into(living, curtain_rail)
into(living, living_furniture)
into(collection('Cidade'), city)
into(collection('Horizonte'), distant_ring)

bpy.data.batch_remove([o for group in loaded.values() for o in group])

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
    # Luz do céu entrando pelas aberturas da varanda.
    area('Céu · abertura oeste', (EDGE - .25, 0, 1.75), (1, 0, -.12), 46, (.97, .93, .88), 4.8, 1.9)
    area('Céu · abertura sul', (-.1, SOUTH - .25, 1.75), (0, 1, -.15), 11, (.95, .94, .92), 2.2, 1.9)
    for x, y in ((-.15, -1.5), (-.15, .15), (-.15, 1.72)):
        data = bpy.data.lights.new('Spot da varanda', 'SPOT')
        data.energy, data.color = 18, (1, .62, .31)
        data.spot_size, data.spot_blend, data.shadow_soft_size = math.radians(80), .85, .04
        link(bpy.data.objects.new(data.name, data)).location = (x, y, CEIL - .03)
    area('Ripado · luz rasante', (.1, NORTH - .17, CEIL - .03), (0, .22, -1), 3.2, (1, .55, .24), 1.6, .05)
    for y in (1.72, -1.62):
        data = bpy.data.lights.new('Lanterna · luz', 'POINT')
        data.energy, data.color, data.shadow_soft_size = 2.5, (1, .55, .22), .1
        link(bpy.data.objects.new(data.name, data)).location = (.72, y, .22)
    # Sala.
    area('Sala · luz geral', (4.0, -.5, CEIL - .05), (0, 0, -1), 66, (1, .76, .52), 3.4, 3.0)
    area('Sala · entrada de luz', (1.62, -.1, 1.7), (1, 0, -.25), 24, (1, .86, .70), 3.6, 1.9)
    area('Sala · jantar', (3.35, 1.75, 1.80), (0, 0, -1), 20, (1, .66, .38), .36, .36)
    area('Sala · banho de parede', (6.1, -.55, CEIL - .06), (.55, 0, -1), 22, (1, .68, .42), .1, 3.0)
    area('Sala · painel de nogueira', (3.4, ROOM_N - .2, CEIL - .04), (0, .25, -1), 16, (1, .60, .30), 3.4, .05)
    for x, y in ((2.2, -1.6), (2.2, .4), (4.2, -2.0), (6.2, 2.0)):
        data = bpy.data.lights.new('Spot da sala', 'SPOT')
        data.energy, data.color = 30, (1, .70, .43)
        data.spot_size, data.spot_blend, data.shadow_soft_size = math.radians(86), .85, .05
        link(bpy.data.objects.new(data.name, data)).location = (x, y, CEIL - .03)
    sun = bpy.data.lights.new('Sol da tarde', 'SUN')
    sun.energy, sun.angle, sun.color = 2.4, math.radians(1.6), (1, .80, .56)
    obj = link(bpy.data.objects.new(sun.name, sun))
    obj.rotation_euler = Vector((.80, .30, -.52)).to_track_quat('-Z', 'Y').to_euler()


build_into(collection('Luzes'), lighting)


def sky():
    """Céu parcialmente nublado (HDRI já incorporado na sala aprovada)."""
    with bpy.data.libraries.load(str(ROOT / 'blender' / 'sala-360.blend')) as (src, dst):
        dst.worlds = ['Varanda · Kloofendal']
    world = dst.worlds[0]
    scene.world = world
    nodes = world.node_tree.nodes
    background = next(n for n in nodes if n.type == 'BACKGROUND')
    background.inputs[1].default_value = .56


sky()


def new_camera(name, position):
    data = bpy.data.cameras.new(name)
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = position
    data.clip_end = 600
    return obj


def aim(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat('-Z', 'Y').to_euler()


PHOTO_AT = (-.98, -2.22, 1.46)
PANO_AT = (-.42, -.38, 1.55)
photo = new_camera('Foto', PHOTO_AT)
photo.rotation_euler = (pi / 2, 0, math.radians(-33))
photo.data.lens, photo.data.sensor_width, photo.data.shift_y = 20, 36, -.045
panorama = new_camera('Panorama', PANO_AT)
panorama.rotation_euler = (pi / 2, 0, 0)
panorama.data.type = 'PANO'
panorama.data.panorama_type = 'EQUIRECTANGULAR'
scene.camera = photo


def tour_angles():
    """Longitude e latitude no formato de `rooms` em dist/teste-360/index.html."""
    for name, point in (('produto (puxador da folha 3)', (TRACK_IN, -.001, 1.25)),
                        ('produto (centro da folha 3)', (TRACK_IN, .56, 1.30)),
                        ('vista inicial', (DOOR_X, .05, 1.28)),
                        ('passagem para a sala', (DOOR_X, -.55, .80))):
        d = Vector(point) - Vector(PANO_AT)
        print(f'ÂNGULO {name}: [{math.atan2(d.x, d.y):.2f}, {math.atan2(d.z, math.hypot(d.x, d.y)):.2f}]')


tour_angles()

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
scene.view_settings.exposure = .48
scene.render.resolution_percentage = 100
scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
scene.render.image_settings.file_format = 'WEBP'
scene.render.image_settings.color_mode = 'RGB'

bpy.context.preferences.filepaths.save_version = 0
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / 'blender' / 'varanda-360.blend'), compress=True)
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

draft_dir = Path(tempfile.gettempdir()) / 'elegance-varanda-360'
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
            ('esquadria', (-.8, -.9, 1.45), (1.2, .1, 1.15), 22),
            ('norte', (-.3, -.7, 1.55), (-.1, 2.3, .9), 22),
            ('vista', (.8, -.2, 1.6), (-5, .2, .2), 20),
            ('sul', (-.2, .8, 1.6), (0, -2.4, .7), 20)]:
        camera = new_camera(name, at)
        camera.data.lens = lens
        aim(camera, target)
        render(camera, (900, 600), name + '.webp', 20)
    sys.exit(0)

if args.only in (None, 'foto'):
    render(photo, (960, 540) if args.draft else (1920, 1080), 'varanda-foto.webp', 20 if args.draft else 48)
if args.only in (None, 'pano'):
    render(panorama, (1536, 768) if args.draft else (8192, 4096), 'varanda.webp',
           12 if args.draft else 20, 6_000_000)
    if not args.draft:
        mobile = bpy.data.images.load(str(out / 'varanda.webp'))
        mobile.scale(4096, 2048)
        mobile.filepath_raw = str(out / 'varanda-4096.webp')
        mobile.file_format = 'WEBP'
        mobile.save()
