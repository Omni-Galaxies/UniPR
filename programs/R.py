import math
import random

import bpy
import numpy as np
from mathutils import Matrix, Vector
import upr_lib as L


SEED = 241
TIMELINE = {"fps": 24, "duration": 1.0}
EVENTS = []
STATES = []

FACTS = {
    "scene_description": "Four Adirondack chairs, white, pale yellow, blue, and red from left to right, face the camera in a row on a green lawn in front of an off-white shed and beside a white-sided building.",
    "chair_count": 4,
    "chair_colors_left_to_right": ["white", "pale yellow", "blue", "red"],
    "chair_alignment": "Nearly straight row with roughly even spacing and all four chairs facing the photographer.",
    "shed_window_count": 2,
    "shed_facade_layout": "A closed central door has one small window on either side. The pale yellow chair overlaps the lower part of the door in the photograph.",
    "right_side_layout": "The red chair sits directly in front of a dark gray outdoor air-conditioning unit beside the partially visible white-sided building.",
    "foreground_layout": "Open grass fills the lower portion of the square frame. A narrow pale strip crosses the lawn in front of the chairs.",
    "original_viewpoint": "From the lawn in front of the chairs, looking toward their fronts and the shed, with the shed on the left and the white-sided building at the right edge.",
    "reverse_viewpoint": "Place the camera behind the chair row and aim it toward the original camera position, showing the chair backs and the open lawn. The chairs appear red, blue, pale yellow, and white from left to right.",
    "reverse_view_background": "The reference shows the lawn between the chairs and the original camera. The area beyond the original camera position is outside the reference frame.",
    "chairs": (
        ("white_chair", (-1.57, 0.035, 0), -0.025, ("#c7c7bc", "#e0dfd3", "#f1efe6")),
        ("yellow_chair", (-0.55, 0.018, 0), 0.019, ("#bf9c4a", "#e9c66d", "#f9dc91")),
        ("blue_chair", (0.56, 0.007, 0), -0.022, ("#1a5873", "#287fa6", "#419aba")),
        ("red_chair", (1.68, -0.025, 0), 0.035, ("#802c23", "#b8362b", "#d44537")),
    ),
    "chair_size_m": (0.88, 0.94, 0.95),
    "back_slat_count": 7,
    "seat_slat_count": 8,
    "shed_bounds_m": (-2.64, 0.43, 1.76, 4.43, 2.36),
    "shed_roof_ridge_m": 3.09,
    "shed_yaw_deg": 15.0,
    "shed_door_m": (-1.04, 1.755, 0.067, 0.79, 2.06),
    "shed_window_x_m": (-1.82, -0.25),
    "shed_window_center_z_m": 1.69,
    "right_wall_m": (2.14, 5.62, 2.47, 4.40),
    "outdoor_unit_m": (1.86, 2.01, 0.96, 0.52, 1.34),
    "strip_m": (-2.20, 0.13, 0.055, 0.36),
    "lawn_colors": ("#44502c", "#57653a", "#717b48"),
    "original_camera": ((0.016, -10.90, 1.24), (0.016, 0.0, 0.70), 89.5),
    "reverse_camera": ((0.016, 1.69, 1.34), (0.016, -10.90, 1.24), 9.0),
    "reverse_camera_center": (0.036, 0.16, 0.51),
    "vegetation_origin": (0.0, 6.25, 0.0),
    "shrub_origin": (-2.30, 0.59, 0.0),
    "daylight": (58, 215, 1.25, 0.17, 0.52),
    "still_time_s": 0.0,
    "still_resolution": 768,
}
F = FACTS

ENTITIES = {
    "lawn": {
        "category": "lawn", "color": "green",
        "appearance": "Short green grass with a narrow pale strip running across the foreground just in front of the chair row.",
        "box": [0.0, 0.62, 1.0, 1.0],
    },
    "shed": {
        "category": "shed", "color": "off-white with a dark gray roof",
        "appearance": "vertical siding and a shingled roof", "box": [0.0, 0.01, 0.64, 0.64],
    },
    "shed_door": {
        "category": "door", "color": "off-white", "state": "closed",
        "appearance": "vertical panels with diagonal bracing at the bottom",
        "box": [0.22, 0.2, 0.39, 0.63],
    },
    "shed_windows": {
        "category": "window", "count": F["shed_window_count"], "count_kind": "counted",
        "color": "white frames with dark panes",
        "appearance": "Two small windows with white trim, dark angled panes, and projecting ledges, one on each side of the closed door.",
        "box": [0.08, 0.21, 0.52, 0.43],
    },
    "right_building": {
        "category": "building", "color": "white", "appearance": "partially visible wall with horizontal siding",
        "box": [0.84, 0.0, 1.0, 0.58],
    },
    "outdoor_unit": {
        "category": "outdoor air-conditioning unit", "color": "dark gray",
        "appearance": "rectangular housing with a vertical grille", "box": [0.76, 0.36, 0.97, 0.61],
    },
    "background_vegetation": {
        "category": "vegetation", "color": "dark green and brown",
        "appearance": "dense foliage and bare branches", "box": [0.18, 0.0, 0.86, 0.64],
    },
    "left_shrub": {
        "category": "shrub", "color": "brown and green",
        "appearance": "thin woody branches with sparse leaves", "box": [0.0, 0.15, 0.1, 0.69],
    },
}
for chair, color, box in zip(
    F["chairs"], F["chair_colors_left_to_right"],
    ([0.02, 0.44, 0.23, 0.66], [0.27, 0.44, 0.48, 0.67],
     [0.52, 0.45, 0.73, 0.67], [0.78, 0.46, 1.0, 0.68]),
):
    ENTITIES[chair[0]] = {
        "category": "Adirondack chair", "color": color,
        "appearance": "wide armrests and a rounded slatted back", "box": box,
    }

