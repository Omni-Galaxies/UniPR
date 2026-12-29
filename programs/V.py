"""Nine equal-amplitude pendulums with integer swing counts over ten seconds."""

import math
import random

import bpy
import numpy as np
import upr_lib as L


SEED = 42
FACTS = {
    "duration_s": 10.0,
    "release_time_s": 0.0,
    "opposite_extremes_time_s": 5.0,
    "release_angle_deg": 15.0,
    "release_angular_velocity_rad_s": 0.0,
    "release_side": "+X",
    "swing_counts": tuple(range(8, 17)),
    "gravity_m_s2": 9.81,
    "ball_identity": "polished steel ball",
    "ball_radius_m": 0.021,
    "attachment_spacing_m": 0.245,
    "pivot_height_m": 1.13,
    "beam_end_overhang_m": 0.115,
    "beam_width_m": 0.085,
    "beam_height_m": 0.072,
    "beam_material": "walnut wood",
    "string_material": "gray braided cord",
    "string_radius_m": 0.0016,
    "beam_axis": "Y",
    "swing_plane": "XZ",
    "camera_location_m": (1.28, -3.03, 1.79),
    "camera_target_m": (-0.055, -0.12, 0.88),
    "camera_lens_mm": 55,
    "camera_fstop": 11,
    "fps": 60,
    "palette": {
        "steel": "#9da7b2",
        "cord": "#777c82",
        "wood_light": "#906747",
        "wood_mid": "#80583d",
        "wood_dark": "#6e4b35",
        "backdrop": "#424c58",
    },
}

FACTS["ball_count"] = len(FACTS["swing_counts"])
FACTS["periods_s"] = tuple(
    FACTS["duration_s"] / count for count in FACTS["swing_counts"]
)
FACTS["pivot_positions_m"] = tuple(
    (0.0, (i - (FACTS["ball_count"] - 1) / 2) * FACTS["attachment_spacing_m"],
     FACTS["pivot_height_m"])
    for i in range(FACTS["ball_count"])
)

# In the finite-amplitude pendulum solution, this integral gives the
# dimensionless time as a function of phase. A quarter period is K.
_PHASE = np.linspace(0.0, math.tau, 8193)
_K_MOD = math.sin(math.radians(FACTS["release_angle_deg"]) / 2.0)
_INTEGRAND = 1.0 / np.sqrt(1.0 - (_K_MOD * np.cos(_PHASE)) ** 2)
_CLOCK = np.concatenate((
    [0.0],
    np.cumsum(0.5 * (_INTEGRAND[:-1] + _INTEGRAND[1:]) * (_PHASE[1] - _PHASE[0])),
))
_K = float(_CLOCK[-1]) / 4.0
FACTS["string_lengths_m"] = tuple(
    FACTS["gravity_m_s2"] * (period / (4.0 * _K)) ** 2
    for period in FACTS["periods_s"]
)

TIMELINE = {"fps": FACTS["fps"], "duration": FACTS["duration_s"]}
EVENTS = [{
    "t": FACTS["release_time_s"],
    "type": "release",
    "id": "simultaneous_release",
    "obj": "balls",
    "angle_deg": FACTS["release_angle_deg"],
    "angular_velocity_rad_s": FACTS["release_angular_velocity_rad_s"],
}]
STATES = []

ENTITIES = {
    "beam": {"category": "wooden beam", "material": FACTS["beam_material"]},
    "balls": {
        "category": "ball",
        "identity": FACTS["ball_identity"],
        "material": "steel",
        "appearance": "polished",
        "count": FACTS["ball_count"],
    },
}
RELATIONS = [["balls", "suspended_from", "beam"]]
for index, length in enumerate(FACTS["string_lengths_m"], start=1):
    string_id = f"string_{index:02d}"
    ENTITIES[string_id] = {
        "category": "pendulum string",
        "color": "gray",
        "material": FACTS["string_material"],
        "size": f"{length:.6f} m",
    }
    RELATIONS.append([string_id, "anchored_to", "beam"])

APPEARANCE = {
    "style": "photographic laboratory demonstration with polished steel and satin walnut",
    "setting": "one wooden beam and nine pendulums against a plain slate-gray studio background",
    "lighting": "broad softbox highlights on the steel and soft illumination on the walnut",
    "camera": "fixed slightly elevated view looking down the row just off the beam axis",
}


