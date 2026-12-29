"""UPR v2: a continuous walk through a brick and carved-stone arcade."""

import math
import random

import bpy
import numpy as np
import upr_lib as L


SEED = 37
FACTS = {
    "duration_seconds": 5,
    "shot_count": 1,
    "opening_frame": "Match the supplied photograph.",
    "camera_path": "Walk straight forward at a steady pace along the aisle between the rectangular brick piers on the left and the spiral-fluted stone columns on the right, toward the far brick wall.",
    "camera_orientation": "Keep the camera at eye level and facing forward, with subtle natural walking motion.",
    "perspective_change": "The nearest piers and columns slide past the frame edges, the pointed brick arches pass overhead, and the far wall with its small blue plaque grows closer.",
    "scene_continuity": "Preserve the empty hall, warm amber vault lighting, daylight entering from the left, and worn stone slab floor.",
    "video_fps": 24,
    "camera_start": (0.10, -0.38, 1.74),
    "camera_aim_rise_m": 0.40,
    "walk_speed_m_s": 1.13,
    "steps_per_second": 1.83,
    "bob_m": 0.023,
    "lens_mm": 25,
    "left_pier_x": -2.22,
    "column_x": 2.24,
    "side_column_x": 5.88,
    "first_column_y": 4.53,
    "bay_pitch_m": 2.63,
    "receding_column_count": 4,
    "side_column_count": 3,
    "left_pier_count": 4,
    "arch_count": 8,
    "spring_z": 4.20,
    "arch_center_ratio": 1.65,
    "transverse_rise_scale": 0.31,
    "longitudinal_rise_scale": 0.43,
    "shaft_radius": 0.389,
    "flute_count": 12,
    "back_wall_y": 16.91,
    "side_wall_x": 8.69,
    "plaque_center_xz": (0.43, 1.62),
    "plaque_size_m": (0.58, 0.31),
    "plaque_markings": "two rows of indistinct dark markings",
}
TIMELINE = {"fps": 72, "duration": FACTS["duration_seconds"]}
EVENTS = []

ENTITIES = {
    "foreground_column": {
        "category": "column", "color": "warm beige", "material": "stone",
        "size": "large",
        "appearance": "Spiral fluting and a flared capital carved with fan-shaped leaves.",
    },
    "receding_columns": {
        "category": "column", "count": FACTS["receding_column_count"],
        "color": "beige", "material": "stone",
        "appearance": "Spiral-fluted stone columns continuing the foreground column’s row.",
    },
    "side_columns": {
        "category": "column", "count": FACTS["side_column_count"],
        "color": "beige", "material": "stone",
        "appearance": "Partly obscured spiral-fluted columns in the right bays.",
    },
    "left_piers": {
        "category": "pier", "count": FACTS["left_pier_count"],
        "color": "pale tan with gray-beige bases", "material": "brick and stone",
        "appearance": "Broad rectangular brick piers with pale stone bases.",
    },
    "brick_arches": {
        "category": "arch", "count": FACTS["arch_count"],
        "color": "tan to dark brown", "material": "brick",
        "appearance": "Repeating pointed arches with darker brick undersides.",
    },
    "vaulted_ceiling": {
        "category": "ceiling", "color": "golden tan and brown", "material": "brick",
        "state": "warmly lit",
        "appearance": "Curved bays with geometric patterns formed by the brick courses.",
    },
    "back_wall": {
        "category": "wall", "color": "brown with a gray-beige base",
        "material": "brick and stone", "appearance": "Brick infill within the far pointed arch.",
    },
    "side_wall": {
        "category": "wall", "color": "amber-brown", "material": "brick and stone",
        "appearance": "Brick wall visible through gaps between the right-hand columns.",
    },
    "floor": {
        "category": "floor", "color": "gray-beige", "material": "stone",
        "state": "worn and cracked",
        "appearance": "Large rectangular slabs with uneven seams and daylight from the left.",
    },
    "blue_sign": {
        "category": "sign", "color": "blue with a pale border", "size": "small",
        "appearance": FACTS["plaque_markings"],
    },
}
RELATIONS = [
    ["foreground_column", "in_front_of", "receding_columns", {"t0": 0.0, "t1": 2.0}],
    ["foreground_column", "in_front_of", "side_columns", {"t0": 0.0, "t1": 2.0}],
    ["receding_columns", "right_of", "left_piers"],
    ["receding_columns", "in_front_of", "back_wall"],
    ["foreground_column", "on", "floor"],
    ["receding_columns", "on", "floor"],
    ["side_columns", "on", "floor"],
    ["left_piers", "on", "floor"],
    ["brick_arches", "spring_from", "left_piers"],
    ["brick_arches", "spring_from", "foreground_column"],
    ["brick_arches", "spring_from", "receding_columns"],
    ["brick_arches", "spring_from", "side_columns"],
    ["brick_arches", "frame", "vaulted_ceiling"],
    ["vaulted_ceiling", "spans_over", "floor"],
    ["side_columns", "stand_alongside", "side_wall"],
    ["blue_sign", "touching", "back_wall"],
]