F["original_view_relations"] = [
    ["white_chair", "left_of", "yellow_chair"],
    ["yellow_chair", "left_of", "blue_chair"],
    ["blue_chair", "left_of", "red_chair"],
    ["white_chair", "in_front_of", "shed"],
    ["yellow_chair", "in_front_of", "shed_door"],
    ["shed", "left_of", "right_building"],
    ["red_chair", "in_front_of", "outdoor_unit"],
    ["outdoor_unit", "in_front_of", "right_building"],
    ["background_vegetation", "behind", "shed"],
    ["left_shrub", "in_front_of", "shed"],
]

RELATIONS = [
    *[[chair[0], "on", "lawn"] for chair in F["chairs"]],
    ["shed_door", "part_of", "shed"],
    ["shed_windows", "part_of", "shed"],
]


class Mesh:
    def __init__(self):
        self.vertices = []
        self.faces = []
        self.indices = []

    def add(self, vertices, faces, material=0):
        start = len(self.vertices)
        self.vertices.extend(vertices)
        self.faces.extend(tuple(start + i for i in face) for face in faces)
        self.indices.extend([material] * len(faces))

    def box(self, center, size, material=0, angle=0):
        x, y, z = center
        a, b, c = (v / 2 for v in size)
        co, si = math.cos(angle), math.sin(angle)
        self.add(
            [(x + u, y + co*v - si*w, z + si*v + co*w)
             for u, v, w in ((-a,-b,-c), (a,-b,-c), (a,b,-c), (-a,b,-c),
                             (-a,-b,c), (a,-b,c), (a,b,c), (-a,b,c))],
            [(3,2,1,0), (4,5,6,7), (0,1,5,4), (1,2,6,5), (2,3,7,6), (3,0,4,7)],
            material,
        )

    def prism(self, outline, offset, material=0):
        origin = Vector(outline[0])
        edges = [Vector(point) - origin for point in outline[1:]]
        normal = sum((a.cross(b) for a, b in zip(edges, edges[1:])), Vector())
        if normal.dot(Vector(offset)) < 0:
            outline = list(reversed(outline))
        n = len(outline)
        self.add(
            list(outline) + [tuple(a+b for a, b in zip(p, offset)) for p in outline],
            [tuple(reversed(range(n))), tuple(range(n, 2*n))] +
            [(i, (i+1) % n, (i+1) % n+n, i+n) for i in range(n)],
            material,
        )

    def beam(self, a, b, width, depth, material=0):
        a, b = Vector(a), Vector(b)
        basis = (b-a).to_track_quat('Z', 'Y')
        u = basis @ Vector((width/2, 0, 0))
        v = basis @ Vector((0, depth/2, 0))
        self.prism([tuple(a-u-v), tuple(a+u-v), tuple(a+u+v), tuple(a-u+v)], tuple(b-a), material)

    def object(self, name, materials, location=(0, 0, 0), bevel=0):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.vertices, [], self.faces)
        for material in materials:
            mesh.materials.append(material)
        if len(materials) > 1:
            mesh.polygons.foreach_set("material_index", self.indices)
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        obj.location = location
        if bevel:
            mod = obj.modifiers.new("Softened edges", "BEVEL")
            mod.width = bevel
            mod.segments = 2
            mod.limit_method = 'ANGLE'
            obj.modifiers.new("Weighted corner normals", "WEIGHTED_NORMAL")
        return obj


