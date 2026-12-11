"""Monta e renderiza o Corredor em 360° Elegance (Blender 5.2).

blender -b -Y --factory-startup --python-exit-code 1 --python tools/corredor-360.py -- --draft
Sem --draft gera os arquivos de entrega em dist/teste-360/.
--only montar | foto | pano | detalhes

Grava blender/corredor-360.blend. O painel de alumínio bronze com espelho e vidro
fumê, na parede do fundo, fica na coleção própria "Produto Elegance · Painel do
corredor" para ser trocado pelo produto real.

Medidas em metros. O corredor tem 14 x 1,05 m. X cresce de oeste para leste
(0 a 14). Y = 0 é a parede da sala e da cozinha (sul), Y = 1,05 é a parede dos
quartos e banheiros (norte). A câmera do panorama olha para +Y (longitude 0).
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
scene.name = 'Corredor 360°'

co.load_materials()
MAT = co.MAT
M = bpy.data.materials
wood = M['Nogueira acetinada']
floor_base = M['Porcelanato acetinado']

PANO_AT = (8.0, .525, 1.45)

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
    mat.name = 'Nogueira do corredor'
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    uv = nodes.new('ShaderNodeTexCoord')
    mapping = nodes.new('ShaderNodeMapping')
    mapping.inputs['Scale'].default_value = (1 / 2.9, 1 / 1.63, 1)
    links.new(uv.outputs['UV'], mapping.inputs['Vector'])
    tex = nodes.new('ShaderNodeTexImage')
    tex.image = image
    tex.extension = 'REPEAT'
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



# ---------------------------------------------------------------- materiais do corredor
walnut = reference_walnut((.210, .127, .092))
floor = tinted(floor_base, 'Porcelanato areia', (.93, .83, .70))
ceiling = co.material('Teto marfim', (.74, .68, .59), .8)
wall = co.grain(co.material('Reboco areia', (.53, .45, .35), .85), 380, .0008,
                [(.35, (.50, .42, .32)), (.65, (.56, .48, .37))])
frame = co.grain(co.material('Alumínio bronze escuro anodizado', (.022, .017, .013), .32, .85), 1500, .00003)
nickel = co.grain(co.material('Bronze acetinado da luminária', (.36, .27, .17), .28, 1.0), 900, .00003)
door_glass = glass('Vidro fumê bronze', (.56, .47, .38), .085, .012)
mirror = co.material('Espelho bronze', (.66, .55, .43), .018, 1.0)
backlight = emissive("Retroiluminação 2700 K", (1, .62, .30), 1.0)
led = emissive('LED 2700 K', (1, .55, .22), 6.5)
led_soft = emissive('LED 2700 K difuso', (1, .66, .36), 6)
dark = co.material('Fundo escuro do ripado', (.020, .014, .010), .8)
rug = co.grain(co.material('Tapete de juta', (.34, .25, .15), .97), 170, .008,
               [(.36, (.19, .135, .08)), (.64, (.33, .24, .145))])
rug_band = co.grain(co.material('Faixa do tapete', (.17, .115, .070), .97), 220, .004)
sala_glow = emissive('Janela da sala ao fundo', (1, .78, .52), 3.2)


def pane(name, corners, mat):
    obj = co.mesh(name, corners, [(0, 1, 2, 3)], mat, flat=True)
    obj.visible_shadow = False
    return obj


# ---------------------------------------------------------------- arquitetura
CL, W, CEIL = 14.0, 1.05, 2.60
MIDY = W / 2
DOOR_H = 2.12
DOORS = (('Quarto 1', 3.45, .90), ('Banheiro 1', 5.30, .80), ('Banheiro 2', 7.40, .80), ('Quarto 2', 9.60, .90))
SALA = (6.55, 7.85)                # abertura para a sala, parede sul
SALA_H = 2.30
SALA_BOX = (5.30, 9.30, -3.30)     # x0, x1, fundo (y) da sala vista pela abertura
LAMPS = (1.0, 3.1, 5.2, 7.3, 9.4, 11.5, 13.2)
RIPA_BAYS = ((.55, 4.15), (9.1, 13.4))   # ripado de nogueira na parede sul
RIPA_NORTE = ((4.02, 4.78), (5.85, 6.85), (7.95, 8.95))
rng = random.Random(21)


def architecture():
    box('Contrapiso', (-.4, CL + .4), (-.4, W + .4), (-.2, -.02), co.material('Rejunte', (.30, .23, .16), .8), 0)
    tile = 1.2
    n = int(math.ceil(CL / tile))
    for i in range(n):
        x0, x1 = i * tile, min((i + 1) * tile, CL)
        box('Porcelanato 120 cm', (x0 + .0012, x1 - .0012), (.0012, W - .0012), (-.02, 0), floor, .0008)
    box('Teto', (-.4, CL + .4), (-.4, W + .4), (CEIL, CEIL + .16), ceiling, 0)
    # Parede oeste e leste (fundos).
    box('Parede oeste', (-.16, 0), (-.16, W + .16), (0, CEIL), wall, 0)
    box('Parede leste', (CL, CL + .16), (-.16, W + .16), (0, CEIL), wall, 0)
    # Parede sul com a abertura da sala.
    box('Parede sul · antes da sala', (0, SALA[0]), (-.16, 0), (0, CEIL), wall, 0)
    box('Parede sul · depois da sala', (SALA[1], CL), (-.16, 0), (0, CEIL), wall, 0)
    box('Parede sul · verga da sala', SALA, (-.16, 0), (SALA_H, CEIL), wall, 0)
    # Parede norte com os vãos das portas.
    edge = 0.0
    for name, cx, width in DOORS:
        a, b = cx - width / 2, cx + width / 2
        box('Parede norte · trecho', (edge, a), (W, W + .16), (0, CEIL), wall, 0)
        box('Parede norte · verga', (a, b), (W, W + .16), (DOOR_H, CEIL), wall, 0)
        edge = b
    box('Parede norte · trecho', (edge, CL), (W, W + .16), (0, CEIL), wall, 0)
    box('Fecho atrás das portas', (0, CL), (W + .16, W + .2), (0, CEIL), wall, 0)
    # Rodapés de nogueira.
    box('Rodapé sul · oeste', (0, SALA[0] - .06), (0, .016), (0, .085), walnut, .002)
    box('Rodapé sul · leste', (SALA[1] + .06, CL), (0, .016), (0, .085), walnut, .002)
    edge = 0.0
    for name, cx, width in DOORS:
        a = cx - width / 2 - .075
        box('Rodapé norte', (edge, a), (W - .016, W), (0, .085), walnut, .002)
        edge = cx + width / 2 + .075
    box('Rodapé norte', (edge, CL), (W - .016, W), (0, .085), walnut, .002)
    # Luminárias de teto: aro de bronze e difusor aceso.
    for x in LAMPS:
        disc('Luminária · aro', (x, MIDY, CEIL - .012), .125, .012, nickel, .003)
        disc('Luminária · difusor', (x, MIDY, CEIL - .0135), .095, .004, led_soft, .001)
    # Friso de LED no encontro da parede sul com o teto.
    box('Friso de LED · sul', (.3, CL - .3), (.02, .045), (CEIL - .045, CEIL - .035), led, 0)
    # Tapete de juta com faixa escura.
    box('Tapete · base', (1.2, 12.8), (.17, .88), (.001, .009), rug, .003, offset=(0, 0))
    for y in (.20, .85):
        box('Tapete · faixa', (1.2, 12.8), (y - .015, y + .015), (.0095, .0105), rug_band, .001)


def ripado(x0, x1, north=False):
    """Painel ripado de nogueira, ripas verticais com fundo escuro (parede sul ou norte)."""
    s = -1 if north else 1
    base = W if north else 0

    def yy(a, b):
        return tuple(sorted((base + s * a, base + s * b)))

    box('Ripado · fundo escuro', (x0, x1), yy(0, .010), (.09, CEIL - .06), dark, 0)
    pitch = .052
    for i in range(int((x1 - x0) / pitch)):
        a = x0 + .006 + i * pitch
        box('Ripado · ripa de nogueira', (a, a + .032), yy(.010, .052), (.09, CEIL - .06), walnut, .0012, 'v',
            offset=(rng.uniform(0, 6), rng.uniform(0, 6)))
    box('Ripado · arremate inferior', (x0 - .01, x1 + .01), yy(0, .056), (.0, .09), walnut, .003,
        offset=(rng.uniform(0, 6), 0))
    box('Ripado · arremate superior', (x0 - .01, x1 + .01), yy(0, .056), (CEIL - .06, CEIL - .035), walnut, .003,
        offset=(rng.uniform(0, 6), 1))
    # Luz rasante que desenha as ripas.
    area('Ripado · luz rasante', ((x0 + x1) / 2, base + s * .09, CEIL - .08), (0, s * .12 * -1, -1), 7,
         (1, .62, .30), x1 - x0 - .2, .05)


def door(name, cx, width):
    """Batente e folha de nogueira no vão da parede norte."""
    a, b = cx - width / 2, cx + width / 2
    seed = random.Random(name)
    # Guarnição na face do corredor e batente dentro do vão.
    for x in (a - .07, b):
        box('Porta · guarnição', (x, x + .07), (W - .014, W), (0, DOOR_H + .07), walnut, .003, 'v',
            offset=(seed.uniform(0, 6), seed.uniform(0, 6)))
    box('Porta · guarnição superior', (a - .07, b + .07), (W - .014, W), (DOOR_H, DOOR_H + .07), walnut, .003,
        offset=(seed.uniform(0, 6), seed.uniform(0, 6)))
    for x in (a, b - .02):
        box('Porta · batente', (x, x + .02), (W, W + .075), (0, DOOR_H), walnut, .002, 'v')
    box('Porta · batente superior', (a, b), (W, W + .075), (DOOR_H - .02, DOOR_H), walnut, .002)
    # Folha de nogueira com veios verticais.
    box('Porta · folha de nogueira', (a + .02, b - .02), (W + .02, W + .06), (.012, DOOR_H - .02), walnut, .003, 'v',
        offset=(seed.uniform(0, 6), seed.uniform(0, 6)))
    # Friso de alumínio e maçaneta alavanca na face do corredor.
    hx = b - .09
    box('Porta · friso de alumínio', (a + .12, a + .132), (W + .012, W + .02), (.15, DOOR_H - .14), frame, .001, 'v')
    box('Porta · espelho da maçaneta', (hx - .022, hx + .022), (W + .006, W + .02), (.93, 1.11), frame, .004)
    co.pipe('Porta · pescoço da maçaneta', [(hx, W + .02, 1.02), (hx, W - .035, 1.02)], .0095, frame)
    box('Porta · maçaneta', (hx - .13, hx + .012), (W - .060, W - .038), (1.008, 1.034), frame, .006)


def wall_plaques():
    """Plaquetas de LED sobre cada porta indicando o ambiente (apenas a luz)."""
    for name, cx, width in DOORS:
        box('Porta · luz de balizamento', (cx - .12, cx + .12), (W - .012, W), (DOOR_H + .09, DOOR_H + .098), led, 0)
        area('Porta · luz sobre a guarnição', (cx, W - .15, DOOR_H + .085), (0, .1, -1), 1.4, (1, .62, .30), .30, .06)


# ---------------------------------------------------------------- abertura e vista da sala
def sala_view():
    """Passagem para a sala: guarnição de nogueira e um trecho da sala iluminada ao fundo."""
    a, b = SALA
    for x in (a - .075, b):
        box('Passagem · guarnição', (x, x + .075), (-.014, 0), (0, SALA_H + .075), walnut, .003, 'v',
            offset=(rng.uniform(0, 6), rng.uniform(0, 6)))
    box('Passagem · guarnição superior', (a - .075, b + .075), (-.014, 0), (SALA_H, SALA_H + .075), walnut, .003,
        offset=(rng.uniform(0, 6), rng.uniform(0, 6)))
    for x in (a, b - .02):
        box('Passagem · batente', (x, x + .02), (-.16, 0), (0, SALA_H), walnut, .002, 'v')
    box('Passagem · batente superior', (a, b), (-.16, 0), (SALA_H - .02, SALA_H), walnut, .002)
    x0, x1, y0 = SALA_BOX
    box('Sala · piso', (x0, x1), (y0, -.16), (-.02, 0), floor, 0)
    box('Sala · teto', (x0, x1), (y0, -.16), (CEIL, CEIL + .1), ceiling, 0)
    box('Sala · fundo', (x0 - .1, x1 + .1), (y0 - .1, y0), (0, CEIL), wall, 0)
    box('Sala · lateral oeste', (x0 - .1, x0), (y0, -.16), (0, CEIL), wall, 0)
    box('Sala · lateral leste', (x1, x1 + .1), (y0, -.16), (0, CEIL), wall, 0)
    wx = (x0 + x1) / 2
    for z in ((.95, .985), (2.115, 2.15)):
        box('Sala · janela travessa', (wx - 1.15, wx + 1.15), (y0 + .005, y0 + .05), z, frame, .002)
    for x in (wx - 1.15, wx - .38, wx + .38, wx + 1.15 - .035):
        box('Sala · janela montante', (x, x + .035), (y0 + .005, y0 + .05), (.95, 2.15), frame, .002)
    pane('Sala · luz da janela', [(wx - 1.15, y0 + .02, .985), (wx + 1.15, y0 + .02, .985),
                                  (wx + 1.15, y0 + .02, 2.115), (wx - 1.15, y0 + .02, 2.115)], sala_glow)
    area('Sala · luz', (wx, -1.7, CEIL - .06), (0, 0, -1), 60, (1, .76, .52), 2.0, 2.0)
    area('Sala · luz da janela', (wx, y0 + .5, 1.6), (0, 1, -.1), 38, (1, .84, .64), 2.3, 1.1)


# ---------------------------------------------------------------- produto: painel de alumínio, espelho e vidro
PANEL_Z = (.36, 2.36)
PANEL_Y = (.115, .935)


def panel():
    """Painel do fundo do corredor: perfil de alumínio bronze, espelho e vidro fumê sobre luz quente."""
    x = CL
    y0, y1 = PANEL_Y
    z0, z1 = PANEL_Z
    split = y0 + (y1 - y0) * .60
    box('Painel · fundo escuro', (x - .014, x - .004), (y0, y1), (z0, z1), dark, 0)
    for z in ((z0, z0 + .04), (z1 - .04, z1)):
        box('Painel · travessa de alumínio', (x - .062, x - .004), (y0, y1), z, frame, .003)
    for y, w in ((y0, .04), (y1 - .04, .04), (split - .012, .024)):
        box('Painel · montante de alumínio', (x - .062, x - .004), (y, y + w), (z0, z1), frame, .003, 'v')
    # Espelho (esquerda de quem olha) e vidro fumê sobre faixa retroiluminada.
    pane('Painel · espelho bronze', [(x - .036, y0 + .04, z0 + .04), (x - .036, split - .012, z0 + .04),
                                      (x - .036, split - .012, z1 - .04), (x - .036, y0 + .04, z1 - .04)], mirror)
    box('Painel · retroiluminação', (x - .020, x - .012), (split + .012, y1 - .04), (z0 + .04, z1 - .04), backlight, 0)
    pane('Painel · vidro fumê bronze', [(x - .036, split + .012, z0 + .04), (x - .036, y1 - .04, z0 + .04),
                                         (x - .036, y1 - .04, z1 - .04), (x - .036, split + .012, z1 - .04)],
         door_glass)
    # Prateleira de alumínio com vidro, a meia altura do vidro fumê.
    box('Painel · prateleira de alumínio', (x - .20, x - .004), (split + .012, y1 - .04), (1.13, 1.145), frame, .003)
    box('Painel · prateleira de vidro', (x - .19, x - .014), (split + .02, y1 - .05), (1.145, 1.152), door_glass, .001)
    # Luz do painel sobre o piso e o tapete.
    area('Painel · luz', (x - .05, MIDY, 2.34), (-.28, 0, -1), 6, (1, .60, .28), .8, .08)
    area('Painel · luz baixa', (x - .06, MIDY, .40), (-.35, 0, .3), 3, (1, .58, .26), .75, .06)


def furniture():
    """Aparador estreito de nogueira na parede sul, entre o ripado e a sala."""
    x0, x1 = 4.55, 5.75
    top = .78
    box('Aparador · tampo', (x0, x1), (0, .30), (top - .035, top), walnut, .005, offset=(1.3, .4))
    box('Aparador · gaveta', (x0 + .03, x1 - .03), (.20, .30), (top - .20, top - .036), walnut, .004,
        offset=(2.7, 1.1))
    for x in (x0 + .06, x1 - .06):
        box('Aparador · pé', (x - .012, x + .012), (.03, .05), (0, top - .035), frame, .003)
        box('Aparador · pé', (x - .012, x + .012), (.25, .27), (0, top - .035), frame, .003)
    box('Aparador · puxador', (x0 + .45, x1 - .45), (.30, .318), (top - .10, top - .088), frame, .003)
    box('Aparador · fita LED', (x0 + .06, x1 - .06), (.04, .056), (top - .22, top - .214), led, 0)
    area('Aparador · luz', ((x0 + x1) / 2, .08, top - .24), (0, 0, -1), 1.6, (1, .58, .27), x1 - x0 - .2, .05)
    area('Aparador · luz do quadro', ((x0 + x1) / 2, .26, 2.22), (0, -.55, -1), 5, (1, .72, .46), .6, .06)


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
    framed_print(decor, 'Quadro do aparador', (5.15, .028, 1.55), pi)
    place(decor, 'decoracao/vaso-de-gres-pintado', 'Aparador · vaso', (4.85, .15, .78), 0, 1.2)
    place(decor, 'decoracao/livros-em-tons-terrosos', 'Aparador · livros', (5.45, .15, .78), 1.45)
    place(decor, 'decoracao/arranjo-de-ramos', 'Aparador · ramos', (5.12, .15, .78), .8, .75)
    framed_print(decor, 'Quadro da parede sul', (8.5, .028, 1.52), pi)
    framed_print(decor, 'Quadro da parede norte', (12.2, W - .028, 1.52), 0)
    framed_print(decor, 'Quadro do fundo oeste', (.028, MIDY, 1.52), pi / 2)
    place(decor, 'decoracao/ficus-de-piso', 'Ficus do corredor', (.38, .85, 0), 2.1, .9)
    place(decor, 'decoracao/ficus-de-piso', 'Ficus da sala', (SALA_BOX[1] - .6, -.95, 0), .6, 1.0)
    place(decor, 'moveis/sofa-de-boucle', 'Sofa da sala', ((SALA_BOX[0] + SALA_BOX[1]) / 2, -2.45, 0), pi, 1.0)
    framed_print(decor, 'Quadro da sala', ((SALA_BOX[0] + SALA_BOX[1]) / 2, SALA_BOX[2] + .03, 1.5), pi)
    bpy.data.batch_remove([o for group in loaded.values() for o in group])


# ---------------------------------------------------------------- montagem
shell = collection('Arquitetura')
build_into(shell, architecture)
for x0, x1 in RIPA_BAYS:
    build_into(collection('Painel ripado sul %.1f' % x0, shell), ripado, x0, x1)
for x0, x1 in RIPA_NORTE:
    build_into(collection('Painel ripado norte %.1f' % x0, shell), ripado, x0, x1, True)
for name, cx, width in DOORS:
    build_into(collection('Porta · ' + name, shell), door, name, cx, width)
build_into(shell, wall_plaques)
build_into(collection('Passagem para a sala', shell), sala_view)
build_into(collection('Produto Elegance · Painel do corredor'), panel)
build_into(collection('09 · Circulação'), furniture)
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
    for x in LAMPS:
        spot('Luminária · luz', (x, MIDY, CEIL - .04), (0, 0, -1), 26, (1, .80, .60), 100)
    for i in range(0, 14, 2):
        fill = area('Preenchimento do corredor', (1.0 + i, MIDY, CEIL - .03), (0, 0, -1), 15, (1, .84, .68), 1.6, .5)
        fill.data.spread = math.radians(130)


for light in build_into(lights, lighting):
    # Luzes de apoio não aparecem como retângulos brancos no vidro nem no espelho.
    light.visible_glossy = False
world = bpy.data.worlds.new('Escuro')
scene.world = world
world.use_nodes = True
background = world.node_tree.nodes['Background']
background.inputs[0].default_value = (.76, .75, .76, 1)
background.inputs[1].default_value = .05


def new_camera(name, position, group=None):
    data = bpy.data.cameras.new(name)
    obj = bpy.data.objects.new(name, data)
    (group or scene.collection).objects.link(obj)
    obj.location = position
    return obj


photo = new_camera("Foto", (10.2, MIDY, 1.25))
photo.rotation_euler = (pi / 2, 0, -pi / 2)
photo.data.lens, photo.data.sensor_width = 30, 36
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

# Ângulos para o passeio 360°: longitude = atan2(dx, dy), latitude = atan2(dz, hypot(dx, dy)).
def angles(label, target):
    d = Vector(target) - Vector(PANO_AT)
    print('ANGULO', label, round(math.atan2(d.x, d.y), 2), round(math.atan2(d.z, math.hypot(d.x, d.y)), 2), flush=True)


angles('produto', (CL, MIDY, 1.36))
for name, cx, width in DOORS:
    angles('porta ' + name, (cx, W, 1.0))
angles('sala', ((SALA[0] + SALA[1]) / 2, 0, 1.0))

bpy.context.preferences.filepaths.save_version = 0
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / 'blender' / 'corredor-360.blend'), compress=True)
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

draft_dir = Path(tempfile.gettempdir()) / 'elegance-corredor-360'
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
            ('produto', (11.6, .5, 1.4), (14, .525, 1.3), 24),
            ('oeste', (11.2, .52, 1.4), (1, .8, 1.2), 20),
            ('sala', (7.2, .9, 1.4), (7.2, -3, 1.2), 22),
            ('portas', (6.0, .3, 1.5), (7.4, 1.05, 1.1), 20),
            ('ripado', (9.0, .8, 1.4), (11.5, 0, 1.2), 22)]:
        camera = new_camera(name, at)
        camera.data.lens = lens
        camera.rotation_euler = (Vector(target) - Vector(at)).to_track_quat('-Z', 'Y').to_euler()
        render(camera, (900, 600), name + '.webp', 20)
    sys.exit(0)

if args.only in (None, 'foto'):
    render(photo, (960, 540) if args.draft else (1920, 1080), 'corredor-foto.webp', 24 if args.draft else 64)
if args.only in (None, 'pano'):
    render(panorama, (1536, 768) if args.draft else (8192, 4096), 'corredor.webp',
           12 if args.draft else 20, 6_000_000)
    if not args.draft:
        mobile = bpy.data.images.load(str(out / 'corredor.webp'))
        mobile.scale(4096, 2048)
        mobile.filepath_raw = str(out / 'corredor-4096.webp')
        mobile.file_format = 'WEBP'
        mobile.save()
