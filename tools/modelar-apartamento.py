"""Author all showroom furnishings in Blender.

From the checkout root:
  node tools/export-showroom.cjs /tmp/context.json --somente-arquitetura
  blender -b -P tools/modelar-apartamento.py -- /tmp/context.json dist/assets/showroom/mobiliario.js /tmp/apartamento.blend
Then export the complete geometry again without --somente-arquitetura before baking the maps.
The web export and the editable Blender furniture use the same meshes.
"""
import json
import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).parent))
from materiais_apartamento import criar_material

context_path, web_path, blend_path = map(Path, sys.argv[sys.argv.index("--")+1:])
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
randomizer = random.Random(31)
materials = {}
objects = []
TAU = 2 * math.pi

def xyz(point):
    x,y,z = point
    return x,-z,y

def web(point):
    return point.x, point.z, -point.y

def material(hex_color, kind):
    key = hex_color,kind
    if key not in materials:
        materials[key] = criar_material(hex_color,kind)
    return materials[key]

def mesh_object(name, points, faces, color, kind, smooth=True, collection=None):
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata([xyz(point) for point in points],[],faces)
    mesh.validate()
    mesh.update()
    obj=bpy.data.objects.new(name,mesh)
    (collection or bpy.context.collection).objects.link(obj)
    mesh.materials.append(material(color,kind))
    for poly in mesh.polygons:
        poly.use_smooth=smooth
    objects.append((obj,color,kind))
    return obj

def upholstered(name, center, dimensions, radius, color, rotation=0, ripple=0, kind="tecido"):
    # Six sampled panels meet along the rounded edge. Shared vertices keep normals continuous.
    extent=[size/2 for size in dimensions]
    radius=min(radius,*[scale*.93 for scale in extent])
    core=[scale-radius for scale in extent]
    divisions=[max(3,min(15,math.ceil(size/.13))) for size in dimensions]
    co, polys, index=[],[],{}
    ca,sa=math.cos(rotation),math.sin(rotation)
    for normal_axis in range(3):
        a,b=[i for i in range(3) if i!=normal_axis]
        for sign in [-1,1]:
            grid={}
            for i in range(divisions[a]+1):
                for j in range(divisions[b]+1):
                    source=[0.,0.,0.]
                    source[normal_axis]=sign*extent[normal_axis]
                    source[a]=(2*i/divisions[a]-1)*extent[a]
                    source[b]=(2*j/divisions[b]-1)*extent[b]
                    key=tuple(round(v,7) for v in source)
                    if key not in index:
                        interior=[min(max(v,-limit),limit) for v,limit in zip(source,core)]
                        n=Vector([v-Q for v,Q in zip(source,interior)]).normalized()
                        wave=ripple*(.45*math.sin(source[a]*13+source[b]*9)+.55*math.cos(source[b]*17))
                        x,y,z=[v+n[i]*(radius+wave) for i,v in enumerate(interior)]
                        index[key]=len(co)
                        co.append((center[0]+x*ca-z*sa,center[1]+y,center[2]+x*sa+z*ca))
                    grid[i,j]=index[key]
            for i in range(divisions[a]):
                for j in range(divisions[b]):
                    face=[grid[i,j],grid[i+1,j],grid[i+1,j+1],grid[i,j+1]]
                    A,B,C=[Vector(co[k]) for k in face[:3]]
                    mid=sum((Vector(co[k]) for k in face),Vector())/4-Vector(center)
                    if (B-A).cross(C-A).dot(mid)<0:
                        face.reverse()
                    polys.append(face)
    return mesh_object(name,co,polys,color,kind)

def lathe(name,x,z,rings,color,kind,ellipse=1,segments=40,organic=0):
    vertices=[]
    for y,r in rings:
        for i in range(segments):
            angle=i*TAU/segments
            smooth=1+organic*(math.cos(3*angle+.3)+.45*math.sin(2*angle))
            vertices.append((x+r*smooth*math.cos(angle),y,z+r*smooth*ellipse*math.sin(angle)))
    quads=[]
    for j in range(len(rings)-1):
        for i in range(segments):
            k=(i+1)%segments
            quads.append([j*segments+i,(j+1)*segments+i,(j+1)*segments+k,j*segments+k])
    return mesh_object(name,vertices,quads,color,kind)

def stem(name,start,end,width,color):
    vector=Vector(xyz(end))-Vector(xyz(start))
    bpy.ops.mesh.primitive_cone_add(vertices=7,radius1=width,radius2=width*.45,
        depth=vector.length,location=(Vector(xyz(start))+Vector(xyz(end)))*.5)
    obj=bpy.context.object
    obj.name=name
    obj.rotation_euler=vector.to_track_quat('Z','Y').to_euler()
    obj.data.materials.append(material(color,'folha'))
    for poly in obj.data.polygons:
        poly.use_smooth=len(poly.vertices)==4
    objects.append((obj,color,'folha'))

