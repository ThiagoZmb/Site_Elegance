"""Monta e renderiza a Cozinha 360° Elegance (Blender 5.2).

blender -b -Y --factory-startup --python-exit-code 1 --python tools/cozinha-360.py -- --draft
Sem --draft gera os arquivos de entrega em dist/teste-360/.
--only montar | foto | pano | detalhes | biblioteca

Usa os materiais e peças de blender/biblioteca/ (não precisa de arquivos externos).
Grava blender/cozinha-360.blend. O armário com portas de giro fica numa coleção
própria ("Produto Elegance · Portas de giro") para ser trocado pelo produto real.

Medidas em metros. Norte (+Y) é a parede da cozinha, oeste (-X) é a varanda,
sul (-Y) é a sala de estar.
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
parser.add_argument('--only', choices=('montar', 'foto', 'pano', 'detalhes', 'biblioteca'))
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
scene.name = 'Cozinha 360°'

co.load_materials()
MAT = co.MAT
M = bpy.data.materials
wood = M['Nogueira acetinada']
woodv = M['Nogueira vertical']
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


def travertine():
    """Travertino romano: veios horizontais, faixas de cor e poros alongados."""
    rng = np.random.default_rng(21)
    n = 2048
    shape = (n, n)
    y = np.linspace(0, 1, n, endpoint=False, dtype=np.float32)[:, None]
    warp = (value_noise(rng, shape, (4, 5)) - .5) * .045 + (value_noise(rng, shape, (17, 21)) - .5) * .012
    row = ((y + warp) % 1 * (n - 1)).astype(int)
    bands = np.zeros(n, dtype=np.float32)
    for cells, weight in ((9, .42), (31, .30), (97, .18), (260, .10)):
        bands += value_noise(rng, (n, 1), (cells, 1))[:, 0] * weight
    band = bands[row]
    streak = value_noise(rng, shape, (380, 26))
    cloud = value_noise(rng, shape, (7, 9))
    fine = value_noise(rng, shape, (900, 600))
    t = np.clip((band - .5) * 1.9 + .5 + (streak - .5) * .45 + (cloud - .5) * .25, 0, 1)[:, :, None]
    dark = np.array([.66, .53, .38], dtype=np.float32)
    light = np.array([.87, .79, .66], dtype=np.float32)
    color = dark + (light - dark) * t
    color += (fine[:, :, None] - .5) * .06
    pores = value_noise(rng, shape, (520, 130))
    cluster = value_noise(rng, shape, (60, 13))
    hole = np.clip((pores - .74) * 9, 0, 1) * np.clip((cluster - .52) * 5, 0, 1)
    color = color * (1 - hole[:, :, None] * .42)
    image = packed_image('Travertino romano · cor', color)
    mat = co.material('Travertino romano', (.7, .6, .47), .34)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    uv = nodes.new('ShaderNodeTexCoord')
    mapping = nodes.new('ShaderNodeMapping')
    mapping.inputs['Scale'].default_value = (1 / 1.5, 1 / 1.1, 1)
    links.new(uv.outputs['UV'], mapping.inputs['Vector'])
    tex = nodes.new('ShaderNodeTexImage')
    tex.image = image
    links.new(mapping.outputs[0], tex.inputs['Vector'])
    p = principled(mat)
    links.new(tex.outputs['Color'], p.inputs['Base Color'])
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Distance'].default_value = .0012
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
    """Nogueira com o desenho dos veios das portas da foto de referência.

    Recorta as portas altas, remove a variação de luz da foto e aplica a cor
    base `color` (linear). O veio sai ao longo de U.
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
    mat = wood.copy()
    mat.asset_clear()
    mat.name = 'Nogueira da cozinha'
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    uv = nodes.new('ShaderNodeTexCoord')
    mapping = nodes.new('ShaderNodeMapping')
    # O recorte cobre cerca de 1,80 m no sentido do veio e 1,02 m na largura.
    mapping.inputs['Scale'].default_value = (1 / 1.80, 1 / 1.02, 1)
    links.new(uv.outputs['UV'], mapping.inputs['Vector'])
    tex = nodes.new('ShaderNodeTexImage')
    tex.image = image
    tex.extension = 'MIRROR'
    links.new(mapping.outputs[0], tex.inputs['Vector'])
    links.new(tex.outputs['Color'], principled(mat).inputs['Base Color'])
    return mat


stone = travertine()
walnut_h = walnut_v = reference_walnut((.210, .127, .092))
rug = co.grain(co.material('Tapete de juta natural', (.50, .38, .24), .92), 190, .006,
                [(.38, (.27, .19, .11)), (.62, (.52, .40, .26))])
floor = tinted(floor_base, 'Porcelanato areia', (.96, .87, .75))
ceiling = co.material('Teto marfim', (.74, .69, .61), .8)
bronze = co.grain(co.material('Bronze envelhecido escovado', (.125, .082, .046), .38, .88), 900, .00006)
brass = MAT['bronze']
steel = co.grain(co.material('Aço inox escovado', (.50, .48, .45), .30, 1.0), 1100, .00004)
iron = co.grain(co.material('Ferro fundido', (.018, .017, .016), .55, .35), 600, .0002)
black_glass = co.material('Vidro preto', (.006, .006, .007), .06)
frame = co.grain(co.material('Alumínio bronze escuro anodizado', (.030, .023, .017), .30, .85), 1500, .00003)
tinted_glass = glass('Vidro fumê bronze', (.56, .47, .38), .085)
clear_glass = glass('Vidro incolor', (.94, .96, .93), .06)
window_glass = glass('Vidro da esquadria', (.97, .98, .98), .025)
led = emissive('LED 2700 K', (1, .55, .22), 9)
led_soft = emissive('LED 2700 K difuso', (1, .60, .28), 4)
amber = emissive('Vidro âmbar aceso', (1, .46, .12), 2.6)
linen_stool = co.tint_fabric(MAT['fabric'], 'Linho areia das banquetas', (.60, .50, .40))
ceramic = co.grain(co.material('Cerâmica creme', (.72, .62, .47), .26), 700, .00008)
ceramic_white = co.grain(co.material('Cerâmica branca', (.78, .74, .66), .22), 700, .00006)
enamel = co.material('Esmalte areia', (.56, .43, .27), .18)
oil = co.material('Azeite', (.115, .085, .008), .08)
lime = co.grain(co.material('Casca de limão', (.22, .27, .018), .38), 260, .0012,
                [(.35, (.15, .21, .012)), (.65, (.33, .34, .028))])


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


pieces = {}


def piece(name, folder, group, function, mount=None, view=(1.0, -1.6, .85)):
    """Constrói uma peça reutilizável e a registra para exportar à biblioteca."""
    created = build_into(group, function)
    pieces[name] = lib.Piece(name, folder, tuple(created), mount, view)
    return created


# ---------------------------------------------------------------- arquitetura
CEIL = 2.80


