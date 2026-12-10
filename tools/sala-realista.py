"""Build the room GLB, an editable Blender scene, and two baked-material previews.

blender -b -P tools/sala-realista.py -- dist/assets/showroom/sala.glb blender/sala-realista.blend
Add --draft for a quick lighting proof before baking.
"""
import math
import os
import random
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import bmesh
import bpy
import numpy as np
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from materiais_apartamento import criar_material, linear

args = sys.argv[sys.argv.index("--") + 1:]
glb_path, blend_path = (Path(value).resolve() for value in args[:2])
draft = "--draft" in args
rng = random.Random(211)
materials = {}


def xyz(x, y, z):
    return (x, -z, y)


def material(color, kind):
    key = color, kind
    if key not in materials:
        materials[key] = criar_material(color, kind)
        mat = materials[key]
        if kind == "madeira":
            for node in mat.node_tree.nodes:
                if node.bl_idname == "ShaderNodeVectorMath":
                    node.inputs[1].default_value = (.24, 4.2, 3.8)
                if node.bl_idname == "ShaderNodeValToRGB":
                    for element, factor in zip(node.color_ramp.elements, (.42, 1.53)):
                        element.color = (*(c * factor for c in mat.diffuse_color[:3]), 1)
            nodes = mat.node_tree.nodes
            noise = next(node for node in nodes if node.type == 'TEX_NOISE')
            ramp = next(node for node in nodes if node.type == 'VALTORGB')
            mat.node_tree.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        if kind == "tapete":
            for node in mat.node_tree.nodes:
                if node.type == 'VALTORGB':
                    for point, value in zip(node.color_ramp.elements, (.61, 1.27)):
                        point.color = (*(channel * value for channel in mat.diffuse_color[:3]),1)
                if node.type == 'TEX_WAVE':
                    node.inputs["Distortion"].default_value = .42
                    node.inputs["Scale"].default_value *= .73
    return materials[key]


def move(obj, collection):
    for previous in list(obj.users_collection):
        previous.objects.unlink(obj)
    collection.objects.link(obj)
    return obj