def leaf(name,origin,direction,length,width,color,tip=-.05):
    ux,uz=direction
    vx,vz=-uz,ux
    points=[]
    across=[-1,-.53,0,.53,1]
    for j in range(9):
        t=j/8
        shape=max(.025,math.sin(math.pi*t)**.82*(1.12-.24*t))
        for u in across:
            flex=math.sin(math.pi*t)*.084 + t*tip
            rib=shape*width*(.32-.32*abs(u)) + .013*math.sin(t*15)*abs(u)
            points.append((origin[0]+ux*length*t+vx*u*width*shape,
                origin[1]+flex+rib,origin[2]+uz*length*t+vz*u*width*shape))
    faces=[]
    for row in range(8):
        for col in range(4):
            a=row*5+col
            faces.append([a,a+1,a+6,a+5])
    obj=mesh_object(name,points,faces,color,'folha')
    # A distinct central strip follows the bend, with a lighter natural green.
    obj.data.materials.append(material('#6b7950','folha'))
    for i,p in enumerate(obj.data.polygons):
        if i%4==1 and i<20:
            p.material_index=1
    return obj

def ficus(name,x,z,y,scale,count):
    def at(height):
        return y+height*scale
    lathe(f"{name} · vaso",x,z,[(at(.009),.136*scale),(at(.017),.151*scale),(at(.17),.19*scale),
        (at(.235),.192*scale),(at(.254),.182*scale),(at(.253),.169*scale),(at(.218),.168*scale)],
        '#74584a','cerâmica',1,30)
    lathe(f"{name} · terra",x,z,[(at(.219),.169*scale),(at(.219),.002*scale)],'#332e26','cerâmica',1,20)
    crown=(x+.065*scale,at(.97),z-.02*scale)
    stem(f"{name} · tronco",(x,at(.22),z),crown,.022*scale,'#61513b')
    greens=['#3b5635','#4a6840','#526747','#65764c','#344b31','#586d3d']
    for i in range(count):
        angle=i*2.399963+randomizer.uniform(-.29,.29)
        t=i/(count-1)
        h=.43+t*.61
        ux,uz=math.cos(angle),math.sin(angle)
        length=scale*(.26+.15*math.sin(t*math.pi)+randomizer.uniform(-.07,.07))
        origin=(x+.054*t*scale,at(h),z-.02*t*scale)
        reach=length*.36
        start=(origin[0]+ux*reach,origin[1]+.044*scale,origin[2]+uz*reach)
        stem(f"{name} · pecíolo {i+1}",origin,start,.006*scale,'#73744a')
        leaf(f"{name} · folha {i+1}",start,(ux,uz),length,.29*length,greens[i%len(greens)],randomizer.uniform(-.10,.06)*scale)

# Sofa, separate upholstery pieces and wooden feet.
upholstered('Sofá · base estofada',(3.10,.285,7.99),(.86,.28,2.84),.115,'#aa8d71',ripple=.006)
upholstered('Sofá · estrutura inferior',(3.08,.153,7.97),(.75,.085,2.72),.025,'#50382b',kind='madeira')
upholstered('Sofá · encosto contínuo',(2.73,.601,7.99),(.225,.63,2.80),.091,'#bd9e80',ripple=.009)
for index in range(3):
    z=7.12+index*.855
    upholstered(f'Sofá · assento {index+1}',(3.17,.466,z),(.65,.22,.828),.103,'#d1b89a',ripple=.011)
    upholstered(f'Sofá · almofada de encosto {index+1}',(2.877,.737,z),(.272,.454,.811),.11,'#c4a486',ripple=.015)
for z in (6.61,9.37):
    upholstered('Sofá · braço',(3.105,.484,z),(.87,.405,.244),.095,'#b89b7e',ripple=.008)
    for x in (2.798,3.388):
        lathe('Sofá · pé de madeira',x,z,[(.031,.027),(.051,.036),(.16,.046)],'#59422d','madeira',1,12)
upholstered('Almofada · verde oliva',(3.014,.792,6.946),(.201,.383,.386),.094,'#626951',.19,.014)
upholstered('Almofada · canela',(3.024,.757,9.077),(.195,.342,.345),.086,'#966951',-.19,.012)
upholstered('Almofada lombar · areia',(3.026,.661,8.807),(.155,.245,.411),.071,'#dad0b9',-.06,.010)
# Curved throw drapes over the near arm.
points=[]
for i in range(19):
    t=i/18
    for j in range(15):
        u=j/14
        x=2.78+.62*t
        z=9.26+.375*u+.028*math.sin(t*7+u*4)
        y=.663+.042*math.sin(t*math.pi)-.33*max(0,(u-.43)/.57)**1.55+.019*math.cos(t*34+u*7)
        points.append((x,y,z))
throw_faces=[[i*15+j,i*15+j+1,(i+1)*15+j+1,(i+1)*15+j] for i in range(18) for j in range(14)]
mesh_object('Manta · dobras do tecido',points,throw_faces,'#796047','tecido')

# Rounded walnut table with a recessed cylindrical pedestal and stoneware.
lathe('Mesa de centro · tampo arredondado',4.98,7.88,[
    (.389,.003),(.389,.65),(.392,.712),(.401,.745),(.415,.759),(.440,.757),
    (.452,.735),(.459,.699),(.463,.65),(.463,.003)],'#755036','madeira',.65,52,.042)
lathe('Mesa de centro · pedestal',4.98,7.88,[
    (.039,.188),(.049,.211),(.071,.225),(.11,.211),(.29,.184),(.366,.193),(.402,.221)],
    '#58402e','madeira',.9,36)
