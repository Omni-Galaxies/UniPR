import ctypes
import math
import random
from ctypes.util import find_library

import bpy
import numpy as np
from mathutils import Vector

import upr_lib as L


SEED = 31
FACTS = {
    "duration_s": 6.0,
    "scene_fps": 60,
    "video_fps": 30,
    "utterance": "Rain in the north, and sun in the south.",
    "speech_start_s": 0.8,
    "voice": b"en-us+f3",
    "speech_rate_wpm": 145,
    "camera_name": "cam_main",
    "camera_at": (0.0, -11.0, 1.72),
    "camera_target": (0.0, 0.0, 1.72),
    "camera_width_m": 6.48,
    "robot_position_m": (-1.93, 0.0, 1.01),
    "robot_diameter_m": 0.99,
    "map_position_m": (0.89, 0.48, 1.83),
    "map_size_m": (3.76, 0.12, 2.62),
    "map_heading": "WEATHER",
    "north_marker": "N",
    "south_marker": "S",
    "north_symbol_m": (1.14, 0.19, 2.58),
    "south_symbol_m": (1.30, 0.19, 0.96),
    "stage_top_m": 0.35,
    "subtitle_position_m": (0.0, -1.32, 0.17),
    "rain_drop_count": 5,
    "sun_ray_count": 8,
    "mouth_segment_count": 7,
    "map_outline": (
        (-0.72, 0.24), (-0.58, 0.36), (-0.42, 0.35), (-0.31, 0.53),
        (-0.10, 0.55), (0.04, 0.70), (0.21, 0.64), (0.31, 0.53),
        (0.53, 0.51), (0.57, 0.37), (0.77, 0.28), (0.68, 0.13),
        (0.77, -0.01), (0.64, -0.13), (0.62, -0.26), (0.45, -0.32),
        (0.39, -0.47), (0.20, -0.62), (0.02, -0.71), (-0.14, -0.64),
        (-0.21, -0.50), (-0.40, -0.46), (-0.50, -0.30), (-0.70, -0.25),
        (-0.62, -0.10), (-0.75, 0.03),
    ),
}
FACTS["subtitle"] = FACTS["utterance"]
TIMELINE = {"fps": FACTS["scene_fps"], "duration": FACTS["duration_s"]}


class SpeechEvent(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int),
        ("unique_identifier", ctypes.c_uint),
        ("text_position", ctypes.c_int),
        ("length", ctypes.c_int),
        ("audio_position", ctypes.c_int),
        ("sample", ctypes.c_int),
        ("user_data", ctypes.c_void_p),
        ("id", ctypes.c_char * 8),
    ]


def render_voice():
    # eSpeak NG and eSpeak expose the same synchronous PCM and word-event API.
    library = find_library("espeak-ng") or find_library("espeak")
    if library is None:
        raise RuntimeError("Install the eSpeak NG or eSpeak shared library for narration.")
    engine = ctypes.CDLL(library)
    engine.espeak_Initialize.argtypes = [
        ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_int,
    ]
    sample_rate = engine.espeak_Initialize(2, 0, None, 0)
    if sample_rate <= 0:
        raise RuntimeError("Could not initialize the narration voice.")

    callback_type = ctypes.CFUNCTYPE(
        ctypes.c_int, ctypes.POINTER(ctypes.c_short), ctypes.c_int,
        ctypes.POINTER(SpeechEvent),
    )
    chunks = []
    word_times = {}
    text = FACTS["utterance"].encode("utf-8")

    @callback_type
    def collect(samples, count, events):
        if samples and count:
            chunks.append(ctypes.string_at(samples, count * ctypes.sizeof(ctypes.c_short)))
        if events:
            index = 0
            while events[index].type:
                event = events[index]
                if event.type == 1 and event.text_position > 0:
                    word_times.setdefault(event.text_position - 1, event.audio_position / 1000)
                index += 1
        return 0

    engine.espeak_SetSynthCallback.argtypes = [callback_type]
    engine.espeak_SetSynthCallback.restype = None
    engine.espeak_SetVoiceByName.argtypes = [ctypes.c_char_p]
    engine.espeak_SetParameter.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int]
    engine.espeak_Synth.argtypes = [
        ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint, ctypes.c_int,
        ctypes.c_uint, ctypes.c_uint, ctypes.POINTER(ctypes.c_uint), ctypes.c_void_p,
    ]
    try:
        engine.espeak_SetSynthCallback(collect)
        if engine.espeak_SetVoiceByName(FACTS["voice"]) != 0:
            raise RuntimeError("Could not select the English narration voice.")
        engine.espeak_SetParameter(1, FACTS["speech_rate_wpm"], 0)
        if engine.espeak_Synth(text, len(text) + 1, 0, 1, 0, 1, None, None) != 0:
            raise RuntimeError("Could not synthesize the forecast.")
    finally:
        engine.espeak_Terminate()

    pcm = np.frombuffer(b"".join(chunks), dtype=np.int16).astype(np.float32) / 32768
    if not pcm.size or not np.any(pcm):
        raise RuntimeError("The forecast narration is silent.")
    return pcm, sample_rate, word_times