def mesh(name, points, faces, mat, collection, smooth=False):
    data = bpy.data.meshes.new(name)
    data.from_pydata([xyz(*point) for point in points], [], faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    collection.objects.link(obj)
    data.materials.append(mat)
    for polygon in data.polygons:
        polygon.use_smooth = smooth
    return obj


def slab(name, center, size, mat, edge=.005, collection=None):
    bpy.ops.mesh.primitive_cube_add(size=1, location=xyz(*center))
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = xyz(size[0], size[1], -size[2])
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if edge:
        bevel = obj.modifiers.new("Arestas arredondadas", "BEVEL")
        bevel.width = edge
        bevel.segments = 3
        bpy.ops.object.modifier_apply(modifier=bevel.name)
        normal = obj.modifiers.new("Normais ponderadas", "WEIGHTED_NORMAL")
        bpy.ops.object.modifier_apply(modifier=normal.name)
    obj.data.materials.append(mat)
    return move(obj, collection or furniture)


def line(name, points, radius, mat):
    curve = bpy.data.curves.new(name, 'CURVE')
    curve.dimensions = '3D'
    curve.bevel_depth = radius
    curve.bevel_resolution = 1
    spline = curve.splines.new('POLY')
    spline.points.add(len(points) - 1)
    for cp, point in zip(spline.points, points):
        cp.co = (*xyz(*point), 1)
    obj = bpy.data.objects.new(name, curve)
    furniture.objects.link(obj)
    obj.data.materials.append(mat)
    select([obj])
    bpy.ops.object.convert(target='MESH')
    return bpy.context.object


def vessel(name, x, z, base, r, h, mat, flutes=0, rings=None):
    rings = rings or [(0,.02), (0,.54), (.025,.60), (.16,.86), (.35,1),
                      (.55,.98), (.72,.78), (.85,.51), (.94,.44), (1,.46),
                      (1,.35), (.92,.33), (.80,.35), (.76,.02)]
    steps = 48
    points = []
    for height, width in rings:
        for i in range(steps):
            angle = math.tau * i / steps
            radius = r * width * (1 + flutes * math.cos(angle * 12))
            points.append((x + radius * math.cos(angle), base + h * height,
                           z + radius * math.sin(angle)))
    faces = [(j*steps+i, (j+1)*steps+i, (j+1)*steps+(i+1)%steps, j*steps+(i+1)%steps)
             for j in range(len(rings)-1) for i in range(steps)]
    return mesh(name, points, faces, mat, furniture, smooth=True)


def book(x, y, z, width, depth, height, tint, upright=False):
    cover = material(tint, "tecido")
    paper = material("#d2c1a6", "cerâmica")
    if upright:
        slab("Livro · lombada", (x, y+height/2, z+depth/2), (width,height,.014), cover, .002)
        slab("Livro · miolo", (x,y+height/2,z), (width-.006,height-.009,depth-.012), paper,.002)
        for side in (-1, 1):
            slab("Livro · capa", (x+side*(width/2-.002),y+height/2,z),(.004,height,depth),cover,.001)
        for level in (.14,.77,.81):
            slab("Livro · filete dourado", (x,y+height*level,z+depth/2+.008),
                 (width*.68,.003,.001), material("#c6a775","cerâmica"), .0003)
    else:
        slab("Livro · miolo", (x,y+height/2,z), (width-.016,height-.008,depth-.014), paper,.002)
        for layer in (y+.002, y+height-.002):
            slab("Livro · capa", (x,layer,z),(width,.004,depth),cover,.001)
        slab("Livro · lombada", (x,y+height/2,z+depth/2),(width,height,.009),cover,.002)


def hanging_plant(x, y, z, scale):
    vessel("Vaso da jiboia", x,z,y,.104*scale,.14*scale,material("#958470","pedra"))
    greens = [material(color,"folha") for color in ("#485626","#647640","#354925","#72824a")]
    stem = material("#706449","folha")
    for strand in range(10):
        angle = 2.4 * strand
        length = scale * (.10 + .074 * strand)
        points = []
        for i in range(10):
            t = i / 9
            offset = scale * (.07 + .17 * math.sin(t*2))
            points.append((x+math.cos(angle)*offset+.045*math.sin(t*7),
                           y+.13*scale+.06*math.sin(t*4)-length*t*t,
                           z+math.sin(angle)*offset+.19*t*scale))
        line("Jiboia · haste",points,.0021,stem)
        for i,(px,py,pz) in enumerate(points[1:]):
            a = angle + i * 2.2
            ux,uz = math.cos(a),math.sin(a)
            span = scale * rng.uniform(.082,.148)
            vertices = [(px,py,pz)]
            for t,w in ((.20,.80),(.43,1),(.72,.66)):
                for side in (-1,0,1):
                    width = side*w*span*.37
                    vertices.append((px+ux*span*t-uz*width,
                                     py+span*(.21*math.sin(t*3)-.65*t)-abs(width)*.33,
                                     pz+uz*span*t+ux*width))
            vertices.append((px+ux*span,py-span*.72,pz+uz*span))
            faces = [(0,1,2),(0,2,3),(1,4,5,2),(2,5,6,3),
                     (4,7,8,5),(5,8,9,6),(7,10,8),(8,10,9)]
            mesh("Jiboia · folha",vertices,faces,greens[(i+strand)%4],furniture,True)


def select(objects):
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]


def area(name, at, aim, power, color, width, height):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = power
    data.color = color
    data.shape = "RECTANGLE"
    data.size = width
    data.size_y = height
    obj = bpy.data.objects.new(name, data)
    studio.objects.link(obj)
    obj.location = xyz(*at)
    obj.rotation_euler = (Vector(xyz(*aim)) - obj.location).to_track_quat('-Z','Y').to_euler()
    return obj


bpy.ops.wm.open_mainfile(filepath=str(ROOT / "blender/apartamento-elegance.blend"))
bpy.context.preferences.view.language = 'en_US'
furniture = next(c for c in bpy.data.collections if c.name.startswith("01"))
original = list(furniture.objects)
for obj in list(bpy.context.scene.objects):
    if obj not in original:
        bpy.data.objects.remove(obj, do_unlink=True)