lathe('Vaso · cerâmica fosca',5.207,7.882,[(.466,.076),(.477,.104),(.53,.117),(.599,.106),
    (.651,.077),(.692,.055),(.701,.044),(.684,.037),(.626,.040)],'#ad7b5a','cerâmica',.90,30)
lathe('Tigela · travertino',5.389,7.913,[(.465,.054),(.470,.076),(.487,.106),(.520,.132),
    (.527,.122),(.497,.092),(.482,.061),(.482,.003)],'#baac90','cerâmica',1.04,32)
upholstered('Livro · capa inferior',(4.648,.484,7.735),(.395,.036,.235),.008,'#705c45',.11,kind='madeira')
upholstered('Livro · papel',(4.648,.500,7.735),(.372,.027,.220),.005,'#d7c9ad',.11,kind='cerâmica')
upholstered('Livro · capa superior',(4.648,.521,7.735),(.393,.012,.234),.004,'#957650',.11,kind='madeira')
upholstered('Livro aberto · páginas',(4.793,.54,7.752),(.289,.028,.173),.010,'#ded2bc',-.18,kind='cerâmica')
ficus('Ficus da janela',2.60,5.95,0,1.39,22)
ficus('Verde do aparador',7.51,5.52,.83,.55,11)

def mark(obj, group=0):
    obj["grupo_showroom"] = group
    return obj

def panel(name, x, y, z, w, h, d, tint, kind="madeira", edge=.009, group=0):
    """Cabinet panels and stone slabs with a distinct narrow bevel."""
    import bmesh
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    for vertex in bm.verts:
        a,b,c = vertex.co
        vertex.co = xyz((x+w*(a+.5), y+h*(b+.5), z+d*(c+.5)))
    if edge:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(edge,w/4,h/4,d/4),
                        segments=1, affect="EDGES")
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    mesh.materials.append(material(tint,kind))
    objects.append((obj,tint,kind))
    return mark(obj,group)

def glass_door(name,x,y,z,h,d,group,direction=-1):
    profile = '#292724'
    width = .027
    for height in (0,h-width):
        panel(name+" · travessa",x-.017,y+height,z,.034,width,d,profile,"metal",.002,group)
    for side in (0,d-width):
        panel(name+" · montante",x-.017,y+width,z+side,.034,h-width*2,width,profile,"metal",.002,group)
    offset=x+direction*.011
    glass=mesh_object(name+" · vidro",[(offset,y+width,z+width),(offset,y+width,z+d-width),
         (offset,y+h-width,z+d-width),(offset,y+h-width,z+width)],[[0,1,2,3]],
         '#8c7460','vidro',False)
    mark(glass,group)

def bowl(name,x,y,z,r,tint,aspect=1):
    return lathe(name,x,z,[(y,r*.19),(y+.007,r*.34),(y+.026,r*.70),(y+.062,r),
        (y+.069,r),(y+.071,r*.93),(y+.058,r*.91),(y+.026,r*.66),(y+.015,r*.19),(y+.015,r*.01)],tint,"cerâmica",aspect,24)

def lamp(name,x,y,z,r,hanging=False):
    brass='#94704c'
    if hanging:
        lathe(name+" · cabo",x,z,[(y,.007),(2.48,.007)],'#3c3025','metal',1,9)
        panel(name+" · canopla",x-.048,2.445,z-.048,.096,.044,.096,brass,"metal",.006)
    else:
        lathe(name+" · base",x,z,[(y-.36,r*.65),(y-.35,r*.64),(y-.332,r*.56),(y-.325,.02)],brass,"metal",1,20)
        lathe(name+" · haste",x,z,[(y-.34,.012),(y,.012)],brass,"metal",1,12)
    lathe(name+" · cúpula",x,z,[(y-.116,r),(y-.109,r),(y-.03,r*.96),(y+.053,r*.77),
        (y+.09,r*.45),(y+.103,r*.13)],'#c0a47e','tecido',1,32)
    lathe(name+" · difusor",x,z,[(y-.119,r*.025),(y-.119,r*.90)],'#f7d69d','cerâmica',1,24)

def curtain(name,x,y,z,width,height,axis):
    points=[]
    columns=max(20, round(width*55))
    rows=9
    for j in range(rows):
        v=j/(rows-1)
        for i in range(columns+1):
            u=i/columns
            fold=(.026+.014*v)*math.sin(u*math.pi*12+.55*v)+.009*math.sin(u*math.pi*24)
            drop=height*v+.014*math.sin(u*math.pi*12)*v
            point=(x+width*u,y-drop,z+fold) if axis=="x" else (x+fold,y-drop,z+width*u)
            points.append(point)
    indices=[]
    for j in range(rows-1):
        for i in range(columns):
            a=j*(columns+1)+i
            indices.append([a,a+1,a+columns+2,a+columns+1])
    obj=mesh_object(name,points,indices,'#ddd0b9','tecido')
    obj["dupla_face"]=True

def room_collection(name,start):
    collection=bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(collection)
    for obj,_,_ in objects[start:]:
        for old in tuple(obj.users_collection):
            old.objects.unlink(obj)
        collection.objects.link(obj)
    return len(objects)