def architecture():
    box('Contrapiso', (-5.6, 2.7), (-3.95, 7.2), (-.2, -.02), co.material('Rejunte', (.33, .27, .20), .8), 0)
    tile = 1.2
    for i in range(7):
        for j in range(10):
            x0, y0 = -5.52 + i * tile, -3.9 + j * tile
            if x0 > 2.6 or y0 > 7.05:
                continue
            box('Porcelanato 120 cm', (x0 + .001, min(x0 + tile - .001, 2.62)),
                (y0 + .001, min(y0 + tile - .001, 7.12)), (-.02, 0), floor, .0008)
    box('Teto', (-5.6, 2.7), (-3.95, 7.2), (CEIL, CEIL + .16), ceiling, 0)
    box('Parede leste', (2.55, 2.71), (-3.95, 4.5), (0, CEIL), plaster, 0)
    box('Parede sul', (-5.55, 2.71), (-3.95, -3.79), (0, CEIL), plaster, 0)
    box('Parede da cozinha', (-3.25, 2.55), (4.35, 4.50), (0, CEIL), plaster, 0)
    box('Parede lateral da copa', (-3.25, -3.10), (4.50, 7.05), (0, CEIL), plaster, .004)
    # Esquadrias: parede oeste inteira e fundo da copa.
    for y in (-3.76, -2.55, -1.34, -.13, 1.08, 2.29, 3.50, 4.71, 5.92, 6.98):
        box('Montante da esquadria', (-5.45, -5.37), (y - .028, y + .028), (0, 2.50), frame)
    for z in ((0, .05), (2.45, 2.52)):
        box('Trilho da esquadria', (-5.47, -5.36), (-3.8, 7.0), z, frame)
    box('Verga da varanda', (-5.55, -5.35), (-3.9, 7.1), (2.52, CEIL), plaster, 0)
    for x in (-5.38, -4.25, -3.17):
        box('Montante do fundo', (x - .028, x + .028), (7.0, 7.08), (0, 2.50), frame)
    for z in ((0, .05), (2.45, 2.52)):
        box('Trilho do fundo', (-5.4, -3.2), (6.99, 7.09), z, frame)
    box('Verga do fundo', (-5.4, -3.2), (6.99, 7.1), (2.52, CEIL), plaster, 0)
    # Rodapés e perfil preto no teto.
    box('Rodapé leste', (2.527, 2.55), (-3.79, 3.73), (0, .085), walnut_h)
    box('Rodapé sul', (-5.35, 2.55), (-3.79, -3.767), (0, .085), walnut_h)
    box('Perfil de luz no teto', (-3.1, -.75), (3.335, 3.36), (CEIL - .012, CEIL - .0005), frame, .001)
    # Forro rebaixado sobre a bancada e o armário.
    box('Sanca sobre a bancada', (-3.25, -.72), (3.92, 4.35), (2.40, CEIL), ceiling, .002)
    box('Sanca sobre o armário', (-.72, 2.55), (3.735, 4.35), (2.56, CEIL), ceiling, .002)
    for x, y in ((-.15, 2.9), (1.25, 2.9), (-4.3, 4.4), (1.2, .4), (-1.2, .3), (-1.6, -2.4), (.9, -2.4)):
        disc('Aro do spot', (x, y, CEIL - .008), .052, .008, frame)
        disc('Spot aceso', (x, y, CEIL - .011), .032, .004, led_soft, .001)


# ---------------------------------------------------------------- bancada
def base_cabinets():
    box('Caixa da bancada', (-3.22, -.72), (3.775, 4.33), (.10, .70), walnut_h, .002)
    box('Rodapé recuado da bancada', (-3.21, -.73), (3.82, 4.32), (0, .10), black, .002)
    # Frentes: gaveta, forno sob o cooktop e portas sob a pia.
    for x0, x1 in ((-3.22, -2.78), (-2.78, -2.74)):
        box('Frente estreita', (x0 + .002, x1 - .002), (3.735, 3.757), (.10, .84), walnut_v, .0025, 'v')
    box('Gaveta sob o forno', (-2.738, -2.062), (3.735, 3.757), (.10, .235), walnut_h, .0025)
    for x0, x1 in ((-2.06, -1.62), (-1.62, -1.17), (-1.17, -.72)):
        box('Porta da bancada', (x0 + .002, x1 - .002), (3.735, 3.757), (.10, .84), walnut_v, .0025, 'v')
    box('Perfil puxador', (-3.22, -.72), (3.762, 3.775), (.842, .868), black, .001)
    # Tampo de travertino com recorte da cuba.
    z = (.87, .905)
    box('Tampo · esquerda', (-3.25, -1.28), (3.71, 4.33), z, stone, .003, offset=(.1, .3))
    box('Tampo · direita', (-.80, -.72), (3.71, 4.33), z, stone, .003, offset=(2.07, .3))
    box('Tampo · frente da cuba', (-1.28, -.80), (3.71, 3.83), z, stone, .002, offset=(.1, .3))
    box('Tampo · fundo da cuba', (-1.28, -.80), (4.17, 4.33), z, stone, .002, offset=(.1, .3))
    # Cuba de embutir.
    box('Cuba · fundo', (-1.275, -.805), (3.835, 4.165), (.715, .725), steel, .002)
    for x in ((-1.282, -1.268), (-.812, -.798)):
        box('Cuba · lateral', x, (3.832, 4.168), (.72, .884), steel, .004)
    for y in ((3.828, 3.842), (4.158, 4.172)):
        box('Cuba · frente e fundo', (-1.275, -.805), y, (.72, .884), steel, .004)
    disc('Válvula da cuba', (-1.04, 4.0, .725), .04, .006, black)
    # Frontão de travertino até a sanca.
    box('Frontão de travertino', (-3.25, -.72), (4.32, 4.352), (.905, 2.40), stone, .001, offset=(.55, .05))


def oven():
    x0, x1 = -2.738, -2.062
    box('Forno · corpo', (x0, x1), (3.742, 3.776), (.24, .838), steel, .003)
    box('Forno · porta de vidro', (x0 + .025, x1 - .025), (3.732, 3.743), (.27, .705), black_glass, .004)
    box('Forno · painel', (x0 + .025, x1 - .025), (3.734, 3.743), (.732, .822), black_glass, .002)
    box('Forno · visor', (-2.455, -2.345), (3.7325, 3.7345), (.766, .79), emissive('Visor', (1, .55, .2), .8), 0)
    for x in (-2.62, -2.18):
        co.pipe('Forno · botão', [(x, 3.735, .777), (x, 3.712, .777)], .016, steel)
    co.pipe('Forno · puxador', [(x0 + .07, 3.695, .675), (x1 - .07, 3.695, .675)], .009, steel)
    for x in (x0 + .11, x1 - .11):
        co.pipe('Forno · suporte', [(x, 3.70, .675), (x, 3.735, .675)], .006, steel)


def cooktop():
    z = .905
    box('Cooktop · mesa de inox', (-2.86, -1.98), (3.785, 4.265), (z, z + .012), steel, .005)
    for x, y, r in ((-2.67, 4.13, .047), (-2.67, 3.93, .036), (-2.42, 4.04, .062),
                    (-2.17, 4.13, .036), (-2.17, 3.93, .047)):
        disc('Queimador · base', (x, y, z + .012), r * 1.25, .008, black)
        disc('Queimador · coroa', (x, y, z + .02), r, .012, bronze)
        disc('Queimador · tampa', (x, y, z + .032), r * .7, .007, iron)
    for x0, x1 in ((-2.82, -2.555), (-2.55, -2.29), (-2.285, -2.02)):
        top = (z + .046, z + .058)
        for y in (3.855, 4.205):
            box('Grelha · travessa', (x0, x1), (y - .006, y + .006), top, iron, .003)
        for x in (x0 + .006, (x0 + x1) / 2, x1 - .006):
            box('Grelha · haste', (x - .006, x + .006), (3.855, 4.205), top, iron, .003)
        box('Grelha · centro', (x0, x1), (4.034, 4.046), top, iron, .003)
        for x in (x0 + .006, x1 - .006):
            for y in (3.855, 4.205):
                box('Grelha · pé', (x - .006, x + .006), (y - .006, y + .006), (z + .01, z + .048), iron, .002)
    for i in range(5):
        disc('Cooktop · botão', (-2.58 + i * .08, 3.815, z + .012), .016, .022, black, .005)


def pot(at):
    x, y, z = at
    co.soften(co.lathe('Panela · corpo', [(0, 0), (.115, 0), (.132, .006), (.140, .03), (.142, .108),
                       (.147, .116), (.143, .121), (0, .121)], enamel, at))
    co.soften(co.lathe('Panela · tampa', [(0, .122), (.144, .122), (.146, .128), (.130, .141),
                       (.08, .158), (.03, .165), (0, .166)], enamel, at))
    co.soften(co.lathe('Panela · pegador', [(0, .163), (.016, .165), (.014, .176), (.028, .183),
                       (.026, .193), (0, .195)], brass, at))
    for s in (-1, 1):
        co.pipe('Panela · alça', co.smooth_path([(x + s * .137, y - .045, z + .095), (x + s * .185, y - .03, z + .1),
                (x + s * .185, y + .03, z + .1), (x + s * .137, y + .045, z + .095)]), .008, enamel)