VOICE_PCM, VOICE_SR, WORD_TIMES = render_voice()
VOICE_OFFSET = FACTS["speech_start_s"]
audible_samples = np.flatnonzero(np.abs(VOICE_PCM) >= 0.005 * np.max(np.abs(VOICE_PCM)))
SUBTITLE_START = VOICE_OFFSET + audible_samples[0] / VOICE_SR
SUBTITLE_END = VOICE_OFFSET + (audible_samples[-1] + 1) / VOICE_SR

EVENTS = [
    {"id": "northern_forecast",
     "t": VOICE_OFFSET + WORD_TIMES[FACTS["utterance"].index("north")],
     "type": "reveal", "obj": "rain_cloud", "position": FACTS["north_symbol_m"]},
    {"id": "southern_forecast",
     "t": VOICE_OFFSET + WORD_TIMES[FACTS["utterance"].index("south")],
     "type": "reveal", "obj": "sun", "position": FACTS["south_symbol_m"]},
]

ENTITIES = {
    "robot": {"category": "robot", "size": "small", "color": "ivory and teal",
              "appearance": "round shell with a dark visor and an animated cyan mouth light"},
    "map": {"category": "weather map", "size": "large", "color": "deep teal",
            "text": [FACTS["map_heading"], FACTS["north_marker"], FACTS["south_marker"]]},
    "rain_cloud": {"category": "weather symbol", "color": "blue and white",
                   "appearance": "rounded cloud with falling blue drops"},
    "sun": {"category": "weather symbol", "color": "gold",
            "appearance": "bright circular sun with radial rays"},
    "subtitle": {"category": "subtitle", "text": FACTS["subtitle"]},
}

REVEALS = {event["obj"]: event for event in EVENTS if event["type"] == "reveal"}
RELATIONS = [
    ["robot", "left_of", "map"],
    ["rain_cloud", "above", "sun",
     {"t0": REVEALS["sun"]["t"], "t1": FACTS["duration_s"]}],
]
STATES = []
APPEARANCE = {
    "style": "polished practical miniature with clean broadcast graphics",
    "setting": "teal weather studio with an ivory round robot and a wide illuminated map",
    "lighting": "large soft frontal studio lights with gentle cyan edge light",
    "camera": "locked straight-on wide composition at the robot and map",
}


def frame(t):
    return 1 + round(t * TIMELINE["fps"])


def material(name, color, roughness=0.43, emission=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    rgba = L.lin(color)
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = rgba
    bsdf.inputs["Roughness"].default_value = roughness
    if emission:
        bsdf.inputs["Emission Color"].default_value = rgba
        bsdf.inputs["Emission Strength"].default_value = emission
    mat.diffuse_color = rgba
    return mat


def mesh(name, verts, faces, mat, location=(0, 0, 0), parent=None):
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = parent
    obj.location = location
    if mat:
        obj.data.materials.append(mat)
    return obj


def group(name, position):
    obj = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = position
    return obj


def box(name, location, size, mat, radius=0.0, parent=None):
    x, y, z = (dim / 2 for dim in size)
    verts = [(-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z),
             (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)]
    faces = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4),
             (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    obj = mesh(name, verts, faces, mat, location, parent)
    if radius:
        bevel = obj.modifiers.new("Rounded edges", "BEVEL")
        bevel.width = radius
        bevel.segments = 4
        obj.modifiers.new("Face normals", "WEIGHTED_NORMAL")
    return obj


def oval(name, location, radii, mat, parent=None):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=28, ring_count=16)
    obj = bpy.context.object
    obj.name = name
    obj.parent = parent
    obj.location = location
    obj.scale = radii
    obj.data.materials.append(mat)
    for poly in obj.data.polygons:
        poly.use_smooth = True
    return obj