def _cord_material():
    material = bpy.data.materials.new(FACTS["string_material"])
    material.use_nodes = True
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    shader = nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = L.lin(FACTS["palette"]["cord"])
    shader.inputs["Roughness"].default_value = 0.68
    coordinates = nodes.new("ShaderNodeTexCoord")
    texture = nodes.new("ShaderNodeTexNoise")
    texture.inputs["Scale"].default_value = 800.0
    links.new(coordinates.outputs["Object"], texture.inputs["Vector"])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.19
    bump.inputs["Distance"].default_value = 0.00006
    links.new(texture.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    return material


def _beam():
    spacing = FACTS["attachment_spacing_m"]
    length = (FACTS["ball_count"] - 1) * spacing + 2 * FACTS["beam_end_overhang_m"]
    height = FACTS["beam_height_m"]
    palette = FACTS["palette"]
    bpy.ops.mesh.primitive_cube_add(
        size=1.0, location=(0.0, 0.0, FACTS["pivot_height_m"] + height / 2.0)
    )
    beam = bpy.context.active_object
    beam.name = "beam"
    beam.dimensions = (FACTS["beam_width_m"], length, height)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    edges = beam.modifiers.new("Eased edges", "BEVEL")
    edges.width = 0.003
    edges.segments = 4
    beam.modifiers.new("Weighted normals", "WEIGHTED_NORMAL")
    material = bpy.data.materials.new(FACTS["beam_material"])
    material.use_nodes = True
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    shader = nodes.get("Principled BSDF")
    shader.inputs["Roughness"].default_value = 0.38
    shader.inputs["Coat Weight"].default_value = 0.18

    coordinates = nodes.new("ShaderNodeTexCoord")
    stretch = nodes.new("ShaderNodeVectorMath")
    stretch.operation = "MULTIPLY"
    grain_spacing = [320.0, 320.0, 320.0]
    grain_spacing["XYZ".index(FACTS["beam_axis"])] = 5.0
    stretch.inputs[1].default_value = grain_spacing
    grain = nodes.new("ShaderNodeTexNoise")
    grain.inputs["Scale"].default_value = 1.0
    grain.inputs["Detail"].default_value = 3.0
    grain.inputs["Distortion"].default_value = 0.3
    links.new(coordinates.outputs["Object"], stretch.inputs[0])
    links.new(stretch.outputs["Vector"], grain.inputs["Vector"])

    tones = nodes.new("ShaderNodeValToRGB")
    ramp = tones.color_ramp
    ramp.elements[0].position = 0.24
    ramp.elements[0].color = L.lin(palette["wood_dark"])
    ramp.elements[1].position = 0.76
    ramp.elements[1].color = L.lin(palette["wood_light"])
    ramp.elements.new(0.5).color = L.lin(palette["wood_mid"])
    links.new(grain.outputs["Fac"], tones.inputs["Fac"])
    links.new(tones.outputs["Color"], shader.inputs["Base Color"])
    L.assign(beam, material)

    mount_material = L.metal(
        name="Steel beam mounts", color=palette["cord"], roughness=0.42
    )
    mount_bottom = FACTS["pivot_height_m"] + height - 0.006
    mount_top = 3.0
    mount_offset = length / 2.0 - 0.035
    for name, y in (("Near beam mount", -mount_offset), ("Far beam mount", mount_offset)):
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=24,
            radius=0.007,
            depth=mount_top - mount_bottom,
            location=(0.0, y, (mount_bottom + mount_top) / 2.0),
        )
        mount = bpy.context.active_object
        mount.name = name
        L.assign(mount, mount_material)

    return beam


def _area(name, location, target, watts, width, height, color):
    light = bpy.data.lights.new(name, "AREA")
    light.energy = watts
    light.shape = "RECTANGLE"
    light.size = width
    light.size_y = height
    light.color = color
    obj = bpy.data.objects.new(name, light)
    L.link(obj)
    obj.location = location
    L.look_at(obj, target)


def _studio(scene):
    palette = FACTS["palette"]
    world = bpy.data.worlds.new("Slate studio ambience")
    world.use_nodes = True
    scene.world = world
    background = world.node_tree.nodes.get("Background")
    background.inputs["Color"].default_value = (0.72, 0.80, 0.91, 1)
    background.inputs["Strength"].default_value = 0.24

    bpy.ops.mesh.primitive_plane_add(size=100.0, location=(0, 0, 0))
    floor = bpy.context.active_object
    floor.name = "Seamless slate backdrop"
    L.assign(floor, L.plaster(name="Matte slate", color=palette["backdrop"], roughness=0.92))

    _area("Long key softbox", (-1.20, -0.30, 2.48), (0, 0, 0.99),
          235, 2.65, 0.82, (1.0, 0.93, 0.84))
    _area("Long rim softbox", (0.85, 0.61, 2.37), (0, 0.18, 0.99),
          175, 2.50, 0.65, (0.83, 0.91, 1.0))
    _area("Front reflection card", (0.88, -1.63, 1.25), (0, -0.30, 0.93),
          22, 0.45, 0.90, (1.0, 0.98, 0.95))