def hood():
    box('Coifa · corpo em bronze', (-3.02, -1.88), (3.90, 4.335), (1.585, 2.40), bronze, .006, 'v')
    box('Coifa · moldura inferior', (-3.02, -1.88), (3.90, 4.335), (1.55, 1.583), steel, .004)
    box('Coifa · filtro', (-2.93, -1.97), (3.98, 4.26), (1.544, 1.552), black, .001)
    box('Coifa · fita LED', (-2.90, -2.0), (4.275, 4.295), (1.542, 1.551), led, 0)
    area('Coifa · luz', (-2.45, 4.17, 1.535), (0, .22, -1), 7, (1, .60, .30), .86, .12)


def tap():
    z = .905
    x, y = -.93, 4.235
    disc('Torneira · base', (x, y, z), .029, .012, brass)
    disc('Torneira · corpo', (x, y, z + .01), .021, .115, brass)
    path = co.smooth_path([(x, y, z + .12), (x, y, z + .30), (x - .012, y - .018, z + .385),
                           (x - .05, y - .075, z + .425), (x - .095, y - .14, z + .395),
                           (x - .112, y - .165, z + .325), (x - .112, y - .165, z + .28)], 14)
    co.pipe('Torneira · bica alta', path, .0125, brass)
    disc('Torneira · bico', (x - .112, y - .165, z + .195), .019, .09, brass, .004)
    disc('Torneira · aerador', (x - .112, y - .165, z + .186), .015, .01, black)
    co.pipe('Torneira · eixo', [(x + .018, y, z + .085), (x + .055, y, z + .085)], .014, brass)
    co.pipe('Torneira · alavanca', [(x + .052, y, z + .085), (x + .078, y - .01, z + .165)], .006, brass)


def board(name, x, width, height, handle, depth_y, mat):
    """Tábua com cabo e furo, apoiada no frontão."""
    outline = []
    r = .035
    w = width / 2
    for cx, cz, start in ((w - r, r, -90), (w - r, height - r, 0)):
        outline += [(cx + r * cos(math.radians(start + 15 * i)), cz + r * sin(math.radians(start + 15 * i)))
                    for i in range(7)]
    outline += [(.027, height + .012), (.026, height + handle * .55)]
    outline += [(.038 * cos(math.radians(a)), height + handle + .038 * sin(math.radians(a)))
                for a in range(-30, 211, 20)]
    outline += [(-.026, height + handle * .55), (-.027, height + .012)]
    for cx, cz, start in ((-w + r, height - r, 90), (-w + r, r, 180)):
        outline += [(cx + r * cos(math.radians(start + 15 * i)), cz + r * sin(math.radians(start + 15 * i)))
                    for i in range(7)]
    n = len(outline)
    verts = [(px, -.011, pz) for px, pz in outline] + [(px, .011, pz) for px, pz in outline]
    faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
    faces += [(i, i + n, (i + 1) % n + n, (i + 1) % n) for i in range(n)]
    uv = [tuple((verts[i][2] + x, verts[i][0]) for i in face) for face in faces]
    obj = co.mesh(name, verts, faces, mat, uv, flat=True)
    mod = obj.modifiers.new('Borda lixada', 'BEVEL')
    mod.width, mod.segments = .005, 3
    obj.location = (x, depth_y, .908)
    obj.rotation_euler = (math.radians(-7), 0, 0)
    disc_obj = disc(name + ' · furo', (0, 0, 0), .011, .028, black)
    disc_obj.rotation_euler = (math.radians(90 - 7), 0, 0)
    tilt = Matrix.Rotation(math.radians(-7), 3, 'X')
    disc_obj.location = Vector((x, depth_y, .908)) + tilt @ Vector((0, .014, height + handle))


def boards():
    board('Tábua grande', -1.44, .235, .36, .12, 4.235, walnut_v)
    board('Tábua pequena', -1.305, .17, .29, .10, 4.195, tinted(walnut_v, 'Nogueira clara', (1.25, 1.15, 1.0)))


def utensils():
    x, y = -1.74, 4.17
    co.soften(co.lathe('Pote de utensílios', [(0, 0), (.062, 0), (.068, .006), (.07, .15), (.071, .165),
                       (.065, .167), (.062, .155), (.06, .02), (0, .02)], ceramic_white, (x, y, .906)))
    rng = random.Random(5)
    spoon = tinted(walnut_v, 'Madeira das colheres', (1.5, 1.28, 1.0))
    for i, (dx, dy) in enumerate(((-.052, .012), (-.018, -.025), (.022, .02), (.055, -.008))):
        top = Vector((x + dx * 1.25, y + dy, .906 + .27 + rng.uniform(-.015, .03)))
        co.leg('Cabo de colher', (x - dx * .3, y - dy * .3, .93), top, .0055, .007, spoon)
        head = sphere('Concha de colher', (0, 0, 0), .027, spoon, 1.45)
        head.scale.y = .36
        head.location = top + Vector((dx * .12, 0, .028))
        head.rotation_euler = (0, math.atan2(dx, .25), rng.uniform(-.4, .4))


def bottles():
    for x, y, h, r, mat in ((-1.99, 4.22, .30, .033, oil), (-1.90, 4.17, .255, .037,
                            co.material('Vinagre balsâmico', (.025, .012, .006), .07))):
        co.soften(co.lathe('Garrafa', [(0, 0), (r * .9, 0), (r, .008), (r, h * .60), (r * .82, h * .70),
                           (r * .36, h * .79), (r * .34, h * .94), (r * .42, h * .95), (r * .42, h * .965),
                           (0, h * .965)], mat, (x, y, .906)))
        disc('Rolha', (x, y, .906 + h * .962), r * .36, .027, black, .003)
        co.lathe('Rótulo', [(r * 1.012, h * .2), (r * 1.012, h * .45)], MAT['paper'], (x, y, .906))


def shelf():
    box('Prateleira em bronze', (-1.86, -.72), (4.08, 4.322), (1.755, 1.79), bronze, .003)
    box('Prateleira · fita LED', (-1.82, -.76), (4.285, 4.305), (1.748, 1.756), led, 0)
    area('Prateleira · luz', (-1.29, 4.25, 1.74), (0, .18, -1), 4.2, (1, .60, .30), 1.05, .05)


def amber_lamp(at):
    x, y, z = at
    disc('Luminária · base', at, .048, .018, brass, .004)
    n = [(0, .018), (.044, .018), (.058, .04), (.063, .09), (.058, .14), (.040, .163), (0, .167)]
    co.soften(co.lathe('Luminária · vidro canelado', n, amber, at, ribs=.07))
    disc('Luminária · tampa', (x, y, z + .164), .022, .014, brass, .004)
    data = bpy.data.lights.new('Luminária âmbar · luz', 'POINT')
    data.energy, data.color, data.shadow_soft_size = 2.2, (1, .50, .18), .09
    obj = link(bpy.data.objects.new(data.name, data))
    obj.location = (x, y - .10, z + .10)


# ---------------------------------------------------------------- ilha e banquetas
ISLAND_X = (-3.32, -1.02)
ISLAND_Y = (2.05, 2.97)


