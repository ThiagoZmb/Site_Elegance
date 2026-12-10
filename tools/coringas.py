"""Redesenha os coringas em escala real e gera as pranchas da biblioteca.

blender -b -Y --factory-startup --python-exit-code 1 --python tools/coringas.py
Use -- --preview para renderizar estudos sem modificar a biblioteca.
A opção --only aceita os nomes de arquivo sem extensão, separados por espaço.
"""
import argparse
import base64
import math
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
from dataclasses import dataclass
from typing import Callable

import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector
from mathutils.geometry import interpolate_bezier

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import biblioteca as lib

ROOT = lib.ROOT
LIBRARY = ROOT / 'blender/biblioteca'
BACKUP = ROOT / 'blender/biblioteca-antiga'
WORK = ROOT / 'blender/.coringas'
TAU = math.tau
sin, cos, exp = math.sin, math.cos, math.exp
MAT = {}


def material(name, color, roughness=.45, metallic=0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get('Principled BSDF')
    bsdf.inputs['Base Color'].default_value = (*color, 1)
    bsdf.inputs['Roughness'].default_value = roughness
    bsdf.inputs['Metallic'].default_value = metallic
    mat.diffuse_color = (*color, 1)
    return mat


def grain(mat, scale, distance, palette=None, voronoi=False):
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    shader = nodes.get('Principled BSDF')
    coords = nodes.new('ShaderNodeTexCoord')
    texture = nodes.new('ShaderNodeTexVoronoi' if voronoi else 'ShaderNodeTexNoise')
    texture.inputs['Scale'].default_value = scale
    links.new(coords.outputs['Object'], texture.inputs['Vector'])
    signal = texture.outputs[0]
    bump = nodes.new('ShaderNodeBump')
    links.new(signal, bump.inputs['Height'])
    bump.inputs['Distance'].default_value = distance
    bump.inputs['Strength'].default_value = .27
    if shader.inputs['Normal'].is_linked:
        links.new(shader.inputs['Normal'].links[0].from_socket, bump.inputs['Normal'])
    links.new(bump.outputs[0], shader.inputs['Normal'])
    if palette:
        ramp = nodes.new('ShaderNodeValToRGB')
        for element, (position, color) in zip(ramp.color_ramp.elements, palette[:2]):
            element.position, element.color = position, (*color, 1)
        for position, color in palette[2:]:
            ramp.color_ramp.elements.new(position).color = (*color, 1)
        links.new(signal, ramp.inputs[0])
        links.new(ramp.outputs[0], shader.inputs['Base Color'])
    return mat


def tint_fabric(source, name, tint, knitted=False):
    mat = source.copy()
    mat.name = name
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes.get('Principled BSDF')
    color = bsdf.inputs['Base Color']
    multiply = nodes.new('ShaderNodeMixRGB')
    multiply.blend_type = 'MULTIPLY'
    multiply.inputs[0].default_value = 1
    multiply.inputs[2].default_value = (*tint, 1)
    links.new(color.links[0].from_socket, multiply.inputs[1])
    links.new(multiply.outputs[0], color)
    if knitted:
        # Alternating oblique courses on the same UVs as the approved textile.
        uv = nodes.new('ShaderNodeTexCoord')
        separate = nodes.new('ShaderNodeSeparateXYZ')
        links.new(uv.outputs['UV'], separate.inputs[0])

        def math_node(operation, a, b=0):
            node = nodes.new('ShaderNodeMath')
            node.operation = operation
            for socket, value in zip(node.inputs, (a, b)):
                if isinstance(value, (int, float)):
                    socket.default_value = value
                else:
                    links.new(value, socket)
            return node.outputs[0]

        x = math_node('MULTIPLY', separate.outputs['X'], TAU / .012)
        y = math_node('MULTIPLY', separate.outputs['Y'], TAU / .0075)
        braid = math_node('COSINE', math_node('ADD', y, math_node('MULTIPLY',
                          math_node('ABSOLUTE', math_node('SINE', x, 0)), 2.4)), 0)
        bump = nodes.new('ShaderNodeBump')
        bump.inputs['Distance'].default_value = .002
        bump.inputs['Strength'].default_value = .32
        links.new(braid, bump.inputs['Height'])
        links.new(bsdf.inputs['Normal'].links[0].from_socket, bump.inputs['Normal'])
        links.new(bump.outputs[0], bsdf.inputs['Normal'])
    return mat


def load_materials():
    with bpy.data.libraries.load(str(LIBRARY / 'materiais.blend'), link=False) as (source, target):
        target.materials = list(source.materials)
    for mat in target.materials:
        mat.asset_clear()
    names = {
        'fabric': 'Bouclé creme', 'wood': 'Nogueira acetinada',
        'vertical': 'Nogueira vertical', 'leather': 'Couro da cadeira de jantar',
        'metal': 'Alumínio preto microtexturizado',
    }
    MAT.update({key: bpy.data.materials[name] for key, name in names.items()})
    # The source model's baked normal atlas contains leg, edge and stitching
    # islands. Keep the approved leather tint, roughness and pore bump.
    leather = MAT['leather'].copy()
    leather.name = 'Couro da cadeira de jantar · concha'
    shader = leather.node_tree.nodes.get('Principled BSDF')
    for key in ('Metallic','Coat Weight','Coat Normal','Anisotropic IOR Level'):
        socket = shader.inputs.get(key)
        if socket and socket.is_linked:
            leather.node_tree.links.remove(socket.links[0])
    shader.inputs['Metallic'].default_value = 0
    shader.inputs['Coat Weight'].default_value = 0
    normal = shader.inputs['Normal']
    pores = normal.links[0].from_node
    inherited = pores.inputs['Normal']
    if inherited.is_linked:
        leather.node_tree.links.remove(inherited.links[0])
    MAT['leather'] = leather
    MAT['knit'] = tint_fabric(MAT['fabric'], 'Tricô caramelo', (.35, .126, .042), True)
    MAT['throw'] = tint_fabric(MAT['fabric'], 'Manta de aveia', (.68, .54, .38), True)
    MAT['thread'] = material('Vivo de algodão cru', (.19, .081, .035), .8)
    MAT['cream_thread'] = material('Linha marfim', (.40, .304, .214), .85)
    MAT['leather_edge'] = material('Vivo de couro conhaque', (.096, .035, .017), .44)
    MAT['clay'] = grain(material('Grés marfim acetinado', (.62, .54, .42), .32), 780, .00017)
    MAT['speckle'] = grain(material('Grés com pintas de ferro', (.58, .46, .33), .45),
                          540, .00032, [(.07, (.093, .050, .028)),
                                        (.16, (.56, .44, .32)), (.53, (.67, .56, .43))], True)
    MAT['stone'] = grain(material('Travertino bege', (.60, .47, .32), .48),
                        245, .0014, [(.09, (.20, .124, .071)),
                                      (.20, (.49, .36, .24)), (.61, (.71, .59, .43))], True)
    nodes, links = MAT['stone'].node_tree.nodes, MAT['stone'].node_tree.links
    base = nodes.get('Principled BSDF').inputs['Base Color']
    bands = nodes.new('ShaderNodeTexWave')
    bands.bands_direction = 'Z'
    bands.inputs['Scale'].default_value = 16
    bands.inputs['Distortion'].default_value = 7
    bands.inputs['Detail Scale'].default_value = 1.4
    coords = next(node for node in nodes if node.type == 'TEX_COORD')
    links.new(coords.outputs['Object'], bands.inputs['Vector'])
    layers = nodes.new('ShaderNodeMixRGB')
    layers.inputs[1].default_value = (.68,.55,.40,1)
    layers.inputs[2].default_value = (1.00,.94,.84,1)
    links.new(bands.outputs['Fac'], layers.inputs[0])
    mix = nodes.new('ShaderNodeMixRGB')
    mix.blend_type = 'MULTIPLY'
    mix.inputs[0].default_value = .44
    links.new(base.links[0].from_socket, mix.inputs[1])
    links.new(layers.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], base)
    MAT['bronze'] = grain(material('Bronze escovado', (.19, .087, .036), .31, .90),
                         1150, .00008)
    MAT['diffuser'] = material('Difusor âmbar', (.92, .59, .29), .36)
    shader = MAT['diffuser'].node_tree.nodes.get('Principled BSDF')
    shader.inputs['Emission Color'].default_value = (1, .57, .25, 1)
    shader.inputs['Emission Strength'].default_value = 3
    MAT['soil'] = grain(material('Substrato', (.058, .035, .019), .95), 180, .006)
    MAT['stem'] = material('Haste verde oliva', (.10, .145, .036), .52)
    MAT['vein'] = material('Nervura verde clara', (.18, .23, .045), .6)
    MAT['paper'] = material('Papel natural', (.61, .53, .41), .85)
    MAT['foil'] = material('Hot stamping champanhe', (.69, .54, .29), .38, .48)
    for name, color in [('olive', (.11, .14, .086)), ('rust', (.33, .092, .049)),
                        ('sand', (.55, .40, .23)), ('ink', (.033, .071, .077)),
                        ('linen', (.68, .58, .42))]:
        MAT[name] = grain(material('Capa · ' + name, color, .76), 530, .0002)