def line(name, coords, mat, width, parent=None, closed=False):
    data = bpy.data.curves.new(name, "CURVE")
    data.dimensions = "3D"
    data.bevel_depth = width
    data.bevel_resolution = 3
    data.use_fill_caps = True
    spline = data.splines.new("POLY")
    spline.points.add(len(coords) - 1)
    for point, co in zip(spline.points, coords):
        point.co = (*co, 1.0)
    spline.use_cyclic_u = closed
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = parent
    obj.data.materials.append(mat)
    return obj


def label(name, body, location, size, mat, parent=None):
    data = bpy.data.curves.new(name, "FONT")
    data.body = body
    data.align_x = "CENTER"
    data.align_y = "CENTER"
    data.size = size
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = parent
    obj.location = location
    obj.rotation_euler = (math.pi / 2, 0.0, 0.0)
    obj.data.materials.append(mat)
    return obj


def area(name, position, target, power, size, color):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = power
    data.shape = "DISK"
    data.size = size
    data.color = color
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = position
    L.look_at(obj, target)


def window_scale(obj, start, end=None):
    start_frame = frame(start)
    for f, value in ((1, 0.0), (start_frame - 1, 0.0), (start_frame, 1.0)):
        obj.scale = (value,) * 3
        obj.keyframe_insert("scale", frame=f)
    if end is not None:
        for f, value in ((frame(end) - 1, 1.0), (frame(end), 0.0)):
            obj.scale = (value,) * 3
            obj.keyframe_insert("scale", frame=f)


def make_map(p):
    board = box("map", FACTS["map_position_m"], FACTS["map_size_m"], p["rim"], 0.055)
    box("Display glass", (0.0, -0.070, 0.0), (3.64, 0.040, 2.50),
        p["sea"], 0.017, board)
    for x in np.linspace(-1.67, 1.67, 13):
        line("Longitude grid", [(x, -0.093, -1.10), (x, -0.093, 0.88)],
             p["grid"], 0.002, board)
    for z in np.linspace(-1.10, 0.88, 9):
        line("Latitude grid", [(-1.67, -0.093, z), (1.67, -0.093, z)],
             p["grid"], 0.002, board)

    shore = [(1.53 * x + 0.10, -0.101, 1.34 * z - 0.15)
             for x, z in FACTS["map_outline"]]
    mesh("Main landmass", shore, [tuple(range(len(shore) - 1, -1, -1))],
         p["land"], parent=board)
    line("Coastline", [(x, -0.107, z) for x, _, z in shore],
         p["coast"], 0.005, board, closed=True)
    for factor in (0.42, 0.58, 0.73, 0.87):
        contour = [(0.10 + (x - 0.10) * factor, -0.104,
                    -0.15 + (z + 0.15) * factor) for x, _, z in shore]
        line("Elevation contour", contour, p["contour"], 0.0025, board, closed=True)
    for x, z, radius in ((-1.23, -0.62, 0.095), (-1.13, -0.80, 0.060),
                         (1.31, 0.46, 0.095), (1.48, 0.39, 0.043)):
        island = [
            (x + radius * math.cos(a), -0.105,
             z + radius * 0.64 * math.sin(a))
            for a in np.linspace(0, math.tau, 9, endpoint=False)
        ]
        mesh("Island", island, [tuple(range(len(island)))], p["land"], parent=board)
        line("Island shoreline", island, p["coast"], 0.004, board, closed=True)

    label("Map title", FACTS["map_heading"], (0.0, -0.105, 1.065),
          0.17, p["white"], board)
    line("Title divider", [(-1.66, -0.102, 0.925), (1.66, -0.102, 0.925)],
         p["coast"], 0.003, board)
    for name, z in (("north_marker", 0.68), ("south_marker", -0.86)):
        label(name, FACTS[name], (1.51, -0.110, z), 0.15, p["white"], board)
    return board


