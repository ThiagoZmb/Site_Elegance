"""Exporta a biblioteca sem executar a entrega de imagens de sala-360.py.

blender -b -Y --factory-startup --python-exit-code 1 --python tools/biblioteca.py
Argumentos após --: --assets CAMINHO, --output CAMINHO ou --verify.
"""
import argparse
import ast
import base64
from contextlib import contextmanager
from dataclasses import dataclass
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unicodedata
from uuid import NAMESPACE_URL, uuid5

import bpy
import numpy as np
from mathutils import Matrix, Vector


ROOT = Path(__file__).resolve().parents[1]
CATEGORIES = {
    'moveis': 'Móveis',
    'decoracao': 'Decoração',
    'iluminacao': 'Iluminação',
    'arquitetura': 'Arquitetura',
    'produtos-elegance': 'Produtos Elegance',
    'materiais': 'Materiais',
}


@dataclass
class Piece:
    name: str
    folder: str
    objects: tuple
    mount: tuple | None = None
    view: tuple = (1.0, -1.6, .85)


def slug(name):
    plain = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode()
    return '-'.join(plain.lower().split())


def catalog(folder):
    return str(uuid5(NAMESPACE_URL, 'elegance/sala-360/' + folder))


def build_room(asset_path):
    source = ROOT / 'tools/sala-360.py'
    tree = ast.parse(source.read_text(encoding='utf-8'), filename=str(source))
    # Map the approved script's construction blocks, including individual loop
    # iterations where several pieces are built by the same statement.
    blocks = {
        443: ('Contrapiso', 'arquitetura'),
        444: ('Piso de porcelanato', 'arquitetura'),
        448: ('Teto', 'arquitetura'),
        449: ('Parede da estante', 'arquitetura'),
        450: ('Parede leste', 'arquitetura'),
        451: ('Parede sul', 'arquitetura'),
        (452, 454): ('Vão da varanda', 'arquitetura'),
        (455, 457): ('Esquadria da varanda', 'arquitetura', (-3.235, .17, 0), (1.6, -1, .75)),
        459: ('Laje da varanda', 'arquitetura'),
        (460, 461): ('Guarda-corpo', 'arquitetura'),
        (464, 466): ('Painel de nogueira do jantar', 'arquitetura', None, (.6, -2, .6)),
        (503, 510): ('Estante Evidence', 'produtos-elegance', None, (.8, -2, .65)),
        590: ('Jiboia pendente longa', 'decoracao', (.40, 2.61, 2.140)),
        591: ('Jiboia pendente curta', 'decoracao', (1.84, 2.63, 1.030)),
        592: ('Livros em pé', 'decoracao'),
        593: ('Pilha de livros 01', 'decoracao'),
        594: ('Pilha de livros 02', 'decoracao'),
        595: ('Vaso cerâmico 04 pequeno', 'decoracao'),
        596: ('Tigela de madeira pequena', 'decoracao'),
        597: ('Pilha de livros 03', 'decoracao'),
        598: ('Pilha de livros 04', 'decoracao'),
        599: ('Pilha de livros 05', 'decoracao'),
        630: ('Manta drapeada', 'decoracao'),
        635: ('Sofá de bouclé', 'moveis', None, (2, -.9, .8)),
        636: ('Almofada caramelo', 'decoracao'),
        638: ('Tapete de juta', 'decoracao', None, (.4, -1, 2)),
        639: ('Mesa de centro redonda', 'moveis'),
        640: ('Planta de mesa pequena', 'decoracao'),
        641: ('Pilha de livros 06', 'decoracao'),
        642: ('Tigela de madeira baixa', 'decoracao'),
        643: ('Mesa de jantar', 'moveis'),
        646: ('Planta de mesa de jantar', 'decoracao'),
        647: ('Planta de piso', 'decoracao'),
        648: ('Mesa de apoio retangular', 'moveis'),
        649: ('Vaso cerâmico 03 grande', 'decoracao'),
        (716, 719): ('Porta de entrada com batente', 'arquitetura', None, (.5, 2, .55)),
        720: ('Painel ripado do hall', 'arquitetura', None, (-2, -.6, .55)),
        (723, 727): ('Pendente de latão', 'iluminacao', (-1.8, 1.86, 2.7925)),
        736: ('Paisagem urbana', 'arquitetura', None, (1.5, -1, 1.2)),
        761: ('Terreno da cidade', 'arquitetura'),
    }
    loops = {
        467: [('Rodapé leste', 'arquitetura'), ('Rodapé sul', 'arquitetura')],
        481: [
            ('Cortina wave estreita', 'arquitetura', (-3.105, -2.015, 2.75), (2, -.6, .25)),
            ('Cortina wave larga', 'arquitetura', (-3.105, 2.085, 2.75), (2, -.6, .25)),
        ],
        600: [(name, 'decoracao') for name in (
            'Vaso cerâmico 01', 'Vaso cerâmico 02', 'Vaso cerâmico 04 grande',
            'Vaso cerâmico 03 pequeno', 'Tigela de madeira grande', 'Tigela de madeira média',
        )],
        644: [('Cadeira de jantar', 'moveis', None, (1, -1.6, .85)), None, None, None],
        689: [
            ('Quadro abstrato vertical', 'decoracao', (-1.35, 2.9525, 1.59), (.4, -2, .6)),
            ('Quadro abstrato horizontal', 'decoracao', (.55, -2.9925, 1.61), (.4, 2, .6)),
        ],
    }
    pieces, previous, loop_indices = [], set(), {}

    def begin():
        nonlocal previous
        previous = set(bpy.context.scene.objects)

    def finish(spec):
        objects = tuple(sorted(set(bpy.context.scene.objects) - previous, key=lambda obj: obj.name))
        if spec:
            if not objects:
                raise RuntimeError(f'Bloco sem objetos: {spec[0]}')
            pieces.append(Piece(*spec[:2], objects, *spec[2:]))

    def finish_iteration(line):
        index = loop_indices.get(line, 0)
        finish(loops[line][index])
        loop_indices[line] = index + 1

    before = {key if isinstance(key, int) else key[0]: spec for key, spec in blocks.items()}
    after = {key if isinstance(key, int) else key[1]: spec for key, spec in blocks.items()}
    markers = {node.lineno for node in tree.body}
    if not (set(before) | set(after) | set(loops)) <= markers:
        raise RuntimeError('Os blocos de sala-360.py mudaram. Revise o mapa de exportação.')
    body = []
    for node in tree.body:
        line = node.lineno
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == 'out' for target in node.targets
        ):
            break
        if line in before:
            body.extend(ast.parse('_asset_begin()').body)
        if line in loops:
            node.body[:0] = ast.parse('_asset_begin()').body
            node.body.extend(ast.parse(f'_asset_iteration({line})').body)
        body.append(node)
        if line in after:
            body.extend(ast.parse(f'_asset_finish({after[line]!r})').body)
    tree.body = body
    scope = {
        '__file__': str(source), '_asset_begin': begin, '_asset_finish': finish,
        '_asset_iteration': finish_iteration,
    }
    original_argv = sys.argv
    try:
        sys.argv = ['blender', '--', '--assets', str(asset_path), '--cpu']
        exec(compile(ast.fix_missing_locations(tree), str(source), 'exec'), scope)
    finally:
        sys.argv = original_argv
    if any(loop_indices.get(line) != len(specs) for line, specs in loops.items()):
        raise RuntimeError('Quantidade inesperada de peças em sala-360.py.')
    return scope, pieces