def mesh(name, coords, faces, mat, uv=None, flat=False):
    data = bpy.data.meshes.new(name)
    data.from_pydata(coords, [], faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    if mat:
        data.materials.append(mat)
    for poly in data.polygons:
        poly.use_smooth = not flat
    if uv:
        layer = data.uv_layers.new()
        for poly, values in zip(data.polygons, uv):
            for index, point in zip(poly.loop_indices, values):
                layer.data[index].uv = point
    return obj


def surface(name, function, mat, cols, rows, uv_scale=(1, 1), reverse=False):
    coords = [function(i / cols, j / rows) for j in range(rows + 1) for i in range(cols + 1)]
    faces, uv = [], []
    for j in range(rows):
        for i in range(cols):
            a = j * (cols + 1) + i
            face = (a, a + 1, a + cols + 2, a + cols + 1)
            texels = tuple((x * uv_scale[0] / cols, y * uv_scale[1] / rows)
                           for x, y in ((i, j), (i+1, j), (i+1, j+1), (i, j+1)))
            faces.append(face[::-1] if reverse else face)
            uv.append(texels[::-1] if reverse else texels)
    return mesh(name, coords, faces, mat, uv)


def pipe(name, points, radius, mat, loop=False):
    curve = bpy.data.curves.new(name, 'CURVE')
    curve.dimensions = '3D'
    curve.bevel_depth = radius
    curve.bevel_resolution = 2
    curve.use_fill_caps = True
    spline = curve.splines.new('POLY')
    spline.points.add(len(points) - 1)
    for point, xyz in zip(spline.points, points):
        point.co = (*xyz, 1)
    spline.use_cyclic_u = loop
    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


def solidify(obj, thickness):
    solid = obj.modifiers.new('Espessura', 'SOLIDIFY')
    solid.thickness = thickness
    return obj


def smooth_path(points, intervals=9):
    points = list(map(Vector, points))
    result = []
    for i, (a, b) in enumerate(zip(points, points[1:])):
        c = points[max(0, i-1)]
        d = points[min(len(points)-1, i+2)]
        result += list(interpolate_bezier(a, a+(b-c)/6, b-(d-a)/6, b, intervals))[:-1]
    return result + points[-1:]


def lathe(name, profile, mat, center=(0, 0, 0), ribs=0, organic=0, vertical=False, planar=False):
    n = 128 if not ribs else 240
    vertices, faces, uv = [], [], []
    for r, z in profile:
        for i in range(n):
            a = i * TAU / n
            ripple = organic * (.66*cos(3*a+.3) + .33*sin(5*a-.4))
            flute = (ribs * (.5 + .5*cos(24*a))**1.55) if ribs else 0
            radius = max(.00001, r * (1 + ripple + flute))
            vertices.append((center[0]+radius*cos(a), center[1]+radius*sin(a), center[2]+z))
    for j in range(len(profile)-1):
        r, z = profile[j]
        rn, zn = profile[j+1]
        for i in range(n):
            face = (j*n+i, j*n+(i+1)%n, (j+1)*n+(i+1)%n, (j+1)*n+i)
            faces.append(face)
            if planar or (abs(zn-z) < abs(rn-r) * .9 and not vertical):
                uv.append(tuple(vertices[k][:2] for k in face))
            else:
                s = max(row[0] for row in profile)*TAU/n
                unwrap = ((i*s,z), ((i+1)*s,z), ((i+1)*s,zn), (i*s,zn))
                uv.append(tuple((v,u) for u,v in unwrap) if vertical else unwrap)
    return mesh(name, vertices, faces, mat, uv)


def soften(obj):
    sub = obj.modifiers.new('Suavização do perfil torneado', 'SUBSURF')
    sub.levels = sub.render_levels = 2
    return obj


def leg(name, foot, top, radius1, radius2, mat):
    axis = Vector(top) - Vector(foot)
    length = axis.length
    obj = lathe(name, [(0,0), (radius1*.82,0), (radius1,.003),
                       (radius2,length-.003), (radius2*.88,length), (0,length)], mat, vertical=True)
    obj.rotation_euler = axis.to_track_quat('Z', 'Y').to_euler()
    obj.location = foot
    return obj


def cushion(name, center, size, radii, mat, rotation=(0,0,0), wrinkles=.008,
            welt=None, seam_axis=2, seam_levels=()):
    """Closed, welded subdivision cage with face loft and tapered compression folds."""
    half = Vector(size) / 2
    radius = Vector(radii)
    orientation = Euler(rotation).to_matrix()
    transform = Matrix.Translation(Vector(center)) @ orientation.to_4x4()

    def sculpt(q):
        v = Vector([(half[k] + radius[k]*.54)*q[k] for k in range(3)])
        core = half - radius
        anchor = Vector([max(-core[k], min(core[k], v[k])) for k in range(3)])
        norm = Vector([(v[k]-anchor[k])/radius[k] for k in range(3)]).normalized()
        p = anchor + Vector([norm[k]*radius[k] for k in range(3)])
        for k in range(3):
            a, b = (k+1)%3, (k+2)%3
            u, w = q[a], q[b]
            loft = (.024 if seam_axis == 1 else .009) * (1-u*u) * (1-w*w)
            fold = 0
            for edge, at, skew, amp in ((-1, -.53,.25,1), (1,.24,-.32,.92), (-1,.65,-.3,.64)):
                inward = 1-edge*w
                d = u-at-skew*inward
                fold += amp*(exp(-((d-.046)/.06)**2)-.89*exp(-(d/.045)**2)) * exp(-inward*4.6)
            p[k] += norm[k]*(loft + wrinkles*fold + wrinkles*.12*sin(12*u+8*w))
        if seam_axis == 1 and half.x < .30:
            # Corner pull between adjacent stitch lines on a loosely filled insert.
            tension = (abs(q[0]*q[2])**5) * (1-abs(q[1]))**2
            p.x += .033*q[0]*tension
            p.z += .029*q[2]*tension
        return transform @ p

    n = 30
    points, lookup, faces, uv = [], {}, [], []
    for axis in range(3):
        x, y = (axis+1)%3, (axis+2)%3
        for sign in (-1, 1):
            indices = []
            for j in range(n+1):
                for i in range(n+1):
                    key = [0,0,0]
                    key[axis], key[x], key[y] = sign*n, 2*i-n, 2*j-n
                    key = tuple(key)
                    if key not in lookup:
                        lookup[key] = len(points)
                        points.append(sculpt([v/n for v in key]))
                    indices.append(lookup[key])
            for j in range(n):
                for i in range(n):
                    a = j*(n+1)+i
                    face = tuple(indices[k] for k in (a,a+1,a+n+2,a+n+1))
                    texel = tuple(((u/n-.5)*size[x], (v/n-.5)*size[y])
                                   for u,v in ((i,j),(i+1,j),(i+1,j+1),(i,j+1)))
                    faces.append(face if sign > 0 else face[::-1])
                    uv.append(texel if sign > 0 else texel[::-1])
    obj = mesh(name, points, faces, mat, uv)
    sub = obj.modifiers.new('Subdivisão do estofamento', 'SUBSURF')
    sub.levels = sub.render_levels = 1
    for level in seam_levels:
        path = []
        for k in range(4*34):
            side, step = divmod(k,34)
            s = 2*step/34-1
            u, v = ((s,-1),(1,s),(-s,1),(-1,-s))[side]
            q = [0,0,0]
            q[seam_axis], q[(seam_axis+1)%3], q[(seam_axis+2)%3] = level,u,v
            seam = Vector(q)
            seam[seam_axis] = 0
            path.append(sculpt(q) + orientation @ (seam.normalized() * .0024))
        pipe('Vivo · ' + name, path, .0023, welt, True)


def pillow(caramel, position=(0,0,.27), rotation=(0,0,0)):
    cushion('Tricô caramelo' if caramel else 'Almofada creme', position,
            (.49,.17,.48) if caramel else (.50,.16,.48), (.112,.076,.115),
            MAT['knit' if caramel else 'fabric'], rotation, .026,
            MAT['thread' if caramel else 'cream_thread'], 1, (0,))


def throw(draped=True):
    profile = smooth_path([(.037,.531),(-.23,.528),(-.456,.521),(-.548,.468),(-.582,.35),
                           (-.594,.24),(-.605,.102)], 13)
    def cloth(u, v):
        index = v*(len(profile)-1)
        j = min(int(index), len(profile)-2)
        y,z = profile[j].lerp(profile[j+1], index-j)
        phase = 26*u+2.9*v+1.25*sin(6*u-4*v)
        fold = (.004+.020*v**1.55)*sin(phase)+.0035*sin(63*u-4*v)
        edge = (abs(2*u-1)**12)*.008*sin(5*v)
        x = (-.79 if draped else 0) + (.57-.08*v)*(u-.5)+.065*sin(v*3)
        return x, y + (fold+edge)*v**2, z + (fold+edge)*(1-.78*v)+.016*sin(14*u)*v**4
    solidify(surface('Manta com pregas de gravidade', cloth, MAT['throw'], 65, 72, (.53,1)), .003)
    for v in (.87,.895,.92):
        pipe('Faixa tecida na barra', [cloth(k/65,v) for k in range(66)], .0009, MAT['thread'])
    for u in (0, 1):
        pipe('Ourela', [cloth(u,k/64) for k in range(65)], .002, MAT['cream_thread'])
    rng = random.Random(81)
    for k in range(54):
        u = (k+.5)/54
        a = Vector(cloth(u,1))
        d = rng.uniform(.020,.042)
        b = Vector((rng.uniform(-.009,.009), rng.uniform(-.009,.003),-d))
        pipe('Franja', [a, a+b*.52, a+b], .00085, MAT['throw'])


def sofa():
    fabric, seam = MAT['fabric'], MAT['cream_thread']
    cushion('Estrutura estofada', (0,0,.235), (2.74,1.09,.365), (.085,.082,.067),
            fabric, wrinkles=.002)
    cushion('Travessa do encosto', (0,.423,.54), (2.52,.25,.53), (.075,.080,.080),
            fabric, wrinkles=.003)
    for side in (-1,1):
        x = side*1.236
        cushion('Braço estofado', (x,-.006,.463), (.265,1.052,.45), (.071,.075,.082),
                fabric, wrinkles=.006, welt=seam, seam_axis=2, seam_levels=(.62,))
        for y in (-.38,.38):
            leg('Sapata recuada', (side*1.09,y,0), (side*1.09,y,.075), .046,.042,MAT['metal'])
        cushion('Assento profundo', (side*.55,-.071,.417), (1.103,.838,.177), (.079,.092,.068),
                fabric, wrinkles=.014, welt=seam, seam_levels=(-.49,))
        cushion('Almofada de encosto', (side*.548,.348,.664), (1.101,.237,.444), (.118,.095,.103),
                fabric, (-.22,side*.019,-side*.016), .021, seam, 1, (-.14,))
    pillow(True, (-.30,.137,.687), (-.26,-.16,.095))
    pillow(False, (.77,.127,.691), (-.28,.21,-.16))
    throw()


def chair():
    # A continuous Bezier section passes from the waterfall seat to the back.
    knots = (
        ((-.248,.452),(-.153,.44),(.002,.438),(.079,.446)),
        ((.079,.446),(.163,.455),(.162,.539),(.180,.613)),
        ((.180,.613),(.203,.705),(.233,.823),(.221,.863)),
    )
    profile = []
    for segment in knots:
        profile += list(interpolate_bezier(*map(Vector,segment),26))[:-1]
    profile.append(Vector(knots[-1][-1]))

    def section(u,v):
        t = v*(len(profile)-1)
        i = min(int(t),len(profile)-2)
        y,z = profile[i].lerp(profile[i+1],t-i)
        edge = 2*u-1
        width = .232 - .027*sin(math.pi*v)**2 - .035*v**9
        y += (.037*(1-v)**5-.045*v**1.4)*abs(edge)**2.5
        z += .036*sin(math.pi*v)*abs(edge)**2.3 - .046*v**8*abs(edge)**2
        return Vector((edge*width,y,z))

    def thickness_axis(v):
        a = math.pi/2 * max(0,min(1,(v-.19)/.49))
        return Vector((0,-sin(a),cos(a)))

    cols,rows = 44,75
    stride = cols+1
    count = stride*(rows+1)
    front = [section(i/cols,j/rows) for j in range(rows+1) for i in range(cols+1)]
    back = [p-.027*thickness_axis((index//stride)/rows) for index,p in enumerate(front)]
    vertices = front+back
    faces = []
    for j in range(rows):
        for i in range(cols):
            k = j*stride+i
            face = (k,k+1,k+stride+1,k+stride)
            faces.extend([face,tuple(index+count for index in reversed(face))])
    boundary = (list(range(cols)) + [j*stride+cols for j in range(rows)]
                + [rows*stride+i for i in range(cols,0,-1)]
                + [j*stride for j in range(rows,0,-1)])
    previous = boundary
    for step in range(1,5):
        phi = math.pi*step/5
        ring = []
        for k,index in enumerate(boundary):
            v = (index//stride)/rows
            axis = thickness_axis(v)
            tangent = (front[boundary[(k+1)%len(boundary)]]-front[boundary[k-1]]).normalized()
            outward = tangent.cross(axis).normalized()
            p = front[index] + outward*(.006*sin(phi)) - axis*(.0135*(1-cos(phi)))
            ring.append(len(vertices))
            vertices.append(p)
        for k in range(len(boundary)):
            n = (k+1)%len(boundary)
            faces.append((previous[n],previous[k],ring[k],ring[n]))
        previous = ring
        if step == 1:
            welt = [vertices[index] for index in ring]
    for k,index in enumerate(boundary):
        n = (k+1)%len(boundary)
        faces.append((previous[n],previous[k],index+count,boundary[n]+count))
    # The imported leather also carries a tangent-space normal map.
    uv = [tuple((vertices[index].x/.49+.5,
                 (vertices[index].y+vertices[index].z-.20)/.95)
                for index in face) for face in faces]
    shell = mesh('Concha contínua em couro',vertices,faces,MAT['leather'],uv)
    subdivision = shell.modifiers.new('Subdivisão da concha', 'SUBSURF')
    subdivision.levels = subdivision.render_levels = 1
    attribute = shell.data.attributes.new('Couro', 'FLOAT', 'POINT')
    attribute.data.foreach_set('value', np.ones(len(attribute.data), dtype=np.float32))
    pipe('Vivo contínuo',welt,.00165,MAT['leather_edge'], True)
    for side in (-1,1):
        for y in (-.148,.135):
            leg('Pé cônico de metal', (side*.203,y*1.41+.005,0), (side*.161,y,.438),
                .010,.016,MAT['metal'])


def dining():
    lathe('Pedestal maciço de nogueira', [(0,0),(.239,0),(.254,.009),(.258,.022),
          (.249,.055),(.218,.163),(.198,.35),(.181,.61),(.182,.704),(.19,.724),(0,.725)],
          MAT['vertical'], vertical=True)
    lathe('Tampo circular · nogueira maciça', [(0,.713),(.535,.713),(.584,.714),(.62,.726),
          (.641,.747),(.647,.76),(.644,.771),(.635,.778),(.616,.781),(.54,.781),(0,.781)],
          MAT['wood'])


def coffee():
    for x,y in [(-.262,-.14),(.205,-.195),(.019,.265)]:
        lathe('Apoio baixo torneado', [(0,0),(.071,0),(.087,.011),(.095,.035),
              (.099,.245),(.093,.285),(0,.29)], MAT['vertical'], (x,y,0), vertical=True)
    lathe('Tampo orgânico · nogueira maciça', [(0,.262),(.43,.262),(.505,.265),
          (.552,.273),(.577,.291),(.592,.313),(.594,.335),(.584,.353),(.562,.367),
          (.525,.372),(.466,.373),(0,.373)], MAT['wood'], organic=.069)



def leaf_material(name, colors):
    mat = grain(material(name, colors[1][1], .51), 62, .00024, colors)
    bsdf = mat.node_tree.nodes.get('Principled BSDF')
    bsdf.inputs['Specular IOR Level'].default_value = .23
    bsdf.inputs['Subsurface Weight'].default_value = .045
    bsdf.inputs['Subsurface Scale'].default_value = .012
    return mat


def leaf(name, root, direction, normal, length, width, mat, heart=False):
    root = Vector(root)
    down = Vector(direction).normalized()
    side = down.cross(Vector(normal)).normalized()
    front = side.cross(down).normalized()
    if heart:
        outline = [(.018,0),(-.119,.25),(-.13,.52),(-.045,.79),(.13,.97),(.32,1),
                   (.52,.84),(.73,.61),(.90,.31),(1,0)]
    else:
        outline = [(0,0),(.08,.29),(.23,.70),(.44,1),(.62,.88),(.81,.49),(1,0)]
    edge = smooth_path([(z,w) for z,w in outline], 5)

    def blade(u,v):
        i = min(int(v*(len(edge)-1)), len(edge)-2)
        along, outer = edge[i].lerp(edge[i+1], v*(len(edge)-1)-i)
        s = 2*u-1
        middle = v**1.17
        t = middle + (along-middle)*abs(s)**1.18
        lift = .13*sin(math.pi*t)-.17*t**3 - .12*abs(s)**1.55*outer
        lift += .035*sin(v*17+s*4)*s*s*outer
        return root+down*(t*length)+side*(s*outer*width*.5)+front*(lift*length)

    obj = solidify(surface(name, blade, mat, 10, 24), .00048)
    spine = [blade(.5,k/20) + front*.00045 for k in range(20)]
    pipe('Nervura central', spine, .00072 if length > .18 else .00046, MAT['vein'])
    if length > .19:
        for v in (.25,.42,.58,.70):
            for s in (-1,1):
                vein = [blade(.5+s*.38*t/7, v+.12*t/7)+front*.00048 for t in range(8)]
                pipe('Nervura lateral', vein, .00035, MAT['vein'])
    return obj


def pot(radius, height, mat):
    r,h = radius,height
    lathe('Cachepô de grés', [(0,0),(.65*r,0),(.73*r,.008),(.76*r,.04*h),
          (.84*r,.11*h),(.95*r,.46*h),(r,.92*h),(r,h),(.96*r,h),
          (.89*r,.98*h),(.88*r,.80*h),(.70*r,.16*h),(0,.16*h)], mat)
    lathe('Substrato', [(0,h*.88),(.875*r,h*.88),(.88*r,h*.90),(0,h*.902)], MAT['soil'])


def pothos():
    pot(.111,.137,MAT['clay'])
    a = leaf_material('Jiboia · manchas limão', [(.26,(.036,.075,.009)),
                      (.49,(.071,.145,.015)),(.60,(.21,.31,.045)),(.68,(.31,.36,.082))])
    b = leaf_material('Jiboia · folha verde', [(.24,(.017,.051,.006)),(.58,(.056,.139,.017))])
    rng = random.Random(129)
    for i in range(21):
        t = i*2.39996
        r = rng.uniform(.055,.191)
        start = Vector((0,0,.127))
        pos = Vector((r*cos(t),r*sin(t),rng.uniform(.143,.29)))
        pipe('Pecíolo arqueado', smooth_path([start, pos.lerp(start,.5)+Vector((0,0,.025)), pos]),
             .00145, MAT['stem'])
        leaf('Folha cordiforme', pos, (cos(t),sin(t),rng.uniform(-.8,.3)),
             (.2*cos(t),.2*sin(t),1),rng.uniform(.09,.163),rng.uniform(.065,.102),
             a if i%3==0 else b, True)
    for i, length in enumerate((.66,.49,.41,.31,.55)):
        angle = -2.95+i*.61
        r = Vector((cos(angle),sin(angle),0))
        s = Vector((-r.y,r.x,0))
        path = smooth_path([Vector((0,0,.128)), r*.118+Vector((0,0,.161)),
                            r*.182+Vector((0,0,.095)),
                            r*.195+s*.041+Vector((0,0,-length*.38)),
                            r*.24-s*.032+Vector((0,0,-length))], 18)
        pipe('Ramo pendente', path,.0018,MAT['stem'])
        for j,k in enumerate(range(25,len(path)-2,6)):
            sign = (-1)**j
            p = path[k]
            attachment = p+s*.033*sign+r*.017+Vector((0,0,.014))
            pipe('Pecíolo', [p,p.lerp(attachment,.5)+Vector((0,0,.006)),attachment],.0012,MAT['stem'])
            leaf('Folha cordiforme pendente', attachment, s*(.54*sign)+r*.16+Vector((0,0,-1)),
                 r+Vector((0,0,.6)),rng.uniform(.076,.135),rng.uniform(.057,.093),
                 a if (i+j)%4==0 else b,True)


def floor_plant():
    pot(.185,.287,MAT['speckle'])
    greens = [leaf_material('Ficus · folha ' + label, [(.26,dark),(.64,light)])
              for label,dark,light in [
                  ('madura',(.012,.044,.009),(.037,.102,.023)),
                  ('nova',(.031,.075,.009),(.091,.151,.028))]]
    rng = random.Random(176)
    for i,(height, radius) in enumerate(((1.62,.14),(1.31,.26),(1.11,.34),(.99,.30))):
        angle = i*2.38+.75
        start = Vector((0,0,.245))
        tip = Vector((radius*cos(angle),radius*sin(angle),height))
        path = smooth_path([start,start.lerp(tip,.39), start.lerp(tip,.76)+Vector((-.07,.03,0)),tip], 17)
        pipe('Caule lenhoso', path,.008-i*.0016,MAT['stem'])
        picks = range(17,len(path),3 if i<2 else 5)
        for j,k in enumerate(picks):
            p = path[k]
            a = j*2.39+i+rng.uniform(-.24,.24)
            radial = Vector((cos(a),sin(a),0))
            final = j == len(picks)-1
            root = p+radial*(.036 if final else .072)+Vector((0,0,.031))
            pipe('Pecíolo do ficus', [p,p.lerp(root,.46),root], .0034, MAT['stem'])
            leaf('Folha elíptica de ficus', root, radial+Vector((0,0,.65 if final else rng.uniform(-.44,.37))),
                 radial*.75+Vector((0,-.28,1)), rng.uniform(.23,.34)*(.77 if final else 1),
                 rng.uniform(.14,.196),greens[j%len(greens)])


def stems():
    soften(lathe('Jarra de grés', [(0,0),(.048,0),(.061,.007),(.079,.025),(.096,.061),
          (.101,.10),(.097,.137),(.085,.171),(.064,.196),(.047,.215),(.041,.246),
          (.038,.256),(.031,.256),(.03,.247),(.031,.22),(.043,.191),(.078,.144),
          (.085,.073),(.058,.031),(0,.031)], MAT['speckle']))
    green = leaf_material('Arranjo · verde eucalipto', [(.22,(.056,.116,.070)),(.62,(.18,.266,.155))])
    rng = random.Random(43)
    for i in range(10):
        a = i*2.39996
        radial = Vector((cos(a),sin(a),0))
        side = Vector((-sin(a),cos(a),0))
        h = rng.uniform(.37,.61)
        tip = radial*rng.uniform(.12,.28)+Vector((0,0,h))
        path = smooth_path([Vector((0,0,.16)), radial*.027+Vector((0,0,.248)),
                            tip*.62+Vector((0,0,.072)),tip], 12)
        pipe('Ramo do arranjo', path,.0019,MAT['stem'])
        for j,k in enumerate(range(17,len(path),4)):
            p=path[k]
            for sign in (-1,1):
                leaf('Folha do arranjo',p, side*sign+radial*.4+Vector((0,0,.56)),
                     radial*.4+Vector((0,0,1)),rng.uniform(.033,.067),rng.uniform(.016,.033),green)


def ribbed():
    profile = [(0,0),(.046,0),(.063,.005),(.081,.019),(.098,.037),(.109,.061),
               (.11,.089),(.103,.115),(.087,.137),(.059,.157),(.04,.17),(.034,.188),
               (.033,.197),(.031,.201),(.024,.201),(.023,.192),(.025,.168),(.059,.135),
               (.078,.094),(.069,.051),(.040,.018),(0,.017)]
    soften(lathe('Corpo com 24 caneluras', profile, MAT['clay'], ribs=.115))


def speckled():
    soften(lathe('Garrafa de grés pintado', [(0,0),(.061,0),(.072,.005),(.079,.016),
          (.092,.047),(.096,.083),(.091,.119),(.081,.147),(.056,.174),(.035,.197),
          (.031,.22),(.031,.249),(.029,.255),(.022,.255),(.021,.245),(.022,.215),
          (.035,.174),(.067,.143),(.079,.093),(.066,.042),(.042,.019),(0,.019)],
          MAT['speckle'], organic=.019))


def bowl():
    soften(lathe('Tigela escavada em nogueira', [(0,0),(.075,0),(.087,.005),(.103,.009),
          (.125,.017),(.148,.031),(.165,.049),(.175,.068),(.177,.075),(.174,.079),
          (.168,.078),(.163,.068),(.151,.05),(.133,.034),(.108,.022),(.069,.017),(0,.017)],
          MAT['wood'], planar=True))


def tray():
    obj = lathe('Bandeja de travertino', [(0,0),(.111,0),(.133,.002),(.15,.006),
                (.157,.013),(.159,.022),(.159,.036),(.156,.042),(.15,.045),(.143,.044),
                (.14,.039),(.139,.027),(.136,.018),(.129,.014),(.114,.013),(0,.013)],
                MAT['stone'], organic=.032)
    obj.scale.y = .72
    soften(obj)


def lamp():
    soften(lathe('Base em bronze', [(0,0),(.066,0),(.073,.005),(.075,.013),(.075,.123),
          (.073,.134),(.065,.146),(.048,.155),(.032,.163),(.025,.18),(.025,.267),(0,.268)],
          MAT['bronze']))
    profile = [(0,.218),(.125,.218),(.150,.219),(.16,.226),(.163,.237),(.162,.248),
               (.153,.271),(.139,.292),(.119,.31),(.094,.324),(.066,.335),(.034,.343),
               (.013,.346),(0,.347)]
    shade = soften(lathe('Cúpula abaulada em bronze', profile, MAT['bronze']))
    shade.data.materials.append(MAT['diffuser'])
    for poly in shade.data.polygons:
        if poly.index < 2*128:
            poly.material_index = 1


def block(name, size, position, mat, bevel):
    bpy.ops.mesh.primitive_cube_add(size=1, location=position)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    obj.data.materials.append(mat)
    modifier = obj.modifiers.new('Cantos', 'BEVEL')
    modifier.width, modifier.segments = bevel, 3
    normal = obj.modifiers.new('Normais ponderadas', 'WEIGHTED_NORMAL')
    normal.keep_sharp = True
    return obj


def lettering(name, text, point, height, mat, front=False):
    data = bpy.data.curves.new(name,'FONT')
    data.body, data.size = text,height
    data.space_character = 1.20
    data.extrude = .00004
    obj = bpy.data.objects.new(name,data)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)
    obj.location = point
    if front:
        obj.rotation_euler.x = math.pi/2
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.convert(target='MESH')


def books(editions):
    bottom = 0
    for width, depth, height, cover, title, number, angle, shift in editions:
        existing = set(bpy.context.scene.objects)
        spine = -depth/2+.002
        block('Miolo', (width-.009,depth-.008,height-.006),(0,.001,bottom+height/2),MAT['paper'],.0013)
        for z in (bottom+.0014,bottom+height-.0014):
            block('Capa em tecido',(width,depth,.0028),(0,0,z),MAT[cover],.0011)
        block('Lombada',(width,.006,height-.002),(0,spine,bottom+height/2),MAT[cover],.0015)
        for k in range(1, int(height/.0027)-1):
            paperline = MAT['linen'] if k%4 else MAT['sand']
            x = width/2-.0043
            z = bottom+k*.0027
            pipe('Linha das páginas', [(x,-depth/2+.008,z),(x,depth/2-.006,z)], .00019,paperline)
        lettering('Título na lombada',title,(-width*.40,-depth/2-.0013,bottom+height*.32),
                  min(.0085,height*.42),MAT['foil'],True)
        lettering('Título na capa', title,(-width*.36,depth*.18,bottom+height+.0001),
                  min(.015,width*.065),MAT['foil'])
        lettering('Número da edição', number,(-width*.36,depth*.04,bottom+height+.0001),
                  .008,MAT['foil'])
        for y in (-.33,-.29):
            pipe('Filete na capa', [(-width*.36,depth*y,bottom+height+.00015),
                 (width*.36,depth*y,bottom+height+.00015)], .00031,MAT['foil'])
        transform = Matrix.Translation(Vector((*shift,0))) @ Matrix.Rotation(angle,4,'Z')
        bpy.context.view_layer.update()
        for obj in set(bpy.context.scene.objects)-existing:
            obj.matrix_world = transform @ obj.matrix_world
        bottom += height


def books_warm():
    books([(.287,.206,.035,'olive','PAISAGENS','01',-.05,(0,0)),
           (.250,.183,.024,'linen','TERRA E CAL','02',.055,(.006,-.004)),
           (.211,.159,.020,'rust','CASAS DE LUZ','03',-.12,(-.009,.003))])


def books_cool():
    books([(.329,.242,.047,'sand','ATLAS DA MADEIRA','VOLUME I',.05,(0,0)),
           (.273,.196,.036,'ink','FORMAS DO SILENCIO','VOLUME II',-.18,(.012,-.008))])



@dataclass(frozen=True)
class Design:
    name: str
    folder: str
    build: Callable[[],None]
    view: tuple = (1,-2,.91)
    suspended: bool = False

    @property
    def slug(self):
        return lib.slug(self.name)


DESIGNS = (
    Design('Sofá de bouclé', 'moveis', sofa, (1.08,-2.35,1.06)),
    Design('Cadeira de jantar', 'moveis', chair, (1.38,-2,.77)),
    Design('Mesa de jantar', 'moveis', dining, (1,-2,1.03)),
    Design('Mesa de centro redonda', 'moveis', coffee, (1,-2,1.27)),
    Design('Jiboia pendente', 'decoracao', pothos, (.32,-2,.32), True),
    Design('Ficus de piso', 'decoracao', floor_plant, (.85,-2,.45)),
    Design('Arranjo de ramos', 'decoracao', stems, (.7,-2,.84)),
    Design('Vaso redondo canelado', 'decoracao', ribbed, (.7,-2,.91)),
    Design('Vaso de grés pintado', 'decoracao', speckled, (.7,-2,.72)),
    Design('Tigela de nogueira', 'decoracao', bowl, (1,-2,1.45)),
    Design('Bandeja de travertino', 'decoracao', tray, (1,-2,1.85)),
    Design('Livros em tons terrosos', 'decoracao', books_warm, (.87,-2,1.24)),
    Design('Livros em azul e areia', 'decoracao', books_cool, (.94,-2,1.19)),
    Design('Abajur cogumelo de bronze', 'iluminacao', lamp, (1,-2,.61)),
    Design('Almofada caramelo', 'decoracao', lambda: pillow(True, rotation=(.16,-.19,.2)), (.65,-2,.74)),
    Design('Almofada creme', 'decoracao', lambda: pillow(False, rotation=(.16,.18,-.13)), (.65,-2,.74)),
    Design('Manta drapeada', 'decoracao', lambda: throw(False), (1.45,-2,1.16)),
)

# Only exact predecessors are retired. Other groups, including Evidence, are out of scope.
RETIRED = (
    'jiboia-pendente-curta', 'jiboia-pendente-longa',
    'pilha-de-livros-01','pilha-de-livros-02','pilha-de-livros-03',
    'pilha-de-livros-04','pilha-de-livros-05','pilha-de-livros-06',
    'planta-de-mesa-de-jantar','planta-de-mesa-pequena','planta-de-piso',
    'tigela-de-madeira-baixa','tigela-de-madeira-grande',
    'tigela-de-madeira-media','tigela-de-madeira-pequena',
    'vaso-ceramico-01','vaso-ceramico-02','vaso-ceramico-03-grande',
    'vaso-ceramico-03-pequeno','vaso-ceramico-04-grande','vaso-ceramico-04-pequeno',
)


def studio(scene, design, objects, path, size, samples):
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    # O enquadramento ignora os limites inflados de curvas finas.
    points = []
    for obj in objects:
        evaluated = obj.evaluated_get(deps)
        if obj.type == 'MESH':
            points.extend(evaluated.matrix_world @ Vector(v) for v in evaluated.bound_box)
        elif not obj.name.startswith(('Franja', 'Nervura', 'Pecíolo', 'Vivo')):
            points.extend(lib.corners([obj], deps))
    lo, hi = lib.limits(points)
    target = (lo+hi)/2
    scale = max(hi-lo)
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 6
    face_size = max(size,1440) if design.build is sofa and size >= 880 else size
    scene.render.resolution_x = scene.render.resolution_y = face_size
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.view_settings.exposure = -.44
    scene.world = bpy.data.worlds.new('Ambiente do estúdio')
    scene.world.use_nodes = True
    scene.world.node_tree.nodes['Background'].inputs[0].default_value = (.23,.209,.185,1)
    scene.world.node_tree.nodes['Background'].inputs[1].default_value = .37
    camera = lib.camera(scene,'Câmera de produto', target+Vector(design.view).normalized()*(4*scale),target)
    camera.data.type = 'ORTHO'
    camera.data.clip_start = .005
    if design.suspended:
        # An illuminated paper roll keeps the background light behind tall foliage.
        bpy.ops.mesh.primitive_plane_add(size=18*scale,
                                        location=target-Vector(design.view).normalized()*scale*2.3)
        background = bpy.context.object
        background.rotation_euler = camera.rotation_euler
        backdrop = material('Papel de fundo',(.46,.429,.38),1)
        node = backdrop.node_tree.nodes.get('Principled BSDF')
        node.inputs['Emission Color'].default_value = (.63,.587,.52,1)
        node.inputs['Emission Strength'].default_value = .82
        background.data.materials.append(backdrop)
        background.visible_diffuse = False
        background.visible_glossy = False
        background.visible_shadow = False
    rotation = camera.rotation_euler.to_matrix()
    low, high = lib.limits([rotation.transposed() @ (p-target) for p in points])
    camera.location += rotation @ Vector(((low.x+high.x)/2,(low.y+high.y)/2,0))
    camera.data.ortho_scale = (1.17 if design.build is sofa else 1.22)*max(high.x-low.x,high.y-low.y)

    paper = material('Fundo de estúdio · areia clara', (.62,.575,.51),.84)
    if not design.suspended:
        bpy.ops.mesh.primitive_plane_add(size=200*scale, location=(0,0,lo.z-.001))
        bpy.context.object.data.materials.append(paper)
    if design.slug == 'ficus-de-piso':
        nodes, links = paper.node_tree.nodes, paper.node_tree.links
        coords = nodes.new('ShaderNodeTexCoord')
        distance = nodes.new('ShaderNodeVectorMath')
        distance.operation = 'LENGTH'
        links.new(coords.outputs['Object'], distance.inputs[0])
        fade = nodes.new('ShaderNodeMapRange')
        fade.interpolation_type = 'SMOOTHSTEP'
        fade.inputs['From Min'].default_value = scale*.38
        fade.inputs['From Max'].default_value = scale*2
        fade.inputs['To Max'].default_value = .55
        links.new(distance.outputs['Value'], fade.inputs['Value'])
        shader = nodes.get('Principled BSDF')
        shader.inputs['Emission Color'].default_value = (.64,.60,.55,1)
        links.new(fade.outputs['Result'], shader.inputs['Emission Strength'])
    if design.suspended:
        block('Apoio de estúdio', (.44,.34,.075),(0,.117,-.0375),paper,.007)
    if design.slug == 'manta-drapeada':
        block('Apoio de estúdio',(.54,.48,.440),(0,-.272,.247),
              material('Suporte fosco',(.22,.18,.14),.81),.051)

    for name, offset, power, color, width, height in (
        ('Janela principal',(-1.5,-1.6,2.35),280,(1,.935,.865),2.2,1.65),
        ('Refletor branco',(1.8,-.70,1.18),81,(.94,.965,1),2.15,1.7),
        ('Luz de contorno',(.4,1.55,2),188,(1,.94,.86),1.5,1.8),
    ):
        data = bpy.data.lights.new(name,'AREA')
        data.shape, data.size, data.size_y = 'RECTANGLE',width*scale,height*scale
        data.energy, data.color = power*scale**2,color
        light = bpy.data.objects.new(name,data)
        scene.collection.objects.link(light)
        light.location = target+Vector(offset)*scale
        lib.aim(light,target)
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True,scene=scene.name)


def build(design, args):
    scene = bpy.data.scenes.new(design.name)
    export_dir = WORK / design.folder
    export_dir.mkdir(exist_ok=True)
    path = WORK / (design.slug + ('.study.png' if args.preview else '.png'))
    with lib.switch_scene(scene):
        design.build()
        objects = list(scene.objects)
        bpy.context.view_layer.update()
        if not design.suspended:
            lo, hi = lib.limits(lib.corners(objects,bpy.context.evaluated_depsgraph_get()))
            offset = Vector((-(lo.x+hi.x)/2,-(lo.y+hi.y)/2,-lo.z))
            # Preserve the draping origin relative to the studio support.
            if design.slug == 'manta-drapeada':
                offset.x = offset.y = 0
            for obj in objects:
                obj.location += offset
        collection = bpy.data.collections.new(design.name)
        scene.collection.children.link(collection)
        for obj in objects:
            for old in list(obj.users_collection):
                old.objects.unlink(obj)
            collection.objects.link(obj)
        if design.suspended:
            collection.instance_offset = (0,0,0)
        print('RENDER',design.name,flush=True)
        studio(scene,design,objects,path,args.size,args.samples)
        if not args.preview:
            export = bpy.data.scenes.new(design.name+' · Ativo')
            export.unit_settings.system = 'METRIC'
            export.collection.children.link(collection)
            collection.asset_mark()
            collection.asset_data.catalog_id = lib.catalog(design.folder)
            with bpy.context.temp_override(id=collection):
                bpy.ops.ed.lib_id_load_custom_preview(filepath=str(path))
            collection.asset_data.description = (
                'Coringa Elegance em escala real. Texturas incorporadas. '
                + ('Inserção na base do vaso.' if design.suspended else 'Inserção ao nível da base.')
            )
            lib.check_asset(collection,lib.catalog(design.folder))
            bpy.data.libraries.write(str(export_dir / (design.slug+'.blend')),{export},compress=True)
            bpy.data.scenes.remove(export)
    for obj in list(scene.objects):
        bpy.data.objects.remove(obj,do_unlink=True)
    bpy.data.scenes.remove(scene)
    bpy.data.collections.remove(collection)


def render_sheet(designs, target, old_catalog=None, previews=False):
    stem = '.study.png' if previews else '.png'
    rows = [(d.slug+stem, d.name, lib.CATEGORIES[d.folder], -1) for d in designs]
    if old_catalog:
        architecture = ['Contrapiso','Cortina wave estreita','Cortina wave larga','Esquadria da varanda',
            'Guarda-corpo','Laje da varanda','Painel de nogueira do jantar','Painel ripado do hall',
            'Paisagem urbana','Parede da estante','Parede leste','Parede sul','Piso de porcelanato',
            'Porta de entrada com batente','Rodapé leste','Rodapé sul','Terreno da cidade','Teto','Vão da varanda']
        retained = [(i,name,'Arquitetura') for i,name in enumerate(architecture)]
        retained += [(22,'Livros em pé','Decoração'),(33,'Quadro abstrato horizontal','Decoração'),
                     (34,'Quadro abstrato vertical','Decoração'),(35,'Tapete de juta','Decoração'),
                     (46,'Pendente de latão','Iluminação'),(48,'Mesa de apoio retangular','Móveis'),
                     (52,'Estante Evidence','Produtos Elegance')]
        finishes = ['Nogueira acetinada','Nogueira vertical','Bouclé creme','Trama de juta',
                    'Porcelanato acetinado','Reboco cal quente','Alumínio preto microtexturizado',
                    *[f'Cerâmica esmaltada {i:02d}' for i in range(1,5)],'Couro da cadeira de jantar']
        retained += [(i,name,'Materiais') for i,name in enumerate(finishes,53)]
        rows += [('',name,category,i) for i,name,category in retained]
        order = list(lib.CATEGORIES.values())
        rows.sort(key=lambda row: (order.index(row[2]),row[1].lower()))
    labels = WORK / 'labels.txt'
    labels.write_text('\n'.join('|'.join(map(str,row)) for row in rows),encoding='utf-8-sig')
    script = r"""
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$work=$env:CORINGAS_WORK
$rows=Get-Content -Encoding UTF8 (Join-Path $work 'labels.txt')
$old=$null
$cols=4
$tile=[int]$env:CORINGAS_TILE
if ($env:CORINGAS_OLD) { $old=[Drawing.Bitmap]::FromFile($env:CORINGAS_OLD); $cols=6 }
$gap=[int]($tile*.045)
$margin=[int]($tile*.12)
$label=[int]($tile*.115)
$heading=[int]($tile*.18)
$hero=(!$old -and $rows.Count -eq 17)
$slots=@()
if ($hero) { $slots=@(0,2,3,6,7)+(8..19) } else { $slots=@(0..($rows.Count-1)) }
$img=[Drawing.Bitmap]::new((2*$margin+$cols*$tile+($cols-1)*$gap),($heading+$margin+[Math]::Ceiling(($slots[-1]+1)/$cols)*($tile+$label+$gap)))
$g=[Drawing.Graphics]::FromImage($img)
$g.Clear([Drawing.Color]::FromArgb(246,241,233))
$g.InterpolationMode=[Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
$g.TextRenderingHint=[Drawing.Text.TextRenderingHint]::AntiAliasGridFit
$ink=[Drawing.SolidBrush]::new([Drawing.Color]::FromArgb(45,34,26))
$muted=[Drawing.SolidBrush]::new([Drawing.Color]::FromArgb(115,86,64))
$font=[Drawing.Font]::new('Segoe UI',[single]($tile*.043),[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
$small=[Drawing.Font]::new('Segoe UI',[single]($tile*.031),[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
$title=[Drawing.Font]::new('Georgia',[single]($tile*.089),[Drawing.FontStyle]::Regular,[Drawing.GraphicsUnit]::Pixel)
$g.DrawString($env:CORINGAS_TITLE,$title,$ink,$margin,[single]($heading*.18))
for($i=0;$i -lt $rows.Count;$i++) {
    $name,$item,$group,$index=$rows[$i].Split('|')
    $idx=[int]$index
    $slot=$slots[$i]
    $x=$margin+($slot % $cols)*($tile+$gap)
    $y=$heading+[Math]::Floor($slot/$cols)*($tile+$label+$gap)
    $w=$tile
    $h=$tile
    if ($hero -and $i -eq 0) {
        $w=2*$tile+$gap
        $h=$w+$label
    }
    $dest=[Drawing.Rectangle]::new($x,$y,$w,$h)
    if($idx -lt 0) {
        $render=[Drawing.Image]::FromFile((Join-Path $work $name))
        if ($hero -and $i -eq 0) {
            $cropHeight=[int]($render.Width*$h/$w)
            if ($cropHeight -gt $render.Height) {
                $cropWidth=[int]($render.Height*$w/$h)
                $crop=[Drawing.Rectangle]::new([int](($render.Width-$cropWidth)/2),0,$cropWidth,$render.Height)
                $g.DrawImage($render,$dest,$crop,[Drawing.GraphicsUnit]::Pixel)
            } else { $g.DrawImage($render,$dest) }
        } else { $g.DrawImage($render,$dest) }
        $render.Dispose()
    } else {
        $crop=[Drawing.Rectangle]::new((39+244*($idx%6)),(78+247*[Math]::Floor($idx/6)),192,192)
        $g.DrawImage($old,$dest,$crop,[Drawing.GraphicsUnit]::Pixel)
    }
    $g.DrawString($item,$font,$ink,$x,($y+$h+$tile*.009))
    $g.DrawString($group,$small,$muted,$x,($y+$h+$tile*.06))
}
$img.Save($env:CORINGAS_TARGET,[Drawing.Imaging.ImageFormat]::Png)
if($old){$old.Dispose()}
$g.Dispose()
$img.Dispose()
"""
    env = {**os.environ, 'CORINGAS_WORK':str(WORK), 'CORINGAS_TARGET':str(target),
           'CORINGAS_TILE':str(246 if old_catalog else (370 if previews else 720)),
           'CORINGAS_TITLE':'Elegance · Biblioteca da sala 360°' if old_catalog else 'Elegance · Coringas contemporâneos',
           'CORINGAS_OLD':str(old_catalog or '')}
    subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-EncodedCommand',
                    base64.b64encode(script.encode('utf-16-le')).decode('ascii')],env=env,check=True)


def backup_library():
    if not BACKUP.exists():
        shutil.copytree(LIBRARY,BACKUP)
    if not (BACKUP/'produtos-elegance/estante-evidence.blend').is_file():
        raise RuntimeError('A cópia da biblioteca anterior está incompleta.')


def verify(path, design):
    bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False)
    lib.assert_packed()
    assets = [item for item in [*bpy.data.collections,*bpy.data.materials] if item.asset_data]
    collection, = assets
    lib.check_asset(collection,lib.catalog(design.folder))
    pixels = collection.preview.image_pixels
    if len(set(pixels[::max(1,len(pixels)//137)])) < 10:
        raise RuntimeError(f'Prévia vazia: {path}')
    if collection.name != design.name or set(collection.all_objects) != set(bpy.context.scene.objects):
        raise RuntimeError(f'Coleção inválida: {path}')


def publish():
    backup_library()
    for slug in RETIRED:
        target = LIBRARY/'decoracao'/(slug+'.blend')
        if target.exists() and not (BACKUP/'decoracao'/target.name).is_file():
            raise RuntimeError(f'Falta cópia de segurança de {target.name}.')
    for design in DESIGNS:
        verify(WORK/design.folder/(design.slug+'.blend'),design)
    render_sheet(DESIGNS,WORK/'coringas.png')
    render_sheet(DESIGNS,WORK/'catalogo.png',BACKUP/'catalogo.png')
    for design in DESIGNS:
        filename = design.slug+'.blend'
        source = WORK/design.folder/filename
        target = LIBRARY/design.folder/filename
        temporary = target.with_suffix('.coringas.tmp')
        shutil.copy2(source,temporary)
        temporary.replace(target)
    for slug in RETIRED:
        target = LIBRARY/'decoracao'/(slug+'.blend')
        target.unlink(missing_ok=True)
    for filename in ('coringas.png','catalogo.png'):
        shutil.copy2(WORK/filename,LIBRARY/filename)
    print(f'Publicados {len(DESIGNS)} ativos verificados.',flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preview',action='store_true')
    parser.add_argument('--publish',action='store_true',help='Verifica e instala os renders e ativos preparados.')
    parser.add_argument('--only',nargs='+')
    parser.add_argument('--size',type=int)
    parser.add_argument('--samples',type=int)
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    WORK.mkdir(exist_ok=True)
    if args.publish:
        publish()
        return
    args.size = args.size or (480 if args.preview else 880)
    args.samples = args.samples or (8 if args.preview else 24)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    load_materials()
    selected = [d for d in DESIGNS if not args.only or d.slug in args.only]
    if not selected or (args.only and len(set(args.only)) != len(selected)):
        parser.error('Nome de ativo desconhecido em --only.')
    for design in selected:
        build(design,args)
    if args.preview:
        render_sheet(selected,WORK/'estudos.png',previews=True)


if __name__ == '__main__':
    main()