def make_weather(p):
    north = REVEALS["rain_cloud"]
    south = REVEALS["sun"]
    cloud = group("rain_cloud", north["position"])
    oval("Cloud base", (0, 0.005, -0.015), (0.287, 0.054, 0.105), p["cloud"], cloud)
    oval("Cloud left lobe", (-0.133, 0.0, 0.042), (0.141, 0.054, 0.123), p["cloud"], cloud)
    oval("Cloud upper lobe", (-0.012, -0.005, 0.095), (0.159, 0.061, 0.149), p["cloud"], cloud)
    oval("Cloud right lobe", (0.143, 0.0, 0.048), (0.137, 0.054, 0.110), p["cloud"], cloud)

    count = FACTS["rain_drop_count"]
    fall_frames = round(0.58 * TIMELINE["fps"])
    for i in range(count):
        x = (i - (count - 1) / 2) * 0.091
        drop = oval("Falling raindrop", (x, -0.045, -0.14),
                    (0.016, 0.024, 0.048), p["rain"], cloud)
        drop.rotation_euler.y = -0.28
        first = frame(north["t"]) - round(i * fall_frames / count)
        # The first cycle is already distributed beneath the cloud at reveal.
        for f in range(first, frame(FACTS["duration_s"]) + fall_frames, fall_frames):
            for tick, dx, z in ((f, 0.0, -0.135),
                                (f + fall_frames - 1, -0.058, -0.39)):
                if tick >= 1:
                    drop.location = (x + dx, -0.045, z)
                    drop.keyframe_insert("location", frame=tick)
        action = drop.animation_data.action
        for layer in action.layers:
            for strip in layer.strips:
                bag = strip.channelbag(drop.animation_data.action_slot)
                if bag:
                    for curve in bag.fcurves:
                        for key in curve.keyframe_points:
                            key.interpolation = "LINEAR"

    sun = group("sun", south["position"])
    oval("Sun disc", (0, 0, 0), (0.170, 0.062, 0.170), p["sun"], sun)
    for i in range(FACTS["sun_ray_count"]):
        a = math.tau * i / FACTS["sun_ray_count"]
        ray = oval("Sun ray", (0.239 * math.sin(a), -0.006, 0.239 * math.cos(a)),
                   (0.018, 0.028, 0.043), p["sun"], sun)
        ray.rotation_euler.y = a

    window_scale(cloud, north["t"])
    window_scale(sun, south["t"])
    return cloud, sun


def aim_link(obj, a, b, radius):
    delta = b - a
    obj.location = (a + b) / 2
    obj.rotation_quaternion = delta.to_track_quat("Z", "Y")
    obj.scale = (radius, radius, delta.length / 2 + radius * 0.52)


def animate_arm(robot, p):
    shoulder = Vector((0.430, -0.058, 0.045))
    oval("Pointing shoulder joint", shoulder, (0.101, 0.094, 0.103), p["trim"], robot)
    upper = oval("Pointing upper arm", shoulder, (1, 1, 1), p["shell"], robot)
    lower = oval("Pointing forearm", shoulder, (1, 1, 1), p["trim"], robot)
    finger = oval("Pointing finger", shoulder, (1, 1, 1), p["shell"], robot)
    elbow_joint = oval("Pointing elbow", shoulder, (0.067, 0.062, 0.067), p["trim"], robot)
    links = (upper, lower, finger)
    for obj in links:
        obj.rotation_mode = "QUATERNION"

    rest = Vector((0.60, -0.16, -0.34))
    north = REVEALS["rain_cloud"]
    south = REVEALS["sun"]

    def pointing_wrist(event, reach):
        target = Vector(event["position"]) - robot.location
        direction = target - shoulder
        direction.y = 0.0
        direction.normalize()
        result = shoulder + reach * direction
        result.y = -0.17
        return result

    high = pointing_wrist(north, 0.73)
    low = pointing_wrist(south, 0.78)
    poses = (
        (0.0, rest, rest + Vector((0.04, 0, -0.10))),
        (north["t"] - 0.43, rest, rest + Vector((0.04, 0, -0.10))),
        (north["t"], high, Vector(north["position"]) - robot.location),
        (north["t"] + 0.25 * (south["t"] - north["t"]),
         high, Vector(north["position"]) - robot.location),
        (north["t"] + 0.57 * (south["t"] - north["t"]),
         rest, rest + Vector((0.04, 0, -0.10))),
        (north["t"] + 0.73 * (south["t"] - north["t"]),
         rest, rest + Vector((0.04, 0, -0.10))),
        (south["t"], low, Vector(south["position"]) - robot.location),
        (min(SUBTITLE_END + 0.20, FACTS["duration_s"] - 0.30),
         low, Vector(south["position"]) - robot.location),
        (FACTS["duration_s"], rest, rest + Vector((0.04, 0, -0.10))),
    )

    def set_pose(wrist, target, t):
        delta = wrist - shoulder
        direction = delta.normalized()
        bend_axis = direction.cross(Vector((0.0, -1.0, 0.0))).normalized()
        half_length = 0.409
        bend = math.sqrt(max(0.0, half_length ** 2 - (delta.length / 2) ** 2))
        elbow = (shoulder + wrist) / 2 + bend_axis * bend
        elbow_joint.location = elbow
        elbow_joint.keyframe_insert("location", frame=frame(t))
        ray = target - wrist
        ray.y = 0.0
        tip = wrist + ray.normalized() * 0.148
        aim_link(upper, shoulder, elbow, 0.070)
        aim_link(lower, elbow, wrist, 0.065)
        aim_link(finger, wrist, tip, 0.044)
        for obj in links:
            for path in ("location", "rotation_quaternion", "scale"):
                obj.keyframe_insert(path, frame=frame(t))

    set_pose(poses[0][1], poses[0][2], poses[0][0])
    for (t0, wrist0, target0), (t1, wrist1, target1) in zip(poses, poses[1:]):
        steps = 1 if wrist0 == wrist1 else max(1, math.ceil((t1 - t0) * 15))
        for step in range(1, steps + 1):
            u = step / steps
            ease = u * u * (3 - 2 * u)
            set_pose(wrist0.lerp(wrist1, ease), target0.lerp(target1, ease),
                     t0 + (t1 - t0) * u)