studio = bpy.data.collections.new("Iluminação e enquadramento · fora do GLB")
bpy.context.scene.collection.children.link(studio)
for obj in original:
    if obj.name.startswith(("Estante · capa", "Estante · peça", "Estante · folhagem", "Manta · dobras")) or obj.name.endswith(("cúpula", "difusor")):
        bpy.data.objects.remove(obj, do_unlink=True)
        continue
    group = obj.get("grupo_showroom", 0)
    if group == 7 or obj.name.startswith("Sala · pendente"):
        obj.name = "alto_" + obj.name
    if obj.name.startswith("Sala · cortina"):
        obj.data.materials.clear()
        curtain = material("#ddd0b9", "tecido")
        curtain = curtain.copy()
        curtain.name = "Cortina"
        obj.data.materials.append(curtain)
    if group == 5:
        obj.name = "led_" + obj.name
    if obj.name.startswith(("Estante · prateleira", "Mesa de centro", "Sala · aparador", "Aparador · frente")):
        obj.data.materials.clear()
        obj.data.materials.append(material("#69492f" if obj.name.startswith("Estante") else "#694a35", "madeira"))
    if obj.name.startswith("Sofá") and not obj.name.startswith(("Sofá · pé", "Sofá · estrutura")):
        obj.data.materials.clear()
        obj.data.materials.append(material("#c3ae92", "tecido"))

    if obj.name.startswith(("Sala · tapete", "Tapete")):
        obj.data.materials.clear()
        obj.data.materials.append(material("#9b805f" if obj.name.startswith("Sala") else "#795d40", "tapete"))
    if obj.name.startswith("Almofada · canela"):
        obj.data.materials.clear()
        obj.data.materials.append(material("#876044", "tapete"))
    if obj.name.startswith(("alto_Sala · painel", "alto_Painel · ripa")):
        obj.data.materials.clear()
        obj.data.materials.append(material("#947861" if "ripa" in obj.name else "#896b54","madeira"))
    if obj.name.startswith("Estante · montante"):
        obj.data.materials.clear()
        obj.data.materials.append(material("#3a3531","metal"))

# Fix open surface winding before the light bake.
for obj in furniture.objects:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(obj.data)
    bm.free()

oak = material("#694a34","madeira")
charcoal = material("#3a3531","metal")
linen = material("#bea689","tecido")
stone = material("#c3aa8d","pedra")
for left, right in ((3.265,4.421),(4.466,5.63)):
    middle = (left+right)/2
    slab("Evidence · armário inferior",(middle,.167,5.80),(right-left-.012,.225,.447),oak,.006)
    slab("Evidence · frente de porta",(middle,.165,6.027),(right-left-.026,.198,.022),oak,.004)
    slab("Evidence · travessa superior",(middle,2.164,6.001),(right-left,.025,.036),charcoal,.003)
    for y in (.239,.739,1.249,1.759):
        slab("alto_Evidence · fundo em linho",(middle,y+.22,5.574),(right-left,.455,.023),linen,.003)
for i,tint in enumerate(("#ad9072","#d1ba93","#87725a","#ad8978","#b7ad9b")):
    book(3.86+i*.049,1.249,5.832,.045,.19,.195+(i%3)*.029,tint,True)
for x,y,z in ((3.58,.739,5.83),(5.31,1.249,5.79),(5.22,1.759,5.83),(3.82,.284,5.85)):
    for i,tint in enumerate(("#9e8367","#c8b49a","#7b6854")):
        book(x+.012*i,y+.034*i,z,.25-.026*i,.161,.034,tint)
vessel("Evidence · cerâmica canelada",3.67,5.87,.739,.137,.215,stone,.085)
vessel("Evidence · cerâmica torneada",4.75,5.84,1.759,.131,.202,stone)
vessel("Evidence · grés fumado",4.17,5.87,1.249,.083,.113,material("#635045","pedra"))
vessel("Evidence · garrafa esmaltada",5.42,5.79,.739,.078,.225,stone)
vessel("Evidence · cuia de madeira",4.82,5.84,1.249,.134,.083,oak,
       rings=[(0,.03),(0,.40),(.18,.61),(.63,.9),(1,1),(1,.94),(.52,.76),(.15,.34),(.15,.02)])