def aim(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat('-Z', 'Y').to_euler()


def camera(scene, name, position, target):
    data = bpy.data.cameras.new(name)
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = position
    aim(obj, target)
    scene.camera = obj
    return obj


def save_room(scene, path):
    photo = camera(scene, 'Foto', (.10, -2.90, 1.25), (-.41, 2.87, 1.13))
    photo.data.lens = 24
    panorama = camera(scene, 'Panorama', (.63, -.09, 1.62), (.63, 1, 1.62))
    panorama.data.type = 'PANO'
    panorama.data.panorama_type = 'EQUIRECTANGULAR'
    panorama.rotation_euler = (math.pi / 2, 0, 0)
    scene.camera = photo
    scene.name = 'Sala 360°'
    scene.unit_settings.system = 'METRIC'
    scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
    scene.cycles.samples = 36
    scene.render.filepath = '//sala-360-render'
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                area.spaces.active.region_3d.view_perspective = 'CAMERA'
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)


def corners(objects, depsgraph):
    points = []
    for obj in objects:
        evaluated = obj.evaluated_get(depsgraph)
        if obj.type == 'MESH':
            points.extend(evaluated.matrix_world @ Vector(point) for point in evaluated.bound_box)
        elif obj.type == 'CURVE':
            # The curve's viewport box can include placeholder extents.
            mesh = evaluated.to_mesh()
            try:
                if mesh and mesh.vertices:
                    lo, hi = limits([vertex.co for vertex in mesh.vertices])
                    points.extend(evaluated.matrix_world @ Vector((x, y, z))
                                  for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z))
            finally:
                evaluated.to_mesh_clear()
    return points


