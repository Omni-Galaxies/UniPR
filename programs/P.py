import math
import random

import bpy
import numpy as np
from mathutils import Quaternion, Vector

import upr_lib as L


SEED = 7
FACTS = {
    "photo_description": (
        "A single speckled deep-red apple with a short brown stem rests on a worn wooden "
        "table, with a bright window and pale cabinetry blurred in the background."
    ),
    "apple_count": 1,
    "video_duration_seconds": 2,
    "video_action": (
        "The apple rolls from its starting position toward the visible front edge of the table, "
        "rolls off, and lands."
    ),
    "sound": "A brief thud synchronized with the apple landing.",
    "landing_time_s": 1.8,
    "roll_start_s": 0.16,
    "edge_turn_s": 0.078,
    "edge_turn_rad": 0.72,
    "edge_speed_mps": 0.36,
    "gravity_mps2": 9.81,
    "scene_fps": 72,
    "video_fps": 24,
    "table_height_m": 0.76,
    "table_size_m": (1.24, 0.68, 0.033),
    "front_left_xy": (-0.146, -0.106),
    "table_yaw_deg": -22,
    "apple_radius_m": 0.041,
    "apple_half_height_m": 0.040,
    "stem_points_m": (
        (0.000, 0.000, 0.026),
        (0.003, 0.000, 0.035),
        (0.006, 0.001, 0.044),
        (0.010, 0.001, 0.051),
    ),
    "roll_direction_xy": (0.09, -1.0),
    "floor_height_m": 0.0,
    "camera_name": "cam_main",
    "camera_xyz": (0.0, -0.70, 0.905),
    "camera_target_xyz": (0.0, 0.0, 0.800),
    "camera_focus_xyz": (0.0, -0.012, 0.797),
    "lens_mm": 68,
    "fstop": 3.5,
    "key_xyz": (-0.69, 0.22, 1.36),
    "palette": {
        "apple": "#531017",
        "apple_mottle": "#752822",
        "apple_specks": "#d8ae83",
        "stem": "#59371f",
        "stem_tip": "#a68153",
        "wood_light": "#b49a79",
        "wood_mid": "#8a7154",
        "wood_dark": "#443326",
        "wall": "#75685b",
        "cabinet": "#c6c8c1",
        "window_frame": "#dddcd3",
        "floor": "#655749",
    },
}

TIMELINE = {"fps": FACTS["scene_fps"], "duration": FACTS["video_duration_seconds"]}
EVENTS = [
    {"id": "landing", "t": FACTS["landing_time_s"], "type": "impact",
     "obj": "apple", "surface": "kitchen floor", "strength": 1.0},
]
ENTITIES = {
    "apple": {
        "category": "apple", "color": "deep red",
        "appearance": "rounded fruit with pale speckles and a bright upper-left highlight",
    },
    "stem": {
        "category": "stem", "color": "brown",
        "appearance": "short stalk angled up and to the right",
    },
    "table": {
        "category": "table", "color": "tan and dark brown", "material": "wood",
        "appearance": "Worn wood with visible grain, cracks, and a thick rounded front edge in the foreground.",
    },
    "apple_shadow": {
        "category": "shadow", "color": "dark brown",
        "appearance": "soft-edged shadow extending rightward from the base of the apple",
    },
    "window": {"category": "window", "color": "white", "appearance": "bright and out of focus"},
    "wall": {
        "category": "wall", "color": "gray-brown",
        "appearance": "blurred surface beneath and to the right of the window",
    },
    "cabinetry": {
        "category": "cabinetry", "color": "pale gray",
        "appearance": "blurred fronts with a dark pull and a brown countertop",
    },
}
RELATIONS = [
    ["apple", "on", "table", {"t0": 0.0, "t1": FACTS["roll_start_s"]}],
    ["stem", "part_of", "apple"],
    ["apple_shadow", "cast_by", "apple"],
    ["apple_shadow", "on", "table", {"t0": 0.0, "t1": FACTS["roll_start_s"]}],
    ["window", "above", "apple"],
    ["wall", "behind", "table"],
    ["cabinetry", "behind", "table"],
    ["cabinetry", "right_of", "apple"],
]
APPEARANCE = {
    "style": "naturalistic still-life photography with subdued kitchen colors and fine surface texture",
    "setting": "a single deep red apple on an aged wooden kitchen table with pale cabinetry and a blurred window",
    "lighting": "soft upper-left window light with a gentle shadow trailing right",
    "camera": "low tabletop opening that widens to show the rim and follows the apple to the floor",
}
ITEMS = [
    {"type": "text", "draft": 0},
    {"type": "video", "camera": FACTS["camera_name"], "t0": 0.0,
     "t1": FACTS["video_duration_seconds"], "fps": FACTS["video_fps"], "audio": True},
]