APPEARANCE = {
    "style": "natural architectural photography with weathered masonry and deep perspective",
    "setting": "empty historic arcade, pale brick piers to the left and spiral-carved stone columns to the right",
    "lighting": "cool daylight entering between the left piers and warm amber light grazing the brick vaults",
    "camera": "square wide-angle view, eye-level forward walk with gentle vertical bob",
}


def mesh_object(name, verts, faces, materials, indices=None, uv=None, smooth=False):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = L.link(bpy.data.objects.new(name, mesh))
    for material in materials:
        mesh.materials.append(material)
    texture = mesh.uv_layers.new(name="Masonry") if uv is not None else None
    for poly in mesh.polygons:
        poly.use_smooth = smooth
        if indices is not None:
            poly.material_index = indices[poly.index]
        if texture is not None:
            for loop, coord in zip(poly.loop_indices, uv[poly.index]):
                texture.data[loop].uv = coord
    return obj


def shader(name, color, roughness):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = L.lin(color)
    mat.use_nodes = True
    tree = mat.node_tree
    bsdf = tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = L.lin(color)
    bsdf.inputs["Roughness"].default_value = roughness
    return mat, tree.nodes, tree.links, bsdf


def brick(name, tones, mortar, width=0.246, height=0.064):
    mat, nodes, links, bsdf = shader(name, tones[0], 0.87)
    coords = nodes.new("ShaderNodeTexCoord")
    courses = nodes.new("ShaderNodeTexBrick")
    courses.offset = 0.5
    courses.offset_frequency = 2
    for key, value in {
        "Scale": 1.0, "Brick Width": width, "Row Height": height,
        "Mortar Size": 0.0041, "Mortar Smooth": 0.005,
        "Color1": L.lin(tones[0]), "Color2": L.lin(tones[1]),
        "Mortar": L.lin(mortar),
    }.items():
        courses.inputs[key].default_value = value
    links.new(coords.outputs["UV"], courses.inputs["Vector"])
    grain = nodes.new("ShaderNodeTexNoise")
    grain.inputs["Scale"].default_value = 29
    grain.inputs["Detail"].default_value = 4
    links.new(coords.outputs["Object"], grain.inputs["Vector"])
    tint = nodes.new("ShaderNodeMixRGB")
    tint.blend_type = "MULTIPLY"
    tint.inputs[0].default_value = 0.27
    links.new(courses.outputs["Color"], tint.inputs[1])
    links.new(grain.outputs["Fac"], tint.inputs[2])
    links.new(tint.outputs[0], bsdf.inputs["Base Color"])
    joints = nodes.new("ShaderNodeBump")
    joints.invert = True
    joints.inputs["Strength"].default_value = 0.57
    joints.inputs["Distance"].default_value = 0.017
    links.new(courses.outputs["Fac"], joints.inputs["Height"])
    texture = nodes.new("ShaderNodeBump")
    texture.inputs["Strength"].default_value = 0.31
    texture.inputs["Distance"].default_value = 0.012
    links.new(grain.outputs["Fac"], texture.inputs["Height"])
    links.new(joints.outputs["Normal"], texture.inputs["Normal"])
    links.new(texture.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def stone(name, colors, roughness, fissures=False):
    mat, nodes, links, bsdf = shader(name, colors[1], roughness)
    coord = nodes.new("ShaderNodeTexCoord")
    mottling = nodes.new("ShaderNodeTexNoise")
    mottling.inputs["Scale"].default_value = 5.0 if fissures else 3.3
    mottling.inputs["Detail"].default_value = 5.0
    links.new(coord.outputs["Object"], mottling.inputs["Vector"])
    ramp = nodes.new("ShaderNodeValToRGB")
    for stop, position, color in zip(
        (ramp.color_ramp.elements[0], ramp.color_ramp.elements.new(0.51),
         ramp.color_ramp.elements[-1]), (0.22, 0.51, 0.78), colors,
    ):
        stop.position = position
        stop.color = L.lin(color)
    links.new(mottling.outputs["Fac"], ramp.inputs[0])
    base_color = ramp.outputs[0]
    grain = nodes.new("ShaderNodeTexNoise")
    grain.inputs["Scale"].default_value = 67.0
    grain.inputs["Detail"].default_value = 3.0
    links.new(coord.outputs["Object"], grain.inputs["Vector"])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.55 if fissures else 0.43
    bump.inputs["Distance"].default_value = 0.030 if fissures else 0.015
    links.new(grain.outputs["Fac"], bump.inputs["Height"])
    if fissures:
        warp = nodes.new("ShaderNodeVectorMath")
        warp.operation = "SCALE"
        warp.inputs["Scale"].default_value = 0.085
        links.new(grain.outputs["Color"], warp.inputs[0])
        shift = nodes.new("ShaderNodeVectorMath")
        shift.operation = "ADD"
        links.new(coord.outputs["Object"], shift.inputs[0])
        links.new(warp.outputs[0], shift.inputs[1])
        edges = nodes.new("ShaderNodeTexVoronoi")
        edges.feature = "DISTANCE_TO_EDGE"
        edges.voronoi_dimensions = "2D"
        edges.inputs["Scale"].default_value = 1.94
        links.new(shift.outputs[0], edges.inputs["Vector"])
        cracks = nodes.new("ShaderNodeMapRange")
        cracks.inputs["From Max"].default_value = 0.011
        cracks.inputs["To Min"].default_value = 0.76
        cracks.inputs["To Max"].default_value = 0.0
        links.new(edges.outputs["Distance"], cracks.inputs["Value"])
        weathering = nodes.new("ShaderNodeMapRange")
        weathering.inputs["From Min"].default_value = .39
        weathering.inputs["From Max"].default_value = .58
        links.new(mottling.outputs["Fac"], weathering.inputs["Value"])
        visible_cracks = nodes.new("ShaderNodeMath")
        visible_cracks.operation = "MULTIPLY"
        links.new(cracks.outputs[0], visible_cracks.inputs[0])
        links.new(weathering.outputs[0], visible_cracks.inputs[1])
        stain = nodes.new("ShaderNodeMixRGB")
        stain.inputs[2].default_value = L.lin("#756c61")
        links.new(visible_cracks.outputs[0], stain.inputs[0])
        links.new(base_color, stain.inputs[1])
        base_color = stain.outputs[0]
        split = nodes.new("ShaderNodeBump")
        split.invert = True
        split.inputs["Strength"].default_value = 0.31
        split.inputs["Distance"].default_value = 0.007
        links.new(visible_cracks.outputs[0], split.inputs["Height"])
        links.new(split.outputs[0], bump.inputs["Normal"])
    links.new(base_color, bsdf.inputs["Base Color"])
    links.new(bump.outputs[0], bsdf.inputs["Normal"])
    return mat


def box(name, bounds, mat, lower=None, dado=0.0, bevel=0.0):
    x0, x1, y0, y1, z0, z1 = bounds
    zs = [z0, dado, z1] if lower is not None else [z0, z1]
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    verts = [(x, y, z) for z in zs for x, y in corners]
    top = 4 * (len(zs) - 1)
    faces = [(3, 2, 1, 0), tuple(top + j for j in range(4))]
    uv = [corners[::-1], corners]
    indices = [int(lower is not None), 0]
    for k in range(len(zs) - 1):
        for j, (x, y) in enumerate(corners):
            n = (j + 1) % 4
            xx, yy = corners[n]
            u, v = (x, xx) if y == yy else (y, yy)
            faces.append((4*k+j, 4*k+n, 4*(k+1)+n, 4*(k+1)+j))
            uv.append(((u, zs[k]), (v, zs[k]), (v, zs[k+1]), (u, zs[k+1])))
            indices.append(int(lower is not None and k == 0))
    materials = [mat] if lower is None else [mat, lower]
    obj = mesh_object(name, verts, faces, materials, indices, uv)
    if bevel:
        mod = obj.modifiers.new("Worn arrises", "BEVEL")
        mod.width = bevel
        mod.segments = 2
    return obj


def ease(x):
    x = min(1.0, max(0.0, x))
    return x*x*(3.0-2.0*x)


def carved_column(name, x, y, mat, phase):
    spring = FACTS["spring_z"]
    r0 = FACTS["shaft_radius"]
    shaft_top = 2.06
    profile = []
    for i in range(119):
        z = shaft_top * i / 118
        t = z / shaft_top
        radius = r0 + 0.015*(1-t) + 0.006*math.sin(math.pi*t)
        # Taper the twist to zero where the flutes meet the floor and collar.
        end_length = .22
        bottom = min(z / end_length, 1.0)
        top = max(0.0, (z - shaft_top + end_length) / end_length)
        twist = (z - end_length * (bottom - bottom**3 + .5*bottom**4)
                 - end_length * (top**3 - .5*top**4))
        angle = phase + 2.72*twist
        profile.append((z, radius, angle, 0.0, 0.0))
    for z, r in [(2.065, .333), (2.077, .351), (2.094, .365), (2.114, .368),
                 (2.138, .357), (2.150, .339), (2.170, .334)]:
        profile.append((z, r, phase, 0.0, 0.0))
    for i in range(1, 49):
        t = i / 48
        profile.append((2.170 + 0.550*t, .334 + .073*t + .041*t*t,
                        phase, t, ease(t)*.86))
    for z, r, squareness in [(2.727,.453,.90),(2.745,.466,.96),
                             (2.768,.465,.97),(2.778,.450,.98),
                             (2.800,.450,.98),(2.875,.462,1),
                             (2.884,.477,1),(2.902,.477,1),
                             (2.912,.463,1),(2.95,.467,1)]:
        profile.append((z, r, phase, 0, squareness))
    segments = 144
    verts = []
    width_scale = r0 / .322
    for z, radius, angle, t, square in profile:
        nominal_radius = radius - (r0 - .322) if z <= shaft_top else radius
        for j in range(segments):
            a = math.tau*j/segments
            c, s = math.cos(a), math.sin(a)
            square_radius = 1/max(abs(c), abs(s))
            r = nominal_radius*(1 + square*(square_radius-1))
            if z <= shaft_top:
                wave = (0.5 + 0.5*math.cos(FACTS["flute_count"]*(a-angle))) ** 1.32
                r += .026*wave * (1-ease((z-2.025)/.036))
                r += .0011*math.sin(5*a + 9*z)*math.sin(12*z)
            elif t:
                u = (a/(math.pi/2) + .5) % 1 - .5
                for fan_index in range(-3, 4):
                    end = fan_index * .132
                    length = .94 - .095*abs(fan_index)
                    v = t/length
                    if 0 < v < 1:
                        axis = end*(.22+.78*v**.79)
                        width = .019 + .038*math.sin(math.pi*v)**.68
                        d = abs(u-axis)/width
                        if d < 1:
                            r += .056*(1-d*d)**1.10 * math.sin(math.pi*v)**.42
            elif 2.80 <= z <= 2.875:
                r += .019 * (0.5 + .5*math.cos(28*a))**2
            collar_z = 2.17
            collar_lift = .18
            if z <= collar_z:
                height = z * (spring / 2.95 + collar_lift / collar_z)
            else:
                height = z * spring / 2.95 + collar_lift * (2.95-z) / (2.95-collar_z)
            verts.append((width_scale*r*c, width_scale*r*s, height))
    faces = [tuple(reversed(range(segments)))]
    for k in range(len(profile)-1):
        base = k*segments
        for j in range(segments):
            n = (j+1) % segments
            faces.append((base+j, base+n, base+segments+n, base+segments+j))
    last = (len(profile)-1)*segments
    faces.append(tuple(last+j for j in range(segments)))
    obj = mesh_object(name, verts, faces, [mat], smooth=True)
    obj.data.polygons[0].use_smooth = False
    obj.data.polygons[-1].use_smooth = False
    obj.location = (x, y, 0)
    return obj


def pointed_profile(distance, half_span, rise_scale):
    center = FACTS["arch_center_ratio"]*half_span
    radius = half_span + center
    u = min(half_span, abs(distance)) + center
    return rise_scale*math.sqrt(max(0.0, radius*radius-u*u))


def arch(name, lo, hi, axis, fixed, scale, mat, depth=.49, band=.29):
    mid = (lo+hi)*.5
    half = (hi-lo)*.5
    center = FACTS["arch_center_ratio"]*half
    radius = half+center
    tip_angle = math.acos(center/radius)
    verts, faces, uv = [], [], []
    lengths = []
    last = None
    for i in range(81):
        v = (i-40)/40
        angle = (1-abs(v))*tip_angle
        sign = -1 if v < 0 else 1
        q = sign*(radius*math.cos(angle)-center)
        z = FACTS["spring_z"] + scale*radius*math.sin(angle)
        nx, nz = sign*math.cos(angle)*scale, math.sin(angle)
        norm = math.hypot(nx, nz)
        outer_q = q + band*nx/norm
        if i == 40:
            outer_q = 0
        outer_z = z + band*nz/norm
        lengths.append(0.0 if last is None else lengths[-1]+math.hypot(q-last[0], z-last[1]))
        last = (q, z)
        for p, r, offset in [(q,z,-depth/2), (q,z,depth/2),
                             (outer_q,outer_z,depth/2), (outer_q,outer_z,-depth/2)]:
            verts.append((mid+p, fixed+offset, r) if axis == "X"
                         else (fixed+offset, mid+p, r))
    for i in range(80):
        for k in range(4):
            n = (k+1) % 4
            faces.append((4*i+k, 4*(i+1)+k, 4*(i+1)+n, 4*i+n))
            w = depth if k % 2 == 0 else band
            offset = k*0.42
            uv.append(((offset,lengths[i]), (offset,lengths[i+1]),
                       (offset+w,lengths[i+1]), (offset+w,lengths[i])))
    faces += [(0,1,2,3), (323,322,321,320)]
    uv += [[(0,0), (depth,0), (depth,band), (0,band)]]*2
    if axis == "Y":
        faces = [f[::-1] for f in faces]
        uv = [u[::-1] for u in uv]
    return mesh_object(name, verts, faces, [mat], uv=uv)


def vaults(x_lines, y_lines, material, border):
    verts, faces, uv, indices = [], [], [], []
    n = 24
    for a, b in zip(x_lines, x_lines[1:]):
        wx = (b-a)*.5
        for c, d in zip(y_lines, y_lines[1:]):
            wy = (d-c)*.5
            start = len(verts)
            for j in range(n+1):
                v = -1+2*j/n
                for i in range(n+1):
                    u = -1+2*i/n
                    hx = pointed_profile(wx*u, wx, FACTS["transverse_rise_scale"])
                    hy = pointed_profile(wy*v, wy, FACTS["longitudinal_rise_scale"])
                    z = FACTS["spring_z"] + max(hx, hy) + .107
                    z += .095*(1-u*u)*(1-v*v)
                    verts.append((a+wx*(u+1), c+wy*(v+1), z))
            for j in range(n):
                for i in range(n):
                    k = start+j*(n+1)+i
                    face = (k, k+n+1, k+n+2, k+1)
                    u = (2*i+1)/n-1
                    v = (2*j+1)/n-1
                    field = (
                        pointed_profile(wx*u, wx, FACTS["transverse_rise_scale"])
                        >= pointed_profile(wy*v, wy, FACTS["longitudinal_rise_scale"])
                    )
                    diagonal = abs(abs(u)-abs(v))
                    decorative = diagonal < .40 and min(abs(u), abs(v)) > .25
                    indices.append(int(decorative))
                    panel_x = (a+b)*.5 + math.copysign(.68*wx, u)
                    panel_y = (c+d)*.5 + math.copysign(.68*wy, v)
                    coords = []
                    for p in face:
                        x, y, z = verts[p]
                        if decorative:
                            dx, dy = x-panel_x, y-panel_y
                            coords.append((.707*(dx-dy), .707*(abs(dx)+abs(dy))))
                        elif field:
                            coords.append((y, x+.39*z*(-1 if u < 0 else 1)))
                        else:
                            coords.append((x, y+.41*z*(-1 if v < 0 else 1)))
                    faces.append(face)
                    uv.append(coords)
    return mesh_object("Patterned brick groin vaults", verts, faces,
                       [material, border], indices, uv, smooth=True)


def flagstone_floor(mats, grout, rng):
    box("Packed joints beneath the paving", (-3.7, 9.1, -5.0, 17.4, -.21, -.011), grout)
    verts, faces, colors = [], [], []
    y_edges = [-4.8]
    while y_edges[-1] < 17.6:
        y_edges.append(y_edges[-1]+rng.uniform(.74,1.16))
    for y0, y1 in zip(y_edges, y_edges[1:]):
        x0 = -3.7 - rng.uniform(0,.85)
        while x0 < 9.0:
            x1 = x0 + rng.uniform(.93, 1.86)
            seam = rng.uniform(.002,.009)
            z = rng.uniform(-.010, -.001)
            left, right = x0+seam, x1-seam
            front, back = y0+seam, y1-seam
            mid_x = left + (right-left)*rng.uniform(.32,.68)
            mid_y = front + (back-front)*rng.uniform(.32,.68)
            points = [
                (left+rng.uniform(.008,.066),front),
                (mid_x,front+rng.uniform(0,.031)),
                (right-rng.uniform(.008,.066),front),
                (right,front+rng.uniform(.008,.066)),
                (right-rng.uniform(0,.028),mid_y),
                (right,back-rng.uniform(.008,.066)),
                (right-rng.uniform(.008,.066),back),
                (mid_x,back-rng.uniform(0,.028)),
                (left+rng.uniform(.008,.066),back),
                (left,back-rng.uniform(.008,.066)),
                (left+rng.uniform(0,.029),mid_y),
                (left,front+rng.uniform(.008,.066)),
            ]
            start = len(verts)
            count = len(points)
            verts.extend((x,y,z+rng.uniform(-.003,.003)) for x,y in points)
            verts.extend((x,y,-.061) for x,y in points)
            faces.append(tuple(start+i for i in range(count)))
            color = int(rng.choice(len(mats), p=(.48,.31,.21)))
            colors.append(color)
            for j in range(count):
                k = (j+1)%count
                faces.append((start+k,start+j,start+count+j,start+count+k))
                colors.append(color)
            x0 = x1
    obj = mesh_object("Worn limestone slab floor", verts, faces, mats, colors)
    bevel = obj.modifiers.new("Rounded edges of worn slabs", "BEVEL")
    bevel.width = .004
    bevel.segments = 2
    return obj


def area(name, location, target, energy, color, size, height=None):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy
    data.color = color
    if height is None:
        data.shape = "DISK"
        data.size = size
    else:
        data.shape = "RECTANGLE"
        data.size = size
        data.size_y = height
    obj = L.link(bpy.data.objects.new(name, data))
    obj.location = location
    L.look_at(obj, target)


def build_scene():
    random.seed(SEED)
    rng = np.random.default_rng(SEED)
    scene = bpy.context.scene
    f = FACTS
    left, right, side = f["left_pier_x"], f["column_x"], f["side_column_x"]
    end, outer = f["back_wall_y"], f["side_wall_x"]
    y_rows = [f["first_column_y"] + i*f["bay_pitch_m"]
              for i in range(1+f["receding_column_count"])]
    spring = f["spring_z"]

    pale = brick("Pale biscuit brick and sandy lime joints", ("#a68762","#c1a17a"), "#c3ab90")
    wall_brick = brick("Old tan wall brick", ("#644e37","#876c50"), "#83735e")
    amber_brick = brick("Amber brick", ("#8e5d32","#b48350"), "#a48a68")
    arch_brick = brick("Darker brick voussoirs", ("#534537","#786754"), "#93826b",
                       width=.30, height=.066)
    vault_brick = brick("Golden vault brick", ("#9d744b","#bf945f"), "#bd9f79",
                        width=.239, height=.060)
    pattern_brick = brick("Diagonal vault courses", ("#8d663f","#b38a59"), "#d0b48d",
                          width=.20, height=.056)
    column_mat = stone("Honey-beige carved limestone", ("#897057","#b69b7c","#d2b99b"), .84)
    dado_mat = stone("Weathered gray-beige foundation stone", ("#746a60","#a49889","#c4b6a4"), .84)
    paving = [
        stone("Ash-gray limestone", ("#79756e","#a6a29c","#bfbab2"), .83, True),
        stone("Ivory-gray limestone", ("#858079","#b2ada6","#c8c3b9"), .82, True),
        stone("Warm gray limestone", ("#756c63","#9c9389","#b6ada2"), .87, True),
    ]
    grout = L.plaster(name="Dust in paving joints", color="#999082")
    floor = flagstone_floor(paving, grout, rng)

    foreground = carved_column("Foreground spiral column", right, y_rows[0], column_mat, .20)
    receding = [
        carved_column(f"Aisle spiral column {i+1}", right, y, column_mat, .20+i*.26)
        for i, y in enumerate(y_rows[1:])
    ]
    side_columns = [
        carved_column(f"Side bay spiral column {i+1}", side, y, column_mat, .48+i*.18)
        for i, y in enumerate(y_rows[1:1+f["side_column_count"]])
    ]
    piers = [
        box(f"Left brick pier {i+1}", (left-.86,left+.38,y-.51,y+.50,0,spring+.27),
            pale, dado_mat, dado=.59, bevel=.008)
        for i, y in enumerate(y_rows[:f["left_pier_count"]])
    ]
    for i, y in enumerate(y_rows[:f["left_pier_count"]]):
        box(f"Left pier stone edge {i+1}",
            (left+.365,left+.394,y-.522,y-.475,.018,.575), column_mat, bevel=.011)
    box("End pier beside the left aisle",
        (left-.89,left+.39,y_rows[-1]-.53,y_rows[-1]+.54,0,spring+.28),
        pale, dado_mat, dado=.59, bevel=.008)
    for y in [y_rows[0], y_rows[-1]]:
        box("Far bay masonry spring",
            (side-.43,side+.43,y-.45,y+.45,0,spring+.29), amber_brick, dado_mat, dado=.53)

    back_wall = box("Far brick wall", (left-1.0,outer+.35,end,end+.34,0,spring+1.8),
                    wall_brick, dado_mat, dado=.55)
    side_wall = box("Amber side wall", (outer,outer+.37,1.5,end+.25,0,spring+1.8),
                    amber_brick, dado_mat, dado=.47)
    entrance_y = y_rows[0] - 3*f["bay_pitch_m"]
    box("Brickwork above the entrance daylight opening",
        (left-.86,left+.19,entrance_y,y_rows[0]+.14,spring-.02,spring+1.48), pale)
    for i, (a, b) in enumerate(zip(y_rows, y_rows[1:])):
        box(f"Brick lintel above daylight opening {i+1}",
            (left-.86,left+.19,a-.14,b+.14,spring-.02,spring+1.48), pale)

    transverse_rise = f["transverse_rise_scale"]
    longitudinal_rise = f["longitudinal_rise_scale"]
    arches = [
        arch(f"Pointed transverse arch {i+1}", left+.18, right, "X", y,
             transverse_rise, arch_brick, depth=.52)
        for i, y in enumerate(y_rows)
    ]
    arches.extend(
        arch(f"Pointed side bay arch {i+1}", right, side, "X", y,
             transverse_rise, arch_brick, depth=.49)
        for i,y in enumerate(y_rows[1:1+f["side_column_count"]])
    )
    assert len(arches) == f["arch_count"]
    for a, b in zip(y_rows, y_rows[1:]):
        arch("Longitudinal rib above spiral column row", a, b, "Y", right,
             longitudinal_rise, arch_brick, depth=.42, band=.24)
        arch("Longitudinal rib in the side bay", a, b, "Y", side,
             longitudinal_rise, arch_brick, depth=.36, band=.23)
    arch("Pointed recess against the far brick wall", left+.18, right, "X", end-.1,
         transverse_rise, arch_brick, depth=.22, band=.24)
    ceiling = vaults([left+.18, right, side, outer],
                     [entrance_y, y_rows[0]-f["bay_pitch_m"]*2, y_rows[0]-f["bay_pitch_m"]]
                     + y_rows + [end+.02], vault_brick, pattern_brick)

    px, pz = f["plaque_center_xz"]
    pw, ph = f["plaque_size_m"]
    frame_mat = shader("Pale plaque border", "#cec6aa", .72)[0]
    blue_mat = stone("Faded blue plaque enamel", ("#47696e","#61868d","#7c9a9d"), .64)
    ink = shader("Weathered plaque markings", "#364749", .71)[0]
    plaque = box("Small blue plaque", (px-pw/2,px+pw/2,end-.039,end,pz-ph/2,pz+ph/2),
                 frame_mat, bevel=.006)
    box("Blue face of plaque",
        (px-pw/2+.027,px+pw/2-.027,end-.047,end-.038,pz-ph/2+.024,pz+ph/2-.024),
        blue_mat, bevel=.003)
    marks, mark_faces = [], []
    for row, base in enumerate((pz+.047,pz-.066)):
        for j in range(9-row):
            x = px-.216+.046*j+row*.021
            z = base+rng.uniform(-.010,.012)
            y = end-.048
            k = len(marks)
            marks.extend([(x,y,z), (x+.035,y,z+rng.uniform(-.013,.004)),
                          (x+.034,y,z+.010), (x+.012,y,z+.008),
                          (x+.008,y,z+rng.uniform(.015,.029)), (x,y,z+.019)])
            mark_faces.append(tuple(k+i for i in range(6)))
    mesh_object("Indistinct marks on the plaque", marks, mark_faces, [ink])

    world = bpy.data.worlds.new("Muted exterior daylight")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (.66,.77,1.0,1)
    bg.inputs["Strength"].default_value = .07
    scene.world = world
    scene.view_settings.exposure = -.12
    for i, y in enumerate([1.5]+[(a+b)/2 for a,b in zip(y_rows,y_rows[1:])]+[15.9]):
        area(f"Daylight through left opening {i+1}", (left-1.18,y,2.18),
             (.15,y+.16,.04), 300 if i < 3 else 160, (.77,.87,1), 1.25, 2.3)
    area("Soft daylight from the entrance", (-.35,-2.6,2.7), (0,5.5,1.5),
         85, (.87,.92,1), 3.7, 2.75)
    for i, y in enumerate([2.3]+y_rows):
        area(f"Amber light on aisle vault {i+1}", (1.39,y-.54,spring-.47),
             (.10,y+.25,spring+1.08), 107 if i < 3 else 53, (1,.73,.38), .79)
        area(f"Amber light in side bays {i+1}", (5.38,y+.39,spring-.73),
             (6.17,y+.81,spring+.98), 98, (1,.68,.32), .94)
    area("Reflected light on far wall", (-1.12,14.78,2.7), (.4,end,1.8),
         9, (1,.88,.73), 1.1)

    x0, y0, eye = f["camera_start"]
    aim_rise = f["camera_aim_rise_m"]
    camera = L.camera("cam_main", f["camera_start"], (x0,y0+8,eye+aim_rise),
                      lens=f["lens_mm"])
    camera.data.shift_x = .004
    camera.data.clip_end = 90
    scene.camera = camera
    clock_fps = TIMELINE["fps"]
    for tick in range(0, f["duration_seconds"]*clock_fps+1, 3):
        t = tick/clock_fps
        phase = math.tau*f["steps_per_second"]*t
        z = eye + f["bob_m"]*(.87*math.sin(phase)-.18*math.sin(2*phase))
        y = y0+f["walk_speed_m_s"]*t
        camera.location = (x0,y,z)
        L.look_at(camera, (x0,y+8,z+aim_rise+.013*math.sin(phase-.32)))
        camera.rotation_euler.rotate_axis("Z", .0028*math.sin(phase*.5))
        camera.keyframe_insert(data_path="location", frame=tick+1)
        camera.keyframe_insert(data_path="rotation_euler", frame=tick+1)
    action = camera.animation_data.action
    for layer in action.layers:
        for strip in layer.strips:
            channel_bag = strip.channelbag(camera.animation_data.action_slot)
            if channel_bag:
                for curve in channel_bag.fcurves:
                    for key in curve.keyframe_points:
                        key.interpolation = "LINEAR"
    scene.frame_set(1)
    return {
        "foreground_column": foreground, "receding_columns": receding,
        "side_columns": side_columns, "left_piers": piers, "brick_arches": arches,
        "vaulted_ceiling": ceiling, "back_wall": back_wall, "side_wall": side_wall,
        "floor": floor, "blue_sign": plaque, "cam_main": camera,
    }


def synth_audio(events, t0, t1, sr=48000):
    return np.zeros(max(0, round((t1-t0)*sr)), dtype=np.float32)


ITEMS = [
    {"type": "video", "camera": "cam_main", "t0": 0.0,
     "t1": FACTS["duration_seconds"], "fps": FACTS["video_fps"],
     "aspect": "1:1", "audio": False},
]