brass = material("#a97e51","metal")
for x,y,z,r in ((4.72,2.07,7.47,.215),(5.24,2.19,7.74,.163)):
    vessel("alto_Pendente · disco de bronze",x,z,y-.078,r,.100,brass,
           rings=[(0,.94),(.06,.995),(.13,1),(.67,1),(.81,.97),(.99,.36),(1,.04)])
    vessel("alto_Pendente · difusor",x,z,y-.079,r*.94,.005,material("#f7d69d","cerâmica"),
           rings=[(0,.003),(0,.89),(.15,.99),(1,1)])
hanging_plant(3.51,1.759,5.81,1)
hanging_plant(4.91,.739,5.83,.70)
for obj in [piece for piece in furniture.objects if piece.name.startswith("Sofá · assento")]:
    center = sum((obj.matrix_world @ vertex.co for vertex in obj.data.vertices), Vector()) / len(obj.data.vertices)
    inverse = obj.matrix_world.inverted()
    points = []
    for i in range(97):
        angle = math.tau*i/96
        direction = Vector((math.cos(angle),math.sin(angle),0))
        hit, position, _, _ = obj.ray_cast(inverse @ (center+direction), inverse.to_3x3() @ -direction)
        if hit:
            point = obj.matrix_world @ position + direction*.0012
            points.append((point.x,point.z,-point.y))
    line("Sofá · vivo do assento",points,.0019,material("#aa9479","tecido"))
arm = max((obj for obj in furniture.objects if obj.name.startswith("Sofá · braço")),
          key=lambda obj: max(-(obj.matrix_world @ v.co).y for v in obj.data.vertices))
arm_inverse = arm.matrix_world.inverted()
throw_points = []
across, along = 37, 30
for i in range(across):
    t = i/(across-1)
    for j in range(along):
        u = j/(along-1)
        x = 2.78+.62*t
        folds = (.009 + .015*u) * math.sin(t*34+u*4)
        z = 9.26+.358*u+folds*.45
        height = .678-.335*max(0,(u-.49)/.51)**1.28+folds
        hit, point, _, _ = arm.ray_cast(arm_inverse @ Vector(xyz(x,1.1,z)),
                                       arm_inverse.to_3x3() @ Vector((0,0,-1)))
        if hit:
            height = max(height, (arm.matrix_world @ point).z + .014 + abs(folds)*.34)
        throw_points.append((x,height,z))
throw_faces = [(a,a+1,a+along+1,a+along) for i in range(across-1)
               for j in range(along-1) for a in (i*along+j,)]
mesh("Manta · tecido sobre o braço",throw_points,throw_faces,material("#b89c78","tapete"),furniture,True)
for i in range(0,across,2):
    x,y,z = throw_points[i*along+along-1]
    line("Manta · franja",[(x,y,z),(x+.006,y-.043-rng.random()*.018,z+.009)],.0015,linen)

for branch in range(7):
    angle = branch * 2.40
    dx, dz = math.cos(angle), math.sin(angle)
    reach = .070 + .010 * branch
    length = .10 + rng.random()*.16
    start = (5.207,.671,7.882)
    tip = (start[0]+dx*reach,start[1]+length,start[2]+dz*reach)
    line("Mesa · ramo de eucalipto",[start,tip],.0015,material("#716547","folha"))
    for level in (.56,.74,.91):
        for side in (-1,1):
            u = (tip[0]-start[0])*level
            v = (tip[2]-start[2])*level
            x,y,z = start[0]+u,start[1]+length*level,start[2]+v
            sx,sz = dx*.027-side*dz*.035,dz*.027+side*dx*.035
            vertices = [(x,y,z),(x+sx*.45-dz*.013,y+.013,z+sz*.45+dx*.013),
                        (x+sx,y+.024,z+sz),(x+sx*.51+dz*.013,y+.013,z+sz*.51-dx*.013),
                        (x+sx*.50,y+.022,z+sz*.50)]
            green = material("#74804e" if side == 1 else "#596d46","folha")
            mesh("Mesa · folha de eucalipto",vertices,
                 [(0,1,4),(1,2,4),(2,3,4),(3,0,4)],green,furniture,True)
# Studio geometry reproduces the key light openings and receives indirect light.
plaster = material("#d6c5af","parede")
floor_mat = material("#c3b39e","pedra")
floor = slab("Piso de referência",(5.31,-.054,7.57),(6.24,.10,4.82),floor_mat,.008,studio)
back = slab("Parede de referência",(5.30,1.27,5.111),(6.24,2.59,.11),plaster,0,studio)
ceiling = slab("Forro de referência",(5.26,2.545,7.52),(6.22,.10,4.7),plaster,0,studio)
window_mat = material("#5a4d40","metal")
for x in (2.5,3.69,4.92,6.11):
    slab("Janela · montante",(x,1.27,9.8),(.039,2.42,.062),window_mat,.002,studio)