# Sala: the sofa, table and plants already authored above, plus the complete fittings.
panel('Sala · tapete de lã',3.06,.012,6.49,4.24,.029,2.94,'#ab9b86','tapete',.010)
for name,x,z,w,d in [('frente',3.18,6.61,4,.024),('fundo',3.18,9.28,4,.024),
                     ('esquerda',3.18,6.634,.024,2.646),('direita',7.156,6.634,.024,2.646)]:
    panel('Tapete · borda tecida '+name,x,.041,z,w,.004,d,'#79634f','tapete',.001)
panel('Sala · trilho cortina janela',2.47,2.416,9.635,3.64,.033,.036,'#292724','metal',.004)
for x in [2.48,5.66]:
    curtain('Sala · cortina da janela',x,2.411,9.63,.42,2.32,'x')
for z in [6.26,8.04]:
    curtain('Sala · cortina da varanda',2.265,2.44,z,.27,2.34,'z')
lamp('Sala · pendente maior',4.72,2.07,7.47,.215,True)
lamp('Sala · pendente menor',5.24,2.19,7.74,.163,True)

panel('Sala · painel da estante',3.02,.025,5.268,2.8,2.37,.084,'#775744','madeira',.006,7)
for i in range(16):
    panel('Painel · ripa',3.06+i*.167,.032,5.349,.024,2.35,.020,'#5a3e30','madeira',.005,7)
for x in [3.22,4.42,5.63]:
    for z in [5.56,5.98]:
        panel('Estante · montante de alumínio',x,.052,z,.043,2.12,.045,'#292724','metal',.003)
for y in [.19,.69,1.2,1.71,2.14]:
    panel('Estante · prateleira',3.22,y,5.56,2.463,.048,.486,'#876445','madeira',.006)
    panel('Estante · fita de luz',3.26,y-.009,6.017,2.38,.009,.012,'#ffdf8a','cerâmica',.001,5)
for i,tint in enumerate(('#a48c70','#c3ae93','#7c6b55','#a56e54','#a5a286','#7e5c4b')):
    panel('Estante · capa de livro',4.51+i*.075,.741,5.78,.058,.17+(i%3)*.047,.195,tint,'tecido',.003)
bowl('Estante · peça de cerâmica',5.3,1.249,5.81,.135,'#b1a18c')
ficus('Estante · folhagem',3.49,5.76,1.25,.49,8)

panel('Sala · aparador com gavetas',6.59,.479,5.32,1.21,.355,.39,'#775742','madeira',.014)
for i in range(3):
    panel('Aparador · frente de gaveta',6.607+i*.396,.498,5.704,.382,.305,.022,'#806149','madeira',.004)
    panel('Aparador · puxador',6.734+i*.396,.746,5.723,.129,.015,.017,'#292724','metal',.003)
for x in [6.63,7.709]:
    for z in [5.34,5.64]:
        panel('Aparador · pé',x,.022,z,.044,.464,.047,'#292724','metal',.005)
panel('Sala · moldura',6.57,1.09,5.181,1.03,.77,.046,'#4f3c32','madeira',.010,7)
panel('Sala · tela em linho',6.601,1.122,5.225,.968,.706,.015,'#d4c4ae','tecido',.002,7)
panel('Obra · faixa ocre',6.74,1.244,5.24,.53,.257,.004,'#a17d54','tecido',0,7)
panel('Obra · faixa terra',6.88,1.402,5.245,.56,.256,.004,'#795749','tecido',0,7)
start=room_collection('01 · Sala',0)

# Varanda: seats, a bistro table, pots, and woven outdoor cushions.
for index,(x,z) in enumerate(((.42,7.22),(1.18,8.20))):
    upholstered('Varanda · assento', (x,.45,z),(.53,.13,.49),.052,'#b59f80',kind='tecido')
    panel('Varanda · encosto',x-.247,.517,z-.22,.053,.315,.444,'#785a43','madeira',.01)
    for offset in [-.17,.17]:
        for side in [-.17,.17]:
            panel('Varanda · pé',x+offset,.025,z+side,.035,.39,.035,'#292724','metal',.005)
lathe('Varanda · tampo de bistrô',1.16,7.37,[(.68,.015),(.68,.305),(.694,.325),(.721,.325),(.732,.308),(.732,.015)],'#8b694f','madeira',1,38)
lathe('Varanda · coluna',1.16,7.37,[(.026,.127),(.071,.110),(.14,.045),(.672,.045)],'#292724','metal',1,22)
ficus('Varanda · planta alta',.44,5.78,0,1.34,12)
ficus('Varanda · vaso baixo',.43,9.32,0,.84,10)
start=room_collection('02 · Varanda',start)

# Cozinha: split cabinet fronts with toe-kick, a stone island, lit display and hardware.
oak='#816248'
walnut='#664832'
counter='#d2c2aa'
def kitchen_bank(z,depth,bays):
    panel('Bancada · corpo',11.08,.108,z,.63,.81,depth,oak,'madeira',.01)
    panel('Bancada · rodapé recuado',11.15,.023,z,.52,.09,depth,'#4b392d','madeira',.004)
    panel('Bancada · pedra',10.984,.92,z,.743,.052,depth+.012,counter,'pedra',.012)
    for i in range(bays):
        spacing=depth/bays
        Z=z+spacing*i+.009
        panel('Bancada · frente',11.04,.134,Z,.046,.737,spacing-.018, '#8c6d51','madeira',.007)
        panel('Bancada · puxador',11.015,.812,Z+spacing*.23,.034,.018,spacing*.54,'#292724','metal',.004)