def make_robot(p):
    robot = group("robot", FACTS["robot_position_m"])
    radius = FACTS["robot_diameter_m"] / 2
    oval("Ceramic robot shell", (0, 0, 0), (radius, 0.36, radius), p["shell"], robot)
    oval("Visor trim", (0, -0.273, 0.070), (0.385, 0.137, 0.282), p["trim"], robot)
    oval("Dark face glass", (0, -0.321, 0.070), (0.351, 0.111, 0.249), p["visor"], robot)
    for side in (-1, 1):
        oval("Eye light", (side * 0.118, -0.425, 0.135),
             (0.036, 0.019, 0.047), p["eye"], robot)
        oval("Boot", (side * 0.208, -0.075, -0.560),
             (0.170, 0.213, 0.100), p["trim"], robot)
        oval("Ankle", (side * 0.208, 0.0, -0.445),
             (0.079, 0.082, 0.113), p["shell"], robot)
    oval("Resting shoulder", (-0.433, -0.022, 0.016), (0.110, 0.091, 0.104),
         p["trim"], robot)
    arm = oval("Resting arm", (-0.486, -0.087, -0.153), (0.084, 0.086, 0.206),
               p["shell"], robot)
    arm.rotation_euler.y = -0.20

    envelope = mouth_envelope()
    count = FACTS["mouth_segment_count"]
    for i in range(count):
        distance = abs(i - (count - 1) / 2)
        x = (i - (count - 1) / 2) * 0.041
        y = -0.459 + 0.013 * distance / 3
        oval("Mouth dark backing", (x, y + 0.016, -0.061),
             (0.020, 0.017, 0.067), p["visor"], robot)
        bar = oval("Mouth light segment", (x, y, -0.061),
                   (0.015, 0.010, 0.004), p["mouth"], robot)
        peak = 0.057 - 0.010 * distance
        for index, level in enumerate(envelope, start=1):
            bar.scale.z = 0.004 + peak * float(level)
            bar.keyframe_insert("scale", index=2, frame=index)
    animate_arm(robot, p)
    return robot