def island():
    x0, x1 = ISLAND_X
    y0, y1 = ISLAND_Y
    box('Ilha · tampo de travertino', (x0, x1), (y0, y1), (.865, .93), stone, .0035, offset=(.3, .1))
    box('Ilha · lateral cascata direita', (x1 - .065, x1), (y0, y1), (0, .8648), stone, .0035, offset=(.77, .36))
    box('Ilha · lateral cascata esquerda', (x0, x0 + .065), (y0, y1), (0, .8648), stone, .0035, offset=(.17, .71))
    box('Ilha · corpo em nogueira', (x0 + .065, x1 - .065), (y0 + .36, y1 - .03), (.09, .864), walnut_h, .002)
    box('Ilha · rodapé recuado', (x0 + .07, x1 - .07), (y0 + .40, y1 - .08), (0, .09), black, .002)
    width = (x1 - x0 - .13) / 4
    for i in range(4):
        a = x0 + .065 + i * width
        box('Ilha · painel frontal', (a + .002, a + width - .002), (y0 + .345, y0 + .359), (.10, .86),
            walnut_v, .002, 'v')
        box('Ilha · porta traseira', (a + .002, a + width - .002), (y1 - .028, y1 - .008), (.10, .835),
            walnut_v, .002, 'v')


def stool(x, y, yaw):
    """Banqueta com assento estofado, encosto curvo e estrutura de nogueira (olha para +Y)."""
    rot = Matrix.Rotation(yaw, 3, 'Z')

    def world(p):
        return rot @ Vector(p) + Vector((x, y, 0))

    seat = co.lathe('Banqueta · assento estofado', [(0, .595), (.17, .595), (.212, .601), (.228, .617),
                    (.231, .642), (.222, .668), (.196, .683), (.12, .692), (0, .695)], linen_stool)
    seat.scale.y = .90
    seat.location, seat.rotation_euler = (x, y, 0), (0, 0, yaw)
    co.soften(seat)
    base = co.lathe('Banqueta · aro de nogueira', [(0, .560), (.200, .560), (.212, .567), (.212, .596), (0, .596)],
                    walnut_h, planar=True)
    base.scale.y = .90
    base.location, base.rotation_euler = (x, y, 0), (0, 0, yaw)

    def backrest(u, v):
        s = 2 * u - 1
        angle = -pi / 2 + s * math.radians(76)
        a = v * TAU
        # Seção arredondada que afina nas pontas.
        end = max(0.0, 1 - abs(s) ** 10)
        taper = max(.02, end ** .5)
        c, d = cos(a), sin(a)
        radial = .028 * math.copysign(abs(c) ** .65, c) * taper
        height = (.108 - .018 * s * s) * math.copysign(abs(d) ** .6, d) * taper
        radius = .237 + radial
        return world((radius * cos(angle), radius * sin(angle) * .96 + .006, .878 - .012 * s * s + height))

    co.surface('Banqueta · encosto curvo', backrest, linen_stool, 56, 36, (.74, .52), reverse=True)
    legs = {}
    for key, sx, sy in (('fl', -1, 1), ('fr', 1, 1), ('bl', -1, -1), ('br', 1, -1)):
        foot, top = Vector((sx * .205, sy * .195, 0)), Vector((sx * .148, sy * .128, .575))
        legs[key] = (foot, top)
        co.leg('Banqueta · perna torneada', world(foot), world(top), .0145, .023, walnut_v)
    for sx in (-1, 1):
        a = Vector((sx * .150, -.130, .565))
        b = Vector((sx * .165, -.176, .86))
        co.leg('Banqueta · montante do encosto', world(a), world(b), .018, .013, walnut_v)

    def at_height(key, z):
        foot, top = legs[key]
        return world(foot.lerp(top, z / top.z))

    for a, b, z in (('fl', 'fr', .22), ('bl', 'br', .33), ('fl', 'bl', .31), ('fr', 'br', .31)):
        co.leg('Banqueta · travessa', at_height(a, z), at_height(b, z), .012, .012, walnut_v)
    co.pipe('Banqueta · protetor de latão', [at_height('fl', .236), at_height('fr', .236)], .0045, brass)


# ---------------------------------------------------------------- produto: portas de giro
CAB_X = (-.57, .79)
CAB_Z = (.09, 2.47)
SHELVES = (.56, 1.035, 1.51, 1.99)


def cabinet_body():
    x0, x1 = CAB_X
    z0, z1 = CAB_Z
    box('Armário · pilar esquerdo', (-.72, x0), (3.735, 4.34), (0, 2.56), walnut_v, .003, 'v')
    box('Armário · lateral direita', (x1, x1 + .025), (3.735, 4.34), (0, 2.56), walnut_v, .002, 'v')
    box('Armário · testeira', (x0, x1), (3.735, 4.34), (z1, 2.56), walnut_h, .002)
    box('Armário · base', (x0, x1), (3.755, 4.34), (0, z0 - .003), walnut_h, .002)
    interior = tinted(walnut_v, 'Nogueira do interior', (.90, .86, .80))
    width = (x1 - x0) / 3
    for i in range(3):
        box('Armário · fundo', (x0 + i * width, x0 + (i + 1) * width - .001), (4.28, 4.34), (z0, z1),
            interior, .001, 'v')
    for z in SHELVES:
        box('Armário · prateleira em alumínio', (x0, x1), (3.83, 4.28), (z - .022, z), frame, .002)
        box('Armário · tampo da prateleira', (x0 + .004, x1 - .004), (3.835, 4.278), (z, z + .004),
            walnut_h, .001)
    for z in (*SHELVES, z1 + .022):
        under = z - .022
        box('Armário · canal do LED', (x0 + .02, x1 - .02), (4.244, 4.268), (under - .009, under), frame, .001)
        box('Armário · fita LED', (x0 + .03, x1 - .03), (4.250, 4.262), (under - .012, under - .0085), led, 0)
        area('Armário · luz da prateleira', ((x0 + x1) / 2, 4.20, under - .02), (0, .20, -1),
             1.5, (1, .58, .27), x1 - x0 - .08, .03)
    # Luz frontal discreta para a louça aparecer através do vidro.
    for x in (x0 + .05, x1 - .05):
        area('Armário · luz lateral', (x, 3.83, 1.28), (-1 if x > 0 else 1, .75, 0), 1.1, (1, .64, .36), .03, 2.1)


def swing_doors():
    """Duas folhas de giro: perfil fino de alumínio, vidro fumê, puxadores e dobradiças."""
    x0, x1 = CAB_X
    z0, z1 = CAB_Z
    middle = (x0 + x1) / 2
    profile = .026
    for side, (a, b) in enumerate(((x0 + .004, middle - .0022), (middle + .0022, x1 - .004))):
        y = (3.730, 3.754)
        box('Porta · perfil montante', (a, a + profile), y, (z0, z1), frame, .0022, 'v')
        box('Porta · perfil montante', (b - profile, b), y, (z0, z1), frame, .0022, 'v')
        box('Porta · perfil travessa', (a + profile, b - profile), y, (z0, z0 + profile), frame, .0022)
        box('Porta · perfil travessa', (a + profile, b - profile), y, (z1 - profile, z1), frame, .0022)
        inner = (a + profile, b - profile)
        for bead_x in ((inner[0], inner[0] + .004), (inner[1] - .004, inner[1])):
            box('Porta · gaxeta', bead_x, (3.736, 3.744), (z0 + profile, z1 - profile), black, 0)
        for bead_z in ((z0 + profile, z0 + profile + .004), (z1 - profile - .004, z1 - profile)):
            box('Porta · gaxeta', inner, (3.736, 3.744), bead_z, black, 0)
        # Vidro como lâmina única, para o reflexo ficar limpo.
        points = [(inner[0], 3.739, z0 + profile), (inner[1], 3.739, z0 + profile),
                  (inner[1], 3.739, z1 - profile), (inner[0], 3.739, z1 - profile)]
        pane = co.mesh('Porta · vidro fumê 4 mm', points, [(0, 1, 2, 3)], tinted_glass, flat=True)
        pane.visible_shadow = False
        hx = b - .013 if side == 0 else a + .013
        box('Porta · puxador', (hx - .006, hx + .006), (3.697, 3.708), (.965, 1.235), steel, .0035)
        for z in (.995, 1.205):
            box('Porta · fixação do puxador', (hx - .004, hx + .004), (3.706, 3.731), (z - .006, z + .006),
                steel, .001)
        hinge_x = a - .001 if side == 0 else b + .001
        for z in (.34, 1.28, 2.22):
            co.pipe('Porta · dobradiça', [(hinge_x, 3.729, z - .035), (hinge_x, 3.729, z + .035)], .0042, frame)


