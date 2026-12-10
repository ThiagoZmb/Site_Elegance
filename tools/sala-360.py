"""Build and render the Elegance living room with Blender 5.2.
blender -b -Y --factory-startup --python-exit-code 1 --python tools/sala-360.py -- --draft
Omit --draft for delivery. Pass --assets to point at the scratchpad.
"""
import argparse
import math
from pathlib import Path
import random
import sys
import tempfile

import bpy
from mathutils import Matrix, Vector

parser = argparse.ArgumentParser()
parser.add_argument('--assets', type=Path, default=Path.home() /
                    'AppData/Local/Temp/claude/s/653321769814/scratchpad')
parser.add_argument('--draft', action='store_true')
parser.add_argument('--cpu', action='store_true')
parser.add_argument('--only', choices=('foto', 'pano'))
parser.add_argument('--tag', default='preview')
args = parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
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


def pbr(name, package, tint, repeat=(1, 1, 1), uv=False, detail=.001):
    mat = surface(name, tint)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    p = nodes.get('Principled BSDF')
    tc = nodes.new('ShaderNodeTexCoord')
    mapping = nodes.new('ShaderNodeVectorMath')
    mapping.operation = 'MULTIPLY'
    mapping.inputs[1].default_value = repeat
    links.new(tc.outputs['UV' if uv else 'Generated'], mapping.inputs[0])
    for channel in ('Color', 'Roughness', 'NormalGL'):
        path = args.assets / 'tex' / package / f'{package}_2K-JPG_{channel}.jpg'
        tex = nodes.new('ShaderNodeTexImage')
        tex.image = bpy.data.images.load(str(path), check_existing=True)
        links.new(mapping.outputs[0], tex.inputs[0])
        if not uv:
            tex.projection = 'BOX'
            tex.projection_blend = .12
        if channel == 'Color':
            color = nodes.new('ShaderNodeMixRGB')
            color.blend_type = 'MULTIPLY'
            color.inputs[0].default_value = 1
            color.inputs[2].default_value = (*tint, 1)
            links.new(tex.outputs[0], color.inputs[1])
            links.new(color.outputs[0], p.inputs['Base Color'])
        else:
            tex.image.colorspace_settings.name = 'Non-Color'
            if channel == 'Roughness':
                floor = nodes.new('ShaderNodeMath')
                floor.operation = 'MAXIMUM'
                floor.inputs[1].default_value = .43
                links.new(tex.outputs[0], floor.inputs[0])
                links.new(floor.outputs[0], p.inputs['Roughness'])
            else:
                bump = nodes.new('ShaderNodeBump')
                bump.inputs['Distance'].default_value = detail
                links.new(tex.outputs[0], bump.inputs['Height'])
                links.new(bump.outputs[0], p.inputs['Normal'])
    return mat


plaster = pbr('Reboco cal quente', 'PaintedPlaster017', (.76,.64,.52), (2,2,2))
ceiling = surface('Teto marfim', (.72,.67,.59))
stone = pbr('Porcelanato acetinado', 'Marble012', (.58,.50,.42), (3,3,3))
walnut = pbr('Nogueira acabinada', 'Wood049', (.48,.29,.16), (1,.52,.52))
wallwood = pbr('Painel folheado', 'Wood049', (.60,.39,.24), (.68,.4,.81))
black = surface('Alumínio preto microtexturizado', (.026,.022,.018), .29, .73)
bronze = surface('Latão escovado', (.31,.148,.056), .30, .72)
led = surface('Difusor LED 2700 K', (1,.54,.22), .35, emission=5)
rug = pbr('Trama de juta', 'Fabric030', (.72,.51,.28), (1.45,1.7,1), detail=.0017)
linen = pbr('Bouclé creme', 'Fabric030', (.88,.76,.60), (8,8,8), uv=True, detail=.002)
linen.node_tree.nodes.get('Principled BSDF').inputs['Sheen Weight'].default_value = .35
for material, lift in [(linen,.53),(rug,.27)]:
    nodes, links = material.node_tree.nodes, material.node_tree.links
    base = nodes.get('Principled BSDF').inputs['Base Color']
    old = base.links[0].from_socket
    tint = nodes.new('ShaderNodeMixRGB')
    tint.blend_type = 'SCREEN'
    tint.inputs[0].default_value = lift
    tint.inputs[2].default_value = (.66,.46,.25,1)
    links.new(old,tint.inputs[1])
    links.new(tint.outputs[0],base)


def finish(obj, mat, edge=0):
    obj.data.materials.append(mat)
    if edge:
        mod = obj.modifiers.new('Raios de fabricação', 'BEVEL')
        mod.width, mod.segments = edge, 3
        obj.modifiers.new('Normais ponderadas', 'WEIGHTED_NORMAL')
    return obj


def slab(name, center, size, mat, edge=.004):
    bpy.ops.mesh.primitive_cube_add(size=1, location=center)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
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
            for slot in obj.material_slots:
                if 'fringe' not in slot.material.name:
                    slot.link = 'OBJECT'
                    slot.material = material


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
curtain = pbr('Linho translúcido', 'Fabric030', (.92,.79,.62), (2,8,1), uv=True)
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
            uv.append((u,v))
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


