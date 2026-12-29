"""Two views of the same setting of the Lanting Preface."""
import math
import os
import random

import bpy
import numpy as np
import upr_lib as L
from mathutils import Vector

SEED = 284
TIMELINE = {"fps": 24, "duration": 1.0}
EVENTS = []
STATES = []

FACTS = {
    "source": "Lanting Preface",
    "calligrapher": "Wang Xizhi",
    "script": "running script",
    "font": "Lanting",
    "font_path": "~/.fonts/Lanting.ttf",
    "right_column": "天朗氣清",
    "left_column": "惠風和暢",
    "column_count": 2,
    "character_count": 8,
    "reading_order": "top to bottom, right column first",
    "additional_marks": "",
    "ink_color": "#15130f",
    "paper_color": "#f0e6d2",
    "paper_size_m": (0.680, 0.890),
    "column_offsets_m": (0.135, -0.135),
    "row_offsets_m": (0.251, 0.084, -0.083, -0.250),
    "max_glyph_extent_m": 0.143,
    "scroll_center": (-0.19, 0.0, 1.38),
    "scroll_scale": 1.57,
    "silk_color": "#827b60",
    "mount_size_m": (0.835, 1.175),
    "roller_length_m": 0.934,
    "beam_height_m": 2.50,
    "floor_height_m": 0.0,
    "grove_center_m": (1.50, 1.65),
    "stalk_count": 34,
    "weather": "clear and breezy",
    "breeze_direction": "toward image left",
    "still_time": 0.0,
    "flat_aspect": "4:5",
    "pavilion_aspect": "4:3",
}
F = FACTS

ENTITIES = {
    "scroll_paper": {
        "category": "paper",
        "color": "pale ivory",
        "size": tuple(value * F["scroll_scale"] for value in F["paper_size_m"]),
    },
    "scroll_ink": {
        "category": "calligraphy",
        "color": "black",
        "identity": F["source"],
        "text": F["right_column"] + "\n" + F["left_column"],
        "appearance": F["font"] + " running script",
    },
    "silk_mount": {"category": "scroll mounting", "material": "silk", "color": "muted olive taupe"},
    "lower_roller": {"category": "scroll roller", "material": "wood"},
    "beam": {"category": "pavilion beam", "material": "timber"},
    "floor": {"category": "pavilion floor", "material": "timber"},
    "bamboo_grove": {"category": "bamboo grove", "state": "foliage lightly bent in the breeze"},
}

RELATIONS = [
    ["scroll_ink", "printed_on", "scroll_paper"],
    ["scroll_paper", "mounted_on", "silk_mount"],
    ["silk_mount", "hangs_from", "beam"],
    ["lower_roller", "bottom_roller_of", "silk_mount"],
    ["bamboo_grove", "beside", "floor"],
]

APPEARANCE = {
    "style": "natural photography with ivory paper, soft black ink and subdued earth tones",
    "setting": "plain ivory paper in the flat view, timber pavilion beside bamboo in the scroll view",
    "lighting": "even light on the flat sheet, clear daylight and bamboo shadows in the pavilion",
    "camera": "upright, straight-on lettering, with a wider eye-level view of the pavilion",
}


def material(name, color, roughness, emission=False, texture=None):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.diffuse_color = L.lin(color)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    shader = nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = L.lin(color)
    shader.inputs["Roughness"].default_value = roughness
    if emission:
        shader.inputs["Emission Color"].default_value = L.lin(color)
        shader.inputs["Emission Strength"].default_value = 1.0
    if texture:
        scale, distance, strength, stretch = texture
        coord = nodes.new("ShaderNodeTexCoord")
        scale_vector = nodes.new("ShaderNodeVectorMath")
        scale_vector.operation = "MULTIPLY"
        scale_vector.inputs[1].default_value = stretch
        links.new(coord.outputs["Object"], scale_vector.inputs[0])
        noise = nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = scale
        noise.inputs["Detail"].default_value = 2.0
        links.new(scale_vector.outputs["Vector"], noise.inputs["Vector"])
        bump = nodes.new("ShaderNodeBump")
        bump.inputs["Distance"].default_value = distance
        bump.inputs["Strength"].default_value = strength
        links.new(noise.outputs["Fac"], bump.inputs["Height"])
        links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    if emission:
        light = nodes.new("ShaderNodeEmission")
        light.inputs["Color"].default_value = L.lin(color)
        links.new(light.outputs[0], nodes.get("Material Output").inputs["Surface"])
    return mat