kitchen_bank(5.38,1.012,2)
kitchen_bank(7.81,1.86,3)
panel('Cozinha · cooktop de vidro',11.09,.974,8.185,.502,.014,.80,'#282a28','eletro',.006)
for x,z,r in [(11.226,8.398,.095),(11.436,8.405,.08),(11.224,8.745,.073),(11.443,8.746,.102)]:
    lathe('Cooktop · marcação circular',x,z,[(.989,r),(.989,r+.0028)],'#807a70','eletro',1,24)

panel('Cristaleira · fundo',11.651,.06,6.40,.072,2.27,1.39,walnut,'madeira',.004)
for z in [6.4,7.736]:
    panel('Cristaleira · lateral',11.082,.06,z,.58,2.27,.052,walnut,'madeira',.006)
for y in [.08,.50,.94,1.385,1.83,2.272]:
    panel('Cristaleira · prateleira',11.091,y,6.457,.571,.047,1.275,'#967148','madeira',.006)
    if y<2:
        for j,z in enumerate([6.66,7.39]):
            for k in range(2):
                bowl('Cristaleira · louça empilhada',11.38,y+.049+k*.038,z,.105+j*.021,'#dbccb4')
for z,group in [(6.46,0),(7.09,2)]:
    glass_door('Cristaleira · porta de giro',11.07,.13,z,2.13,.626,group)
    panel('Cristaleira · puxador',11.012,1.073,z+(.055 if group else .547),.039,.232,.019,'#b0946c','metal',.005,group)

panel('Ilha · corpo',8.108,.098,7.043,.694,.817,2.34,walnut,'madeira',.011)
panel('Ilha · rodapé',8.173,.018,7.087,.56,.088,2.25,'#47382d','madeira',.004)
for i in range(3):
    panel('Ilha · frente de armazenamento',8.778,.139,7.08+.765*i,.041,.713,.731,oak,'madeira',.006)
    panel('Ilha · puxador cava',8.815,.788,7.21+.765*i,.018,.035,.44,'#403328','madeira',.004)
panel('Ilha · tampo em pedra',7.997,.905,6.980,.916,.083,2.48,counter,'pedra',.019)
bowl('Ilha · fruteira',8.49,.988,7.96,.146,'#ad8870')
ficus('Ilha · folhagem',8.49,8.68,.988,.44,8)
lamp('Cozinha · pendente 1',8.44,2.16,7.65,.135,True)
lamp('Cozinha · pendente 2',8.44,2.16,8.56,.135,True)
for z in [7.43,8.25,9.06]:
    upholstered('Banqueta · assento acolchoado',(7.57,.723,z),(.405,.109,.405),.049,'#a88e73',kind='tecido')
    for u,v in [(-1,-1),(-1,1),(1,-1),(1,1)]:
        stem('Banqueta · perna',(7.57+u*.167,.055,z+v*.168),(7.57+u*.117,.692,z+v*.117),.016,'#403429')
    for i in [0,1]:
        panel('Banqueta · apoio para pés',7.40,.277,z-.16+i*.30,.338,.023,.024,'#292724','metal',.003)
start=room_collection('03 · Cozinha',start)

# Laundry with visible hardware, framed moving leaf, and a front-load appliance.
panel('Lavanderia · gabinete inferior',13.21,.094,7.83,.56,.797,1.82,'#b4a18a','madeira',.010)
panel('Lavanderia · tampo de pedra',13.145,.899,7.81,.666,.065,1.86,'#bcafa0','pedra',.013)
for i in range(3):
    panel('Lavanderia · frente de gabinete',13.178,.133,7.852+i*.582,.049,.70,.545,'#ad9a82','madeira',.009)
    panel('Lavanderia · puxador',13.146,.772,7.963+i*.582,.032,.019,.274,'#292724','metal',.003)
panel('Lavadora · gabinete',12.55,.055,7.83,.58,.794,.644,'#d4cbc0','eletro',.035)
panel('Lavadora · painel de controle',12.57,.729,8.466,.55,.095,.022,'#bcb0a2','metal',.006)
panel('Lavadora · visor',12.635,.754,8.489,.165,.039,.006,'#313332','eletro',.003)
def disk_z(name,x,y,z,outer,inner,tint,kind,group=0):
    rings=[]
    for r,offset in [(inner,0),(outer*.965,0),(outer,.009),(outer*.978,.017),(inner,.018)]:
        rings.extend([(x+r*math.cos(i*TAU/40),y+r*math.sin(i*TAU/40),z+offset) for i in range(40)])
    indices=[[row*40+i,row*40+(i+1)%40,(row+1)*40+(i+1)%40,(row+1)*40+i] for row in range(4) for i in range(40)]
    return mark(mesh_object(name,rings,indices,tint,kind),group)
