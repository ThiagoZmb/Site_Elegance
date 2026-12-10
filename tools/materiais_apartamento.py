"""Procedural finishes shared by the editable scene and its browser lightmaps."""
import bpy


def linear(channel):
    return channel / 12.92 if channel <= .04045 else ((channel + .055) / 1.055) ** 2.4


def criar_material(hex_color, kind, *, bake_light=False):
    mat = bpy.data.materials.new(f"{kind.title()} · {hex_color}")
    rgb = tuple(linear(int(hex_color[i:i + 2], 16) / 255) for i in (1, 3, 5))
    mat.diffuse_color = (*rgb, 1)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    surface = nodes["Principled BSDF"]
    surface.inputs["Base Color"].default_value = (*rgb, 1)
    surface.inputs["Roughness"].default_value = {
        "madeira": .46, "tecido": .84, "tapete": .91, "pedra": .42,
        "folha": .36, "metal": .30, "espelho": .10, "vidro": .14,
        "cerâmica": .35, "eletro": .29, "parede": .84,
    }.get(kind, .72)
    if kind in {"metal", "espelho"}:
        surface.inputs["Metallic"].default_value = .94 if kind == "espelho" else .72
    if kind == "vidro":
        surface.inputs["Transmission Weight"].default_value = .83
        surface.inputs["IOR"].default_value = 1.46
    if kind in {"tecido", "tapete"}:
        surface.inputs["Sheen Weight"].default_value = .29
    if kind == "folha":
        surface.inputs["Subsurface Weight"].default_value = .04
    if hex_color in {"#f7d69d", "#ffdf8a"}:
        surface.inputs["Emission Color"].default_value = (1, .71, .39, 1)
        surface.inputs["Emission Strength"].default_value = .75
    if bake_light or kind not in {"madeira", "tecido", "tapete", "pedra", "folha", "cerâmica", "parede"}:
        return mat

    coord = nodes.new("ShaderNodeTexCoord").outputs["Object"]
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Detail"].default_value = 2.2
    noise.inputs["Roughness"].default_value = .54
    noise.inputs["Scale"].default_value = {
        "madeira": 4.0, "tecido": 120, "tapete": 48, "pedra": 5.6,
        "folha": 17, "cerâmica": 62, "parede": 20,
    }[kind]
    links.new(coord, noise.inputs["Vector"])
    pattern = noise.outputs["Fac"]
    if kind in {"madeira", "pedra"}:
        stretch = nodes.new("ShaderNodeVectorMath")
        stretch.operation = "MULTIPLY"
        stretch.inputs[1].default_value = (3.1, .44, 13) if kind == "madeira" else (.8, 2.4, 3.8)
        links.new(coord, stretch.inputs[0])
        links.new(stretch.outputs["Vector"], noise.inputs["Vector"])
        wave = nodes.new("ShaderNodeTexWave")
        wave.wave_type = "BANDS"
        wave.bands_direction = "DIAGONAL" if kind == "pedra" else "X"
        wave.inputs["Scale"].default_value = 3.0 if kind == "pedra" else 17
        wave.inputs["Distortion"].default_value = 5.4 if kind == "pedra" else 6.2
        wave.inputs["Detail"].default_value = 3.2
        links.new(stretch.outputs["Vector"], wave.inputs["Vector"])
        mix = nodes.new("ShaderNodeMath")
        mix.operation = "MULTIPLY_ADD"
        links.new(wave.outputs["Fac"], mix.inputs[0])
        mix.inputs[1].default_value = .76 if kind == "pedra" else .56
        links.new(pattern, mix.inputs[2])
        pattern = mix.outputs[0]
    if kind == "tapete":
        warp = nodes.new("ShaderNodeTexWave")
        weft = nodes.new("ShaderNodeTexWave")
        for wave, axis, scale in [(warp, "X", 23), (weft, "Y", 33)]:
            wave.wave_type = "BANDS"
            wave.bands_direction = axis
            wave.inputs["Scale"].default_value = scale
            wave.inputs["Distortion"].default_value = 1.3
            links.new(coord, wave.inputs["Vector"])
        weave = nodes.new("ShaderNodeMath")
        weave.operation = "MULTIPLY"
        links.new(warp.outputs["Fac"], weave.inputs[0])
        links.new(weft.outputs["Fac"], weave.inputs[1])
        pattern = weave.outputs[0]

    depth = {
        "madeira": .14, "tecido": .06, "tapete": .12, "pedra": .10,
        "folha": .18, "cerâmica": .08, "parede": .033,
    }[kind]
    ramp = nodes.new("ShaderNodeValToRGB")
    lower, upper = ramp.color_ramp.elements[0], ramp.color_ramp.elements[1]
    lower.position = .19 if kind != "pedra" else .36
    upper.position = .87 if kind != "pedra" else .72
    lower.color = (*(c * (1 - depth) for c in rgb), 1)
    upper.color = (*(min(1, c * (1 + depth)) for c in rgb), 1)
    if kind == "pedra":
        vein = ramp.color_ramp.elements.new(.49)
        vein.color = (*(c * .90 for c in rgb), 1)
    links.new(pattern, ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], surface.inputs["Base Color"])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = .25 if kind in {"tapete", "tecido"} else .11
    bump.inputs["Distance"].default_value = .0015 if kind in {"madeira", "tapete"} else .0008
    links.new(pattern, bump.inputs["Height"])
    links.new(bump.outputs["Normal"], surface.inputs["Normal"])
    return mat