def box(name, location, size, mat, bevel=0.0):
    x, y, z = (value / 2 for value in size)
    verts = [(-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z),
             (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)]
    faces = [(3, 2, 1, 0), (0, 1, 5, 4), (1, 2, 6, 5),
             (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    obj = L.link(bpy.data.objects.new(name, mesh))
    obj.location = location
    L.assign(obj, mat)
    if bevel:
        edge = obj.modifiers.new("Rounded edges", "BEVEL")
        edge.width = bevel
        edge.segments = 2
        obj.modifiers.new("Face normals", "WEIGHTED_NORMAL")
    return obj


def rod(name, a, b, radius, mat):
    a, b = Vector(a), Vector(b)
    delta = b - a
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=32, radius=radius, depth=delta.length, location=(a + b) / 2
    )
    obj = bpy.context.object
    obj.name = name
    obj.rotation_euler = delta.to_track_quat("Z", "Y").to_euler()
    for face in obj.data.polygons:
        face.use_smooth = len(face.vertices) == 4
    L.assign(obj, mat)
    return obj


def calligraphy_geometry():
    font = bpy.data.fonts.load(os.path.expanduser(F["font_path"]), check_existing=True)
    text_data = bpy.data.curves.new("Lanting glyph source", "FONT")
    text_data.font = font
    text_data.size = 1.0
    text_data.resolution_u = 16
    text_data.fill_mode = "FRONT"
    source = bpy.data.objects.new("Lanting glyph source", text_data)
    bpy.context.scene.collection.objects.link(source)
    glyphs = []

    try:
        for column, text in enumerate((F["right_column"], F["left_column"])):
            for row, char in enumerate(text):
                text_data.body = char
                bpy.context.view_layer.update()
                depsgraph = bpy.context.evaluated_depsgraph_get()
                evaluated = source.evaluated_get(depsgraph)
                mesh = evaluated.to_mesh()
                try:
                    mesh.calc_loop_triangles()
                    vertices = [(v.co.x, v.co.y) for v in mesh.vertices]
                    faces = []
                    seen = set()
                    for triangle in mesh.loop_triangles:
                        a, b, c = triangle.vertices
                        ax, ay = vertices[a]
                        bx, by = vertices[b]
                        cx, cy = vertices[c]
                        area = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
                        if area == 0.0:
                            continue
                        key = tuple(sorted((vertices[a], vertices[b], vertices[c])))
                        if key not in seen:
                            seen.add(key)
                            faces.append((a, b, c) if area > 0 else (a, c, b))
                finally:
                    evaluated.to_mesh_clear()

                if not faces:
                    raise ValueError(f"{F['font']} produced no outline for {char}")
                used = {index for face in faces for index in face}
                xs, ys = zip(*(vertices[index] for index in used))
                bounds = (min(xs), min(ys), max(xs), max(ys))
                glyphs.append((column, row, vertices, faces, bounds))
    finally:
        bpy.data.objects.remove(source, do_unlink=True)
        bpy.data.curves.remove(text_data)

    extent = max(max(x1 - x0, y1 - y0) for _, _, _, _, (x0, y0, x1, y1) in glyphs)
    scale = F["max_glyph_extent_m"] / extent
    geometry = []
    for column, row, vertices, faces, (x0, y0, x1, y1) in glyphs:
        dx = F["column_offsets_m"][column] - scale * (x0 + x1) / 2
        dy = F["row_offsets_m"][row] - scale * (y0 + y1) / 2
        geometry.append(([(scale * x + dx, scale * y + dy) for x, y in vertices], faces))
    return geometry


def flat_calligraphy_svg(geometry):
    _, height = F["paper_size_m"]
    aspect_width, aspect_height = map(float, F["flat_aspect"].split(":"))
    width = height * aspect_width / aspect_height
    # Use millimetres in the SVG view box and flip the vertical axis.
    unit = 1000.0
    w, h = width * unit, height * unit
    paths = []
    for vertices, faces in geometry:
        points = [f"{x * unit:.6f},{-y * unit:.6f}" for x, y in vertices]
        commands = " ".join(f"M{points[a]} L{points[b]} {points[c]} Z" for a, b, c in faces)
        paths.append(f'<path d="{commands}"/>')
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-w / 2} {-h / 2} {w} {h}">'
        f'<rect x="{-w / 2}" y="{-h / 2}" width="{w}" height="{h}" fill="{F["paper_color"]}"/>'
        f'<g fill="{F["ink_color"]}" fill-rule="nonzero" stroke="{F["ink_color"]}" '
        f'stroke-width="0.20" stroke-linejoin="round">{"".join(paths)}</g>'
        '</svg>'
    )