def tall_units():
    """Torre de armários de nogueira à direita, com frentes lisas."""
    left = .817
    for i, (a, b) in enumerate(((left, 1.335), (1.34, 1.94), (1.945, 2.545))):
        box('Torre · caixa', (a, b), (3.757, 4.34), (.09, 2.56), walnut_h, .001)
        box('Torre · porta inferior', (a + .002, b - .002), (3.733, 3.756), (.093, 1.065), walnut_v, .0022, 'v',
            offset=(.2 + i * .13, .1 + i * .57))
        box('Torre · porta superior', (a + .002, b - .002), (3.733, 3.756), (1.069, 2.557), walnut_v, .0022, 'v',
            offset=(1.265 + i * .13, .1 + i * .57))
    box('Torre · rodapé', (.815, 2.545), (3.775, 4.33), (0, .09), walnut_h, .002)


# ---------------------------------------------------------------- louças
def plates(x, y, z, radius, count, mat=ceramic):
    radius *= 1.08
    for i in range(count):
        r = radius * (1 - .004 * (i % 3))
        co.lathe('Prato', [(0, 0), (r * .58, 0), (r * .66, .004), (r * .98, .015), (r, .018), (r * .975, .020),
                 (r * .90, .017), (r * .62, .0085), (0, .008)], mat, (x, y, z + i * .0135))


def bowls(x, y, z, radius, count, mat=ceramic, tall=1.0):
    radius *= 1.10
    r, h = radius, radius * .50 * tall
    for i in range(count):
        co.lathe('Cumbuca', [(0, 0), (r * .48, 0), (r * .55, .006), (r * .82, h * .36), (r * .97, h * .75),
                 (r, h), (r * .965, h * 1.02), (r * .935, h * .98), (r * .88, h * .70), (r * .68, h * .34),
                 (r * .35, h * .16), (0, h * .14)], mat, (x, y, z + i * h * .36))


def crockery():
    z = [s + .004 for s in SHELVES]
    bowls(-.25, 4.03, z[3], .188, 1, ceramic, 1.15)
    bowls(.38, 4.05, z[3], .098, 3, ceramic_white)
    bowls(.62, 4.07, z[3], .105, 4, ceramic)
    bowls(-.37, 4.05, z[2], .098, 3, ceramic)
    bowls(-.12, 4.01, z[2], .108, 4, ceramic_white)
    plates(.43, 4.04, z[2], .150, 5, ceramic_white)
    plates(-.34, 4.02, z[1], .135, 5, MAT['speckle'])
    bowls(-.055, 4.06, z[1], .082, 6, ceramic_white, 1.2)
    plates(.30, 4.04, z[1], .13, 6, ceramic)
    plates(.62, 4.06, z[1], .13, 5, ceramic)
    bowls(-.22, 4.03, z[0], .180, 3, ceramic_white)
    bowls(.45, 4.02, z[0], .120, 1, MAT['speckle'], 1.45)
    base = CAB_Z[0] + .002
    plates(-.24, 4.02, base, .162, 11, ceramic)
    bowls(.44, 4.02, base, .165, 4, ceramic)


def crockery_set():
    plates(-.20, 0, 0, .15, 8, ceramic)
    bowls(.13, .03, 0, .13, 4, ceramic_white)
    bowls(.38, -.04, 0, .095, 1, MAT['speckle'], 1.45)
    bowls(-.01, -.21, 0, .085, 3, ceramic)


# ---------------------------------------------------------------- decoração da ilha
def olive(x, y, z):
    co.lathe('Vaso de vidro', [(0, .006), (.066, .006), (.070, .012), (.066, .12), (.068, .29), (.074, .305)],
             clear_glass, (x, y, z))
    co.pipe('Borda do vaso', [(x + .074 * cos(i * TAU / 48), y + .074 * sin(i * TAU / 48), z + .305)
                              for i in range(48)], .0022, clear_glass, True)
    disc('Fundo do vaso', (x, y, z), .066, .012, clear_glass)
    greens = [co.leaf_material('Oliveira · verde acinzentado', [(.3, (.060, .082, .022)), (.7, (.17, .20, .075))]),
              co.leaf_material('Oliveira · verde seco', [(.3, (.095, .095, .020)), (.7, (.26, .23, .065))])]
    bark = co.material('Galho de oliveira', (.10, .075, .035), .7)
    rng = random.Random(77)
    for i in range(21):
        a = i * 2.39996 + rng.uniform(-.2, .2)
        radial = Vector((cos(a), sin(a) * .75, 0))
        reach = rng.uniform(.07, .40)
        height = rng.uniform(.46, .82) - reach * .35
        base = Vector((x - radial.x * .035, y - radial.y * .035, z + .025))
        tip = Vector((x, y, z + height)) + radial * reach
        path = co.smooth_path([base, Vector((x, y, z + .30)) + radial * .035,
                               Vector((x, y, z + height * .82)) + radial * reach * .55, tip], 14)
        co.pipe('Galho', path, .0022, bark)
        for k in range(16, len(path), 2):
            direction = (path[k] - path[k - 1]).normalized()
            side = direction.cross(Vector((0, 0, 1))).normalized()
            if side.length < .5:
                side = Vector((1, 0, 0))
            spin = Matrix.Rotation(rng.uniform(-1.2, 1.2), 3, direction)
            leaf_dir = (spin @ side) * (1 if k % 4 else -1) + direction * .9
            normal = Vector((rng.uniform(-.5, .5), rng.uniform(-1, .2), rng.uniform(.4, 1)))
            co.leaf('Folha de oliveira', path[k], leaf_dir, normal, rng.uniform(.065, .098),
                    rng.uniform(.018, .027), rng.choice(greens))


def fruit_bowl(x, y, z):
    co.soften(co.lathe('Fruteira de pedra', [(0, 0), (.095, 0), (.112, .006), (.155, .045), (.178, .092),
                       (.182, .122), (.174, .127), (.165, .120), (.155, .085), (.118, .042), (0, .032)],
                       MAT['speckle'], (x, y, z), organic=.008))
    rng = random.Random(11)
    spots = [(0, 0, .082)]
    spots += [(.075 * cos(i * TAU / 6), .075 * sin(i * TAU / 6), .086) for i in range(6)]
    spots += [(.128 * cos(i * TAU / 10 + .3), .128 * sin(i * TAU / 10 + .3), .112) for i in range(10)]
    spots += [(.062 * cos(i * TAU / 4 + .5), .062 * sin(i * TAU / 4 + .5), .135) for i in range(4)]
    spots += [(.0, .004, .152)]
    for dx, dy, dz in spots:
        fruit = sphere('Limão', (0, 0, 0), rng.uniform(.033, .038), lime, 1.12)
        fruit.location = (x + dx, y + dy, z + dz)
        fruit.rotation_euler = (rng.uniform(-1.4, 1.4), rng.uniform(-1.4, 1.4), 0)


PENDANT_Z = 1.935