def _animate(pivot, period, frames, times, release):
    cycles = np.maximum(times - release["t"], 0.0) / period
    fraction = np.remainder(cycles, 1.0)
    phase = np.interp(fraction * _CLOCK[-1], _CLOCK, _PHASE)
    # Positive pendulum angle points toward +X. With a local -Z string,
    # that corresponds to a negative Blender rotation about Y.
    angle = -2.0 * np.arcsin(
        math.sin(math.radians(release["angle_deg"]) / 2.0) * np.cos(phase)
    )

    action = bpy.data.actions.new(pivot.name + " motion")
    slot = action.slots.new(id_type="OBJECT", name=pivot.name)
    layer = action.layers.new("Swing")
    strip = layer.strips.new(type="KEYFRAME")
    channelbag = strip.channelbag(slot, ensure=True)
    curve = channelbag.fcurves.new("rotation_euler", index=1)
    curve.keyframe_points.add(len(frames))
    curve.keyframe_points.foreach_set("co", np.column_stack((frames, angle)).ravel())
    for key in curve.keyframe_points:
        key.interpolation = "LINEAR"
    curve.update()
    animation = pivot.animation_data_create()
    animation.action = action
    animation.action_slot = slot


def build_scene():
    random.seed(SEED)
    np.random.default_rng(SEED)
    scene = bpy.context.scene
    fps = TIMELINE["fps"]
    scene.frame_start = 1
    scene.frame_end = 1 + round(TIMELINE["duration"] * fps)
    frames = np.arange(scene.frame_start, scene.frame_end + 1, dtype=float)
    times = (frames - scene.frame_start) / fps

    objects = {"beam": _beam(), "balls": []}
    _studio(scene)

    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=48, ring_count=32, radius=FACTS["ball_radius_m"]
    )
    first_ball = bpy.context.active_object
    for face in first_ball.data.polygons:
        face.use_smooth = True
    L.assign(first_ball, L.metal(
        name=FACTS["ball_identity"], color=FACTS["palette"]["steel"],
        roughness=0.17, smudge=0.025,
    ))

    bpy.ops.mesh.primitive_cylinder_add(
        vertices=12, radius=FACTS["string_radius_m"], depth=1.0
    )
    first_string = bpy.context.active_object
    for face in first_string.data.polygons:
        face.use_smooth = len(face.vertices) == 4
    L.assign(first_string, _cord_material())

    for i, (position, length, period) in enumerate(zip(
        FACTS["pivot_positions_m"], FACTS["string_lengths_m"], FACTS["periods_s"]
    )):
        number = i + 1
        pivot = bpy.data.objects.new(f"pivot_{number:02d}", None)
        L.link(pivot)
        pivot.location = position

        ball_name = f"steel_ball_{number:02d}"
        string_name = f"string_{number:02d}"
        if i == 0:
            ball = first_ball
            string = first_string
            ball.name = ball_name
            string.name = string_name
        else:
            ball = bpy.data.objects.new(ball_name, first_ball.data)
            string = bpy.data.objects.new(string_name, first_string.data)
            L.link(ball)
            L.link(string)

        # Both pieces share the pivot. The modeled cord terminates inside
        # the sphere at its center, the point used for the pendulum length.
        ball.parent = pivot
        ball.location = (0.0, 0.0, -length)
        string.parent = pivot
        string.location = (0.0, 0.0, -length / 2.0)
        string.scale.z = length
        _animate(pivot, period, frames, times, EVENTS[0])

        objects["balls"].append(ball)
        objects[string_name] = string

    camera = L.camera(
        "cam_main", FACTS["camera_location_m"], FACTS["camera_target_m"],
        lens=FACTS["camera_lens_mm"], fstop=FACTS["camera_fstop"],
        focus=FACTS["camera_target_m"],
    )
    scene.camera = camera
    scene.frame_set(scene.frame_start)
    objects["cam_main"] = camera
    return objects


def synth_audio(events, t0, t1, sr=48000):
    return np.zeros(round((t1 - t0) * sr), dtype=np.float32)


ITEMS = [
    {"type": "text", "draft": 0},
    {
        "type": "video",
        "camera": "cam_main",
        "t0": FACTS["release_time_s"],
        "t1": FACTS["duration_s"],
        "fps": FACTS["fps"],
        "res": 576,
        "samples": 16,
        "audio": False,
    },
]
