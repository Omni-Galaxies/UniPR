"""UPR v2: Corrected 6-ball Newton's cradle simulation and synchronized metallic click audio.

Carries over the 6-ball silver-and-dark-wood Newton's cradle on a wooden table from the input
video, correcting the motion so that releasing one ball from the left transfers momentum
through the four stationary middle balls to launch only the single rightmost ball, alternating
one outer ball at a time with crisp metallic clicks synchronized to every collision.
"""
import bpy
import bmesh
import math
import numpy as np
from mathutils import Vector, Matrix
import upr_lib as L

SEED = 42
TIMELINE = {"fps": 72, "duration": 4.0}

FACTS = {
    "ball_count": 6,
    "balls_released_from_left": 1,
    "stationary_middle_balls": 4,
    "first_impact_time_s": 1.33,
    "peak_simultaneous_swing_time_s": 2.08,
    "both_outer_balls_swing_outward_simultaneously": True,
    "corrected_duration_s": 4.0,
    "release_angle_deg": 35.0,
    "quarter_period_s": 0.4,
    "half_period_s": 0.8,
    "damping_per_impact": 0.96,
    "corrected_impact_times_s": [0.4, 1.2, 2.0, 2.8, 3.6],
}

ENTITIES = {
    "cradle_frame": {
        "category": "frame",
        "color": "silver and dark brown",
        "material": "metal and wood",
        "appearance": "double-bar Newton's cradle stand",
    },
    "left_ball": {
        "category": "ball",
        "color": "silver",
        "material": "metal",
        "size": "small",
        "appearance": "reflective suspended sphere",
    },
    "middle_balls": {
        "category": "ball",
        "count": FACTS["stationary_middle_balls"],
        "color": "silver",
        "material": "metal",
        "size": "small",
        "appearance": "four reflective spheres hanging in a row",
    },
    "right_ball": {
        "category": "ball",
        "color": "silver",
        "material": "metal",
        "size": "small",
        "appearance": "reflective suspended sphere",
    },
    "table": {
        "category": "table",
        "color": "brown",
        "material": "wood",
    },
    "books": {
        "category": "book",
        "count": 2,
        "appearance": "blurred stack of two books",
    },
    "paper": {
        "category": "paper",
        "color": "white",
        "appearance": "blurred stack of paper",
    },
}

EVENTS = [
    {
        "id": f"click_{i + 1}",
        "t": t,
        "type": "impact",
        "obj": "left_ball" if i % 2 == 0 else "right_ball",
        "strength": round(FACTS["damping_per_impact"] ** i, 4),
    }
    for i, t in enumerate(FACTS["corrected_impact_times_s"])
]

RELATIONS = [
    ["cradle_frame", "on", "table"],
    ["books", "on", "table"],
    ["books", "right_of", "cradle_frame"],
    ["books", "behind", "cradle_frame"],
    ["paper", "on", "table"],
    ["paper", "left_of", "cradle_frame"],
    ["paper", "behind", "cradle_frame"],
    ["left_ball", "left_of", "middle_balls"],
    ["right_ball", "right_of", "middle_balls"],
    ["middle_balls", "in", "cradle_frame"],
    ["right_ball", "touching", "middle_balls", {"t0": 0.0, "t1": 0.36}],
    ["left_ball", "touching", "middle_balls", {"t0": 0.44, "t1": 1.16}],
    ["right_ball", "touching", "middle_balls", {"t0": 1.24, "t1": 1.96}],
    ["click_1", "before", "click_2"],
    ["click_2", "before", "click_3"],
    ["click_3", "before", "click_4"],
    ["click_4", "before", "click_5"],
]

# Geometry constants (metres, Z up, table top at z = 0)
BALL_R = 0.012
BALL_D = 2.0 * BALL_R
BASE_W = 0.215
BASE_D = 0.135
BASE_H = 0.022
BAR_Y = 0.048
BAR_X = 0.092
BAR_Z = 0.195
TUBE_R = 0.0038
CORNER_R = 0.016
BALL_Z = 0.056
PEND_L = BAR_Z - BALL_Z


def _simple_mat(name, color_hex, roughness=0.75):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = L.lin(color_hex)
    bsdf.inputs["Roughness"].default_value = roughness
    return m