def tones(name, colors, scale, roughness=0.79, stretch=(1, 1, 1), relief=0.002):
    material = bpy.data.materials.new(name)
    material.diffuse_color = L.lin(colors[len(colors)//2])
    material.use_nodes = True
    tree = material.node_tree
    nodes, links = tree.nodes, tree.links
    bs = nodes.get("Principled BSDF")
    bs.inputs["Roughness"].default_value = roughness
    coords = nodes.new("ShaderNodeTexCoord")
    mapping = nodes.new("ShaderNodeVectorMath")
    mapping.operation = 'MULTIPLY'
    mapping.inputs[1].default_value = stretch
    links.new(coords.outputs["Object"], mapping.inputs[0])
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = 3
    links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
    ramp = nodes.new("ShaderNodeValToRGB")
    for i, color in enumerate(colors):
        position = 0.22 + 0.56*i/(len(colors)-1)
        elem = ramp.color_ramp.elements[i] if i < 2 else ramp.color_ramp.elements.new(position)
        elem.position = position
        elem.color = L.lin(color)
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bs.inputs["Base Color"])
    fine = nodes.new("ShaderNodeTexNoise")
    fine.inputs["Scale"].default_value = 155
    links.new(mapping.outputs["Vector"], fine.inputs["Vector"])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.29
    bump.inputs["Distance"].default_value = relief
    links.new(fine.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bs.inputs["Normal"])
    return material


def make_chair(spec, hardware):
    name, place, yaw, colors = spec
    width, depth, height = F["chair_size_m"]
    mid = Vector(L.lin(colors[1])[:3])
    paint_colors = [L.lin(color) for color in colors]
    paint = tones(name + " painted wood", (colors[1], colors[1], colors[1]),
                  23, 0.66, (5.0, 3.0, 0.36), 0.0010)
    for element, color in zip(paint.node_tree.nodes.get("Color Ramp").color_ramp.elements, paint_colors):
        element.color = (*mid.lerp(Vector(color[:3]), 0.44), 1.0)
    horizontal_paint = paint.copy()
    horizontal_paint.name = name + " paint on horizontal boards"
    horizontal_paint.node_tree.nodes.get("Vector Math").inputs[1].default_value = (0.36, 5.0, 3.0)
    arm_paint = paint.copy()
    arm_paint.name = name + " paint on armrests"
    arm_paint.node_tree.nodes.get("Vector Math").inputs[1].default_value = (5.0, 0.36, 3.0)
    side = width * 0.371
    mesh = Mesh()
    for sign in (-1, 1):
        x = side * sign
        mesh.box((x, -0.320, 0.272), (0.054, 0.070, 0.544))
        profile = [(0.44, 0.0), (0.35, 0.0), (0.19, 0.192), (-0.37, 0.285),
                   (-0.37, 0.354), (0.22, 0.243)]
        mesh.prism([(x-0.023, y, z) for y, z in profile], (0.046, 0, 0))
        mesh.beam((x, 0.127, 0.210), (x, 0.302, 0.654), 0.047, 0.061)
        arm_outline = [
            (-0.079, -0.403), (-0.059, -0.434), (0.058, -0.434),
            (0.095, -0.399), (0.088, -0.251), (0.054, 0.245),
            (-0.048, 0.245), (-0.065, 0.070),
        ]
        arm = [(x + sign*u, y, 0.519 - 0.026*(y+0.083)) for u, y in arm_outline]
        mesh.prism(arm if sign > 0 else list(reversed(arm)), (0, 0, 0.038), 3)
        mesh.beam((x*0.94, -0.294, 0.393), (x*0.94, -0.201, 0.515), 0.034, 0.044)
        for y, z in ((-0.359, 0.458), (-0.359, 0.326), (0.296, 0.579)):
            if y > 0:
                y = 0.127 + (z - 0.210) * (0.302 - 0.127) / (0.654 - 0.210) + 0.024
            mesh.box((x, y, z), (0.013, 0.004, 0.013), 1)
    mesh.box((0, -0.369, 0.280), (0.731, 0.046, 0.058), 2)

    def back_point(x, z):
        return (x, 0.128 + (z-0.23)*0.369 - 0.039*(x/0.37)**2, z)

    for z, half_width, rail_height in ((0.416, 0.337, 0.066), (0.636, 0.3565, 0.059)):
        stations = np.linspace(-half_width, half_width, 15)
        face = []
        for edge_z, xs in ((z-rail_height/2, reversed(stations)), (z+rail_height/2, stations)):
            for x in xs:
                _, y, _ = back_point(x, edge_z)
                face.append((x, y+0.018, edge_z))
        mesh.prism(face, (0, 0.039, 0), 2)
    for i in range(F["seat_slat_count"]):
        y = -depth*0.424 + i*0.075
        mesh.box((0, y, 0.355 - 0.188*(y+0.37)),
                 (0.718-0.011*i, 0.070, 0.026), 2, angle=-0.186)
    count = F["back_slat_count"]
    for i in range(count):
        normalized = (2*i+1-count)/count
        center = normalized * 0.372
        low_x = center * 0.78
        top_x = center
        crown = [back_point(x, height - 0.101*(abs(x)/0.374)**2)
                 for x in np.linspace(top_x+0.047, top_x-0.047, 7)]
        points = [back_point(low_x-0.0355, 0.231), back_point(low_x+0.0355, 0.231), *crown]
        mesh.prism(list(reversed(points)), (0, 0.024, 0))
    obj = mesh.object(name, [paint, hardware, horizontal_paint, arm_paint], place, 0.006)
    obj.rotation_euler.z = yaw
    return obj


def architecture(rng):
    siding = [tones("Weathered siding " + c[1], c, 9, 0.88, (4, 4, 0.34)) for c in (
        ("#9d9e92", "#bfc0b5", "#d9d8ce"),
        ("#adada0", "#c8c8bb", "#dcdbd0"),
        ("#a3a497", "#bdbdb1", "#d1d1c6"),
    )]
    trim = tones("Old ivory trim", ("#b0b0a2", "#d3d3c7", "#e2e1d5"), 7)
    recess = tones("Shadowed seams", ("#62665c", "#818578"), 13)
    panes = tones("Dark louver glass", ("#2d3531", "#505954", "#6c736b"), 5, 0.33)
    roof = [tones("Asphalt shingles " + c[1], c, 45, 0.89, relief=0.004) for c in (
        ("#343937", "#464c47", "#60645e"),
        ("#383c39", "#4b514b", "#656960"),
        ("#323735", "#444a45", "#5d615b"),
    )]
    hardware = L.metal("Dull steel fasteners", "#777972", 0.67)
    x0, x1, front, rear, eave = F["shed_bounds_m"]
    width = x1-x0
    sh = Mesh()
    sh.box(((x0+x1)/2, (front+rear)/2, eave/2), (width, rear-front, eave), 4)
    for i in range(44):
        x = x0 + (i+0.5)*width/44
        sh.box((x, front-0.012, eave/2+0.028), (width/44-0.003, 0.035, eave-0.056),
               rng.choices((0,1,2), (7,2,2))[0])
    for x in (x0, x1):
        sh.box((x, front-0.035, eave/2), (0.085, 0.056, eave), 3)
        for i in range(31):
            y = front + (i+0.5)*(rear-front)/31
            sh.box((x, y, eave/2), (0.039, (rear-front)/31-0.004, eave), i % 3)
    ridge_y = (rear+front)/2
    ridge_z = F["shed_roof_ridge_m"]
    sh.prism([(x0, front, eave), (x0, ridge_y, ridge_z), (x0, rear, eave)], (width, 0, 0), 1)
    fringe = 0.26
    sh.box(((x0+x1)/2, front-fringe, eave-0.013), (width+0.51, 0.093, 0.145), 3)
    sh.box(((x0+x1)/2, front-fringe+0.029, eave-0.101), (width+0.50, 0.126, 0.041), 1)
    for x in (x0-0.11, x1+0.10):
        sh.beam((x, front-0.043, eave-0.27), (x, front-fringe, eave-0.080), 0.076, 0.064, 3)
    slope = (ridge_z-eave)/(ridge_y-front+fringe)
    for sign in (-1, 1):
        angle = sign * -math.atan(slope)
        run = ridge_y-front+fringe
        sh.box(((x0+x1)/2, ridge_y + sign*run/2, (eave+ridge_z)/2),
               (width+0.54, math.hypot(run, ridge_z-eave), 0.045), 5, angle)
        for j in range(15):
            distance = (j+0.5)*run/15
            y, z = ridge_y+sign*distance, ridge_z-distance*slope+0.035
            xa, xb = x0-0.267, x1+0.267
            splits = [xa] + [xa+i*0.324+(0.14 if j % 2 else 0)
                             for i in range(1, 12) if xa+i*0.324+(0.14 if j % 2 else 0) < xb-0.04] + [xb]
            for a, b in zip(splits, splits[1:]):
                sh.box(((a+b)/2, y, z+rng.uniform(-0.0018, 0.0018)),
                       (b-a-0.003, 0.120, 0.015), rng.choice((5,5,6,7)), angle)
    sh.box(((x0+x1)/2, ridge_y, ridge_z+0.026), (width+0.55, 0.14, 0.035), 5)
    shed = sh.object("shed", siding+[trim, recess]+roof, bevel=0.003)

    x, y, bottom, w, h = F["shed_door_m"]
    d = Mesh()
    d.box((0, -0.013, h/2), (w+0.038, 0.043, h+0.04), 2)
    for i in range(9):
        d.box(((i-4)*w/9, -0.042, h/2), (w/9-0.0025, 0.037, h), 0)
    for side in (-1, 1):
        d.box((side*(w/2+0.018), -0.075, h/2), (0.061, 0.056, h+0.1), 1)
        d.beam((side*0.30, -0.095, 1.01), (0, -0.095, 0.065), 0.058, 0.038, 1)
    for z in (0.054, 1.035, h-0.042, h+0.040):
        d.box((0, -0.076, z), (w+0.075, 0.055, 0.052), 1)
    for z in (0.85, h-0.085):
        d.box((-0.315, -0.109, z), (0.105, 0.012, 0.038), 3)
    d.box((0.253, -0.124, 0.924), (0.022, 0.039, 0.094), 3)
    door = d.object("shed_door", [siding[1], trim, recess, hardware], (x,y,bottom), 0.003)

    windows = []
    for i, x in enumerate(F["shed_window_x_m"]):
        m = Mesh()
        m.box((0,-0.046,0), (0.318,0.072,0.557), 1)
        for sign in (-1,1):
            m.box((sign*0.170,-0.086,0), (0.066,0.092,0.628), 0)
        for z in (-0.303,0.306):
            m.box((0,-0.085,z), (0.408,0.095,0.046), 0)
        for j in range(4):
            z = -0.203+j*0.14
            m.box((0,-0.094,z), (0.286,0.026,0.149), 2, -0.30)
            m.box((0,-0.117,z-0.072), (0.293,0.021,0.013), 3)
        m.box((0,-0.178,-0.365), (0.60,0.304,0.063), 0)
        m.box((0,-0.110,-0.422), (0.53,0.102,0.070), 0)
        for sign in (-1, 1):
            m.beam((sign*0.21,-0.063,-0.56), (sign*0.21,-0.23,-0.390), 0.046, 0.043)
        windows.append(m.object("Shed window %d" % (i+1), [trim,recess,panes,hardware],
                                (x,front-0.019,F["shed_window_center_z_m"]), 0.003))

    pivot = Vector(((x0+x1)/2, front, 0))
    rotation = Matrix.Rotation(math.radians(F["shed_yaw_deg"]), 3, 'Z')
    for part in (shed, door, *windows):
        part.location = pivot + rotation @ (part.location - pivot)
        part.rotation_euler.z = math.radians(F["shed_yaw_deg"])

    left, right, y, top = F["right_wall_m"]
    wall = Mesh()
    wall.box(((left+right)/2,y+1.04,top/2), (right-left,2.08,top), 0)
    for j in range(math.ceil(top/0.148)):
        z = j*0.148
        wall.prism([(left,y-0.043,z), (left,y+0.024,z),
                    (left,y+0.024,z+0.155), (left,y-0.007,z+0.155)],
                   (right-left,0,0), 1+(j % 4 == 0))
    wall.box((left+0.038,y-0.040,top/2), (0.123,0.113,top), 3)
    wall.box((left+0.105,y-0.10,top/2), (0.039,0.048,top), 3)
    building = wall.object("right_building", siding+[trim], bevel=0.0025)

    x, y, w, depth, h = F["outdoor_unit_m"]
    case = tones("Dark gray condenser shell", ("#292d29","#424743","#535854"), 11, 0.66)
    black = tones("Condenser fin cavity", ("#141a16","#262a26"), 34)
    edge = tones("Condenser ribs", ("#3d423f","#505650"), 12, 0.61)
    ac = Mesh()
    ac.box((0,0,0.043), (w+0.06,depth+0.07,0.086), 3)
    ac.box((0,0,h/2), (w-0.041,depth-0.025,h-0.09), 1)
    ac.box((0,0,h-0.074), (w+0.018,depth+0.012,0.150))
    ac.box((0,-depth/2,h-0.183), (w,0.027,0.040))
    ac.box((0,-depth/2,0.128), (w,0.045,0.050))
    for i in range(33):
        xx = -w*0.46 + i*w*0.92/32
        ac.box((xx,-depth/2,0.65), (0.0105,0.025,h-0.31), 2)
    for sign in (-1, 1):
        ac.box((sign*(w/2-0.020),-depth/2, h*0.49), (0.063,0.057,h-0.20))
        for j in range(15):
            yy = -depth/2+0.049+j*(depth-0.098)/14
            ac.box((sign*w/2,yy,0.65), (0.015,0.010,h-0.31), 2)
    ac.box((0,0,h+0.001), (w*0.71,depth*0.76,0.010), 1)
    for j in range(12):
        yy = (j/11-0.5)*depth*0.73
        ac.box((0,yy,h+0.007), (w*0.71,0.008,0.008), 2)
    unit = ac.object("outdoor_unit", [case,black,edge,recess], (x,y,0), 0.009)
    return shed, door, windows, building, unit, hardware


def strip_center(x):
    center, _, waviness, slope = F["strip_m"]
    return center + slope*x + waviness*math.sin(1.3*x+0.4)


def turf_height(x, y):
    return 0.005*(math.sin(1.24*x+0.4*y)-math.sin(1.24*x)) * min(1, abs(y))
    

def make_lawn(rng):
    base = Mesh()
    xs = np.r_[np.linspace(-110, -10, 15), np.linspace(-9.75, 9.75, 79),
               np.linspace(10, 110, 15)]
    ys = np.r_[np.linspace(-105, -12.2, 38), np.linspace(-12, 15, 145)]
    ny = len(ys)
    base.add([(float(x), float(y), turf_height(x,y)) for x in xs for y in ys],
             [(i*ny+j, (i+1)*ny+j, (i+1)*ny+j+1, i*ny+j+1)
              for i in range(len(xs)-1) for j in range(ny-1)])
    turf = tones("Fine green lawn", F["lawn_colors"], 32.0, 0.94, relief=0.0018)
    nodes, links = turf.node_tree.nodes, turf.node_tree.links
    patches = nodes.new("ShaderNodeTexNoise")
    patches.inputs["Scale"].default_value = 0.72
    patches.inputs["Detail"].default_value = 2
    links.new(nodes.get("Texture Coordinate").outputs["Object"], patches.inputs["Vector"])
    variation = nodes.new("ShaderNodeValToRGB")
    variation.color_ramp.elements[0].color = (0.63, 0.61, 0.56, 1)
    variation.color_ramp.elements[1].color = (1, 1, 1, 1)
    links.new(patches.outputs["Fac"], variation.inputs["Fac"])
    tint = nodes.new("ShaderNodeMixRGB")
    tint.blend_type = 'MULTIPLY'
    tint.inputs[0].default_value = 0.56
    links.new(nodes.get("Color Ramp").outputs["Color"], tint.inputs[1])
    links.new(variation.outputs["Color"], tint.inputs[2])
    links.new(tint.outputs["Color"], nodes.get("Principled BSDF").inputs["Base Color"])
    ground = base.object("lawn", [turf])
    path = Mesh()
    stations = np.linspace(-9, 9, 361)
    for x in stations:
        center = strip_center(x)
        half = F["strip_m"][1] * rng.uniform(0.38, 1.24) / 2
        half *= 0.78 + 0.22 * math.sin(2.3*x + 0.6)
        path.vertices.extend((x, center+sign*half, turf_height(x,center+sign*half)+0.0024)
                             for sign in (-1,1))
    for i, x in enumerate(stations[:-1]):
        if rng.random() < 0.08:
            continue
        path.faces.append((2*i,2*i+2,2*i+3,2*i+1))
        path.indices.append(int(rng.random() < 0.27))
    path.object("Narrow worn line through the grass", [
        tones("Dry grass and pale grit", ("#797358","#9a9171","#b9ae8a"), 38, relief=0.002),
        tones("Grass growing through the worn strip", ("#555d36","#71734b","#8b855f"), 44, relief=0.004),
    ])
    blades = Mesh()
    colors = ("#505f33","#5b693a","#637046","#48582c","#74794b","#7e8051")
    mats = [tones("Grass blade " + c, (c,c), 10) for c in colors]
    xy = rng.uniform((-6.0,-13.5), (6.0,4.5), (185000,2))
    angles = rng.uniform(0,2*math.pi,len(xy))
    sizes = rng.uniform(0.010,0.032,len(xy))
    for (x,y), theta, h in zip(xy, angles, sizes):
        dist = abs(y-strip_center(x))
        if dist < F["strip_m"][1]*0.48 and rng.random() < 0.66:
            continue
        z = turf_height(x,y)
        s, c = math.sin(theta), math.cos(theta)
        w = h*0.079
        blades.add([(x-w*c,y-w*s,z), (x+w*c,y+w*s,z),
                    (x+w*c*0.55-h*s*0.14,y+w*s*0.55+h*c*0.14,z+h*0.58),
                    (x-h*s*0.46,y+h*c*0.46,z+h),
                    (x-w*c*0.49-h*s*0.14,y-w*s*0.49+h*c*0.14,z+h*0.58)],
                   [(0,1,2,4),(4,2,3)], int(rng.integers(0, len(colors))))
    blades.object("Short mown blades", mats)
    return ground


def twig(mesh, a, b, radius):
    start, end = Vector(a), Vector(b)
    axis = (end-start).normalized()
    u = axis.cross(Vector((0,1,0))).normalized()
    v = axis.cross(u)
    vertices = []
    for at, r in ((start,radius),(end,radius*0.46)):
        for i in range(5):
            theta = i*math.tau/5
            vertices.append(tuple(at + r*(u*math.cos(theta)+v*math.sin(theta))))
    mesh.add(vertices, [(i,(i+1)%5,(i+1)%5+5,i+5) for i in range(5)])


def leaf(mesh, x, y, z, size, rng, index):
    theta = rng.uniform(0,math.tau)
    ax, ay = size*math.cos(theta), size*math.sin(theta)
    zz = size*rng.uniform(-0.85,0.85)
    mesh.add([(x-ax,y-ay,z-zz), (x+ay*0.49,y-ax*0.49,z+size*0.12),
              (x+ax,y+ay,z+zz), (x-ay*0.49,y+ax*0.49,z+size*0.22), (x,y,z+size*0.30)],
             [(0,1,4),(1,2,4),(2,3,4),(3,0,4)], index)


def make_vegetation(rng):
    bark = tones("Brown gray bark", ("#35332a","#575143","#776f5b"), 11, 0.9, (2.2,2.2,0.40), 0.007)
    greens = [tones("Mixed foliage " + c[1], c, 22, 0.9) for c in (
        ("#28321b","#3e4d26","#55643a"), ("#343e21","#505932","#667541"),
        ("#35381f","#535536","#6f7044"), ("#4b452d","#665737","#83704d"),
    )]
    wood, foliage = Mesh(), Mesh()
    for i in range(17):
        x = -5.5+i*0.68+rng.uniform(-0.34,0.32)
        y = rng.uniform(-0.59,1.45)
        height = rng.uniform(2.5,5.2)
        nodes = [(x,y,0)]
        for j in range(1, 6):
            nodes.append((x+rng.uniform(-0.43,0.43)*j/5, y+rng.uniform(-0.38,0.38)*j/5, height*j/5))
            twig(wood,nodes[-2],nodes[-1],0.079*(1-j/6)+0.008)
        for j, a in enumerate(nodes[1:]):
            for k in range(4):
                theta = rng.uniform(0,math.tau)
                run = rng.uniform(0.42,1.25)*(1-0.09*j)
                b = (a[0]+run*math.cos(theta),a[1]+run*math.sin(theta),a[2]+rng.uniform(0.29,0.89))
                twig(wood,a,b,0.020*(1-j*0.12))
                for m in range(3):
                    p = tuple(u+(v-u)*(0.45+0.23*m) for u,v in zip(a,b))
                    q = (p[0]+rng.uniform(-0.42,0.42),p[1]+rng.uniform(-0.41,0.41),p[2]+rng.uniform(0.2,0.58))
                    twig(wood,p,q,0.006)
                if (i+j+k) % 5 < 3:
                    for xx,yy,zz in rng.normal(0,1,(49,3)):
                        leaf(foliage,b[0]+xx*0.31,b[1]+yy*0.34,b[2]+zz*0.26,
                             rng.uniform(0.048,0.121),rng,int(rng.integers(0,4)))
    for i in range(23):
        x,y,z = rng.uniform((-5.8,-2.0,0.24),(5.6,-0.68,1.7))
        for xx,yy,zz in rng.normal(0,1,(92,3)):
            leaf(foliage,x+xx*0.27,y+yy*0.20,z+zz*0.28,
                 rng.uniform(0.045,0.109),rng,int(rng.integers(0,3)))
    trees = wood.object("background_vegetation", [bark], F["vegetation_origin"])
    leaves = foliage.object("Background leaf clusters", greens)
    leaves.parent = trees
    groves = [
        ("Second tree line behind the shed", (-0.72, 8.9, 0), (1.20, 1.0, 1.20)),
        ("Upper canopy behind the shed", (2.33, 11.7, 0), (1.60, 1.0, 1.41)),
        ("Understory in the gap between the buildings", (1.22, 5.02, 0), (0.43, 0.66, 0.79)),
        ("Foliage behind the gap", (1.84, 7.9, 0), (0.55, 0.85, 1.15)),
    ]
    for i in range(-4, 5):
        depth = -21.0 - 2.5 * math.cos(1.7*i)
        height = 0.88 + 0.26 * math.sin(2.1*i)
        x = i * 9.0 + 1.6 * math.sin(1.4*i)
        groves.append((f"Trees beyond the photographer {i+5}", (x, depth, 0),
                       (1.10, 0.89, height)))
    for name, location, scale in groves:
        trunks = trees.copy()
        trunks.name = name
        trunks.location = location
        trunks.scale = scale
        bpy.context.scene.collection.objects.link(trunks)
        canopy = leaves.copy()
        canopy.name = name + " foliage"
        canopy.parent = trunks
        bpy.context.scene.collection.objects.link(canopy)

    wood, foliage = Mesh(), Mesh()
    for i in range(13):
        a = (rng.uniform(-0.12,0.1),rng.uniform(-0.14,0.12),0)
        height = rng.uniform(0.72,2.25)
        dx,dy = rng.uniform((-0.54,-0.45),(0.49,0.33))
        for j in range(1,6):
            u = j/5
            b = (dx*u + rng.uniform(-0.085,0.085),dy*u + rng.uniform(-0.075,0.075),height*u)
            twig(wood,a,b,0.014*(1-u)+0.0025)
            if j > 1:
                q = (b[0]+rng.uniform(-0.28,0.27),b[1]+rng.uniform(-0.16,0.19),b[2]+rng.uniform(0.08,0.35))
                twig(wood,b,q,0.0029)
                if rng.random() < 0.66:
                    for xx,yy,zz in rng.normal(0,0.052,(8,3)):
                        leaf(foliage,*[q[0]+xx,q[1]+yy,q[2]+zz],rng.uniform(0.022,0.052),rng,
                             int(rng.integers(0,4)))
            a = b
    shrub = wood.object("left_shrub", [bark], F["shrub_origin"])
    sparse = foliage.object("Sparse leaves on the left shrub", greens)
    sparse.parent = shrub
    return trees, shrub


def build_scene():
    random.seed(SEED)
    rng = np.random.default_rng(SEED)
    lawn = make_lawn(rng)
    shed, door, windows, building, unit, hardware = architecture(random.Random(SEED))
    trees, shrub = make_vegetation(rng)
    objects = {spec[0]: make_chair(spec, hardware) for spec in F["chairs"]}
    objects.update(lawn=lawn, shed=shed, shed_door=door, shed_windows=windows,
                   right_building=building, outdoor_unit=unit,
                   background_vegetation=trees, left_shrub=shrub)
    elevation, azimuth, power, sky, haze = F["daylight"]
    L.outdoor(sun_elevation=elevation, sun_azimuth=azimuth, sun_power=power,
              sky_strength=sky, haze=haze)
    scene = bpy.context.scene
    for obj in scene.objects:
        if obj.type == 'LIGHT' and obj.data.type == 'SUN':
            obj.data.angle = math.radians(18)
            obj.data.color = (1.0, 0.96, 0.89)
    fill_data = bpy.data.lights.new("Daylight reflected across the lawn", 'AREA')
    fill_data.energy = 420
    fill_data.color = (1.0, 0.94, 0.83)
    fill_data.shape = 'DISK'
    fill_data.size = 6.0
    fill = bpy.data.objects.new(fill_data.name, fill_data)
    scene.collection.objects.link(fill)
    fill.location = (-2.8, -4.2, 5.6)
    fill.rotation_euler = (Vector((0, 0.6, 0.75)) - fill.location).to_track_quat('-Z', 'Y').to_euler()
    scene.view_settings.exposure = 0.05
    for name, key in (("cam_main", "original_camera"), ("cam_reverse", "reverse_camera")):
        place, target, lens = F[key]
        camera = L.camera(name, place, target, lens=lens)
        camera.data.sensor_fit = 'HORIZONTAL'
        camera.data.clip_start = 0.045
        camera.data.clip_end = 140
        camera.data.dof.use_dof = False
        objects[name] = camera
    scene.camera = objects["cam_main"]
    bpy.context.view_layer.update()

    from bpy_extras.object_utils import world_to_camera_view

    reverse_camera = objects["cam_reverse"]
    reverse_center = world_to_camera_view(scene, reverse_camera, Vector(F["reverse_camera_center"]))
    reverse_camera.data.shift_x = reverse_center.x - 0.5
    reverse_camera.data.shift_y = reverse_center.y - 0.52

    reference_camera = objects["cam_main"]
    projected = {}
    for first, relation, second in F["original_view_relations"]:
        for entity in (first, second):
            if entity not in projected:
                obj = objects[entity]
                center = sum((Vector(corner) for corner in obj.bound_box), Vector()) / 8
                projected[entity] = world_to_camera_view(
                    scene, reference_camera, obj.matrix_world @ center
                )
        a, b = projected[first], projected[second]
        holds = {"left_of": a.x < b.x, "in_front_of": a.z < b.z, "behind": a.z > b.z}
        if not holds[relation]:
            raise ValueError(f"Original viewpoint relation failed: {first} {relation} {second}")
    return objects


def synth_audio(events, t0, t1, sr=48000):
    return np.zeros(max(0, round((t1-t0)*sr)), dtype=np.float32)


APPEARANCE = {
    "style": "natural square outdoor photograph with subdued greens and painted wood",
    "setting": "short lawn with a thin worn strip, four Adirondack chairs, weathered shed and white siding",
    "lighting": "soft natural daylight with gentle shadows",
    "camera": "reference lawn viewpoint and a low rear view toward the original camera position",
}

ITEMS = [
    {"type": "text", "draft": 0},
    {"type": "image", "camera": "cam_main", "t": F["still_time_s"],
     "res": F["still_resolution"], "samples": 96, "aspect": "1:1"},
    {"type": "text", "draft": 1},
    {"type": "image", "camera": "cam_reverse", "t": F["still_time_s"],
     "res": F["still_resolution"], "samples": 96, "aspect": "1:1"},
]
