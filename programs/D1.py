"""Zigzag Musical Marble Run, UPR v2."""

import math
import random

import bpy
import numpy as np
from mathutils import Quaternion, Vector

import upr_lib as L


SEED = 29
random.seed(SEED)

FACTS = {
    "title": "Zigzag Musical Marble Run",
    "duration_s": 4.0,
    "scene_fps": 120,
    "video_fps": 30,
    "release_s": 0.0,
    "approach_still_s": 1.95,
    "tray_arrival_s": 3.58,
    "rest_s": 3.95,
    "reference_note": "A4",
    "reference_hz": 440,
    "bars": (
        (1, "C5", 523.25, 0.8),
        (2, "D5", 587.33, 1.4),
        (3, "E5", 659.26, 2.0),
        (4, "G5", 783.99, 2.6),
        (5, "C6", 1046.50, 3.2),
    ),
    "lane_count": 5,
    "transfer_chute_count": 4,
    "marble_count": 1,
    "wood": "maple",
    "bar_material": "metal",
    "bar_color": "silver",
    "marble_material": "glass",
    "marble_color": "blue",
    "marble_radius_m": 0.014,
    "lane_length_m": 0.480,
    "lane_start_height_m": 0.735,
    "lane_pitch_m": 0.135,
    "lane_grade": 0.177,
    "lane_offsets_y_m": (-0.045, 0.045),
    "launch_u_m": 0.377,
    "bar_start_u_m": 0.394,
    "bar_end_u_m": 0.445,
    "flight_s": 0.033,
    "gravity_m_s2": 9.81,
    "bar_thickness_m": 0.0012,
    "bar_youngs_modulus_pa": 200e9,
    "bar_density_kg_m3": 7850,
    "lane_exit_delay_s": 0.063,
    "transfer_end_delay_s": 0.220,
    "turn_bulge_m": 0.076,
    "tray_floor_m": 0.045,
    "tray_stop_x_m": 0.080,
    "frame_post_x_m": 0.326,
    "lane_half_width_m": 0.026,
    "lane_thickness_m": 0.012,
    "rail_height_m": 0.008,
    "rail_width_m": 0.004,
    "cream": "#eee5d6",
    "ink": "#26303b",
    "blue": "#164e91",
    "bar_finish": "#536577",
    "labels": {
        "marble": "Marble",
        "lanes": "Wooden lanes",
        "chutes": "Transfer chutes",
        "frame": "Frame",
        "tray": "Catch tray",
        "bar": "Strike bar",
    },
    "table_headings": ("Bar", "Note", "Frequency (Hz)", "Strike time (s)"),
    "strike_time_note": "Strike times are measured from release.",
}

F = FACTS
TIMELINE = {"fps": F["scene_fps"], "duration": F["duration_s"]}
STATES = []
CAM_MAIN = "cam_main"
CAM_LEFT = "cam_left"
CAM_VIDEO = "cam_video"


def bar_id(number):
    return f"bar_{number}"


EVENTS = [
    {"id": "release", "t": F["release_s"], "type": "release", "obj": "marble"}
]
EVENTS.extend(
    {
        "id": f"strike_{number}",
        "t": time,
        "type": "impact",
        "obj": bar_id(number),
        "note": note,
        "frequency": frequency,
        "number": number,
    }
    for number, note, frequency, time in F["bars"]
)
EVENTS.append(
    {"id": "arrival", "t": F["tray_arrival_s"], "type": "arrival", "obj": "marble"}
)

ENTITIES = {
    "toy": {"category": "musical marble run", "material": F["wood"]},
    "frame": {"category": "open frame", "material": F["wood"]},
    "lanes": {
        "category": "sloped wooden lane", "material": F["wood"], "count": F["lane_count"]
    },
    "chutes": {
        "category": "curved transfer chute",
        "material": F["wood"],
        "count": F["transfer_chute_count"],
    },
    "marble": {
        "category": "marble",
        "color": F["marble_color"],
        "material": F["marble_material"],
        "size": f'{2000 * F["marble_radius_m"]:.0f} mm diameter',
    },
    "tray": {"category": "catch tray", "material": F["wood"]},
}
for number, note, _, _ in F["bars"]:
    ENTITIES[bar_id(number)] = {
        "category": "transverse strike bar",
        "material": F["bar_material"],
        "color": F["bar_color"],
        "identity": note,
    }
    ENTITIES[f"label_{number}"] = {"category": "note marking", "text": note}