GLYPHS = calligraphy_geometry()


def make_lettering(ink):
    scale = F["scroll_scale"]
    vertices, faces = [], []
    for points, triangles in GLYPHS:
        offset = len(vertices)
        vertices.extend((x * scale, -0.0014, z * scale) for x, z in points)
        faces.extend((offset + a, offset + b, offset + c) for a, b, c in triangles)
    mesh = bpy.data.meshes.new("Lanting ink outlines")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    lettering = L.link(bpy.data.objects.new("Scroll lettering", mesh))
    lettering.location = F["scroll_center"]
    L.assign(lettering, ink)
    return lettering


def bamboo(rng):
    verts, faces, face_materials, smooth = [], [], [], []

    def face(indices, mat, rounded=False):
        faces.append(indices)
        face_materials.append(mat)
        smooth.append(rounded)

    def tube(points, radii, indices, sides):
        start = len(verts)
        for i, (point, radius) in enumerate(zip(points, radii)):
            axis = points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)]
            u = axis.normalized().cross(Vector((0, 1, 0))).normalized()
            v = axis.normalized().cross(u)
            for j in range(sides):
                angle = math.tau * j / sides
                verts.append(tuple(point + radius * (math.cos(angle) * u + math.sin(angle) * v)))
        for i, mat in enumerate(indices):
            a = start + i * sides
            b = a + sides
            for j in range(sides):
                k = (j + 1) % sides
                face((a + j, a + k, b + k, b + j), mat, True)

    def leaf(origin, heading, length, width, mat):
        along = heading.normalized()
        across = Vector((-along.y, along.x, rng.uniform(-0.45, 0.45))).normalized()
        middle = origin + along * (0.43 * length) + Vector((0, 0, 0.10 * length))
        tip = origin + along * length + Vector((0, 0, -0.14 * length))
        ridge = middle + Vector((0, 0, width * 0.24))
        base = len(verts)
        verts.extend(map(tuple, (origin, middle + across * width, tip, middle - across * width, ridge)))
        face((base, base + 1, base + 2, base + 4), mat)
        face((base + 4, base + 2, base + 3, base), mat)

    grove_x, grove_y = F["grove_center_m"]
    for index in range(F["stalk_count"]):
        if index < 23:
            x = grove_x + rng.uniform(-0.29, 2.1)
            y = grove_y + rng.uniform(0.14, 3.8)
        elif index < 30:
            x = rng.uniform(-3.9, -1.70)
            y = rng.uniform(1.2, 4.3)
        else:
            x = rng.uniform(-0.7, 1.3)
            y = rng.uniform(4.3, 6.1)
        height = rng.uniform(3.0, 5.8)
        bow = rng.uniform(0.48, 1.12)
        drift = rng.uniform(-0.35, 0.40)
        radius = rng.uniform(0.013, 0.034)

        def stalk(u):
            return Vector((x - bow * u ** 2, y + drift * u ** 2, -0.23 + height * u))

        joints = max(7, round(height / rng.uniform(0.29, 0.43)))
        params = [0.0]
        for j in range(1, joints):
            u = j / joints
            params.extend((u - 0.002, u, u + 0.002))
        params.append(1.0)
        stem_mat = index % 3
        radii = [
            radius * (1.0 - 0.72 * u) * (1.19 if i % 3 == 2 else 1.0)
            for i, u in enumerate(params)
        ]
        tube([stalk(u) for u in params], radii,
             [3 if i % 3 == 1 else stem_mat for i in range(len(params) - 1)], 7)

        for branch_index in range(rng.integers(14, 20)):
            u = rng.uniform(0.19, 0.77)
            angle = rng.uniform(0, math.tau)
            outward = Vector((math.cos(angle), math.sin(angle), rng.uniform(0.10, 0.64)))
            reach = rng.uniform(0.24, 0.86)
            if branch_index < 3 and 1.50 < x < 2.20 and y < 3.6:
                u = (1.98 + 0.27 * branch_index) / height
                outward = Vector((-0.85, 0.32 * math.sin(angle), 0.15))
                reach = max(reach, 0.62)
            start = stalk(u)
            elbow = start + outward * (reach * 0.48)
            tip = start + outward * reach + Vector((-0.24, 0, -0.09))
            tube([start, elbow, tip], [0.0037, 0.0024, 0.00065], [stem_mat, stem_mat], 5)
            wing = Vector((-outward.y, outward.x, 0))
            for j in range(12):
                f = 0.18 + 0.80 * j / 12
                origin = elbow.lerp(tip, f) if j >= 3 else start.lerp(elbow, 0.65 + j * 0.12)
                side = -1 if j % 2 else 1
                heading = outward * 0.65 + wing * side * rng.uniform(0.55, 1.35)
                heading += Vector((-0.43, 0.0, rng.uniform(-0.38, 0.29)))
                leaf(origin, heading, rng.uniform(0.125, 0.266),
                     rng.uniform(0.013, 0.026), rng.integers(4, 8))
            leaf(tip, tip - elbow, rng.uniform(0.12, 0.19), 0.013, 6)

    mesh = bpy.data.meshes.new("Jointed culms and lance-shaped leaves")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = L.link(bpy.data.objects.new("Bamboo grove", mesh))

    for index, color in enumerate((
        "#526134", "#707747", "#415735", "#34442a",
        "#567b39", "#3e612f", "#71944d", "#466f36",
    )):
        mat = material("Bamboo " + str(index + 1), color, 0.45 if index < 4 else 0.59)
        if index >= 4:
            nodes = mat.node_tree.nodes
            links = mat.node_tree.links
            out = nodes.get("Material Output")
            transmission = nodes.new("ShaderNodeBsdfTranslucent")
            transmission.inputs["Color"].default_value = L.lin(color)
            mix = nodes.new("ShaderNodeMixShader")
            mix.inputs[0].default_value = 0.24
            links.new(nodes.get("Principled BSDF").outputs[0], mix.inputs[1])
            links.new(transmission.outputs[0], mix.inputs[2])
            links.new(mix.outputs[0], out.inputs["Surface"])
        L.assign(obj, mat)

    mesh.polygons.foreach_set("material_index", np.asarray(face_materials, dtype=np.int32))
    mesh.polygons.foreach_set("use_smooth", np.asarray(smooth, dtype=np.bool_))
    return obj