for y in (.09,2.44):
    slab("Janela · travessa",(4.31,y,9.8),(3.66,.055,.062),window_mat,.002,studio)
for z in (5.33,6.25,8.19,9.77):
    slab("Varanda · montante",(2.207,1.25,z),(.054,2.46,.038),window_mat,.002,studio)
for y in (.12,1.02,2.46):
    slab("Varanda · travessa",(2.207,y,7.55),(.054,.044,4.43),window_mat,.002,studio)
# Grout lines stay in the reference scene.
grout = material("#ab9a85","pedra")
for x in [2.42+.78*i for i in range(8)]:
    slab("Junta do piso",(x,-.0035,7.57),(.004,.001,4.81),grout,0,studio)
for z in [5.32+.77*i for i in range(6)]:
    slab("Junta do piso",(5.31,-.0035,z),(6.23,.001,.004),grout,0,studio)
area("Janela · céu difuso",(4.12,1.91,9.91),(4.8,.5,6.65),320,(.84,.91,1),3.45,2.16)
area("Varanda · luz natural",(2.02,1.48,7.44),(4.45,.75,7.42),225,(1,.91,.79),4.10,2.15)
area("Rebatimento da sala",(7.90,2.32,8.81),(4.39,.78,6.21),53,(1,.89,.75),2.5,1.55)
area("Luz difusa sobre o linho",(3.50,1.90,8.04),(2.69,1.73,9.39),10,(.96,.92,.83),1.2,.85).data.spread = math.radians(84)
for y in (.69,1.20,1.71,2.14):
    for x in (3.821,5.026):
        area("Evidence · luz linear",(x,y-.019,5.74),(x,y-.18,5.61),8,(1,.55,.20),1.125,.009).data.spread = math.radians(96)
for x,y,z in ((4.72,1.936,7.47),(5.24,2.056,7.74)):
    area("Pendente · luz quente",(x,y,z),(x,0,z),13,(1,.65,.32),.26,.26)

scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.world = bpy.data.worlds.new("Céu de referência")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (.58,.66,.82,1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = .23
scene.cycles.max_bounces = 5
scene.cycles.diffuse_bounces = 4
scene.render.resolution_x = 1440
scene.render.resolution_y = 900
scene.render.resolution_percentage = 55 if draft else 100
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = 'RGB'
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.view_settings.exposure = -.68
scene.render.threads_mode = 'FIXED'
scene.render.threads = min(12, max(4, os.cpu_count() or 4))


def camera(name, location, target, vertical_fov=None, width=None):
    data = bpy.data.cameras.new(name)
    obj = bpy.data.objects.new(name, data)
    studio.objects.link(obj)
    obj.location = xyz(*location)
    obj.rotation_euler = (Vector(xyz(*target)) - obj.location).to_track_quat('-Z','Y').to_euler()
    if vertical_fov is not None:
        data.sensor_fit = 'VERTICAL'
        data.angle_y = vertical_fov
    else:
        data.type = 'ORTHO'
        data.ortho_scale = width
    return obj


walk = camera("Caminhar", (7.22,1.60,8.69),(6.384,1.53,8.141),vertical_fov=2*math.atan(1/1.38))
overview = camera("Vista geral", (9.79,8.4,12.91),(5.10,.86,7.50),width=11.45)


def render(camera_obj, filename, hide=(), samples=32):
    for obj in hide:
        obj.hide_render = True
    scene.camera = camera_obj
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.render.filepath = str(blend_path.with_name(filename))
    bpy.ops.render.render(write_still=True)
    for obj in hide:
        obj.hide_render = False


if draft:
    render(walk,".sala-draft.png",samples=20)
    render(overview,".sala-overview-draft.png",
           [ceiling,back,*[obj for obj in furniture.objects if obj.name.startswith("alto_")]],16)
    sys.exit(0)



def merge(name, members):
    select(members)
    if len(members) > 1:
        bpy.ops.object.join()
    obj = bpy.context.object
    obj.name = name
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return obj


def unlit(name, image=None, color=None):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = False
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    if image:
        texture = nodes.new("ShaderNodeTexImage")
        texture.image = image
        links.new(texture.outputs["Color"], out.inputs["Surface"])
    else:
        rgb = nodes.new("ShaderNodeRGB")
        rgb.outputs[0].default_value = (*[linear(value) for value in color], 1)
        links.new(rgb.outputs[0], out.inputs["Surface"])
    return mat


def assign(obj, mat):
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    for face in obj.data.polygons:
        face.material_index = 0


def unwrap(obj, size):
    select([obj])
    while len(obj.data.uv_layers):
        obj.data.uv_layers.remove(obj.data.uv_layers[0])
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(72), island_margin=5/size,
                             margin_method='FRACTION', area_weight=.25, scale_to_bounds=True)
    bpy.ops.object.mode_set(mode='OBJECT')