def _material(name, color, roughness):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    shader = material.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = L.lin(color)
    shader.inputs["Roughness"].default_value = roughness
    return material


def _box(name, center, size, material, bevel=0.0, yaw=0.0):
    x, y, z = (value / 2 for value in size)
    vertices = [
        (-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z),
        (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z),
    ]
    faces = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4),
             (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    L.link(obj)
    obj.location = center
    obj.rotation_euler.z = yaw
    L.assign(obj, material)
    if bevel:
        edge = obj.modifiers.new("Rounded edges", "BEVEL")
        edge.width = bevel
        edge.segments = 5
        edge.harden_normals = True
        normals = obj.modifiers.new("Face normals", "WEIGHTED_NORMAL")
        normals.keep_sharp = True
    return obj


def _tube(name, points, radii, thickness, material, parent=None):
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = 8
    curve.bevel_resolution = 3
    curve.bevel_depth = thickness
    curve.use_fill_caps = True
    spline = curve.splines.new("BEZIER")
    spline.bezier_points.add(len(points) - 1)
    for point, xyz, radius in zip(spline.bezier_points, points, radii):
        point.co = xyz
        point.radius = radius
        point.handle_left_type = "AUTO"
        point.handle_right_type = "AUTO"
    obj = bpy.data.objects.new(name, curve)
    L.link(obj)
    obj.parent = parent
    L.assign(obj, material)
    return obj


def _apple():
    colors = FACTS["palette"]
    radius = FACTS["apple_radius_m"]
    height = FACTS["apple_half_height_m"]
    profile = [
        (0.00, -0.91), (0.13, -0.97), (0.30, -1.00), (0.45, -0.98),
        (0.61, -0.90), (0.77, -0.73), (0.90, -0.49), (0.98, -0.20),
        (1.00, 0.10), (0.97, 0.39), (0.87, 0.66), (0.72, 0.85),
        (0.55, 0.96), (0.40, 0.99), (0.28, 0.93), (0.17, 0.81),
        (0.08, 0.71), (0.00, 0.68),
    ]
    segments = 96
    vertices = [(0.0, 0.0, height * profile[0][1])]
    for r, z in profile[1:-1]:
        for i in range(segments):
            angle = math.tau * i / segments
            lobe = math.cos(5 * angle + 0.6)
            variation = 1 + 0.018 * math.sin(3 * angle) + 0.027 * abs(z) * lobe
            radial = r * radius * variation
            crown = 0.021 * lobe * max(z, 0) * math.sin(math.pi * r)
            vertices.append((radial * math.cos(angle), radial * math.sin(angle),
                             height * (z + crown)))
    top = len(vertices)
    vertices.append((0.0, 0.0, height * profile[-1][1]))
    faces = [(0, 1 + (i + 1) % segments, 1 + i) for i in range(segments)]
    for ring in range(len(profile) - 3):
        a = 1 + ring * segments
        b = a + segments
        for i in range(segments):
            j = (i + 1) % segments
            faces.append((a + i, a + j, b + j, b + i))
    a = top - segments
    faces.extend((a + i, a + (i + 1) % segments, top) for i in range(segments))
    mesh = bpy.data.meshes.new("Apple skin")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    for face in mesh.polygons:
        face.use_smooth = True
    apple = bpy.data.objects.new("apple", mesh)
    L.link(apple)
    smooth = apple.modifiers.new("Smooth fruit contour", "SUBSURF")
    smooth.levels = 2
    skin = L.skin_sss(
        name="Mottled apple skin", base=colors["apple"], blotch=colors["apple_mottle"],
        speck=colors["apple_specks"], sss=0.06, roughness=0.49,
    )
    nodes = skin.node_tree.nodes
    links = skin.node_tree.links
    shader = next(node for node in nodes if node.type == "BSDF_PRINCIPLED")
    shader.inputs["Coat Weight"].default_value = 0.012
    shader.inputs["Coat Roughness"].default_value = 0.48
    shader.inputs["Specular IOR Level"].default_value = 0.32
    shader.inputs["Subsurface Scale"].default_value = 0.002
    coords = nodes.new("ShaderNodeTexCoord")
    pores = nodes.new("ShaderNodeTexVoronoi")
    pores.inputs["Scale"].default_value = 320
    links.new(coords.outputs["Object"], pores.inputs["Vector"])
    lenticels = nodes.new("ShaderNodeValToRGB")
    lenticels.color_ramp.elements[0].position = 0.11
    lenticels.color_ramp.elements[0].color = (0.80, 0.80, 0.80, 1)
    lenticels.color_ramp.elements[1].position = 0.25
    lenticels.color_ramp.elements[1].color = (0, 0, 0, 1)
    links.new(pores.outputs["Distance"], lenticels.inputs["Fac"])
    tint = nodes.new("ShaderNodeMixRGB")
    base = shader.inputs["Base Color"]
    tint.inputs[1].default_value = base.default_value
    if base.is_linked:
        links.new(base.links[0].from_socket, tint.inputs[1])
    tint.inputs[2].default_value = L.lin(colors["apple_specks"])
    links.new(lenticels.outputs["Color"], tint.inputs[0])
    links.new(tint.outputs["Color"], base)
    skin_roughness = nodes.new("ShaderNodeTexNoise")
    skin_roughness.inputs["Scale"].default_value = 85
    skin_roughness.inputs["Detail"].default_value = 2
    links.new(coords.outputs["Object"], skin_roughness.inputs["Vector"])
    roughness_range = nodes.new("ShaderNodeMapRange")
    roughness_range.inputs["To Min"].default_value = 0.43
    roughness_range.inputs["To Max"].default_value = 0.62
    links.new(skin_roughness.outputs["Fac"], roughness_range.inputs["Value"])
    links.new(roughness_range.outputs["Result"], shader.inputs["Roughness"])
    skin_bump = nodes.new("ShaderNodeBump")
    skin_bump.inputs["Strength"].default_value = 0.18
    skin_bump.inputs["Distance"].default_value = 0.0001
    links.new(lenticels.outputs["Color"], skin_bump.inputs["Height"])
    links.new(skin_bump.outputs["Normal"], shader.inputs["Normal"])
    L.assign(apple, skin)

    stem_material = L.wood(name="Stem bark", grain="Z", light=colors["stem_tip"],
                          mid=colors["stem"], dark="#2d1b10", roughness=0.76, coat=0)
    stem = _tube("stem", FACTS["stem_points_m"], (0.98, 0.72, 0.78, 1.04),
                 0.00165, stem_material, apple)
    return apple, stem, np.asarray(vertices)


def _table(rng):
    colors = FACTS["palette"]
    top = FACTS["table_height_m"]
    width, depth, thickness = FACTS["table_size_m"]
    yaw = math.radians(FACTS["table_yaw_deg"])
    x_axis = Vector((math.cos(yaw), math.sin(yaw), 0))
    y_axis = Vector((-math.sin(yaw), math.cos(yaw), 0))
    corner = Vector((*FACTS["front_left_xy"], top))

    def point(x, y, z):
        return corner + x_axis * x + y_axis * y + Vector((0, 0, z))

    wood = _material("Worn tabletop", colors["wood_mid"], 0.61)
    nodes = wood.node_tree.nodes
    links = wood.node_tree.links
    coords = nodes.new("ShaderNodeTexCoord")
    stretch = nodes.new("ShaderNodeVectorMath")
    stretch.operation = "MULTIPLY"
    stretch.inputs[1].default_value = (25, 620, 260)
    warping = nodes.new("ShaderNodeTexNoise")
    warping.inputs["Scale"].default_value = 15
    warping.inputs["Detail"].default_value = 3
    links.new(coords.outputs["Object"], warping.inputs["Vector"])
    offset = nodes.new("ShaderNodeVectorMath")
    offset.operation = "SCALE"
    offset.inputs["Scale"].default_value = 0.003
    links.new(warping.outputs["Color"], offset.inputs[0])
    warped_coords = nodes.new("ShaderNodeVectorMath")
    warped_coords.operation = "ADD"
    links.new(coords.outputs["Object"], warped_coords.inputs[0])
    links.new(offset.outputs["Vector"], warped_coords.inputs[1])
    links.new(warped_coords.outputs["Vector"], stretch.inputs[0])
    grain = nodes.new("ShaderNodeTexNoise")
    grain.inputs["Scale"].default_value = 1.0
    grain.inputs["Detail"].default_value = 4.0
    grain.inputs["Roughness"].default_value = 0.72
    grain.inputs["Distortion"].default_value = 0.27
    links.new(stretch.outputs["Vector"], grain.inputs["Vector"])

    tones = nodes.new("ShaderNodeValToRGB")
    tones.color_ramp.elements[0].position = 0.35
    tones.color_ramp.elements[0].color = L.lin(colors["wood_dark"])
    tones.color_ramp.elements[1].position = 0.68
    tones.color_ramp.elements[1].color = L.lin(colors["wood_light"])
    tones.color_ramp.elements.new(0.51).color = L.lin(colors["wood_mid"])
    links.new(grain.outputs["Fac"], tones.inputs["Fac"])

    wear = nodes.new("ShaderNodeTexNoise")
    wear.inputs["Scale"].default_value = 17
    wear.inputs["Detail"].default_value = 4
    links.new(coords.outputs["Object"], wear.inputs["Vector"])
    patina = nodes.new("ShaderNodeValToRGB")
    patina.color_ramp.elements[0].position = 0.30
    patina.color_ramp.elements[0].color = (0.31, 0.28, 0.24, 1)
    patina.color_ramp.elements[1].position = 0.66
    patina.color_ramp.elements[1].color = (0.97, 0.95, 0.91, 1)
    links.new(wear.outputs["Fac"], patina.inputs["Fac"])
    weathered = nodes.new("ShaderNodeMixRGB")
    weathered.blend_type = "MULTIPLY"
    weathered.inputs[0].default_value = 0.66
    links.new(tones.outputs["Color"], weathered.inputs[1])
    links.new(patina.outputs["Color"], weathered.inputs[2])

    wear_bump = nodes.new("ShaderNodeBump")
    wear_bump.inputs["Strength"].default_value = 0.25
    wear_bump.inputs["Distance"].default_value = 0.0011
    links.new(wear.outputs["Fac"], wear_bump.inputs["Height"])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.36
    bump.inputs["Distance"].default_value = 0.00085
    links.new(grain.outputs["Fac"], bump.inputs["Height"])
    links.new(wear_bump.outputs["Normal"], bump.inputs["Normal"])
    shader = nodes.get("Principled BSDF")
    links.new(weathered.outputs["Color"], shader.inputs["Base Color"])
    links.new(bump.outputs["Normal"], shader.inputs["Normal"])

    table = _box("table", point(width / 2, depth / 2, -thickness / 2),
                 (width, depth, thickness), wood, 0.011, yaw)
    frame = L.wood(name="Darkened table frame", grain="X", light="#8d6f50",
                   mid="#5e4531", dark="#322418", roughness=0.64, coat=0.03)
    _box("Front apron", point(width / 2, 0.046, -0.075),
         (width - 0.065, 0.024, 0.098), frame, 0.005, yaw)
    legs = wood.copy()
    legs.name = "Weathered vertical leg grain"
    leg_nodes = legs.node_tree.nodes
    leg_nodes[stretch.name].inputs[1].default_value = (210, 210, 17)
    leg_tones = leg_nodes[tones.name].color_ramp.elements
    leg_tones[0].color = L.lin("#3e2e21")
    leg_tones[1].color = L.lin("#59432f")
    leg_tones[2].color = L.lin("#80684c")
    leg_nodes[bump.name].inputs["Strength"].default_value = 0.22
    leg_nodes[shader.name].inputs["Roughness"].default_value = 0.68
    leg_height = top - thickness - FACTS["floor_height_m"]
    for x in (0.066, width - 0.066):
        for y in (0.066, depth - 0.066):
            _box("Table leg", point(x, y, -thickness - leg_height / 2),
                 (0.062, 0.062, leg_height), legs, 0.006, yaw)

    fissure = _material("Dark grain splits", "#42342a", 0.87)
    for _ in range(41):
        x = rng.uniform(0.024, 0.66)
        y = rng.uniform(0.016, depth - 0.018)
        length = rng.uniform(0.012, 0.075)
        drift = rng.uniform(-0.002, 0.002)
        path = [
            point(x, y, 0.00004),
            point(x + 0.30 * length, y + drift, 0.00004),
            point(x + 0.71 * length, y + 0.85 * drift, 0.00004),
            point(x + length, y + 1.6 * drift, 0.00004),
        ]
        _tube("Fine split in wood", path, (0.10, 0.80, 0.47, 0.05),
              float(rng.uniform(0.00014, 0.00042)), fissure)
    return table, corner, y_axis


def _kitchen():
    colors = FACTS["palette"]
    wall_material = L.plaster(name="Warm gray plaster", color=colors["wall"])
    wall = _box("wall", (0.0, 1.16, 0.74), (3.8, 0.09, 1.48), wall_material)
    _box("Left return wall", (-1.72, 0.1, 0.82), (0.09, 2.2, 1.64), wall_material)
    floor_material = L.plaster(name="Matte kitchen floor", color=colors["floor"])
    _box("Kitchen floor", (0, 0, FACTS["floor_height_m"] - 0.03),
         (4.0, 4.0, 0.06), floor_material)

    frame = _material("Painted window trim", colors["window_frame"], 0.54)
    glass = _material("Diffused daylight through glass", "#e3e9e4", 0.46)
    shader = glass.node_tree.nodes.get("Principled BSDF")
    nodes = glass.node_tree.nodes
    links = glass.node_tree.links
    coords = nodes.new("ShaderNodeTexCoord")
    daylight = nodes.new("ShaderNodeTexNoise")
    daylight.inputs["Scale"].default_value = 6
    daylight.inputs["Detail"].default_value = 1
    links.new(coords.outputs["Generated"], daylight.inputs["Vector"])
    tones = nodes.new("ShaderNodeValToRGB")
    tones.color_ramp.elements[0].position = 0.27
    tones.color_ramp.elements[0].color = L.lin("#a4b2a6")
    tones.color_ramp.elements[1].position = 0.70
    tones.color_ramp.elements[1].color = L.lin("#eef1e8")
    links.new(daylight.outputs["Fac"], tones.inputs["Fac"])
    links.new(tones.outputs["Color"], shader.inputs["Emission Color"])
    shader.inputs["Emission Strength"].default_value = 1.35
    window = _box("window", (-0.46, 1.095, 1.137), (0.88, 0.023, 0.544), glass, 0.005)
    for x in (-0.903, -0.70, -0.017):
        _box("Window stile", (x, 1.072, 1.136), (0.038, 0.045, 0.58), frame, 0.006)
    for z in (0.863, 1.41):
        _box("Window rail", (-0.46, 1.071, z), (0.93, 0.054, 0.039), frame, 0.006)
    _box("Window sill", (-0.46, 1.045, 0.848), (0.96, 0.119, 0.025), frame, 0.006)

    paint = _material("Pale cabinet enamel", colors["cabinet"], 0.58)
    countertop = L.wood(name="Kitchen counter", light="#a17b53", mid="#725436",
                         dark="#443221", roughness=0.54)
    pull = L.metal(name="Dark cabinet pulls", color="#535651", roughness=0.43)
    cabinetry = _box("cabinetry", (0.62, 0.91, 0.443), (0.91, 0.38, 0.866), paint, 0.009)
    _box("Countertop", (0.62, 0.887, 0.890), (0.95, 0.43, 0.038), countertop, 0.009)
    for x in (0.343, 0.674, 0.969):
        _box("Pale drawer front", (x, 0.708, 0.797), (0.29, 0.027, 0.143), paint, 0.008)
        _box("Pale cupboard front", (x, 0.710, 0.394), (0.29, 0.026, 0.642), paint, 0.008)
        handle = [(x - 0.026, 0.694, 0.803), (x - 0.021, 0.678, 0.793),
                  (x + 0.021, 0.678, 0.793), (x + 0.026, 0.694, 0.803)]
        _tube("Curved drawer pull", handle, (1, 1, 1, 1), 0.0036, pull)
    return window, wall, cabinetry


def _area(name, location, target, power, size, height, color):
    data = bpy.data.lights.new(name, "AREA")
    data.shape = "RECTANGLE"
    data.size = size
    data.size_y = height
    data.energy = power
    data.color = color
    obj = bpy.data.objects.new(name, data)
    L.link(obj)
    obj.location = location
    L.look_at(obj, target)
    return obj


def _animate(apple, shadow, vertices, corner, inward, camera):
    top = FACTS["table_height_m"]
    radius = FACTS["apple_radius_m"]
    floor = FACTS["floor_height_m"]
    gravity = FACTS["gravity_mps2"]
    land = EVENTS[0]["t"]
    start = FACTS["roll_start_s"]
    pivot_duration = FACTS["edge_turn_s"]
    pivot_angle = FACTS["edge_turn_rad"]
    speed = FACTS["edge_speed_mps"]
    direction = Vector((*FACTS["roll_direction_xy"], 0)).normalized()
    up = Vector((0, 0, 1))
    axis = up.cross(direction)
    travel = -corner.dot(inward) / -direction.dot(inward)
    rim = direction * travel
    rim.z = top

    stem_points = np.asarray(FACTS["stem_points_m"])
    stem_radii = 0.00165 * np.asarray((0.98, 0.72, 0.78, 1.04))

    def support(rotation):
        vertical = np.asarray(rotation.inverted() @ up)
        fruit_bottom = float(np.min(vertices @ vertical)) + 0.00025
        stem_bottom = float(np.min(stem_points @ vertical - stem_radii))
        return -min(fruit_bottom, stem_bottom)

    rim_spin = travel / radius
    rim_radius = support(Quaternion(axis, rim_spin))
    initial_omega = speed / rim_radius
    angular_accel = 2 * (pivot_angle - initial_omega * pivot_duration) / pivot_duration**2
    flight_omega = initial_omega + angular_accel * pivot_duration
    flight_z = top + rim_radius * math.cos(pivot_angle)
    launch_vz = -rim_radius * math.sin(pivot_angle) * flight_omega
    launch_speed = rim_radius * math.cos(pivot_angle) * flight_omega

    def flight_height(dt):
        return flight_z + launch_vz * dt - 0.5 * gravity * dt**2

    lo, hi = 0.0, 0.6
    for _ in range(30):
        middle = (lo + hi) / 2
        rotation = Quaternion(axis, rim_spin + pivot_angle + flight_omega * middle)
        if flight_height(middle) > floor + support(rotation):
            lo = middle
        else:
            hi = middle
    air_duration = (lo + hi) / 2
    release = land - air_duration
    at_rim = release - pivot_duration
    roll_duration = at_rim - start
    roll_exponent = speed * roll_duration / travel

    fps = TIMELINE["fps"]
    apple.rotation_mode = "QUATERNION"
    camera.rotation_mode = "QUATERNION"
    camera.data.dof.focus_object = apple
    opening_camera = Vector(FACTS["camera_xyz"])
    opening_target = Vector(FACTS["camera_target_xyz"])
    edge_camera = Vector((0.25, -1.04, 0.97))
    floor_camera = Vector((0.40, -1.47, 0.70))
    opening_lens = FACTS["lens_mm"]
    previous = None

    def smoothstep(value):
        value = min(1.0, max(0.0, value))
        return value * value * (3.0 - 2.0 * value)
    for tick in range(round(TIMELINE["duration"] * fps) + 1):
        t = tick / fps
        if t <= at_rim:
            u = max(0.0, (t - start) / roll_duration)
            distance = travel * u**roll_exponent
            rotation = Quaternion(axis, distance / radius)
            position = direction * distance
            position.z = top + support(rotation)
        elif t < release:
            dt = t - at_rim
            angle = initial_omega * dt + 0.5 * angular_accel * dt**2
            rotation = Quaternion(axis, rim_spin + angle)
            position = rim + direction * (rim_radius * math.sin(angle))
            position.z += rim_radius * math.cos(angle)
        else:
            dt = min(t, land) - release
            spin = rim_spin + pivot_angle + flight_omega * dt
            position = rim + direction * (rim_radius * math.sin(pivot_angle) + launch_speed * dt)
            position.z = flight_height(dt)
            if t >= land:
                rest = t - land
                settle_distance = 0.55 * launch_speed * (1 - math.exp(-18 * rest)) / 18
                spin += settle_distance / radius
                position += direction * settle_distance
                rotation = Quaternion(axis, spin)
                position.z = floor + support(rotation)
            else:
                rotation = Quaternion(axis, spin)
        if previous is not None:
            rotation.make_compatible(previous)
        previous = rotation.copy()
        apple.location = position
        apple.rotation_quaternion = rotation
        apple.keyframe_insert(data_path="location", frame=1 + tick)
        apple.keyframe_insert(data_path="rotation_quaternion", frame=1 + tick)

        widen = smoothstep((t - start) / (at_rim - start))
        descend = smoothstep((flight_z - position.z) / (flight_z - floor - radius))
        camera.location = opening_camera.lerp(edge_camera, widen).lerp(floor_camera, descend)
        edge_target = position + Vector((0, 0, -0.085))
        floor_target = Vector((position.x, position.y, position.z + 0.075))
        target = opening_target.lerp(edge_target, widen).lerp(floor_target, descend)
        camera.rotation_quaternion = (target - camera.location).to_track_quat("-Z", "Y")
        camera.data.lens = opening_lens + (43 - opening_lens) * widen + 10 * descend
        camera.data.dof.aperture_fstop = FACTS["fstop"] + 2.1 * widen
        camera.keyframe_insert(data_path="location", frame=1 + tick)
        camera.keyframe_insert(data_path="rotation_quaternion", frame=1 + tick)
        camera.data.keyframe_insert(data_path="lens", frame=1 + tick)
        camera.data.keyframe_insert(data_path="dof.aperture_fstop", frame=1 + tick)

        # The light and fruit generate the shadow. This anchor tracks its projection.
        light = Vector(FACTS["key_xyz"])
        receiving_z = top if t <= at_rim else floor
        ray = position - light
        shadow.location = light + ray * ((receiving_z - light.z) / ray.z)
        shadow.keyframe_insert(data_path="location", frame=1 + tick)


def build_scene():
    random.seed(SEED)
    rng = np.random.default_rng(SEED)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.render.fps = TIMELINE["fps"]
    scene.frame_start = 1
    scene.frame_end = 1 + round(TIMELINE["duration"] * TIMELINE["fps"])

    table, corner, inward = _table(rng)
    window, wall, cabinetry = _kitchen()
    apple, stem, vertices = _apple()
    shadow = bpy.data.objects.new("apple_shadow", None)
    L.link(shadow)
    shadow.empty_display_type = "PLAIN_AXES"
    shadow.empty_display_size = 0.012

    target = (0, 0, FACTS["table_height_m"] + FACTS["apple_half_height_m"])
    key = _area("Soft left window light", FACTS["key_xyz"], target,
                86, 0.58, 0.74, (1.0, 0.94, 0.85))
    _area("Diffuse kitchen fill", (0.55, -0.44, 1.28), target,
          11, 0.78, 0.62, (0.85, 0.91, 1.0))
    world = bpy.data.worlds.new("Dim kitchen ambient")
    world.use_nodes = True
    background = world.node_tree.nodes.get("Background")
    background.inputs["Color"].default_value = (0.59, 0.63, 0.69, 1)
    background.inputs["Strength"].default_value = 0.18
    scene.world = world
    scene.view_settings.exposure = -0.15

    camera = L.camera(FACTS["camera_name"], FACTS["camera_xyz"], FACTS["camera_target_xyz"],
                      lens=FACTS["lens_mm"], fstop=FACTS["fstop"],
                      focus=FACTS["camera_focus_xyz"])
    scene.camera = camera
    _animate(apple, shadow, vertices, corner, inward, camera)
    scene.frame_set(1)
    return {
        "apple": apple, "stem": stem, "table": table, "apple_shadow": shadow,
        "window": window, "wall": wall, "cabinetry": cabinetry,
        FACTS["camera_name"]: camera, "window_light": key,
    }


def synth_audio(events, t0, t1, sr=48000):
    count = max(0, round((t1 - t0) * sr))
    times = t0 + np.arange(count, dtype=np.float64) / sr
    signal = np.zeros(count, dtype=np.float64)
    for event in events:
        if event["type"] != "impact" or event.get("obj") != "apple":
            continue
        elapsed = times - event["t"]
        duration = 0.016
        active = (elapsed >= 0.0) & (elapsed < duration)
        phase = elapsed[active] / duration
        pulse = np.sin(math.tau * phase) * np.sin(math.pi * phase)**2
        signal[active] += 0.9 * event["strength"] * pulse
    return np.clip(signal, -1, 1).astype(np.float32)