def _tube_mesh_bm(bm, pts, radius, segs=16, mat_index=1):
    """Add a smooth tubular sweep along 3D polyline pts into bmesh bm."""
    rings = []
    n = len(pts)
    for i, p in enumerate(pts):
        p = Vector(p)
        if i == 0:
            t = (Vector(pts[1]) - p).normalized()
        elif i == n - 1:
            t = (p - Vector(pts[-2])).normalized()
        else:
            t = (Vector(pts[i + 1]) - Vector(pts[i - 1])).normalized()
        up = Vector((0, 1, 0)) if abs(t.y) < 0.9 else Vector((1, 0, 0))
        u = t.cross(up).normalized()
        v = t.cross(u).normalized()
        ring = []
        for s in range(segs):
            a = 2.0 * math.pi * s / segs
            pos = p + radius * (math.cos(a) * u + math.sin(a) * v)
            ring.append(bm.verts.new(pos))
        rings.append(ring)
    for i in range(n - 1):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(segs):
            s2 = (s + 1) % segs
            f = bm.faces.new((r0[s], r0[s2], r1[s2], r1[s]))
            f.smooth = True
            f.material_index = mat_index


def _build_cradle_frame(mat_wood, mat_chrome):
    """Build the dark wooden base and twin silver U-shaped rails as one mesh object."""
    bm = bmesh.new()

    # Stepped/beveled wooden base sitting cleanly on z = 0.0
    bmesh.ops.create_cube(
        bm,
        size=1.0,
        matrix=Matrix.Translation((0.0, 0.0, BASE_H * 0.5))
        @ Matrix.Diagonal((BASE_W, BASE_D, BASE_H, 1.0)),
    )
    top_edges = [e for e in bm.edges if all(v.co.z > BASE_H * 0.5 for v in e.verts)]
    bmesh.ops.bevel(bm, geom=top_edges, offset=0.0025, segments=3, affect="EDGES")
    for f in bm.faces:
        f.material_index = 0
        f.smooth = False

    # Two parallel U-shaped chrome bars (front at -BAR_Y, back at +BAR_Y)
    arc_steps = 10
    for sy in (-BAR_Y, BAR_Y):
        pts = [( -BAR_X, sy, BASE_H - 0.002), (-BAR_X, sy, BAR_Z - CORNER_R)]
        # Left rounded 90-deg corner
        for k in range(1, arc_steps + 1):
            ang = math.pi - (math.pi * 0.5) * (k / arc_steps)
            cx = -BAR_X + CORNER_R + CORNER_R * math.cos(ang)
            cz = BAR_Z - CORNER_R + CORNER_R * math.sin(ang)
            pts.append((cx, sy, cz))
        # Right rounded 90-deg corner
        for k in range(0, arc_steps + 1):
            ang = (math.pi * 0.5) * (1.0 - k / arc_steps)
            cx = BAR_X - CORNER_R + CORNER_R * math.cos(ang)
            cz = BAR_Z - CORNER_R + CORNER_R * math.sin(ang)
            pts.append((cx, sy, cz))
        pts.append((BAR_X, sy, BASE_H - 0.002))
        _tube_mesh_bm(bm, pts, TUBE_R, segs=18, mat_index=1)

    me = bpy.data.meshes.new("cradle_frame")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat_wood)
    me.materials.append(mat_chrome)
    obj = bpy.data.objects.new("cradle_frame", me)
    L.link(obj)
    return obj


def _build_ball_assembly(idx, x_pos, mat_steel, mat_string):
    """Create a pivot empty at the top bar with a steel sphere, eyelet, and V-strings."""
    piv = bpy.data.objects.new(f"pivot_{idx}", None)
    piv.location = (x_pos, 0.0, BAR_Z)
    L.link(piv)

    # Steel sphere
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=48, ring_count=32, radius=BALL_R, location=(0.0, 0.0, -PEND_L)
    )
    ball = bpy.context.active_object
    ball.name = f"ball_{idx}"
    for p in ball.data.polygons:
        p.use_smooth = True
    L.assign(ball, mat_steel)
    ball.parent = piv

    # Small eyelet ring at top of sphere
    bpy.ops.mesh.primitive_torus_add(
        major_radius=0.0018,
        minor_radius=0.00055,
        major_segments=16,
        minor_segments=8,
        location=(0.0, 0.0, -PEND_L + BALL_R + 0.0008),
        rotation=(0.0, math.radians(90), 0.0),
    )
    eye = bpy.context.active_object
    eye.name = f"eyelet_{idx}"
    for p in eye.data.polygons:
        p.use_smooth = True
    L.assign(eye, mat_steel)
    eye.parent = piv

    # V-shaped thin suspension strings to front and back top bars
    bm = bmesh.new()
    p_bot = Vector((0.0, 0.0, -PEND_L + BALL_R + 0.0014))
    for sy in (-BAR_Y, BAR_Y):
        p_top = Vector((0.0, sy, 0.0))
        _tube_mesh_bm(bm, [p_bot, p_top], 0.00042, segs=6, mat_index=0)
    sme = bpy.data.meshes.new(f"strings_{idx}")
    bm.to_mesh(sme)
    bm.free()
    sme.materials.append(mat_string)
    sobj = bpy.data.objects.new(f"strings_{idx}", sme)
    L.link(sobj)
    sobj.parent = piv

    return piv, ball