def smooth_lightmap(image):
    # Reduce Cycles sample noise in darker texels while preserving material and UV boundaries.
    width, height = image.size
    pixels = np.empty((height,width,4), dtype=np.float32)
    image.pixels.foreach_get(pixels.ravel())
    rgb = pixels[:,:,:3]
    luminance = rgb.mean(axis=2)
    total = rgb.copy()
    weights = np.ones_like(luminance)
    for y,x in ((-1,0),(1,0),(0,-1),(0,1),(-1,-1),(-1,1),(1,-1),(1,1)):
        sample = np.roll(rgb,(y,x),axis=(0,1))
        other = np.roll(luminance,(y,x),axis=(0,1))
        limit = .012 + .18*np.maximum(luminance,other)
        weight = np.exp(-np.square((other-luminance)/limit))
        weight *= (luminance > 0) & (other > 0)
        total += sample * weight[:,:,None]
        weights += weight
    pixels[:,:,:3] = total / weights[:,:,None]
    image.pixels.foreach_set(pixels.ravel())
    image.update()

def bake(obj, size, directory, name, curtain=False, smooth=True):
    unwrap(obj,size)
    img = bpy.data.images.new(name,width=size,height=size,alpha=False,float_buffer=True)
    targets = {}
    for mat in set(obj.data.materials):
        nodes = mat.node_tree.nodes
        target = nodes.new('ShaderNodeTexImage')
        target.image = img
        nodes.active = target
        targets[mat] = target
    scene.cycles.samples = 64
    scene.cycles.use_adaptive_sampling = False
    bake_settings = scene.render.bake
    bake_settings.use_pass_direct = True
    bake_settings.use_pass_indirect = True
    bake_settings.use_pass_color = True
    bake_settings.margin = 5
    print(f"Baking {name} ({size} px)", flush=True)
    bpy.ops.object.bake(type='DIFFUSE')
    if smooth:
        smooth_lightmap(img)
    if curtain:
        pixels = np.empty((size, size, 4), dtype=np.float32)
        img.pixels.foreach_get(pixels.ravel())
        # Diffuse transmission supplies a warm ambient floor in the folds.
        ambient = np.array([.17, .145, .11], dtype=np.float32)
        rgb = pixels[:, :, :3]
        rgb[:] = np.sqrt(rgb ** 2 + ambient ** 2)
        img.pixels.foreach_set(pixels.ravel())
        img.update()
    path = directory / (name + ".png")
    img.save_render(str(path),scene=scene)
    for mat, node in targets.items():
        mat.node_tree.nodes.remove(node)
    bpy.data.images.remove(img)
    encoded = bpy.data.images.load(str(path))
    encoded.pack()
    return encoded


def assign_baked(obj, name, image):
    categories = {"madeira": "wood", "tecido": "fabric", "tapete": "fabric",
                  "pedra": "stone", "cortina": "fabric"}
    by_category = {}
    indices = []
    for source in obj.data.materials:
        kind = source.name.lower().split()[0].partition(".")[0]
        category = categories.get(kind, "plain")
        if category not in by_category:
            by_category[category] = len(by_category)
        indices.append(by_category[category])
    polygon_indices = [indices[face.material_index] for face in obj.data.polygons]
    obj.data.materials.clear()
    for category in by_category:
        obj.data.materials.append(unlit(f"{name}_{category}", image))
    obj.data.polygons.foreach_set("material_index", polygon_indices)