def limits(points):
    return Vector(map(min, zip(*points))), Vector(map(max, zip(*points)))


def stage():
    scene = bpy.data.scenes.new('Prévia')
    scene.unit_settings.system = 'METRIC'
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 8
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 5
    scene.cycles.transparent_max_bounces = 8
    scene.render.resolution_x = scene.render.resolution_y = 192
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.world = bpy.data.worlds.new('Estúdio')
    scene.world.use_nodes = True
    scene.world.node_tree.nodes['Background'].inputs[0].default_value = (.23, .26, .30, 1)
    scene.world.node_tree.nodes['Background'].inputs[1].default_value = .7
    cam = camera(scene, 'Câmera de prévia', (1, -2, 1), (0, 0, 0))
    cam.data.type = 'ORTHO'
    lights = []
    for name, direction, power, color in (
        ('Principal', (-1.4, -2, 2.3), 660, (1, .90, .78)),
        ('Preenchimento', (2, -.4, 1.3), 320, (.80, .89, 1)),
        ('Contorno', (-.3, 2, 2), 530, (1, .94, .82)),
    ):
        data = bpy.data.lights.new(name, 'AREA')
        data.color = color
        obj = bpy.data.objects.new(name, data)
        scene.collection.objects.link(obj)
        lights.append((obj, Vector(direction), power))
    return scene, cam, lights


def render_preview(studio, objects, direction, path):
    scene, cam, lights = studio
    bpy.context.view_layer.update()
    points = corners(objects, bpy.context.evaluated_depsgraph_get())
    lo, hi = limits(points)
    target = (lo + hi) / 2
    scale = max(hi - lo)
    cam.location = target + Vector(direction).normalized() * (2.5 * scale + 1)
    aim(cam, target)
    rotation = cam.rotation_euler.to_matrix().transposed()
    projected = [rotation @ point for point in points]
    low, high = limits(projected)
    cam.location += cam.rotation_euler.to_matrix() @ Vector(
        ((low.x + high.x) / 2 - (rotation @ target).x,
         (low.y + high.y) / 2 - (rotation @ target).y, 0))
    cam.data.ortho_scale = 1.17 * max(high.x - low.x, high.y - low.y)
    cam.data.clip_end = 12 * scale + 10
    for obj, offset, power in lights:
        obj.location = target + offset * scale
        aim(obj, target)
        obj.data.energy = power * scale ** 2
        obj.data.size = 1.7 * scale
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True, scene=scene.name)