disk_z('Lavadora · aro inox',12.84,.445,8.48,.242,.188,'#837970','metal')
disk_z('Lavadora · visor fumê',12.84,.445,8.491,.184,.001,'#3d403c','eletro')
disk_z('Lavadora · seletor',12.961,.775,8.49,.028,.001,'#81756a','metal')
panel('Aéreo · fundo',13.73,1.566,6.42,.061,.604,.77,walnut,'madeira',.007)
for z in [6.42,7.139]:
    panel('Aéreo · lateral',13.113,1.566,z,.638,.604,.05,oak,'madeira',.005)
for y in [1.566,2.12]:
    panel('Aéreo · travessa',13.112,y,6.45,.63,.047,.71,oak,'madeira',.005)
for i in range(3):
    upholstered('Aéreo · toalha dobrada',(13.44,1.645+i*.052,6.894),(.266,.058,.299),.021,'#d3c0a4',kind='tecido')
glass_door('Aéreo · folha basculante',13.113,1.61,6.46,.51,.69,4)
panel('Aéreo · puxador',13.048,1.644,6.709,.029,.028,.214,'#9e8263','metal',.006,4)
panel('Lavanderia · cesto com tampa',13.31,.029,9.15,.424,.49,.455,'#9b7c58','tapete',.043)
start=room_collection('04 · Lavanderia',start)

# Bedrooms: upholstered beds, nightstands, wardrobe, workstation, lighting and curtains.
def bed_set(name,x,z,w,d,linen):
    panel(name+' · estrado',x,.09,z,w,.31,d,'#644b38','madeira',.025)
    upholstered(name+' · colchão',(x+w/2,.478,z+d/2),(w,.153,d),.052,'#e0d6c4')
    upholstered(name+' · colcha',(x+w/2,.608,z+d*.595),(w*1.041,.112,d*.80),.044,linen,ripple=.006)
    headboard_w=w+.086
    upholstered(name+' · cabeceira', (x+w/2,.74,z-.028),(headboard_w,.99,.157),.070,'#a08b72',ripple=.007)
    for i in range(2):
        upholstered(name+' · travesseiro',(x+w*(.26+.48*i),.718,z+.295),(w*.425,.207,.389),.081,'#d7c8b0',ripple=.010)
    upholstered(name+' · manta aos pés',(x+w/2,.694,z+d-.38),(w*1.05,.072,.49),.028,'#8e7155',ripple=.004)
def nightstand(name,x,z):
    panel(name+' · corpo',x,.113,z,.445,.412,.45,'#8d6b50','madeira',.014)
    for i in range(2):
        panel(name+' · gaveta',x+.011,.133+.187*i,z+.438,.422,.174,.027,'#967258','madeira',.007)
        panel(name+' · puxador',x+.164,.245+.187*i,z+.466,.122,.013,.018,'#292724','metal',.003)
    for dx in [.031,.378]:
        for dz in [.032,.379]:
            panel(name+' · pé',x+dx,.026,z+dz,.031,.105,.033,'#292724','metal',.004)
    lamp(name+' · abajur',x+.223,.899,z+.227,.132)
bed_set('Quarto 1 · cama',1.32,.626,1.53,2.48,'#b6a68f')
nightstand('Quarto 1 · criado',2.988,.779)
curtain('Quarto 1 · cortina esquerda',1.04,2.44,.217,.40,2.28,'x')
curtain('Quarto 1 · cortina direita',2.96,2.44,.217,.35,2.28,'x')
panel('Roupeiro · costas',.222,.071,1.54,.061,2.14,1.98,walnut,'madeira',.006)
for z in [1.54,3.466]:
    panel('Roupeiro · lateral',.246,.071,z,.761,2.14,.059,walnut,'madeira',.005)
for y in [.071,.61,1.87,2.158]:
    panel('Roupeiro · prateleira',.249,y,1.59,.735,.047,1.866,'#967451','madeira',.006)
panel('Roupeiro · varão',.486,1.721,1.636,.032,.033,1.742,'#a78b65','metal',.006)
for i,z in enumerate([1.704,1.83,1.954,2.091,2.239,2.422]):
    stem('Roupeiro · cabide',(.495,1.699,z),(.36,1.583,z),.010,'#a78b65')
    upholstered('Roupeiro · peça de roupa',(.47,1.376,z),(.239,.611,.061),.023,
         ['#ac9a84','#825943','#cab99f','#9e9278','#695d4e','#b8a587'][i],ripple=.015)
for y in [.129,2.068]:
    panel('Roupeiro · trilho',.953,y,1.6,.081,.026,1.833,'#292724','metal',.003)
for z,group in [(1.61,3),(2.54,0)]:
    glass_door('Roupeiro · porta de correr',1.013,.13,z,1.94,.91,group,1)
    panel('Roupeiro · puxador',1.033,.87,z+.746,.028,.234,.025,'#292724','metal',.006,group)
start=room_collection('05 · Quarto 1',start)

bed_set('Quarto 2 · cama',10.35,.63,1.73,2.48,'#9b907c')
nightstand('Quarto 2 · criado',12.24,.779)
curtain('Quarto 2 · cortina esquerda',9.33,2.44,.218,.41,2.29,'x')
curtain('Quarto 2 · cortina direita',11.19,2.44,.218,.38,2.29,'x')
panel('Quarto 2 · painel ripado',13.393,.041,1.21,.318,1.99,2.02,'#75583f','madeira',.008)
for i in range(24):
    panel('Quarto 2 · ripa',13.357,.067,1.242+i*.079,.029,1.935,.022,'#604430','madeira',.004)