bpy.context.preferences.filepaths.save_version = 0
scene.camera = walk
scene.cycles.samples = 48
bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))

groups = {"Estante e objetos": [], "Estofados": [], "Tapete": [], "alto_Painéis e quadro": [], "Cortinas": []}
metal = []
pendant_metal = []
glass = []
led = []
bulbs = []
for obj in list(furniture.objects):
    kinds = [mat.name.lower() for mat in obj.data.materials]
    if obj.name.startswith("led_"):
        led.append(obj)
    elif kinds and all(name.startswith(("metal", "espelho")) for name in kinds):
        (pendant_metal if obj.name.startswith("alto_") else metal).append(obj)
    elif kinds and all(name.startswith("vidro") for name in kinds):
        glass.append(obj)
    elif obj.name.endswith("difusor"):
        bulbs.append(obj)
    elif obj.name.startswith("alto_"):
        groups["alto_Painéis e quadro"].append(obj)
    elif obj.name.startswith("Sala · cortina"):
        groups["Cortinas"].append(obj)
    elif obj.name.startswith(("Sofá","Manta","Almofada")):
        groups["Estofados"].append(obj)
    elif obj.name.startswith(("Sala · tapete","Tapete")):
        groups["Tapete"].append(obj)
    else:
        groups["Estante e objetos"].append(obj)

with TemporaryDirectory(prefix="sala-") as temp:
    folder = Path(temp)
    batches = [(merge(name, members), size) for (name,members),size in
               zip(groups.items(), (2048,2048,2048,1536,1024))]
    # Keep the physical materials on all batches until all interactions have been baked.
    lightmaps = [bake(obj, size, folder, f"luz-{i+1}", obj.name == "Cortinas", obj.name != "Tapete")
                 for i, (obj, size) in enumerate(batches)]
    for i, ((obj, _), image) in enumerate(zip(batches, lightmaps)):
        assign_baked(obj, f"luz-{i+1}", image)
    if metal:
        merge("Alumínio e ferragens",metal)
    if pendant_metal:
        merge("alto_Pendentes", pendant_metal)
    if glass:
        merge("Vidro",glass)
    for name, members, tint in (
        ("led_Evidence",led,(1,.79,.48)),("alto_Difusores quentes",bulbs,(1,.85,.59))
    ):
        if members:
            assign(merge(name,members),unlit(name,color=tint))

    select(list(furniture.objects))
    bpy.ops.export_scene.gltf(filepath=str(glb_path), export_format='GLB', use_selection=True,
                             export_yup=True, export_image_format='WEBP', export_image_quality=87,
                             export_image_webp_fallback=False, export_animations=False)
    if "--export-only" in args:
        sys.exit(0)
    # Re-import the delivered payload so the previews use its actual WebP texels.
    for obj in list(furniture.objects):
        bpy.data.objects.remove(obj,do_unlink=True)
    bpy.ops.import_scene.gltf(filepath=str(glb_path))
    imported = list(bpy.context.selected_objects)
    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.look = 'None'
    scene.view_settings.exposure = 0
    for obj in studio.objects:
        if obj.type == 'LIGHT':
            obj.data.energy *= .40
    world = scene.world.node_tree
    rays = world.nodes.new("ShaderNodeLightPath")
    backdrop = world.nodes.new("ShaderNodeBackground")
    backdrop.inputs["Color"].default_value = (.49,.63,.78,1)
    mix = world.nodes.new("ShaderNodeMixShader")
    world.links.new(rays.outputs["Is Camera Ray"],mix.inputs[0])
    world.links.new(world.nodes["Background"].outputs[0],mix.inputs[1])
    world.links.new(backdrop.outputs[0],mix.inputs[2])
    world.links.new(mix.outputs[0],world.nodes["World Output"].inputs[0])
    render(walk,"previa-sala.png",samples=48)
    backdrop.inputs["Color"].default_value = (.18,.20,.23,1)
    cutaway = [obj for obj in studio.objects if obj.name.startswith(("Janela", "Varanda"))]
    cutaway.extend(obj for obj in imported if obj.name.startswith("alto_"))
    render(overview,"previa-sala-overview.png",[ceiling,back,*cutaway],48)