def vine(x, y, z, length):
    model('ceramic_vase_02',(x,y,z),.145)
    leaf = [surface('Folha acetinada', c, .43) for c in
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
                 [(0,1,2),(1,3,2),(1,4,3),(0,5,1),(1,5,4)],rng.choice(leaf))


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
throw = pbr('Manta de linho', 'Fabric030', (.67,.52,.36), (3,5,1), uv=True, detail=.003)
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
        uv.append((u,v))
        if i and j:
            n = j*(cols+1)+i
            faces.append((n-cols-2,n-cols-1,n,n-1))
cloth = mesh('Manta sobre o braço',points,faces,throw,uv)
for face in cloth.data.polygons:
    face.use_smooth = True
cloth.modifiers.new('Espessura do tecido','SOLIDIFY').thickness = .0025

model('sofa_03',(-2.33,-.36,.011),(2.70,.98,.93),yaw=math.pi/2,material=linen)
ochre = pbr('Almofada em linho caramelo','Fabric030',(.74,.39,.16),(2,2,2),uv=True)
model('throw_pillows_01',(-2.245,-.61,.445),(.43,.44,.205),yaw=-.10,
      tilt=1.32,match='pillow01',material=ochre)
slab('Tapete de juta',(-.91,-.65,.009),(3.83,2.98,.017),rug,.008)
model('coffee_table_round_01',(-.51,-.49,.018),(1.28,1.28,.395),material=walnut)
model('potted_plant_04',(-.72,-.37,.413),.29)
books(-.31,-.58,.413)
model('wooden_bowl_01',(-.18,-.29,.413),.055)
model('round_wooden_table_01',(-1.80,1.86,0),(1.26,1.26,.76))
for x,y,a in [(-2.59,1.83,-math.pi/2),(-.99,1.83,math.pi/2),(-1.8,1.04,0),(-1.8,2.63,math.pi)]:
    model('dining_chair_02',(x,y,0),.88,yaw=a)
model('potted_plant_04',(-1.80,1.86,.76),.30)
model('potted_plant_02',(2.53,-2.24,0),.93)
model('modern_coffee_table_01',(1.72,-2.67,0),(1.20,.50,.46))
model('ceramic_vase_03',(1.58,-2.67,.46),.34)


def cylinder(name, at, radius, depth, mat):
    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=radius, depth=depth, location=at)
    obj = bpy.context.object
    obj.name = name
    return finish(obj,mat,.0015)


# Framed mineral relief and veneered entrance on the reverse of the room.
paper = pbr('Papel de algodão', 'PaintedPlaster017', (.82,.73,.60), (1,1,1))
art_colors = [surface('Pigmento mineral',c) for c in
              ((.54,.42,.31),(.36,.26,.18),(.65,.53,.40))]
for x,z,width,height in [(-1.35,1.59,.70,.96),(.55,1.61,1.10,.80)]:
    y = 2.935 if x < 0 else -2.975
    side = -1 if x < 0 else 1
    slab('Moldura de nogueira',(x,y,z),(width,.035,height),walnut)
    slab('Papel',(x,y+side*.021,z),(width-.044,.006,height-.044),paper,.001)
    for k,mat in enumerate(art_colors):
        h = height*(.19+.108*k)
        line = [(x+width*(i/40-.5)*.825,y+side*(.026+.001*k),
                 z-height*.37) for i in (0,40)]
        line += [(x+width*(i/40-.5)*.825,y+side*(.026+.001*k),
                  z+h-height*.22+.028*math.sin(i*.19+k)+.011*math.cos(i*.69+k))
                 for i in range(40,-1,-1)]
        mesh('Relevo pigmentado',line,[tuple(range(len(line)))],mat)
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


def render(kind, pos, size, filename, target=None):
    camera = bpy.data.cameras.new(kind)
    obj = bpy.data.objects.new(kind, camera)
    scene.collection.objects.link(obj)
    obj.location = pos
    if target:
        obj.rotation_euler = (Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()
        camera.lens = 24
    else:
        obj.rotation_euler = (math.pi/2,0,0)
        camera.type = 'PANO'
        camera.panorama_type = 'EQUIRECTANGULAR'
    scene.camera = obj
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.cycles.samples = 10 if args.draft else (40 if target else 24)
    quality = 90
    path = out/filename
    scene.render.filepath = str(path)
    scene.render.image_settings.quality = quality
    print('Rendering', kind, size, scene.cycles.device, flush=True)
    try:
        bpy.ops.render.render(write_still=True)
    except RuntimeError:
        if scene.cycles.device != 'GPU':
            raise
        print('HIP render failed, retrying on CPU.', flush=True)
        scene.cycles.device = 'CPU'
        bpy.ops.render.render(write_still=True)
    while True:
        bpy.data.images['Render Result'].save_render(str(path), scene=scene)
        if target or path.stat().st_size < 4_000_000:
            break
        if quality <= 5:
            raise RuntimeError('WebP exceeded the 4 MB panorama budget.')
        quality -= 5
        scene.render.image_settings.quality = quality


if args.only != 'pano':
    render('Foto',(.10,-2.90,1.25),(768,432) if args.draft else (1920,1080),
           args.tag+'-foto.webp' if args.draft else 'sala-foto.webp',(-.41,2.87,1.13))
if args.only != 'foto':
    render('Panorama',(.63,-.09,1.62),(1152,576) if args.draft else (6144,3072),
           args.tag+'-pano.webp' if args.draft else 'sala.webp')




