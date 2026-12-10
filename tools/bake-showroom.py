"""Bake the live showroom's diffuse materials and lighting into two shared UV atlases.

From the checkout root, export the face list with tools/export-showroom.cjs.
Pass that JSON and an existing output directory after Blender's -- separator.
The site uses WebP conversions of the two PNG atlases.
"""
import json
import math
import os
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).parent))
from materiais_apartamento import criar_material

arguments = sys.argv[sys.argv.index("--")+1:]
source, destination = map(Path, arguments[:2])
render_only = "--preview" in arguments[2:]
walk_hd = "--walk-hd" in arguments[2:]
plan_only = "--plan-only" in arguments[2:]
model = json.loads(source.read_text())
faces = model["faces"]
palette = model["palette"]
size = 3072
page_count = 4 if walk_hd else 1
border = 2

def face_size(face, scale):
    a,b,c,d = [Vector(point) for point in face["points"]]
    width = max((b-a).length, (c-d).length)
    height = max((d-a).length, (c-b).length)
    return (max(3, min(960, math.ceil(width * scale))),
            max(3, min(960, math.ceil(height * scale))))

def pack():
    for scale in range(160, 12, -5):
        dimensions = [face_size(face, scale) for face in faces]
        order = sorted(range(len(dimensions)), key=lambda i: dimensions[i][1], reverse=True)
        pages = [[] for _ in range(page_count)]
        bottoms = [0] * page_count
        rectangles = [None] * len(faces)
        for i in order:
            w,h = dimensions[i]
            width,height = w+2*border,h+2*border
            slot = next(((page, row) for page, shelves in enumerate(pages) for row in shelves
                         if row[0]+width <= size and row[2] >= height), None)
            if slot is None:
                page = next((page for page,y in enumerate(bottoms) if y+height <= size), None)
                if page is None:
                    break
                shelf = [0,bottoms[page],height]
                pages[page].append(shelf)
                bottoms[page] += height
            else:
                page,shelf = slot
            rectangles[i] = [shelf[0]+border, shelf[1]+border,w,h] + ([page] if walk_hd else [])
            shelf[0] += width
        else:
            print(f"Packed {len(faces)} faces at {scale}px/m", flush=True)
            return rectangles
    raise RuntimeError("Could not pack the atlas")

rectangles = pack()
(destination / "showroom-uv.json").write_text(json.dumps({"size": size,"faces": rectangles}, separators=(",",":")))

def xyz(point):
    x,y,z = point
    return (x,-z,y)

def material(hex_value, authored=None):
    if authored:
        return criar_material(hex_value, authored, bake_light=not render_only)
    if hex_value in {palette["oak"],palette["wood"],palette["lightWood"],*(model["roomFloors"][i] for i in (0,2,5,6))}:
        return criar_material(hex_value,"madeira", bake_light=not render_only)
    if hex_value in {model["roomFloors"][i] for i in (1,3,4,7,8)}:
        return criar_material(hex_value,"pedra", bake_light=not render_only)
    return criar_material(hex_value,"parede", bake_light=not render_only)

def area(name, position, target, power, length, color, width=None):
    lamp = bpy.data.lights.new(name,"AREA")
    lamp.energy = power
    lamp.color = color
    lamp.shape = "RECTANGLE"
    lamp.size = length
    lamp.size_y = width or length
    obj = bpy.data.objects.new(name,lamp)
    bpy.context.collection.objects.link(obj)
    obj.location = xyz(position)
    delta = Vector(xyz(target))-obj.location
    obj.rotation_euler = delta.to_track_quat('-Z','Y').to_euler()