RELATIONS = [
    [bar_id(upper[0]), "above", bar_id(lower[0])]
    for upper, lower in zip(F["bars"], F["bars"][1:])
]
RELATIONS += [
    [first["id"], "before", second["id"]]
    for first, second in zip(EVENTS, EVENTS[1:])
]

APPEARANCE = {
    "style": "real tabletop product photograph in warm maple, silver and cobalt blue",
    "setting": "handcrafted open maple musical toy on a seamless warm cream background",
    "lighting": "large soft studio light with subtle fill and shadows under the frame",
    "camera": "full-toy front three-quarter view and level left-oblique detail view",
}


def lane_position(index, u):
    direction = (-1) ** index
    z = F["lane_start_height_m"] - index * F["lane_pitch_m"] - u * F["lane_grade"]
    return (direction * (u - F["lane_length_m"] / 2),
            F["lane_offsets_y_m"][index % 2], z)


def approach(index):
    start = (F["release_s"] if index == 0 else
             F["bars"][index - 1][3] + F["transfer_end_delay_s"])
    duration = F["bars"][index][3] - F["flight_s"] - start
    distance = F["launch_u_m"]
    grade = F["lane_grade"]
    rolling_acceleration = (5 / 7) * F["gravity_m_s2"] * grade / (1 + grade**2)
    acceleration = 2 * distance / duration**2 if index == 0 else rolling_acceleration
    entry_speed = distance / duration - 0.5 * acceleration * duration
    return start, duration, entry_speed, acceleration


def launch_speed(index):
    _, duration, entry_speed, acceleration = approach(index)
    return entry_speed + acceleration * duration


def strike_u(index):
    return F["launch_u_m"] + launch_speed(index) * F["flight_s"]


def bar_top(index):
    launch_z = lane_position(index, F["launch_u_m"])[2]
    flight = F["flight_s"]
    return (launch_z - F["lane_grade"] * launch_speed(index) * flight
            - 0.5 * F["gravity_m_s2"] * flight**2)


def tuned_bar_span(frequency):
    thickness = F["bar_thickness_m"]
    wave_speed = math.sqrt(F["bar_youngs_modulus_pa"] / F["bar_density_kg_m3"])
    # First bending mode of a free-free rectangular beam, supported near its nodes.
    return math.sqrt(4.730**2 * thickness * wave_speed
                     / (math.tau * math.sqrt(12) * frequency))


def downstream(index, u):
    x, y, _ = lane_position(index, u)
    return x, y, bar_top(index) - F["lane_grade"] * (u - F["bar_end_u_m"])


def bezier(controls, s):
    p0, p1, p2, p3 = (Vector(point) for point in controls)
    r = 1.0 - s
    return r**3 * p0 + 3 * r*r*s * p1 + 3 * r*s*s * p2 + s**3 * p3


def chute_controls(index):
    start = downstream(index, F["lane_length_m"])
    end = lane_position(index + 1, 0.0)
    side = (-1) ** index
    x, y, z = start
    ex, ey, ez = end
    bulge = side * F["turn_bulge_m"]
    return (start, (x + bulge, y, z - 0.014), (ex + bulge, ey, ez + 0.014), end)


def tray_controls():
    index = len(F["bars"]) - 1
    x, y, z = downstream(index, F["lane_length_m"])
    floor = F["tray_floor_m"]
    return ((x, y, z), (x + 0.053, y, z - 0.010),
            (x + 0.038, y + 0.057, floor), (x - 0.034, y + 0.057, floor))


def mesh_object(name, vertices, faces, material, parent=None):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    L.link(obj)
    if material is not None:
        L.assign(obj, material)
    obj.parent = parent
    return obj