def mark_asset(item, folder, path):
    item.asset_mark()
    item.asset_data.catalog_id = catalog(folder)
    image = bpy.data.images.load(str(path))
    try:
        width, height = image.size
        pixels = np.empty(width * height * 4, dtype=np.float32)
        image.pixels.foreach_get(pixels)
        rgba = np.rint(np.clip(pixels, 0, 1) * 255).astype(np.uint8)
        raster = rgba.view(np.int32).reshape(height, width)
        preview = item.preview_ensure()
        preview.image_size = (width, height)
        preview.image_pixels = raster.ravel().tolist()
        preview.icon_size = (32, 32)
        preview.icon_pixels = raster[np.ix_(np.arange(32) * height // 32,
                                             np.arange(32) * width // 32)].ravel().tolist()
    finally:
        bpy.data.images.remove(image)
    if not all(item.preview.image_size):
        raise RuntimeError(f'Prévia ausente: {item.name}')


def write_piece(piece, library, studio, thumbnail):
    scene = studio[0]
    bpy.context.view_layer.update()
    lo, hi = limits(corners(piece.objects, bpy.context.evaluated_depsgraph_get()))
    origin = Vector(piece.mount) if piece.mount else Vector(
        ((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
    collection = bpy.data.collections.new(piece.name)
    transforms = {obj: obj.matrix_world.copy() for obj in piece.objects}
    scene.collection.children.link(collection)
    try:
        for obj in piece.objects:
            if obj.parent:
                raise RuntimeError(f'Objeto com hierarquia em {piece.name}: {obj.name}')
            collection.objects.link(obj)
            obj.matrix_world = Matrix.Translation(-origin) @ transforms[obj]
        export = bpy.data.scenes.new(piece.name)
        export.unit_settings.system = 'METRIC'
        export.collection.children.link(collection)
        with switch_scene(scene):
            render_preview(studio, piece.objects, piece.view, thumbnail)
        mark_asset(collection, piece.folder, thumbnail)
        collection.asset_data.description = (
            'Peça em escala real da Sala 360° Elegance. Texturas incorporadas.'
        )
        folder = library / piece.folder
        folder.mkdir(exist_ok=True)
        bpy.data.libraries.write(str(folder / (slug(piece.name) + '.blend')),
                                 {export}, compress=True)
        bpy.data.scenes.remove(export)
    finally:
        for obj, transform in transforms.items():
            obj.matrix_world = transform
        bpy.data.collections.remove(collection)


@contextmanager
def switch_scene(scene):
    window = bpy.context.window
    previous = window.scene
    window.scene = scene
    try:
        yield
    finally:
        window.scene = previous


def write_materials(scope, library, studio, work, entries):
    materials = {scope[key]: scope[key].name for key in (
        'walnut', 'wallwood', 'linen', 'rug', 'stone', 'plaster', 'black',
    )}
    for (key, _), mat in sorted(scope['material_variants'].items()):
        if key == 'dining_chair_02':
            materials[mat] = 'Couro da cadeira de jantar'
        elif key.startswith('ceramic_vase'):
            materials[mat] = 'Cerâmica esmaltada ' + key[-2:]

    with switch_scene(studio[0]):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=.16)
        sample = bpy.context.object
        for face in sample.data.polygons:
            face.use_smooth = True
        for loop in sample.data.uv_layers.active.data:
            loop.uv.y *= .5
        attr = sample.data.attributes.new('Couro', 'FLOAT', 'POINT')
        attr.data.foreach_set('value', [1.0] * len(sample.data.vertices))
        old_names = {mat: mat.name for mat in materials}
        for mat, name in materials.items():
            mat.name = name
            sample.data.materials.clear()
            sample.data.materials.append(mat)
            path = work / f'{len(entries):02d}.png'
            render_preview(studio, [sample], (1, -1.6, .85), path)
            mark_asset(mat, 'materiais', path)
            if name.startswith('Couro'):
                mat.asset_data.description = 'Usa o atributo Couro: 1 no estofado e 0 nos pés.'
            entries.append((path, name, CATEGORIES['materiais']))
        bpy.data.libraries.write(str(library / 'materiais.blend'), set(materials), compress=True)
        bpy.data.objects.remove(sample, do_unlink=True)
        for mat, name in old_names.items():
            mat.asset_clear()
            mat.name = name


def contact_sheet(work, entries, target):
    (work / 'labels.txt').write_text(
        '\n'.join(f'{path.name}|{name}|{category}' for path, name, category in entries),
        encoding='utf-8',
    )
    drawing = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$work = $env:ELEGANCE_CATALOG_WORK
$labels = Get-Content -Encoding UTF8 (Join-Path $work 'labels.txt')
$columns = 6
$width = 244
$height = 247
$bitmap = [Drawing.Bitmap]::new((24 + $columns * $width), (88 + [Math]::Ceiling($labels.Count / $columns) * $height))
$canvas = [Drawing.Graphics]::FromImage($bitmap)
$canvas.Clear([Drawing.Color]::FromArgb(245, 240, 233))
$canvas.InterpolationMode = [Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
$canvas.TextRenderingHint = [Drawing.Text.TextRenderingHint]::AntiAliasGridFit
$ink = [Drawing.SolidBrush]::new([Drawing.Color]::FromArgb(42, 36, 32))
$muted = [Drawing.SolidBrush]::new([Drawing.Color]::FromArgb(102, 78, 62))
$title = [Drawing.Font]::new('Georgia', 27)
$label = [Drawing.Font]::new('Segoe UI', 11)
$category = [Drawing.Font]::new('Segoe UI', 9)
$canvas.DrawString('Elegance · Biblioteca da sala 360°', $title, $ink, 20, 17)
for ($i = 0; $i -lt $labels.Count; $i++) {
    $file, $name, $group = $labels[$i].Split('|')
    $x = 20 + $width * ($i % $columns)
    $y = 78 + $height * [Math]::Floor($i / $columns)
    $image = [Drawing.Image]::FromFile((Join-Path $work $file))
    $canvas.DrawImage($image, ($x + 19), $y, 192, 192)
    $image.Dispose()
    $rect = [Drawing.RectangleF]::new($x, ($y + 195), 230, 30)
    $format = [Drawing.StringFormat]::new()
    $format.Alignment = 'Center'
    $canvas.DrawString($name, $label, $ink, $rect, $format)
    $rect.Y = $y + 223
    $canvas.DrawString($group, $category, $muted, $rect, $format)
    $format.Dispose()
}
$bitmap.Save($env:ELEGANCE_CATALOG_TARGET, [Drawing.Imaging.ImageFormat]::Png)
$canvas.Dispose()
$bitmap.Dispose()
"""
    env = {**os.environ, 'ELEGANCE_CATALOG_WORK': str(work), 'ELEGANCE_CATALOG_TARGET': str(target)}
    encoded = base64.b64encode(drawing.encode('utf-16-le')).decode('ascii')
    subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-EncodedCommand', encoded],
                   env=env, check=True)


def assert_packed():
    if any(item.library for item in bpy.data.user_map()):
        raise RuntimeError('O arquivo depende de outro .blend.')
    for image in bpy.data.images:
        if image.source in {'VIEWER', 'RENDER_RESULT'} or (image.name == 'Render Result'):
            continue
        if not image.packed_files or not all(packed.packed_file.size for packed in image.packed_files):
            raise RuntimeError(f'Imagem sem dados incorporados: {image.name} ({image.filepath})')


def generate(asset_path, output):
    library = output / 'biblioteca'
    library.mkdir(parents=True, exist_ok=True)
    (library / 'blender_assets.cats.txt').write_text(
        'VERSION 1\n\n' + ''.join(f'{catalog(key)}:{title}:{title}\n'
                                  for key, title in CATEGORIES.items()),
        encoding='utf-8',
    )
    bpy.context.preferences.filepaths.save_version = 0
    scope, pieces = build_room(asset_path)
    bpy.data.orphans_purge(do_recursive=True)
    for image in bpy.data.images:
        if image.source == 'GENERATED':
            image.pack()
    bpy.ops.file.pack_all()
    assert_packed()
    save_room(scope['scene'], output / 'sala-360.blend')
    studio = stage()
    entries = []
    with tempfile.TemporaryDirectory(prefix='elegance-biblioteca-') as scratch:
        work = Path(scratch)
        for piece in sorted(pieces, key=lambda item: (item.folder, item.name)):
            path = work / f'{len(entries):02d}.png'
            print(f'EXPORTANDO {piece.name}', flush=True)
            write_piece(piece, library, studio, path)
            entries.append((path, piece.name, CATEGORIES[piece.folder]))
        write_materials(scope, library, studio, work, entries)
        contact_sheet(work, entries, library / 'catalogo.png')
    print(f'EXPORTAÇÃO CONCLUÍDA: {len(pieces)} peças e {len(entries) - len(pieces)} materiais.')


def check_asset(item, expected_catalog):
    if (item.asset_data.catalog_id != expected_catalog
            or not item.preview or not all(item.preview.image_size)):
        raise RuntimeError(f'Catálogo ou prévia ausente: {item.name}')


def verify(output):
    library = output / 'biblioteca'
    files = sorted(library.glob('*/*.blend'))
    if not files:
        raise RuntimeError('Nenhuma peça para verificar.')
    studio = stage()
    scene = studio[0]
    samples = {
        'estante-evidence': (1.8, 1.2, 0),
        'sofa-de-boucle': (-1.2, .1, 0),
        'tapete-de-juta': (.05, -.25, 0),
        'mesa-de-centro-redonda': (.05, -.25, .02),
        'vaso-ceramico-03-grande': (.10, -.20, .415),
        'quadro-abstrato-vertical': (-1.1, 1.4, 1.65),
        'pendente-de-latao': (.15, -.25, 2.8),
    }
    with switch_scene(scene):
        for slug_name, position in samples.items():
            path = next(library.glob(f'*/{slug_name}.blend'))
            with bpy.data.libraries.load(str(path), link=False) as (source, target):
                target.collections = list(source.collections)
            collection, = target.collections
            instance = bpy.data.objects.new(collection.name, None)
            instance.instance_type = 'COLLECTION'
            instance.instance_collection = collection
            instance.location = position
            scene.collection.objects.link(instance)
        assert_packed()
        for image in bpy.data.images:
            if image.packed_files:
                image.filepath = '//originais_indisponiveis/' + Path(image.filepath).name
                if min(image.size) < 1:
                    raise RuntimeError(f'Imagem ilegível: {image.name}')
        scene.render.resolution_x = 480
        scene.render.resolution_y = 360
        scene.cycles.samples = 12
        _, cam, lights = studio
        cam.data.type = 'PERSP'
        cam.data.lens = 35
        cam.location = (5.4, -6, 3.6)
        aim(cam, (0, .3, 1.15))
        for obj, offset, power in lights:
            obj.location = offset * 3
            aim(obj, (0, .3, 1))
            obj.data.energy = power * 5
            obj.data.size = 4
        scene.render.filepath = str(output / 'teste-biblioteca.png')
        bpy.ops.render.render(write_still=True)
    with bpy.data.libraries.load(str(library / 'materiais.blend'), link=False) as (source, target):
        target.materials = list(source.materials)
    if len(target.materials) != 12 or not all(mat.asset_data for mat in target.materials):
        raise RuntimeError('A biblioteca de materiais está incompleta.')
    assert_packed()
    for mat in target.materials:
        check_asset(mat, catalog('materiais'))
    for path in files:
        bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False)
        assert_packed()
        assets = [item for item in [*bpy.data.collections, *bpy.data.materials] if item.asset_data]
        if len(assets) != 1 or not isinstance(assets[0], bpy.types.Collection):
            raise RuntimeError(f'Coleção de ativo inválida: {path}')
        check_asset(assets[0], catalog(path.parent.name))
        if set(bpy.context.scene.objects) != set(assets[0].all_objects):
            raise RuntimeError(f'Objetos fora da coleção do ativo: {path}')
    bpy.ops.wm.open_mainfile(filepath=str(output / 'sala-360.blend'), load_ui=False)
    assert_packed()
    print(f'VERIFICAÇÃO CONCLUÍDA: {len(files)} peças, materiais e sala; {len(samples)} peças no render.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assets', type=Path, default=Path.home() /
                        'AppData/Local/Temp/claude/s/653321769814/scratchpad')
    parser.add_argument('--output', type=Path, default=ROOT / 'blender')
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
    if args.verify:
        verify(args.output.resolve())
    else:
        generate(args.assets.resolve(), args.output.resolve())


if __name__ == '__main__':
    main()