def bake(inside, page=0):
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 24
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 3
    scene.render.threads_mode = "FIXED"
    scene.render.threads = int(os.environ.get("ELEGANCE_BAKE_THREADS", "5"))
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes["Background"]
    background.inputs[0].default_value = (.83,.89,1,1)
    background.inputs[1].default_value = .32 if inside else .53
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.exposure = -.53 if inside else -.25

    coordinates, polygons, uv_faces, colors, normals, smooth = [],[],[],[],[],[]
    for face, rect in zip(faces,rectangles):
        if face.get("pane") and not render_only:
            continue
        group = face["group"]
        if not inside and group == 7:
            continue
        points = [Vector(xyz((x,y*.34 if not inside and group == 1 else y,z))) for x,y,z in face["points"]]
        a,b,c,d = points
        triangle = (a-d).length < .000001
        ids = [0,1,2] if triangle else [0,1,2,3]
        normal = (b-a).cross(c-a)
        if normal.length < .000001:
            continue
        if normal.dot(Vector(xyz(face["normal"]))) < 0:
            ids.reverse()
        offset = len(coordinates)
        coordinates.extend(points)
        polygons.append([offset+i for i in ids])
        x,y,w,h = rect[:4]
        if walk_hd and rect[4] != page:
            x=y=w=h=0
        uv = [(x, y),(x+w,y),(x+w,y+h),(x,y+h)]
        uv_faces.append([(uv[i][0]/size,1-uv[i][1]/size) for i in ids])
        colors.append((face["hex"], face.get("pane", False), face.get("material")))
        directions = face.get("smoothNormals")
        smooth.append(bool(directions))
        normals.extend([xyz(directions[i] if directions else face["normal"]) for i in ids])

    mesh = bpy.data.meshes.new("Apartamento")
    mesh.from_pydata(coordinates, [], polygons)
    mesh.update()
    for poly, custom in zip(mesh.polygons,smooth):
        poly.use_smooth = custom
    mesh.normals_split_custom_set(normals)
    obj = bpy.data.objects.new("Apartamento",mesh)
    bpy.context.collection.objects.link(obj)
    uv = mesh.uv_layers.new(name="Atlas")
    image = bpy.data.images.new("Luz",width=size,height=size,alpha=False)
    indices = {}
    for poly, coords, (hex_value, pane, authored) in zip(mesh.polygons,uv_faces,colors):
        key = (hex_value, pane, authored)
        if key not in indices:
            mat = material(hex_value, authored)
            target = mat.node_tree.nodes.new("ShaderNodeTexImage")
            target.image = image
            mat.node_tree.nodes.active = target
            if pane:
                bsdf = mat.node_tree.nodes["Principled BSDF"]
                bsdf.inputs["Transmission Weight"].default_value = .80
                bsdf.inputs["Roughness"].default_value = .17
            indices[key] = len(obj.data.materials)
            obj.data.materials.append(mat)
        poly.material_index = indices[key]
        for loop, coord in zip(poly.loop_indices, coords):
            uv.data[loop].uv = coord

    if inside:
        area("Sala · janela",(4.03,1.76,9.49),(4.84,.6,5.28),335,3.6,(1,.89,.76),2.02)
        area("Sala · teto",(5.08,2.43,7.38),(5.08,0,7.38),142,2.8,(1,.9,.78),1.9)
        area("Cozinha · teto",(9.71,2.43,7.12),(10,0,7.8),240,2,(1,.88,.76),1.5)
        area("Corredor · teto",(6.5,2.43,4.71),(6.5,0,4.71),110,4.4,(1,.87,.77),.38)
        for x,z,power in [(2.3,1.31,245),(11.02,1.24,260),(5.33,1.52,125),(7.4,1.55,125),(12.81,7.27,165)]:
            area("Luz ambiente",(x,2.42,z),(x,.15,z),power,1.05,(1,.89,.79),.78)
        area("Varanda · luz difusa",(1.1,2.4,7.8),(1.0,.2,7.8),150,1.4,(1,.94,.84),1.03)
        for y in [.68,1.19,1.7,2.13]:
            area("Estante · luz integrada",(4.45,y-.012,5.91),(4.45,y-.28,5.69),16,2.29,(1,.73,.44),.056)
        area("Luminária da sala",(4.72,1.945,7.47),(4.72,.3,7.47),37,.34,(1,.69,.39))
        area("Luminária da cozinha",(8.44,1.9,8.54),(8.44,.8,8.54),30,.24,(1,.73,.48))
        for y in [.54,.98,1.42,1.86,2.30]:
            area("Cristaleira",(11.17,y-.012,7.0),(11.38,y-.31,7.0),5,1.22,(1,.68,.37),.022)
        area("Luz indireta banheiro",(5.28,1.61,.33),(5.28,1.61,.1),25,.53,(1,.69,.44),.53)
    else:
        area("Janela de estúdio",(-3.5,9,7),(6,0,5),2800,8,(1,.85,.68),5)
        area("Preenchimento",(13,7,-4),(7,0,5),1250,6,(.78,.87,1),5)
        area("Luz superior",(6,10,6),(6,0,6),1600,7,(1,.95,.87),6)

    if render_only:
        camera = bpy.data.cameras.new("Câmera do showroom")
        point = bpy.data.objects.new("Câmera do showroom",camera)
        bpy.context.collection.objects.link(point)
        if inside:
            location = Vector(xyz((7.16,1.56,8.48)))
            heading = Vector(xyz((-math.sin(.82),-.065,-math.cos(.82))))
            camera.lens = 24
        else:
            heading = Vector(xyz((-.16,-.77,-.61))).normalized()
            location = Vector(xyz((7,.34,5)))-heading*22
            camera.type = "ORTHO"
            camera.ortho_scale = 16.4
        point.location = location
        point.rotation_euler = heading.to_track_quat('-Z','Y').to_euler()
        scene.camera = point
        scene.cycles.samples = 24
        scene.cycles.use_denoising = False
        scene.render.resolution_x = 1180
        scene.render.resolution_y = 790
        scene.render.resolution_percentage = 100
        scene.render.filepath = str(destination / ("preview-interior.png" if inside else "preview-planta.png"))
        bpy.ops.render.render(write_still=True)
        return
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    scene.render.bake.use_pass_direct = True
    scene.render.bake.use_pass_indirect = True
    scene.render.bake.use_pass_color = True
    scene.render.bake.margin = 1
    print("Baking " + ("interior" if inside else "cutaway"), flush=True)
    bpy.ops.object.bake(type="DIFFUSE")
    name = f"interior-{page}" if walk_hd else ("interior" if inside else "planta")
    image.save_render(str(destination / f"showroom-{name}.png"), scene=scene)
    print(f"Saved {name}", flush=True)

if walk_hd:
    selected_page = next((int(arg.split("=",1)[1]) for arg in arguments[2:] if arg.startswith("--page=")),None)
    for page in (range(page_count) if selected_page is None else [selected_page]):
        bake(True,page)
elif plan_only:
    bake(False)
else:
    bake(True)
    bake(False)