def finish_edges(obj, radius):
    bevel = obj.modifiers.new("Rounded edges", "BEVEL")
    bevel.width = radius
    bevel.segments = 3
    bevel.use_clamp_overlap = True
    obj.modifiers.new("Weighted normals", "WEIGHTED_NORMAL")


def block(name, center, size, material, parent=None, rounding=0.002):
    x, y, z = (value / 2 for value in size)
    vertices = [(-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z),
                (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)]
    faces = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4),
             (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    obj = mesh_object(name, vertices, faces, material, parent)
    obj.location = center
    if rounding:
        finish_edges(obj, rounding)
    return obj


def sweep(name, points, section, material, parent, rounding):
    vertices = []
    faces = []
    size = len(section)
    for index, point in enumerate(points):
        tangent = points[min(index + 1, len(points) - 1)] - points[max(index - 1, 0)]
        left = Vector((-tangent.y, tangent.x, 0)).normalized()
        for lateral, height in section:
            vertices.append(tuple(point + lateral * left + Vector((0, 0, height))))
    faces.append(tuple(reversed(range(size))))
    for index in range(len(points) - 1):
        first = index * size
        second = first + size
        for side in range(size):
            after = (side + 1) % size
            faces.append((first + side, first + after, second + after, second + side))
    end = (len(points) - 1) * size
    faces.append(tuple(end + side for side in range(size)))
    obj = mesh_object(name, vertices, faces, material, parent)
    finish_edges(obj, rounding)
    return obj


def channel(name, points, wood, parent):
    width = F["lane_half_width_m"]
    thickness = F["lane_thickness_m"]
    rail = F["rail_width_m"]
    height = F["rail_height_m"]
    section = [
        (-width, -thickness), (width, -thickness), (width, height),
        (width - rail, height), (width - rail, 0), (-width + rail, 0),
        (-width + rail, height), (-width, height),
    ]
    return sweep(name, points, section, wood, parent, 0.00125)


def strip(name, points, half_width, thickness, wood, parent):
    return sweep(name, points, [
        (-half_width, -thickness), (half_width, -thickness),
        (half_width, 0), (-half_width, 0),
    ], wood, parent, 0.0012)


def note_mesh(name, body, location, ink, parent):
    font = bpy.data.curves.new(name, "FONT")
    font.body = body
    font.align_x = "CENTER"
    font.align_y = "CENTER"
    font.size = 0.013
    font.extrude = 0.00008
    source = bpy.data.objects.new(name, font)
    L.link(source)
    bpy.context.view_layer.update()
    data = bpy.data.meshes.new_from_object(
        source.evaluated_get(bpy.context.evaluated_depsgraph_get())
    )
    bpy.data.objects.remove(source, do_unlink=True)
    obj = bpy.data.objects.new(name, data)
    L.link(obj)
    obj.parent = parent
    obj.location = location
    obj.rotation_euler.x = math.pi / 2
    L.assign(obj, ink)
    return obj


def marble_position(time):
    radius = F["marble_radius_m"]

    def center(point):
        return Vector(point) + Vector((0, 0, radius))

    strikes = [event for event in EVENTS if event["type"] == "impact"]
    for index, event in enumerate(strikes):
        strike = event["t"]
        takeoff = strike - F["flight_s"]
        exit_lane = strike + F["lane_exit_delay_s"]
        finish_turn = strike + F["transfer_end_delay_s"]
        start, _, entry_speed, acceleration = approach(index)
        speed = launch_speed(index)
        if time < takeoff:
            elapsed = max(0.0, time - start)
            u = entry_speed * elapsed + 0.5 * acceleration * elapsed**2
            return center(lane_position(index, u))
        if time <= strike:
            elapsed = time - takeoff
            u = F["launch_u_m"] + speed * elapsed
            x, y, z = lane_position(index, u)
            return center((x, y, z - 0.5 * F["gravity_m_s2"] * elapsed**2))
        if time < exit_lane:
            duration = exit_lane - strike
            s = (time - strike) / duration
            impact_u = strike_u(index)
            distance = F["lane_length_m"] - impact_u
            if index < len(strikes) - 1:
                controls = chute_controls(index)
                turn_duration = finish_turn - exit_lane
            else:
                controls = tray_controls()
                turn_duration = F["tray_arrival_s"] - exit_lane
            exit_speed = 3 * abs(controls[1][0] - controls[0][0]) / turn_duration
            u = (impact_u + distance * s*s * (3 - 2*s)
                 + duration * s * (1 - s) * (speed * (1 - s) - exit_speed * s))
            x, y, _ = lane_position(index, u)
            z = bar_top(index) - F["lane_grade"] * max(0.0, u - F["bar_end_u_m"])
            return center((x, y, z))
        if index < len(strikes) - 1 and time < finish_turn:
            controls = chute_controls(index)
            duration = finish_turn - exit_lane
            s = (time - exit_lane) / duration
            end_tangent_x = 3 * abs(controls[3][0] - controls[2][0])
            _, _, next_entry_speed, _ = approach(index + 1)
            end_rate = next_entry_speed * duration / end_tangent_x
            progress = s + (1 - end_rate) * s*s * (1 - s)
            return center(bezier(controls, progress))

    arrival = next(event["t"] for event in EVENTS if event["id"] == "arrival")
    controls = tray_controls()
    if time < arrival:
        s = (time - exit_lane) / (arrival - exit_lane)
        return center(bezier(controls, s))
    s = min(1.0, (time - arrival) / (F["rest_s"] - arrival))
    x, y, z = controls[-1]
    x += (F["tray_stop_x_m"] - x) * (2*s - s*s)
    return center((x, y, z))


def animate_marble(marble):
    fps = TIMELINE["fps"]
    marble.rotation_mode = "QUATERNION"
    spin = Quaternion()
    previous = marble_position(F["release_s"])
    for step in range(round(TIMELINE["duration"] * fps) + 1):
        position = marble_position(step / fps)
        delta = position - previous
        axis = Vector((-delta.y, delta.x, 0.0))
        if axis.length > 1e-9:
            spin = Quaternion(axis.normalized(), delta.length / F["marble_radius_m"]) @ spin
        marble.location = position
        marble.rotation_quaternion = spin
        marble.keyframe_insert(data_path="location", frame=1 + step, group="Marble path")
        marble.keyframe_insert(data_path="rotation_quaternion", frame=1 + step, group="Marble roll")
        previous = position


def build_scene():
    scene = bpy.context.scene
    scene.render.fps = TIMELINE["fps"]
    scene.frame_start = 1
    scene.frame_end = 1 + round(TIMELINE["fps"] * TIMELINE["duration"])

    maple = L.wood("Maple, long grain", light="#d8aa73", mid="#ba8550",
                  dark="#996136", roughness=0.50, coat=0.07)
    upright = L.wood("Maple, upright grain", grain="Z", light="#dfb581",
                    mid="#c28c57", dark="#9f683d", roughness=0.49)
    silver = L.metal("Brushed steel strike bars", F["bar_finish"], roughness=0.41, smudge=0.11)
    dark = L.plaster("Dark elastomer mounts", "#38353a", roughness=0.82)
    ink = L.plaster("Dark note markings", F["ink"], roughness=0.68)

    # Match the Blender object name to the model3d export ID.
    toy = block("toy", (0, 0, 0), (0.714, 0.294, 0.024), maple, rounding=0.006)
    post_x = F["frame_post_x_m"]
    frame = block("Left maple upright", (-post_x, 0.099, 0.390),
                  (0.033, 0.041, 0.758), upright, toy, 0.003)
    block("Right maple upright", (post_x, 0.099, 0.390),
          (0.033, 0.041, 0.758), upright, toy, 0.003)
    block("Upper rear crosspiece", (0, 0.099, 0.756),
          (0.681, 0.039, 0.027), maple, toy, 0.003)
    block("Lower rear crosspiece", (0, 0.099, 0.097),
          (0.681, 0.039, 0.032), maple, toy, 0.003)

    out = {"toy": toy, "frame": frame, "lanes": [], "chutes": []}
    for index, (number, note, frequency, _) in enumerate(F["bars"]):
        launch = F["launch_u_m"]
        lane = channel(f"Maple lane {number}",
                       [Vector(lane_position(index, u)) for u in (0, launch)],
                       maple, toy)
        out["lanes"].append(lane)
        strip(f"Wood after bar {number}",
              [Vector(downstream(index, u)) for u in (F["bar_end_u_m"], F["lane_length_m"])],
              F["lane_half_width_m"], F["lane_thickness_m"], maple, toy)

        x, y, _ = lane_position(index, (F["bar_start_u_m"] + F["bar_end_u_m"]) / 2)
        top = bar_top(index)
        bar_length = F["bar_end_u_m"] - F["bar_start_u_m"]
        span = tuned_bar_span(frequency)
        thickness = F["bar_thickness_m"]
        out[bar_id(number)] = block(
            f"Strike bar {number} {note}", (x, y, top - thickness / 2),
            (bar_length, span, thickness), silver, toy, 0.00025)
        block(f"Maple saddle {number}", (x, y, top - 0.027),
              (0.073, 0.124, 0.012), maple, toy)
        pad_thickness = 0.004
        support_top = top - thickness - pad_thickness
        support_bottom = top - 0.022
        for sign in (-1, 1):
            pad_y = y + sign * 0.224 * span
            block(f"Wood support {number} {sign}",
                  (x, pad_y, (support_top + support_bottom) / 2),
                  (0.030, 0.014, support_top - support_bottom), maple, toy, 0.0015)
            block(f"Rubber pad {number} {sign}",
                  (x, pad_y, support_top + pad_thickness / 2),
                  (0.026, 0.008, pad_thickness), dark, toy, 0.0008)

        plaque_y = y - 0.062
        plaque_z = top - 0.026
        block(f"Maple note plate {number}", (x, plaque_y, plaque_z),
              (0.062, 0.009, 0.024), maple, toy, 0.002)
        out[f"label_{number}"] = note_mesh(f"Maple marking {note}", note,
                                         (x, plaque_y - 0.00465, plaque_z), ink, toy)

        rail_z = top - 0.048
        block(f"Rear lane bearer {number}", (0, 0.099, rail_z),
              (0.65, 0.025, 0.017), maple, toy)
        for u, shelf in ((0.061, False), ((F["bar_start_u_m"] + F["bar_end_u_m"]) / 2, True)):
            support_x, support_y, surface = lane_position(index, u)
            bearing_top = top - 0.033 if shelf else surface - F["lane_thickness_m"]
            bearing_bottom = rail_z - 0.0085
            standoff_end = support_y - 0.016
            block(f"Lane bracket {number} {u:.3f}",
                  (support_x, (standoff_end + 0.105) / 2,
                   (bearing_top + bearing_bottom) / 2),
                  (0.023, 0.105 - standoff_end, bearing_top - bearing_bottom),
                  upright, toy, 0.0016)

        if index < F["transfer_chute_count"]:
            points = [bezier(chute_controls(index), step / 32) for step in range(33)]
            out["chutes"].append(channel(f"Curved transfer chute {number}", points, maple, toy))

    outlet = [bezier(tray_controls(), step / 32) for step in range(33)]
    strip("Curved outlet into tray", outlet, 0.021, 0.009, maple, toy)
    floor = F["tray_floor_m"]
    out["tray"] = block("Catch tray floor", (0.038, -0.023, floor - 0.017),
                        (0.557, 0.179, 0.034), maple, toy, 0.004)
    for y in (-0.1145, 0.0685):
        block("Catch tray long rim", (0.038, y, floor + 0.009),
              (0.557, 0.013, 0.029), maple, toy, 0.004)
    for x, height in ((-0.236, 0.029), (0.310, 0.021)):
        block("Catch tray end rim", (x, -0.023, floor + height/2 - 0.004),
              (0.013, 0.177, height), maple, toy, 0.003)

    glass = L.glossy("Cobalt blue glass", F["blue"], roughness=0.105, coat=0.35)
    nodes = glass.node_tree.nodes
    bsdf = next(node for node in nodes if node.type == "BSDF_PRINCIPLED")
    bsdf.inputs["IOR"].default_value = 1.49
    bsdf.inputs["Transmission Weight"].default_value = 0.24
    glass.diffuse_color = L.lin(F["blue"])
    coord = nodes.new("ShaderNodeTexCoord")
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.7
    noise.inputs["Detail"].default_value = 2.4
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.29
    ramp.color_ramp.elements[0].color = L.lin("#0a2859")
    ramp.color_ramp.elements[1].position = 0.71
    ramp.color_ramp.elements[1].color = L.lin("#398fc9")
    glass.node_tree.links.new(coord.outputs["Generated"], noise.inputs["Vector"])
    glass.node_tree.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    glass.node_tree.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bpy.ops.mesh.primitive_uv_sphere_add(segments=40, ring_count=24,
                                        radius=F["marble_radius_m"])
    marble = bpy.context.object
    marble.name = "Blue glass marble"
    marble.parent = toy
    L.assign(marble, glass)
    for polygon in marble.data.polygons:
        polygon.use_smooth = True
    animate_marble(marble)
    out["marble"] = marble

    backdrop = L.plaster("Warm cream seamless backdrop", F["cream"], roughness=0.94)
    ground_z = -0.012
    bend_start = 0.75
    bend_radius = 1.8
    profile = [(-20.0, ground_z)]
    for step in range(33):
        angle = step * math.pi / 64
        profile.append((bend_start + bend_radius * math.sin(angle),
                        ground_z + bend_radius * (1 - math.cos(angle))))
    profile.append((bend_start + bend_radius, 8.0))
    vertices = [(x, y, z) for y, z in profile for x in (-20.0, 20.0)]
    faces = [(i, i + 1, i + 3, i + 2) for i in range(0, len(vertices) - 2, 2)]
    seamless = mesh_object("Seamless cream surface", vertices, faces, backdrop)
    for polygon in seamless.data.polygons:
        polygon.use_smooth = True

    L.studio(subject=(0, 0, 0.38), key_power=215, world_strength=0.19)
    front = L.camera(CAM_MAIN, (0.94, -2.29, 0.93), (0, 0, 0.380),
                     lens=62, fstop=8, focus=(0, 0, 0.415))
    middle = bar_top(len(F["bars"]) // 2)
    left = L.camera(CAM_LEFT, (-1.30, -1.61, middle), (0, 0, middle),
                    lens=49, fstop=9, focus=(0, 0, middle))
    video = L.camera(CAM_VIDEO, (0.94, -2.29, 0.93), (0, 0, 0.380),
                     lens=54, fstop=8, focus=(0, 0, 0.415))
    scene.camera = front
    scene.frame_set(1)
    out[CAM_MAIN] = front
    out[CAM_LEFT] = left
    out[CAM_VIDEO] = video
    return out


def synth_audio(events, t0, t1, sr=48000):
    count = max(0, int(round((t1 - t0) * sr)))
    mix = np.zeros(count, dtype=np.float64)
    for event in events:
        if event["type"] != "impact":
            continue
        onset = int(round((event["t"] - t0) * sr))
        start = max(0, onset)
        tail_s = 0.48
        end = min(count, onset + round(tail_s * sr))
        if end <= start:
            continue
        time = np.arange(start - onset, end - onset) / sr
        frequency = event["frequency"]
        ring = np.sin(math.tau * frequency * time) * np.exp(-time / 0.105)
        ring += 0.05 * np.sin(math.tau * frequency * 3.99 * time) * np.exp(-time / 0.018)
        contact = np.sin(math.tau * 2800 * time) * np.exp(-time / 0.0015)
        attack = 1.0 - np.exp(-time / 0.00018)
        fade = np.clip((tail_s - time) / 0.045, 0.0, 1.0)
        mix[start:end] += attack * (0.42 * ring + 0.16 * contact) * fade
    return np.clip(mix, -1.0, 1.0).astype(np.float32)


def document_source():
    labels = F["labels"]

    def paper(point):
        x, _, z = point
        return f"({11.9*x:.3f},{11.9*(z - 0.025):.3f})"

    path = []
    for index, (number, _, _, _) in enumerate(F["bars"]):
        start = lane_position(index, 0)
        end_wood = lane_position(index, F["launch_u_m"])
        x0, y, _ = lane_position(index, F["bar_start_u_m"])
        x1, _, _ = lane_position(index, F["bar_end_u_m"])
        top = bar_top(index)
        after = downstream(index, F["lane_length_m"])
        path.append(rf"\draw[wood] {paper(start)} -- {paper(end_wood)};")
        path.append(rf"\draw[wood] {paper(downstream(index, F['bar_end_u_m']))} -- {paper(after)};")
        path.append(rf"\draw[metal] {paper((x0,y,top))} -- {paper((x1,y,top))};")
        sx, sy, _ = lane_position(index, strike_u(index))
        path.append(rf"\draw[support] {paper((sx,sy,top-0.034))} -- {paper((sx,sy,top-0.007))};")
        path.append(
            rf"\draw[route,-{{Stealth[length=2.5mm]}}] "
            rf"{paper(lane_position(index, 0.054)[:2] + (lane_position(index, 0.054)[2]+0.022,))}"
            rf" -- {paper((sx, sy, top + 0.022))};"
        )
        side = (-1)**index
        anchor = "west" if side > 0 else "east"
        tx = side * 4.17
        ty = 11.9 * (top - 0.025) + 0.36
        path.append(
            rf"\draw[leader] {paper((sx,sy,top))} -- ({tx:.2f},{ty:.3f})"
            rf" node[anchor={anchor},label text] {{{labels['bar']} {number}}};"
        )
        control = chute_controls(index) if index < F["transfer_chute_count"] else tray_controls()
        path.append(
            rf"\draw[wood] {paper(control[0])} .. controls {paper(control[1])}"
            rf" and {paper(control[2])} .. {paper(control[3])};"
        )
        raised = [(x, y, z + 0.021) for x, y, z in control]
        path.append(
            rf"\draw[route,-{{Stealth[length=2mm]}}] {paper(raised[0])}"
            rf" .. controls {paper(raised[1])} and {paper(raised[2])} .. {paper(raised[3])};"
        )

    mx, my, mz = lane_position(0, 0)
    rows = "\n".join(
        f"{n} & {note} & {frequency:.2f} & {time:.1f} \\\\"
        for n, note, frequency, time in F["bars"]
    )
    headings = " & ".join(r"\textbf{" + label + "}" for label in F["table_headings"])
    return r"""
\documentclass[11pt,a4paper]{article}
\usepackage[margin=19mm]{geometry}
\usepackage[T1]{fontenc}
\usepackage{lmodern,booktabs,xcolor,tikz}
\usetikzlibrary{arrows.meta}
\renewcommand{\familydefault}{\sfdefault}
\definecolor{ink}{HTML}{INKHEX}
\definecolor{blue}{HTML}{BLUEHEX}
\definecolor{paper}{HTML}{CREAMHEX}
\definecolor{maple}{HTML}{BC8A56}
\definecolor{silver}{HTML}{8493A2}
\pagecolor{paper}\color{ink}\pagestyle{empty}
\setlength{\parindent}{0pt}
\begin{document}
{\huge\bfseries TITLE\par}
\vspace{6mm}
\begin{center}
\begin{tikzpicture}[
  wood/.style={draw=maple,line width=4pt,line cap=round},
  metal/.style={draw=silver,line width=5pt,line cap=round},
  support/.style={draw=ink!70,line width=2.2pt},
  route/.style={draw=blue,line width=0.85pt},
  leader/.style={draw=ink!70,line width=0.45pt},
  label text/.style={font=\small,inner sep=3pt}]
\draw[draw=maple!80,line width=5pt] (POSTLEFT,0) -- (POSTLEFT,8.73)
  -- (POSTRIGHT,8.73) -- (POSTRIGHT,0);
\draw[wood] (-4.18,0) -- (4.18,0);
\draw[wood] (-2.77,0.49) -- (-2.77,0.24) -- (3.66,0.24) -- (3.66,0.47);
PATH
\fill[blue] MARBLE circle[radius=0.125];
\draw[leader] MARBLE -- (-4.17,8.71) node[anchor=east,label text] {LABELMARBLE};
\draw[leader] (-0.15,7.95) -- (-0.15,9.14) node[above,label text] {LABELLANES};
\draw[leader] (POSTRIGHT,8.73) -- (4.17,9.03) node[anchor=west,label text] {LABELFRAME};
\draw[leader] TRANSFER -- (4.17,6.30)
  node[anchor=west,label text,align=left] {LABELCHUTES};
\draw[leader] (-2.77,0.33) -- (-4.17,0.63) node[anchor=east,label text] {LABELTRAY};
\end{tikzpicture}
\end{center}
\vspace{10mm}
\renewcommand{\arraystretch}{1.52}
\begin{tabular*}{\linewidth}{@{\extracolsep{\fill}}l l r r@{}}
\toprule
HEADINGS\\
\midrule
ROWS
\bottomrule
\end{tabular*}
\vspace{7mm}

{\small TUNING STRIKENOTE\par}
\end{document}
""".replace("INKHEX", F["ink"][1:].upper()
    ).replace("BLUEHEX", F["blue"][1:].upper()
    ).replace("CREAMHEX", F["cream"][1:].upper()
    ).replace("TITLE", F["title"]
    ).replace("POSTLEFT", f'{-11.9*F["frame_post_x_m"]:.3f}'
    ).replace("POSTRIGHT", f'{11.9*F["frame_post_x_m"]:.3f}'
    ).replace("PATH", "\n".join(path)
    ).replace("LABELMARBLE", labels["marble"]
    ).replace("MARBLE", paper((mx, my, mz + F["marble_radius_m"]))
    ).replace("LABELLANES", labels["lanes"]
    ).replace("LABELFRAME", labels["frame"]
    ).replace("LABELCHUTES", labels["chutes"].replace(" ", r"\\")
    ).replace("TRANSFER", paper(bezier(chute_controls(0), 0.56))
    ).replace("LABELTRAY", labels["tray"]
    ).replace("HEADINGS", headings
    ).replace("ROWS", rows
    ).replace("TUNING", f'Frequencies use equal temperament with {F["reference_note"]} = {F["reference_hz"]} Hz.'
    ).replace("STRIKENOTE", F["strike_time_note"])


ITEMS = [
    {
        "type": "text",
        "text": (
            f'Gravity rolls the marble down {F["lane_count"]} sloped {F["wood"]} '
            "lanes, and curved chutes turn it onto each successive lane "
            "(the stills show the whole toy and a left view at bar height, "
            "and the 3D model shows how the lanes, bars and tray fit together). "
            f'In the {F["duration_s"]:g}-second video, the marble strikes the '
            f'{F["bar_material"]} bars in order, playing '
            + ", ".join(note for _, note, _, _ in F["bars"][:-1])
            + f', and {F["bars"][-1][1]} at '
            + ", ".join(f"{time:.1f}" for _, _, _, time in F["bars"][:-1])
            + f', and {F["bars"][-1][3]:.1f} seconds after release, respectively, '
            "before settling in the catch tray "
            "(the one-page document labels the marble's route and lists each "
            "bar's note, frequency and strike time)."
        ),
    },
    {"type": "image", "camera": CAM_MAIN, "t": F["release_s"], "res": 1024,
     "samples": 96, "aspect": "4:3"},
    {"type": "image", "camera": CAM_LEFT, "t": F["approach_still_s"], "res": 1024,
     "samples": 96, "aspect": "4:3"},
    {"type": "video", "camera": CAM_VIDEO, "t0": F["release_s"], "t1": F["duration_s"],
     "fps": F["video_fps"], "audio": True},
    {"type": "model3d", "objects": ["toy"], "t": F["release_s"]},
    {"type": "document", "format": "pdf", "latex": document_source()},
]