def _build_table():
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.15, -0.02))
    tbl = bpy.context.active_object
    tbl.name = "table"
    tbl.scale = (1.8, 1.2, 0.04)
    mat_tbl = L.wood(
        name="table_wood",
        grain="X",
        light="#784b2a",
        mid="#513018",
        dark="#2b170a",
        ring_scale=18.0,
        roughness=0.28,
        coat=0.25,
        space="world",
    )
    L.assign(tbl, mat_tbl)
    return tbl


def _build_books():
    """Stack of two hardcover books on the right-rear of the table."""
    specs = [
        ("book_bottom", (0.25, 0.20, 0.014), (0.16, 0.22, 0.028), -0.10, "#3b2419"),
        ("book_top", (0.255, 0.205, 0.040), (0.15, 0.20, 0.024), -0.06, "#5c3c28"),
    ]
    mat_pages = _simple_mat("book_pages", "#dfd7c4", roughness=0.88)
    books = []
    for name, loc, dim, yaw, cover_hex in specs:
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((dim[0], dim[1], dim[2], 1.0)))
        for f in bm.faces:
            # Front/left page edges get cream paper material
            f.material_index = 1 if (f.normal.x < -0.5 or f.normal.y < -0.5) else 0
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(_simple_mat(f"{name}_cover", cover_hex, roughness=0.72))
        me.materials.append(mat_pages)
        ob = bpy.data.objects.new(name, me)
        ob.location = loc
        ob.rotation_euler = (0.0, 0.0, yaw)
        L.link(ob)
        books.append(ob)
    return books


def _build_paper():
    """Neat stack of white paper on the left-rear of the table."""
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-0.24, 0.22, 0.006))
    pap = bpy.context.active_object
    pap.name = "paper"
    pap.scale = (0.21, 0.28, 0.012)
    pap.rotation_euler = (0.0, 0.0, 0.14)
    L.assign(pap, _simple_mat("paper_mat", "#ebe6da", roughness=0.85))
    return pap


def _angles_at_time(t):
    """Return (rot_y_left, rot_y_right) in radians for physically accurate 1-ball cradle motion.

    Positive Y-rotation swings a hanging ball toward -X (left);
    negative Y-rotation swings a hanging ball toward +X (right).
    """
    th0 = math.radians(FACTS["release_angle_deg"])
    q_t = FACTS["quarter_period_s"]
    h_t = FACTS["half_period_s"]
    damp = FACTS["damping_per_impact"]
    omega = math.pi / h_t

    if t < q_t:
        return th0 * math.cos(omega * t), 0.0

    # Which half-cycle after the first impact (k = 1, 2, 3, ...)
    k = int(math.floor((t - q_t) / h_t)) + 1
    dt = t - (q_t + (k - 1) * h_t)
    amp = th0 * (damp ** k)
    s = math.sin(omega * dt)
    if k % 2 == 1:
        # Odd half-cycle: right ball swings out to +X (rot_y < 0) and returns
        return 0.0, -amp * s
    else:
        # Even half-cycle: left ball swings out to -X (rot_y > 0) and returns
        return amp * s, 0.0