def pendant():
    x0, x1, y = -3.08, -1.33, 2.50
    box('Pendente · perfil de bronze', (x0, x1), (y - .036, y + .036), (PENDANT_Z, PENDANT_Z + .058), bronze, .005)
    box('Pendente · difusor', (x0 + .012, x1 - .012), (y - .024, y + .024), (PENDANT_Z - .005, PENDANT_Z + .001),
        led, 0)
    for x in (x0 + .34, x1 - .34):
        co.pipe('Pendente · haste', [(x, y, PENDANT_Z + .05), (x, y, CEIL - .02)], .0065, bronze)
        disc('Pendente · canopla', (x, y, CEIL - .022), .045, .022, bronze)
    area('Pendente · luz', ((x0 + x1) / 2, y, PENDANT_Z - .012), (0, 0, -1), 16, (1, .64, .36), x1 - x0 - .06, .05)


# ---------------------------------------------------------------- vista da janela
def city_view():
    """Pintura panorâmica: céu, serra com mata, prédios em profundidade e arborização."""
    rng = np.random.default_rng(8)
    W, H = 6144, 1792
    radius, z0, z1, eye = 60.0, -32.0, 30.0, 1.5
    phi0, phi1 = -180.0, 15.0
    elevation = np.degrees(np.arctan((np.linspace(z0, z1, H) - eye) / radius)).astype(np.float32)
    phi = np.linspace(phi0, phi1, W).astype(np.float32)
    E = elevation[:, None]
    ppd = W / (phi1 - phi0)

    def mix(base, color, alpha):
        return base + (np.asarray(color, dtype=np.float32) - base) * alpha[:, :, None]

    # Céu
    t = np.clip(E / 22, 0, 1)
    sky = np.array([.93, .89, .82], np.float32) + (np.array([.36, .56, .86], np.float32) -
                                                   np.array([.93, .89, .82], np.float32)) * (t ** .7)[:, :, None]
    img = np.repeat(sky, W, axis=1)
    clouds = sum(value_noise(rng, (H, W), (c, c * 2)) * a for c, a in ((9, .55), (22, .28), (60, .12), (160, .05)))
    img = mix(img, (.98, .96, .93), np.clip((clouds - .50) * 3.2, 0, 1) * np.clip((E - 2) / 6, 0, 1) * .9)

    def profile(base, peaks, rough):
        line = np.full(W, base, np.float32)
        for center, height, width in peaks:
            line += height * np.exp(-((phi - center) / width) ** 2)
        for cells, amp in ((22, 1.0), (70, .38), (230, .13), (900, .05)):
            line += (value_noise(rng, (1, W), (1, cells))[0] - .5) * amp * rough
        return line

    forest = sum(value_noise(rng, (H, W), (c, c * 3)) * a for c, a in ((40, .3), (130, .35), (340, .35)))

    def mountain(line, dark, light, haze):
        nonlocal img
        alpha = np.clip((line[None, :] - E) * ppd * .5, 0, 1)
        depth = np.clip((line[None, :] - E) / 5, 0, 1)
        slope = value_noise(rng, (H, W), (26, 120))
        shade = np.clip((forest - .5) * 2.6 + (slope - .5) * 1.5 + .5, 0, 1)[:, :, None]
        color = np.asarray(dark, np.float32) + (np.asarray(light, np.float32) - np.asarray(dark, np.float32)) * shade
        mist = np.clip(haze + depth * .16, 0, 1)[:, :, None]
        color = color + (np.array([.74, .79, .82], np.float32) - color) * mist
        img = img + (color - img) * alpha[:, :, None]

    mountain(profile(-.2, ((-135, 1.8, 20), (-72, 1.2, 14), (-8, 1.8, 16)), .9),
             (.30, .38, .38), (.40, .48, .44), .58)
    mountain(profile(-2.3, ((-98, 5.2, 13), (-57, 6.4, 7.0), (-44, 3.4, 7), (-150, 3.5, 15)), .9),
             (.13, .21, .12), (.33, .42, .22), .22)

    def paint(x_a, x_b, e_a, e_b, color, alpha=1.0):
        c0, c1 = int((x_a - phi0) * ppd), int((x_b - phi0) * ppd)
        r0, r1 = np.searchsorted(elevation, (e_a, e_b))
        c0, c1 = max(c0, 0), min(c1, W)
        if c1 <= c0 or r1 <= r0:
            return
        region = img[r0:r1, c0:c1]
        region += (np.asarray(color, np.float32) - region) * alpha

    def trees(count, low, high, haze, size):
        for _ in range(count):
            cx, cy = rng.uniform(phi0, phi1), rng.uniform(low, high)
            r = rng.uniform(*size)
            c0, c1 = int((cx - r - phi0) * ppd), int((cx + r - phi0) * ppd) + 1
            r0, r1 = np.searchsorted(elevation, (cy - r, cy + r))
            c0, c1 = max(c0, 0), min(c1, W)
            if c1 - c0 < 2 or r1 - r0 < 2:
                continue
            dx = (phi[c0:c1] - cx)[None, :] / r
            dy = (elevation[r0:r1] - cy)[:, None] / (r * .8)
            alpha = np.clip((1 - dx * dx - dy * dy) * 3, 0, 1)
            lit = np.clip((dy - dx) * .5 + .45 + (rng.random(alpha.shape) - .5) * .7, 0, 1)[:, :, None]
            tone = rng.uniform(.8, 1.15)
            color = np.array([.10, .17, .07], np.float32) * tone + np.array([.22, .27, .10], np.float32) * lit
            color = color + (np.array([.74, .78, .79], np.float32) - color) * haze
            region = img[r0:r1, c0:c1]
            region += (color - region) * alpha[:, :, None]

    palette = ((.90, .88, .83), (.94, .93, .90), (.84, .79, .70), (.77, .62, .50), (.86, .86, .86),
               (.70, .72, .73), (.92, .87, .76))
    # Camadas do fundo para a frente: horizonte, quantidade, topos, base, largura, névoa.
    for count, tops, base, widths, haze, floor_step in (
            (190, (-4.0, -1.2), -9, (.7, 1.9), .52, .22),
            (120, (-6.2, -.5), -14, (1.2, 3.0), .30, .34),
            (60, (-10.5, .6), -26, (2.0, 4.4), .13, .55),
            (26, (-20.0, -10.0), -40, (3.5, 7.5), .03, .85)):
        trees(int(count * 7), base * .55 - 3, tops[0] + .8, haze, (widths[0] * .22, widths[0] * .6))
        for _ in range(count):
            x = rng.uniform(phi0, phi1)
            w = rng.uniform(*widths)
            top = rng.uniform(*tops)
            if rng.random() < .55:
                top -= rng.uniform(0, 3)
            color = np.array(palette[rng.integers(len(palette))], np.float32)
            air = np.array([.74, .79, .83], np.float32)
            front = color + (air - color) * haze
            side = color * .70 + (air - color * .70) * haze
            glass_color = np.array([.24, .31, .36], np.float32)
            window = glass_color + (air - glass_color) * haze
            split = x + w * rng.uniform(.62, .8)
            paint(x, split, base, top, front)
            paint(split, x + w, base, top, side)
            paint(x + w * .2, x + w * .48, top, top + floor_step * .9, side)
            paint(x - .04, x + w + .04, top - floor_step * .22, top, front * 1.05)
            columns = max(2, int(w / (floor_step * 1.15)))
            style = rng.integers(3)
            level = top - floor_step * 1.15
            while level > max(base, -29):
                if style == 0:
                    paint(x + w * .05, split - w * .05, level, level + floor_step * .46, window, .88)
                    paint(x + w * .05, split - w * .05, level - floor_step * .1, level, front * 1.08)
                else:
                    cell = (split - x) / columns
                    for i in range(columns):
                        tone = rng.uniform(.65, 1)
                        paint(x + cell * (i + .24), x + cell * (i + (.80 if style == 1 else .62)),
                              level, level + floor_step * .55, window, tone)
                paint(split + w * .04, x + w - w * .04, level, level + floor_step * .40, window, .72)
                level -= floor_step
    trees(1500, -33, -15, .02, (.7, 1.9))

    image = packed_image('Vista da cidade e da serra', img)
    mat = bpy.data.materials.new('Vista da varanda')
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    tex = nodes.new('ShaderNodeTexImage')
    tex.image, tex.extension = image, 'EXTEND'
    emit = nodes.new('ShaderNodeEmission')
    emit.inputs['Strength'].default_value = 1.0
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