def build_scene():
    random.seed(SEED)
    rng = np.random.default_rng(SEED)
    scene = bpy.context.scene
    scene.render.fps = TIMELINE["fps"]
    scene.frame_start = 1
    scene.frame_end = 1 + round(TIMELINE["duration"] * TIMELINE["fps"])

    paper_mat = material("Ivory paper", F["paper_color"], 0.89,
                         texture=(850, 0.00005, 0.18, (1, 1, 1.8)))
    ink_mat = material("Black ink", F["ink_color"], 0.91, emission=True)
    silk = material("Muted olive silk", F["silk_color"], 0.67,
                    texture=(820, 0.00012, 0.30, (1.0, 1.0, 2.6)))
    silk.node_tree.nodes.get("Principled BSDF").inputs["Sheen Weight"].default_value = 0.26
    cord = material("Braided brown hanging cord", "#392c22", 0.84)
    wood = L.wood(name="Aged pavilion timber", grain="X", light="#7c6249",
                  mid="#6d5540", dark="#5d4937", roughness=0.63, coat=0.04, space="world")
    post_wood = L.wood(name="Pavilion post timber", grain="Z", light="#8c6946",
                       mid="#614631", dark="#412e22", roughness=0.63, coat=0.04, space="world")
    rafter_wood = L.wood(name="Pavilion rafter timber", grain="Y", light="#735b43",
                         mid="#6b543d", dark="#634e39", roughness=0.69, space="world")
    roller_wood = L.wood(name="Polished roller wood", grain="X", light="#85583b",
                         mid="#563523", dark="#362117", roughness=0.37, coat=0.18)
    stone = L.plaster(name="Grey stone bases", color="#77766b", roughness=0.87)
    soil = L.ground(name="Grove floor", a="#6c6350", b_="#433c2e", scale=4.8)

    scale = F["scroll_scale"]
    width, height = (value * scale for value in F["paper_size_m"])
    scroll_paper = box("Scroll ivory sheet", F["scroll_center"], (width, 0.002, height), paper_mat)
    scroll_ink = make_lettering(ink_mat)

    x, y, z = F["scroll_center"]
    mount_w, mount_h = (value * scale for value in F["mount_size_m"])
    mount = box("Silk scroll mounting", (x, y + 0.0047, z), (mount_w, 0.007, mount_h), silk, 0.0014)
    top = z + mount_h / 2
    bottom = z - mount_h / 2
    rod("Upper wooden slat", (x - mount_w / 2, y + 0.006, top),
        (x + mount_w / 2, y + 0.006, top), 0.010, roller_wood)
    half_roller = F["roller_length_m"] * scale / 2
    roller = rod("Lower wooden roller", (x - half_roller, y + 0.010, bottom),
                 (x + half_roller, y + 0.010, bottom), 0.020, roller_wood)
    for side in (-1, 1):
        a = (x + side * (half_roller - 0.036), y + 0.01, bottom)
        b = (x + side * half_roller, y + 0.01, bottom)
        rod("Roller end cap", a, b, 0.024, roller_wood)

    beam_z = F["beam_height_m"]
    beam = box("Scroll suspension beam", (0, 0.078, beam_z), (3.96, 0.24, 0.22), wood, 0.012)
    for side in (-1, 1):
        rod("Hanging cord", (x + side * 0.31 * scale, y - 0.001, top + 0.003),
            (x, -0.042, beam_z - 0.097), 0.009, cord)

    deck_z = F["floor_height_m"]
    floor = box("Raised timber platform", (0, -0.01, deck_z - 0.077),
                (4.10, 3.32, 0.13), wood, 0.007)
    for j in range(21):
        board_y = -1.595 + j * 0.158
        box("Pavilion floorboard", (0, board_y, deck_z - 0.013),
            (4.10, 0.154, 0.026), wood, 0.0025)

    for px in (-1.73, 1.73):
        for py in (0.078, 1.37):
            box("Stone post base", (px, py, 0.048), (0.25, 0.25, 0.096), stone, 0.011)
            box("Timber pavilion post", (px, py, 1.255), (0.174, 0.174, 2.32), post_wood, 0.009)
        box("Side tie beam", (px, 0.71, 2.46), (0.164, 1.91, 0.16), post_wood, 0.009)
        brace_a = Vector((px, 0.078, 1.95))
        brace_b = Vector((px - math.copysign(0.44, px), 0.078, 2.40))
        brace = box("Timber knee brace", (brace_a + brace_b) / 2,
                    (0.12, 0.13, (brace_b - brace_a).length + 0.095), post_wood, 0.006)
        brace.rotation_euler = (brace_b - brace_a).to_track_quat("Z", "Y").to_euler()

    for px in np.linspace(-1.86, 1.86, 10):
        rafter = box("Rafter", (float(px), 0.64, 2.65), (0.072, 2.40, 0.109), rafter_wood, 0.004)
        rafter.rotation_euler.x = math.radians(7)
    box("Pavilion roof underside", (0, 0.67, 2.77), (4.18, 2.44, 0.075), wood, 0.008)
    box("Garden earth", (0, 0, -0.21), (300.0, 300.0, 0.14), soil)
    grove = bamboo(rng)

    meadow = L.ground(name="Meadow beyond the bamboo", a="#7b8250", b_="#545e36", scale=1.3)
    terrain_vertices, terrain_faces = [], []
    terrain_x = np.linspace(-85.0, 85.0, 121)
    terrain_y = np.linspace(5.5, 105.0, 81)
    for row, gy in enumerate(terrain_y):
        rise = 1.0 - math.exp(-((gy - 5.5) / 11.0) ** 2)
        for col, gx in enumerate(terrain_x):
            crest_y = 32.0 + 5.0 * math.sin(gx * 0.09)
            crest = math.exp(-((gy - crest_y) / 14.0) ** 2)
            rolling_height = 2.45 + 0.54 * math.sin(gx * 0.22) + 0.38 * math.cos(gx * 0.43)
            z_ground = -0.141 + rise * (0.16 + rolling_height * crest)
            terrain_vertices.append((float(gx), float(gy), z_ground))
            if row and col:
                corner = row * len(terrain_x) + col
                terrain_faces.append((corner - len(terrain_x) - 1, corner - len(terrain_x),
                                      corner, corner - 1))
    terrain_mesh = bpy.data.meshes.new("Rolling meadow surface")
    terrain_mesh.from_pydata(terrain_vertices, [], terrain_faces)
    terrain_mesh.update()
    for polygon in terrain_mesh.polygons:
        polygon.use_smooth = True
    terrain = L.link(bpy.data.objects.new("Meadow beyond the grove", terrain_mesh))
    L.assign(terrain, meadow)

    L.outdoor(sun_elevation=31, sun_azimuth=52, sun_power=3.2, sky_strength=0.18, haze=0.2)
    fill_data = bpy.data.lights.new("Open sky at the pavilion front", "AREA")
    fill_data.energy = 105
    fill_data.shape = "DISK"
    fill_data.size = 2.3
    fill = L.link(bpy.data.objects.new("Open sky at the pavilion front", fill_data))
    fill.location = (0.12, -1.87, 2.12)
    L.look_at(fill, F["scroll_center"])

    cam_main = L.camera("cam_main", (0, -4.45, 1.49), (-0.06, 0.00, 1.365),
                        lens=53, fstop=8.0, focus=F["scroll_center"])
    scene.camera = cam_main

    return {
        "scroll_paper": scroll_paper,
        "scroll_ink": scroll_ink,
        "silk_mount": mount,
        "lower_roller": roller,
        "beam": beam,
        "floor": floor,
        "bamboo_grove": grove,
        "cam_main": cam_main,
    }


def synth_audio(events, t0, t1, sr=48000):
    return np.zeros(max(0, round((t1 - t0) * sr)), dtype=np.float32)


ITEMS = [
    {"type": "text", "text": (
        "**1. Calligraphy on paper**\n\n"
        f"Two lines from the {F['source']} in the {F['font']} font, "
        f"in the {F['script']} of {F['calligrapher']}. "
        f"Read each column from top to bottom, starting with {F['right_column']} "
        f"on the right and continuing with {F['left_column']} on the left."
    )},
    {"type": "figure", "engine": "svg", "code": flat_calligraphy_svg(GLYPHS),
     "width": 880, "height": 1100},
    {"type": "text", "text": (
        "**2. Hanging scroll**\n\n"
        "On a clear, breezy day, the same Lanting calligraphy hangs in an open timber pavilion "
        "beside a bamboo grove, with the outer branches and leaves bending to the left."
    )},
    {"type": "image", "camera": "cam_main", "t": F["still_time"],
     "aspect": F["pavilion_aspect"], "res": 1920, "samples": 96},
]