panel('Quarto 2 · painel com vidro canelado',13.313,.235,1.836,.042,1.463,.733,'#766b56','metal',.007)
for i in range(21):
    panel('Quarto 2 · canelura',13.286-(i%2)*.002,.267,1.855+i*.033,.026,1.402,.020,'#88765c','cerâmica',.008)
panel('Quarto 2 · luminária linear',13.283,.278,1.846,.012,1.389,.014,'#f7d69d','cerâmica',.003)
panel('Quarto 2 · bancada de trabalho',12.91,.728,2.64,.87,.069,.916,'#9b7659','madeira',.018)
panel('Quarto 2 · gaveteiro',13.332,.059,3.221,.423,.66,.325,'#8a684e','madeira',.012)
for y in [.129,.31,.491]:
    panel('Quarto 2 · frente de gaveta',13.296,y,3.23,.043,.167,.307,'#927254','madeira',.005)
upholstered('Quarto 2 · cadeira',(12.92,.466,3.137),(.432,.10,.413),.049,'#8d7963')
upholstered('Quarto 2 · encosto da cadeira',(12.753,.719,3.137),(.092,.352,.409),.039,'#a18b70')
for x in [12.752,13.077]:
    for z in [2.965,3.298]:
        panel('Cadeira · pé',x,.026,z,.027,.406,.028,'#292724','metal',.004)
ficus('Quarto 2 · folhagem',9.185,.695,0,.88,10)
start=room_collection('06 · Quarto 2',start)

def bathroom(label,x,illuminated):
    panel(label+' · gabinete suspenso',x+.232,.239,.176,1.545,.558,.528,'#927051','madeira',.018)
    for i in range(3):
        panel(label+' · frente de gaveta',x+.254+.508*i,.267,.688,.488,.481,.039,'#a58260','madeira',.006)
        panel(label+' · puxador',x+.392+.508*i,.692,.720,.210,.018,.022,'#292724','metal',.004)
    panel(label+' · bancada de pedra',x+.195,.798,.157,1.621,.069,.599,'#cfc1ab','pedra',.014)
    bowl(label+' · cuba',x+1.01,.867,.471,.273,'#e3dfd4',.75)
    stem(label+' · torneira haste',(x+1.01,.875,.308),(x+1.01,1.105,.308),.019,'#888375')
    stem(label+' · torneira bica',(x+1.01,1.105,.308),(x+1.01,1.105,.451),.014,'#888375')
    if illuminated:
        disk_z(label+' · faixa de luz',x+1.01,1.55,.239,.461,.418,'#ffdf8a','cerâmica',6)
        disk_z(label+' · moldura',x+1.01,1.55,.268,.425,.401,'#292724','metal')
        disk_z(label+' · espelho',x+1.01,1.55,.283,.402,.001,'#a4aea6','espelho')
    else:
        panel(label+' · moldura do espelho',x+.514,1.105,.206,.996,.836,.051,'#292724','metal',.010)
        panel(label+' · espelho',x+.540,1.136,.253,.945,.774,.009,'#a4aea6','espelho',.007)
    upholstered(label+' · bacia sanitária',(x+1.506,.257,1.574),(.45,.425,.61),.133,'#ded8ca',kind='cerâmica')
    upholstered(label+' · assento',(x+1.505,.465,1.59),(.475,.077,.569),.030,'#e8e0d3',kind='cerâmica')
    upholstered(label+' · caixa acoplada',(x+1.505,.495,1.157),(.439,.37,.205),.042,'#e0d9cc',kind='cerâmica')
    panel(label+' · piso do box',x+.213,.013,2.147,.840,.057,1.235,'#b9b9ad','pedra',.006)
    panel(label+' · perfil do box',x+.226,.071,2.164,.032,1.961,.036,'#292724','metal',.003)
    panel(label+' · perfil do box',x+.226,.071,3.332,.032,1.961,.036,'#292724','metal',.003)
    mesh_object(label+' · vidro do box',[(x+.242,.085,2.201),(x+.242,.085,3.331),
        (x+.242,1.99,3.331),(x+.242,1.99,2.201)],[[0,1,2,3]],'#aebcb6','vidro',False)
    stem(label+' · chuveiro', (x+.20,2.14,2.50),(x+.61,2.14,2.50),.011,'#897e70')
    lathe(label+' · ducha',x+.61,2.5,[(2.10,.125),(2.115,.125),(2.122,.077)],'#8d8376','metal',1,26)
    for i in range(2):
        upholstered(label+' · toalha', (x+.452,.888+i*.038,.487),(.250,.047,.228),.017,
            '#b7a58b' if i else '#c9b8a0',kind='tecido')
bathroom('Banheiro 1',4.25,True)
start=room_collection('07 · Banheiro 1',start)
bathroom('Banheiro 2',6.35,False)
start=room_collection('08 · Banheiro 2',start)
for x in [4.32,6.92,9.5]:
    lamp('Circulação · luminária de teto',x,2.38,4.70,.102,True)
room_collection('09 · Circulação',start)