def balcony():
    box('Laje da varanda', (-6.7, -5.47), (-3.9, 7.1), (-.22, -.02), floor, .003)
    box('Corrimão', (-6.66, -6.60), (-3.9, 7.1), (1.02, 1.065), frame, .004)
    box('Guarda-corpo · travessa', (-6.65, -6.61), (-3.9, 7.1), (.08, .11), frame, .002)
    for i in range(10):
        y = -3.85 + i * 1.21
        box('Guarda-corpo · montante', (-6.65, -6.61), (y - .018, y + .018), (-.02, 1.03), frame, .002)
    glass_rail = co.mesh('Guarda-corpo · vidro', [(-6.63, -3.85, .11), (-6.63, 7.05, .11), (-6.63, 7.05, 1.02),
                         (-6.63, -3.85, 1.02)], [(0, 1, 2, 3)], window_glass, flat=True)
    glass_rail.visible_shadow = False


def curtains():
    cloth = boucle.copy()
    cloth.asset_clear()
    cloth.name = 'Linho translúcido da cozinha'
    nodes, links = cloth.node_tree.nodes, cloth.node_tree.links
    output = next(n for n in nodes if n.type == 'OUTPUT_MATERIAL')
    mix = nodes.new('ShaderNodeMixShader')
    mix.inputs[0].default_value = .36
    links.new(principled(cloth).outputs[0], mix.inputs[1])
    translucent = nodes.new('ShaderNodeBsdfTranslucent')
    translucent.inputs[0].default_value = (.86, .74, .57, 1)
    links.new(translucent.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], output.inputs[0])
    for start, end in ((-3.74, -2.75), (-.40, .30)):
        def fold(u, v, a=start, b=end):
            y = a + (b - a) * u
            wave = sin(y * 62 + (.3 + u) * sin(v * 4))
            return (-5.25 + (.035 + .018 * (1 - v)) * wave + .02 * sin(y * 21 + v * 2), y, .02 + 2.48 * v)
        co.surface('Cortina wave', fold, cloth, 150, 24, (end - start, 2.48))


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


def hanging_plant(group, label, x, front_edge, shelf_z, scale=1, yaw=0):
    """Jiboia na prateleira, com os ramos caindo à frente da borda."""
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
    """Copa junto à varanda e sala de estar integrada (peças aprovadas da sala)."""
    dining_group = collection('Copa')
    table = Vector((-4.25, 4.15, 0))
    place(dining_group, 'moveis/mesa-de-jantar', 'Mesa da copa', table, 0, .95)
    chair_fabric = tinted(boucle, 'Bouclé das cadeiras da copa', (.98, .92, .84))
    for index, angle in enumerate((35, 150, 232, 318)):
        a = math.radians(angle)
        at = table + Vector((cos(a), sin(a), 0)) * .72
        for obj in place(dining_group, 'moveis/cadeira-de-jantar', f'Cadeira da copa {index + 1}', at, a - pi / 2):
            for slot in obj.material_slots:
                if slot.material and slot.material.name.startswith('Couro'):
                    slot.link = 'OBJECT'
                    slot.material = chair_fabric
    top = .95 * .781
    place(dining_group, 'decoracao/vaso-redondo-canelado', 'Copa · vaso', (-4.30, 4.13, top), 0, .85)
    place(dining_group, 'decoracao/arranjo-de-ramos', 'Copa · ramos', (-4.30, 4.13, top + .02), 1.1, .75)
    place(dining_group, 'decoracao/tigela-de-nogueira', 'Copa · tigela', (-3.98, 4.05, top), 0, .8)

    living = collection('Sala de estar integrada')
    rug_obj = build_into(living, box, 'Tapete da sala', (-3.55, .25), (-3.25, -.45), (.001, .016), rug, .006,
                         offset=(0, 0))
    del rug_obj
    build_into(living, box, 'Passadeira de juta', (.62, 2.35), (.15, 3.18), (.001, .014), rug, .005, offset=(.4, .2))
    sofa = place(living, 'moveis/sofa-de-boucle', 'Sofá de bouclé', (-1.75, -.98, .016), 0)
    del sofa
    place(living, 'moveis/mesa-de-centro-redonda', 'Mesa de centro', (-1.65, -2.18, .016), .35)
    place(living, 'decoracao/arranjo-de-ramos', 'Centro · ramos', (-1.88, -2.08, .389), .6, .85)
    place(living, 'decoracao/livros-em-tons-terrosos', 'Centro · livros', (-1.52, -2.35, .389), .22)
    place(living, 'decoracao/bandeja-de-travertino', 'Centro · bandeja', (-1.32, -2.08, .389), -.35)
    # A estante foi modelada de frente para o sul; aqui ela fica na parede sul.
    shelf_x, shelf_y = -1.55, -3.53
    place(living, 'produtos-elegance/estante-evidence', 'Estante Evidence', (shelf_x, shelf_y, 0), pi)
    levels = (.475, 1.030, 1.585, 2.140)
    for path, dx, level, scale in (
            ('decoracao/livros-em-tons-terrosos', -1.12, 0, 1.2), ('decoracao/vaso-de-gres-pintado', -.15, 0, 1.45),
            ('decoracao/livros-em-azul-e-areia', .92, 0, 1.15), ('decoracao/vaso-redondo-canelado', -1.0, 1, 1.4),
            ('decoracao/livros-em-azul-e-areia', .05, 1, 1.05), ('decoracao/tigela-de-nogueira', 1.0, 1, 1.6),
            ('decoracao/livros-em-tons-terrosos', -.75, 2, 1.2), ('decoracao/vaso-de-gres-pintado', .75, 2, 1.3),
            ('decoracao/vaso-de-gres-pintado', .02, 3, 1.35), ('decoracao/tigela-de-nogueira', .98, 3, 1.3),
            ('decoracao/livros-em-azul-e-areia', -.98, 3, 1.1)):
        place(living, path, 'Estante · objeto', (shelf_x + dx, shelf_y, levels[level]), pi, scale)
    framed_print(living, 'Quadro da sala', (.75, -3.765, 1.55), pi)
    place(living, 'decoracao/ficus-de-piso', 'Ficus da sala', (.55, -3.15, 0), 2.2, 1.05)
    place(living, 'decoracao/ficus-de-piso', 'Ficus da copa', (-4.95, 6.35, 0), -.5, 1.0)
    place(living, 'decoracao/ficus-de-piso', 'Ficus da varanda', (-4.88, 1.65, 0), .7, .82)
    # Parede leste: ripado de nogueira, aparador e quadro.
    for i in range(20):
        y = -.10 - i * .078
        build_into(living, box, 'Ripa de nogueira', (2.49, 2.55), (y - .016, y + .016), (.086, CEIL),
                   walnut_v, .003, 'v')
    place(living, 'moveis/mesa-de-apoio-retangular', 'Aparador', (2.20, 1.15, 0), pi / 2)
    place(living, 'decoracao/vaso-de-gres-pintado', 'Aparador · vaso', (2.22, 1.40, .46), 0, 1.35)
    place(living, 'decoracao/livros-em-tons-terrosos', 'Aparador · livros', (2.20, .92, .46), 1.45)
    framed_print(living, 'Quadro do aparador', (2.525, 1.15, 1.52), -pi / 2)

    decor = collection('Decoração da cozinha')
    hanging_plant(decor, 'Jiboia da prateleira', -1.55, 4.08, 1.79, .92)
    place(decor, 'decoracao/livros-em-tons-terrosos', 'Livros da prateleira', (-1.10, 4.20, 1.79), 0, .8)
    build_into(decor, amber_lamp, (-.86, 4.19, 1.79))

    bpy.data.batch_remove([o for group in loaded.values() for o in group])