def build_scene():
    scene = bpy.context.scene
    fps = TIMELINE["fps"]
    duration = TIMELINE["duration"]

    # Daylit indoor room with soft window light from the left
    L.room(
        subject=(0.0, 0.0, 0.10),
        size=(3.6, 4.0, 2.6),
        desk_height=0.75,
        window="left",
        wall="#dfd6c8",
        floor_light="#8a5d38",
        floor_dark="#4e3019",
        sun_elevation=24.0,
        sun_power=4.0,
        window_power=160.0,
        sky_strength=0.55,
        back_offset=1.3,
        exposure=-0.9,
    )

    # Gentle warm rim/fill from the right-front so the chrome spheres show crisp reflections
    bpy.ops.object.light_add(type="AREA", location=(0.55, -0.45, 0.35))
    fill = bpy.context.active_object
    fill.data.size = 0.65
    fill.data.energy = 18.0
    fill.data.color = (1.0, 0.96, 0.90)
    L.look_at(fill, (0.0, 0.0, 0.09))

    table = _build_table()
    books = _build_books()
    paper = _build_paper()

    mat_base = L.wood(
        name="base_wood",
        grain="X",
        light="#3f2110",
        mid="#271308",
        dark="#140904",
        ring_scale=28.0,
        roughness=0.22,
        coat=0.45,
    )
    mat_chrome = L.metal(name="chrome_frame", color="#dcdde0", roughness=0.06, smudge=0.02)
    mat_steel = L.metal(name="steel_ball", color="#e4e5e8", roughness=0.035, smudge=0.015)
    mat_string = L.metal(name="string_wire", color="#c8c8cc", roughness=0.35, smudge=0.0)

    cradle_frame = _build_cradle_frame(mat_base, mat_chrome)

    n_balls = FACTS["ball_count"]
    pivots = []
    balls = []
    for i in range(n_balls):
        x_pos = (i - (n_balls - 1) * 0.5) * BALL_D
        piv, ball = _build_ball_assembly(i, x_pos, mat_steel, mat_string)
        pivots.append(piv)
        balls.append(ball)

    # Animate left_ball (pivot 0) and right_ball (pivot 5) at every frame of the timeline
    n_frames = int(round(duration * fps))
    for f in range(1, n_frames + 2):
        t = min((f - 1) / fps, duration)
        ry_l, ry_r = _angles_at_time(t)
        pivots[0].rotation_euler = (0.0, ry_l, 0.0)
        pivots[0].keyframe_insert("rotation_euler", frame=f)
        pivots[-1].rotation_euler = (0.0, ry_r, 0.0)
        pivots[-1].keyframe_insert("rotation_euler", frame=f)

    # Camera framed on the full cradle and full outer-ball swing arcs
    cam = L.camera(
        "cam_main",
        location=(0.0, -0.68, 0.125),
        target=(0.0, 0.0, 0.10),
        lens=55,
        fstop=2.8,
        focus=(0.0, 0.0, 0.08),
    )

    return {
        "cradle_frame": cradle_frame,
        "left_ball": balls[0],
        "middle_balls": balls[1:-1],
        "right_ball": balls[-1],
        "table": table,
        "books": books,
        "paper": paper,
        "camera": cam,
    }


def synth_audio(events, t0, t1, sr=48000):
    """Synthesize crisp steel-on-steel metallic clicks strictly at each collision event."""
    n = int(round((t1 - t0) * sr))
    y = np.zeros(n, dtype=np.float64)
    rng = np.random.default_rng(SEED)

    click_len = int(0.14 * sr)
    tt = np.arange(click_len) / sr
    attack = np.minimum(1.0, tt / 0.00025)

    # Steel sphere contact modes (Hz, amplitude, decay_s)
    modes = [
        (1180.0, 0.22, 0.011),
        (2680.0, 0.45, 0.016),
        (4210.0, 0.55, 0.013),
        (6340.0, 0.42, 0.009),
        (8920.0, 0.28, 0.006),
        (12450.0, 0.16, 0.004),
        (610.0, 0.08, 0.028),
    ]

    for ev in events:
        if ev.get("type") != "impact":
            continue
        i0 = int(round((ev["t"] - t0) * sr))
        if i0 < 0 or i0 >= n:
            continue
        g = float(ev.get("strength", 1.0)) ** 1.15
        ring = np.zeros(click_len, dtype=np.float64)
        for freq, amp, dec in modes:
            ph = rng.uniform(0.0, 2.0 * np.pi)
            ring += amp * np.sin(2.0 * np.pi * freq * tt + ph) * np.exp(-tt / dec)

        # Ultra-brief Hertzian contact transient
        noise = rng.standard_normal(click_len) * np.exp(-tt / 0.0009)
        transient = 0.65 * (noise - np.convolve(noise, np.ones(4) / 4.0, mode="same"))

        seg = (ring + transient) * attack * g
        e = min(n, i0 + click_len)
        y[i0:e] += seg[: e - i0]

    peak = float(np.max(np.abs(y))) or 1.0
    return (y / peak * 0.85).astype(np.float32)


APPEARANCE = {
    "style": "a crisp real close-up photograph, full-frame DSLR",
    "setting": "a 6-ball silver and dark wood Newton's cradle on a polished brown wooden desk, blurred books on the right and papers on the left in a quiet indoor room",
    "lighting": "soft warm natural window daylight from the left with clean specular reflections on the chrome spheres",
    "camera": "eye-level close-up, 55 mm lens, shallow depth of field focused on the hanging steel balls",
}

ITEMS = [
    {"type": "text", "draft": 0},
    {"type": "video", "camera": "cam_main", "t0": 0.0, "t1": 4.0, "fps": 24, "audio": True},
    {"type": "text", "draft": 1},
]