def build_scene():
    random.seed(SEED)
    np.random.default_rng(SEED)
    scene = bpy.context.scene
    scene.render.fps = TIMELINE["fps"]
    scene.frame_start = 1
    scene.frame_end = frame(FACTS["duration_s"])

    p = {
        "shell": material("Warm ivory ceramic", "#e7e2d1", 0.29),
        "trim": L.metal(name="Satin teal anodized metal", color="#398a8a", roughness=0.33),
        "visor": L.glossy(name="Smoked face glass", color="#102329", roughness=0.28, coat=0.28),
        "eye": material("Eye cyan", "#acefec", 0.34, 0.85),
        "mouth": material("Voice cyan", "#4ae7ed", 0.32, 1.20),
        "rim": L.metal(name="Petrol display casing", color="#397079", roughness=0.38),
        "sea": material("Screen ocean", "#143d48", 0.68, 0.48),
        "grid": material("Fine chart grid", "#38646b", 0.62, 0.38),
        "land": material("Map land", "#528b82", 0.71, 0.45),
        "coast": material("Pale shore", "#7db8a6", 0.68, 0.50),
        "contour": material("Relief contour", "#659e91", 0.68, 0.45),
        "white": material("Ivory lettering", "#f0f5ed", 0.63, 0.92),
        "cloud": material("Pearl cloud", "#d7eafa", 0.31, 0.32),
        "rain": material("Blue rain", "#57d0fa", 0.35, 0.91),
        "sun": material("Golden sun", "#ffc33e", 0.31, 1.18),
        "caption": material("Subtitle backing", "#10262d", 0.73, 0.25),
        "stage": material("Matte studio platform", "#294953", 0.78),
    }
    wall = L.plaster(name="Teal studio plaster", color="#30636b", roughness=0.79)
    box("Studio wall", (0, 1.00, 1.81), (9.0, 0.18, 4.9), wall)
    for x in (-2.99, -2.76, 2.94):
        box("Studio wall joint", (x, 0.899, 1.94), (0.009, 0.012, 3.67), p["stage"])
    floor_top = FACTS["stage_top_m"]
    box("Studio platform", (0, -0.10, floor_top - 0.14),
        (8.0, 2.16, 0.28), p["stage"], 0.025)
    box("Lower studio fascia", (0, 0.10, 0.047), (8.0, 2.02, 0.10), p["caption"])
    board = make_map(p)
    robot = make_robot(p)
    cloud, sun = make_weather(p)

    pos = FACTS["subtitle_position_m"]
    subtitle = group("subtitle", pos)
    caption_width = 0.112 * len(FACTS["subtitle"]) + 0.46
    box("Subtitle backing", (0, 0.021, 0), (caption_width, 0.040, 0.33),
        p["caption"], 0.018, subtitle)
    label("Subtitle text", FACTS["subtitle"], (0, -0.005, 0), 0.24, p["white"], subtitle)
    window_scale(subtitle, SUBTITLE_START, SUBTITLE_END + 1 / TIMELINE["fps"])

    world = bpy.data.worlds.new("Dim studio ambient")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.59, 0.74, 0.81, 1.0)
    bg.inputs["Strength"].default_value = 0.24
    area("Robot softbox", (-2.75, -1.9, 2.90), (-1.63, 0.0, 1.10),
         220, 2.1, (1.0, 0.91, 0.78))
    area("Map softbox", (1.30, -1.72, 3.45), (0.76, 0.46, 1.78),
         200, 2.5, (0.80, 0.94, 1.0))
    area("Cyan shoulder light", (-0.77, 0.39, 2.15), (-1.94, 0.0, 1.05),
         56, 0.92, (0.41, 0.87, 1.0))
    camera = L.camera(FACTS["camera_name"], FACTS["camera_at"], FACTS["camera_target"])
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = FACTS["camera_width_m"]
    scene.camera = camera
    scene.frame_set(1)
    return {"robot": robot, "map": board, "rain_cloud": cloud, "sun": sun,
            "subtitle": subtitle, FACTS["camera_name"]: camera}


def mouth_envelope():
    times = np.arange(frame(FACTS["duration_s"])) / TIMELINE["fps"]
    centres = np.rint((times - VOICE_OFFSET) * VOICE_SR).astype(int)
    half_window = round(0.018 * VOICE_SR)
    left = np.clip(centres - half_window, 0, VOICE_PCM.size)
    right = np.clip(centres + half_window, 0, VOICE_PCM.size)
    energy = np.r_[0.0, np.cumsum(VOICE_PCM ** 2, dtype=np.float64)]
    rms = np.sqrt((energy[right] - energy[left]) / (2 * half_window))
    reference = np.quantile(rms[rms > 0], 0.90)
    return np.clip((rms / reference - 0.025) / 0.975, 0.0, 1.0) ** 0.65


def synth_audio(events, t0, t1, sr=48000):
    times = t0 + np.arange(max(0, round((t1 - t0) * sr))) / sr
    sample_positions = (times - VOICE_OFFSET) * VOICE_SR
    return np.interp(
        sample_positions, np.arange(VOICE_PCM.size), VOICE_PCM,
        left=0.0, right=0.0,
    ).astype(np.float32)


ITEMS = [
    {"type": "text", "draft": 0,
     "text": "A small round robot presents the forecast from a fixed front view. "
             + FACTS["subtitle"]},
    {"type": "video", "camera": FACTS["camera_name"], "t0": 0.0,
     "t1": FACTS["duration_s"], "fps": FACTS["video_fps"], "audio": True},
    {"type": "text", "draft": 1,
     "text": "The robot points to the top as a rain cloud appears on “north” "
             "and to the bottom as a sun appears on “south.” The subtitle "
             "shows the spoken line, and the mouth light pulses with the speech."},
]