# ---------------------------------------------------------------- montagem
shell = collection('Arquitetura')
build_into(shell, architecture)
build_into(shell, balcony)
build_into(shell, curtains)
build_into(collection('Vista da janela'), city_view)

kitchen = collection('Cozinha')
build_into(kitchen, base_cabinets)
build_into(kitchen, tall_units)
piece('Forno de embutir inox', 'arquitetura', kitchen, oven, view=(.5, -2, .45))
piece('Cooktop a gás de cinco bocas', 'arquitetura', kitchen, cooktop, view=(.7, -1.5, 1.4))
piece('Coifa de bronze', 'arquitetura', kitchen, hood, view=(1, -2, .35))
piece('Torneira gourmet de latão', 'arquitetura', kitchen, tap, view=(.4, -2, .55))
build_into(kitchen, shelf)
piece('Ilha de travertino com cascata', 'moveis', kitchen, island, view=(1.2, -1.8, 1.05))
for number, (sx, sy, syaw) in enumerate(((-1.62, 1.90, .10), (-2.31, 1.93, -.07), (-2.98, 1.91, .04))):
    if number == 0:
        piece('Banqueta alta curva', 'moveis', kitchen, lambda: stool(0, 0, 0), view=(1.1, -1.5, .75))
        for obj in pieces['Banqueta alta curva'].objects:
            obj.matrix_world = Matrix.Translation((sx, sy, 0)) @ Matrix.Rotation(syaw, 4, 'Z') @ obj.matrix_basis
    else:
        build_into(kitchen, stool, sx, sy, syaw)

product = collection('Produto Elegance · Portas de giro')
cabinet_objects = build_into(product, cabinet_body) + build_into(product, swing_doors)
pieces['Armário com portas de giro'] = lib.Piece('Armário com portas de giro', 'produtos-elegance',
                                                tuple(cabinet_objects), None, (.45, -2, .35))
build_into(collection('Louças do armário'), crockery)

props = collection('Objetos da cozinha')
piece('Vaso de vidro com ramos de oliveira', 'decoracao', props, lambda: olive(-2.13, 2.52, .93), view=(.4, -2, .45))
piece('Fruteira com limões', 'decoracao', props, lambda: fruit_bowl(-1.68, 2.40, .93), view=(.6, -1.6, 1.1))
piece('Tábuas de corte em nogueira', 'decoracao', props, boards, view=(.25, -2, .35))
piece('Panela esmaltada', 'decoracao', props, lambda: pot((-2.42, 4.04, .963)), view=(.5, -1.8, .9))
build_into(props, utensils)
build_into(props, bottles)
piece('Pendente linear de bronze', 'iluminacao', collection('Pendente'), pendant,
      mount=(-2.205, 2.50, CEIL), view=(.55, -2, .12))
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
    area('Varanda · luz do entardecer', (-5.20, 1.3, 1.45), (1, 0, -.16), 230, (1, .85, .66), 6.8, 2.3)
    area('Copa · janela do fundo', (-4.3, 6.85, 1.4), (0, -1, -.1), 55, (1, .88, .72), 1.9, 2.2)
    area('Preenchimento da cozinha', (-.7, 1.7, 2.74), (-.1, .35, -1), 26, (1, .74, .50), 1.7, 1.1)
    area('Preenchimento da sala', (-.9, -1.5, 2.74), (0, 0, -1), 34, (1, .76, .54), 2.2, 1.6)
    area('Rebatida quente', (2.2, .2, 1.9), (-1, .45, -.25), 14, (1, .72, .48), 1.4, 1.2)
    for x, y, power in ((-.15, 2.9, 14), (1.25, 2.9, 12), (-4.3, 4.4, 14), (1.2, .4, 10),
                        (-1.2, .3, 8), (-1.6, -2.4, 12), (.9, -2.4, 14)):
        data = bpy.data.lights.new('Spot de teto', 'SPOT')
        data.energy, data.color = power * 2.2, (1, .72, .46)
        data.spot_size, data.spot_blend, data.shadow_soft_size = math.radians(88), .85, .05
        obj = link(bpy.data.objects.new(data.name, data))
        obj.location = (x, y, CEIL - .03)
    sun = bpy.data.lights.new('Sol baixo', 'SUN')
    sun.energy, sun.angle, sun.color = 1.3, math.radians(4), (1, .72, .44)
    obj = link(bpy.data.objects.new(sun.name, sun))
    obj.rotation_euler = Vector((1, .22, -.42)).to_track_quat('-Z', 'Y').to_euler()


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


# Enquadramento calculado a partir da foto de referência (dist/assets/visita/cozinha.webp).
photo = new_camera('Foto', (0, .0, 1.48))
photo.rotation_euler = (pi / 2, 0, math.radians(12))
photo.data.lens, photo.data.sensor_width, photo.data.shift_y = 24, 36, -.075
panorama = new_camera('Panorama', (-.05, .85, 1.55))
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
scene.view_settings.exposure = .62
scene.render.resolution_percentage = 100
scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
scene.render.image_settings.file_format = 'WEBP'
scene.render.image_settings.color_mode = 'RGB'

bpy.context.preferences.filepaths.save_version = 0
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / 'blender' / 'cozinha-360.blend'), compress=True)
print('Cena montada:', len(scene.objects), 'objetos', flush=True)
if args.only == 'montar':
    sys.exit(0)


def export_library():
    """Grava as peças novas na biblioteca, como ativos com miniatura."""
    group = collection('Exportação')
    created = build_into(group, crockery_set)
    pieces['Conjunto de louças de cerâmica'] = lib.Piece('Conjunto de louças de cerâmica', 'decoracao',
                                                         tuple(created), None, (.4, -1.6, 1.1))
    studio = lib.stage()
    studio[0].view_settings.view_transform = 'AgX'
    studio[0].view_settings.exposure = -.5
    studio[0].cycles.samples = 24
    studio[0].render.resolution_x = studio[0].render.resolution_y = 384
    thumbs = Path(tempfile.gettempdir()) / 'elegance-cozinha-360' / 'miniaturas'
    thumbs.mkdir(parents=True, exist_ok=True)
    for name, item in pieces.items():
        print('EXPORTANDO', name, flush=True)
        lib.write_piece(item, LIBRARY, studio, thumbs / (lib.slug(name) + '.png'))


if args.only == 'biblioteca':
    export_library()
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

draft_dir = Path(tempfile.gettempdir()) / 'elegance-cozinha-360'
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
            ('armario', (.35, 1.7, 1.40), (.10, 3.9, 1.25), 32),
            ('bancada', (-.9, 2.9, 1.65), (-1.9, 4.3, 1.15), 22),
            ('banquetas', (-.55, .55, 1.25), (-2.0, 2.1, .70), 35),
            ('janela', (-.3, 1.4, 1.55), (-5.4, 3.6, 1.35), 24),
            ('sala', (.2, 1.2, 1.60), (-2.0, -2.8, .9), 20)]:
        camera = new_camera(name, at)
        camera.data.lens = lens
        camera.rotation_euler = (Vector(target) - Vector(at)).to_track_quat('-Z', 'Y').to_euler()
        render(camera, (900, 600), name + '.webp', 20)
    sys.exit(0)

if args.only in (None, 'foto'):
    render(photo, (960, 540) if args.draft else (1920, 1080), 'cozinha-foto.webp', 20 if args.draft else 48)
if args.only in (None, 'pano'):
    render(panorama, (1536, 768) if args.draft else (8192, 4096), 'cozinha.webp',
           12 if args.draft else 20, 6_000_000)
    if not args.draft:
        mobile = bpy.data.images.load(str(out / 'cozinha.webp'))
        mobile.scale(4096, 2048)
        mobile.filepath_raw = str(out / 'cozinha-4096.webp')
        mobile.file_format = 'WEBP'
        mobile.save()