def export_geometry():
    bpy.context.view_layer.update()
    data = []
    for obj,color,kind in objects:
        mesh=obj.data
        world=obj.matrix_world
        normal_matrix=world.to_3x3().inverted_safe().transposed()
        coordinates=[web(world@v.co) for v in mesh.vertices]
        vertices=[[round(value,5) for value in point] for point in coordinates]
        normals=[[round(value,4) for value in web((normal_matrix@v.normal).normalized())] for v in mesh.vertices]
        polygons=[]
        for polygon in mesh.polygons:
            indices=list(polygon.vertices)
            pieces=[indices] if len(indices)<5 else [[indices[0],indices[i],indices[i+1]] for i in range(1,len(indices)-1)]
            selected_color='#6b7950' if kind=='folha' and polygon.material_index else color
            for quad in pieces:
                if len(quad)==3:
                    quad=quad+[quad[0]]
                normal=[round(value,4) for value in web((normal_matrix@polygon.normal).normalized())]
                polygons.append([*quad,normal,selected_color if selected_color!=color else None])
        data.append({"vertices":vertices,"normals":normals,"polygons":polygons,
            "color":color,"material":kind,"group":obj.get("grupo_showroom",0),
            **({"wardrobe":True} if obj.name.startswith("Roupeiro ·") else {}),
            "double":kind in {"folha","vidro"} or obj.get("dupla_face",False) or obj.name.startswith("Manta")})
    return data

payload=export_geometry()
web_path.write_text("const apartmentFurniture="+json.dumps(payload,separators=(",",":"))+";\n")

# Editable scene with the original apartment as a separate context collection.
context=json.loads(context_path.read_text())
palette=context["palette"]
base=bpy.data.collections.new("Apartamento · referência")
bpy.context.scene.collection.children.link(base)
contexts={}
for face in context["faces"]:
    if face.get("pane"):
        continue
    key=face["hex"]
    points,polygons=contexts.setdefault(key,([],[]))
    offset=len(points)
    local=face["points"]
    order=[0,1,2] if local[0]==local[3] else [0,1,2,3]
    a,b,c=[Vector(local[i]) for i in order[:3]]
    if (b-a).cross(c-a).dot(Vector(face["normal"]))<0:
        order.reverse()
    points.extend(local)
    polygons.append([offset+i for i in order])
for color,(points,polygons) in contexts.items():
    kind = 'parede'
    if color in {palette['wood'],palette['oak'],palette['lightWood'],'#72513e',*(context["roomFloors"][i] for i in (0,2,5,6))}:
        kind = 'madeira'
    elif color in {context["roomFloors"][i] for i in (1,3,4,7,8)}:
        kind = 'pedra'
    mesh_object("Contexto · "+color,points,polygons,color,kind,False,base)

def area(name,position,focus,power,width,height,tint):
    light=bpy.data.lights.new(name,'AREA')
    light.energy=power
    light.shape='RECTANGLE'
    light.size=width
    light.size_y=height
    light.color=tint
    obj=bpy.data.objects.new(name,light)
    bpy.context.collection.objects.link(obj)
    obj.location=xyz(position)
    obj.rotation_euler=(Vector(xyz(focus))-obj.location).to_track_quat('-Z','Y').to_euler()

area('Janela · luz difusa',(3.25,1.75,8.28),(4.6,.56,6.3),375,2.9,1.88,(1,.94,.82))
area('Preenchimento do estar',(6.0,2.29,8.5),(3.9,.4,7.43),156,2.35,1.8,(1,.84,.69))
for y in (.68,1.19,1.7,2.13):
    area('Estante · luz de referência',(4.45,y-.012,5.91),(4.45,y-.27,5.68),14,2.29,.05,(1,.72,.39))
for name,x,z,power in [('Cozinha',9.82,7.38,206),('Lavanderia',12.98,7.21,174),
                       ('Quarto 1',2.26,1.52,210),('Quarto 2',10.98,1.56,215),
                       ('Banheiro 1',5.31,1.48,117),('Banheiro 2',7.42,1.49,117),
                       ('Circulação',7.18,4.68,105),('Varanda',1.05,7.92,104)]:
    area(name+' · iluminação ambiente',(x,2.417,z),(x,.6,z),power,.96,.64,(1,.89,.78))
cam=bpy.data.cameras.new('Câmera · Caminhar')
camera=bpy.data.objects.new('Câmera · Caminhar',cam)
bpy.context.collection.objects.link(camera)
camera.location=xyz((7.16,1.56,8.48))
camera.rotation_euler=Vector(xyz((-.71,-.073,-.70))).to_track_quat('-Z','Y').to_euler()
cam.lens=26
scene=bpy.context.scene
scene.camera=camera
scene.render.engine='CYCLES'
scene.cycles.samples=36
scene.cycles.use_denoising=False
scene.world.use_nodes=True
scene.world.node_tree.nodes.get('Background').inputs[1].default_value=.27
scene.render.resolution_x,scene.render.resolution_y=1300,880
scene.render.resolution_percentage=100
scene.view_settings.view_transform='AgX'
scene.view_settings.exposure=-.25
bpy.ops.object.select_all(action='DESELECT')
for area_ui in bpy.context.screen.areas:
    if area_ui.type=='VIEW_3D':
        area_ui.spaces.active.region_3d.view_perspective='CAMERA'
bpy.ops.wm.save_as_mainfile(filepath=str(blend_path),compress=True)
