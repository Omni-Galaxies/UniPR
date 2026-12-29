"""A floor-level view into a circular antiquarian library."""
import math
import random

import bpy
import numpy as np
import upr_lib as L

SEED = 418
TIMELINE = {"fps": 24, "duration": 1.0}
EVENTS = []
STATES = []

FACTS = {
    "room": {"category": "library", "identity": "old circular library",
             "appearance": "round interior with dark wood fittings"},
    "floor": {"category": "floor", "material": "aged oak",
              "appearance": "staggered wooden boards"},
    "shelves": {"category": "bookshelves", "color": "dark brown", "material": "walnut",
                "count": 3, "appearance": "curved bookcases wrapping around each story"},
    "books": {"category": "books", "material": "worn leather and book cloth",
              "appearance": "muted oxblood, olive, faded blue and tan bindings"},
    "stair": {"category": "spiral staircase", "identity": "central open-riser stair",
              "appearance": "wooden treads with slender wrought-iron rails"},
    "treads": {"category": "stair tread", "material": "oak", "count": 24},
    "landing": {"category": "upper landing", "material": "oak"},
    "roof": {"category": "roof", "material": "glass and iron",
             "appearance": "round glazed dome divided by radial ribs"},
    "room_radius_m": 8.65,
    "story_height_m": 2.70,
    "roof_rise_m": 2.15,
    "shelf_back_m": 8.59,
    "shelf_front_m": 8.13,
    "gallery_inner_m": 7.12,
    "bays_per_story": 26,
    "rows_per_bay": 5,
    "stair_center_xy_m": (0.0, 0.0),
    "tread_inner_m": 0.69,
    "tread_outer_m": 2.25,
    "tread_depth_m": 0.073,
    "stair_start_deg": 145,
    "stair_sweep_deg": 188,
    "stair_rail_height_m": 0.88,
    "roof_sectors": 24,
    "camera_location_m": (0.00, -8.05, 0.62),
    "camera_target_m": (0.45, 1.60, 4.85),
    "camera_lens_mm": 18.5,
    "sun_entry_m": (-4.40, -3.60, 10.10),
    "sun_target_m": (2.00, -0.40, 0.0),
    "lighting": "warm sunlight through the dome, soft daylight in the galleries, fine airborne dust",
}
ENTITIES = {key: FACTS[key].copy() for key in (
    "room", "floor", "shelves", "books", "stair", "treads", "landing", "roof",
)}
RELATIONS = [
    ["shelves", "wrap_around", "room"],
    ["books", "fill", "shelves"],
    ["treads", "form_flight_of", "stair"],
    ["stair", "rises_to", "landing"],
    ["roof", "crowns", "room"],
]

APPEARANCE = {
    "style": "photorealistic architectural photography, natural aged finishes",
    "setting": "historic circular library with three tiers of dark walnut bookshelves and an open central oak spiral stair",
    "lighting": FACTS["lighting"],
    "camera": "wide architectural view from just above the oak floor, tilted upward, entire stair flight and glass dome in frame",
}


def point(radius, angle, z):
    return (radius * math.cos(angle), radius * math.sin(angle), z)


class MeshBatch:
    def __init__(self):
        self.vertices = []
        self.faces = []
        self.indices = []

    def face(self, vertices, material=0):
        offset = len(self.vertices)
        self.vertices.extend(vertices)
        self.faces.append(tuple(range(offset, offset + len(vertices))))
        self.indices.append(material)

    def prism(self, lower, upper, material=0):
        base = len(self.vertices)
        count = len(lower)
        self.vertices.extend(lower)
        self.vertices.extend(upper)
        self.faces.append(tuple(base + i for i in reversed(range(count))))
        self.faces.append(tuple(base + count + i for i in range(count)))
        for i in range(count):
            j = (i + 1) % count
            self.faces.append((base + i, base + j, base + count + j, base + count + i))
        self.indices.extend([material] * (count + 2))

    def sector(self, inner, outer, a, b, z, h, material=0, segments=5):
        angles = [a + (b - a) * i / segments for i in range(segments + 1)]
        outline = [point(outer, angle, z) for angle in angles]
        outline.extend(point(inner, angle, z) for angle in reversed(angles))
        self.prism(outline, [(x, y, zz + h) for x, y, zz in outline], material)

    def box(self, center, size, angle=0.0, material=0):
        x, y, z = center
        dx, dy, dz = (dimension * 0.5 for dimension in size)
        c, s = math.cos(angle), math.sin(angle)
        lower = [(x + u * c - v * s, y + u * s + v * c, z - dz)
                 for u, v in ((-dx, -dy), (dx, -dy), (dx, dy), (-dx, dy))]
        self.prism(lower, [(a, b, z + dz) for a, b, _ in lower], material)

    def make(self, name, materials, bevel=0.0):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.vertices, [], self.faces)
        mesh.update()
        for material in materials:
            mesh.materials.append(material)
        mesh.polygons.foreach_set("material_index", self.indices)
        obj = L.link(bpy.data.objects.new(name, mesh))
        if bevel:
            edge = obj.modifiers.new("Softened edges", "BEVEL")
            edge.width = bevel
            edge.segments = 2
            edge.limit_method = "ANGLE"
            normals = obj.modifiers.new("Weighted corner normals", "WEIGHTED_NORMAL")
            normals.keep_sharp = True
        return obj


def pipes(name, paths, radius, material, resolution=2):
    data = bpy.data.curves.new(name, "CURVE")
    data.dimensions = "3D"
    data.bevel_depth = radius
    data.bevel_resolution = resolution
    data.use_fill_caps = True
    for path in paths:
        line = data.splines.new("POLY")
        line.points.add(len(path) - 1)
        for p, xyz in zip(line.points, path):
            p.co = (*xyz, 1)
    obj = L.link(bpy.data.objects.new(name, data))
    L.assign(obj, material)
    return obj


def arc(radius, a, b, z, count=160):
    return [point(radius, a + (b - a) * i / count, z) for i in range(count + 1)]


def textured(name, dark, light, roughness, scale, bump_distance):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    nodes, links = material.node_tree.nodes, material.node_tree.links
    shader = nodes.get("Principled BSDF")
    shader.inputs["Roughness"].default_value = roughness
    grain = nodes.new("ShaderNodeTexNoise")
    grain.inputs["Scale"].default_value = scale
    grain.inputs["Detail"].default_value = 2.6
    links.new(nodes.new("ShaderNodeTexCoord").outputs["Object"], grain.inputs["Vector"])
    tint = nodes.new("ShaderNodeValToRGB")
    tint.color_ramp.elements[0].position = 0.22
    tint.color_ramp.elements[0].color = L.lin(dark)
    tint.color_ramp.elements[1].position = 0.78
    tint.color_ramp.elements[1].color = L.lin(light)
    links.new(grain.outputs["Fac"], tint.inputs["Fac"])
    links.new(tint.outputs["Color"], shader.inputs["Base Color"])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.23
    bump.inputs["Distance"].default_value = bump_distance
    links.new(grain.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    return material


def make_materials():
    floor_oak = [
        L.wood("Floor oak " + light, grain="X", light=light, mid=mid, dark=dark,
               space="world", roughness=0.48)
        for light, mid, dark in (
            ("#a68564", "#795739", "#563b28"),
            ("#967654", "#6a4b31", "#4a3222"),
            ("#b08e69", "#815f40", "#5b3e28"),
            ("#a07c57", "#735034", "#503624"),
            ("#987c60", "#705338", "#4d3626"),
        )
    ]
    return {
        "floor_oak": floor_oak,
        "walnut": L.wood("Dark oiled walnut", grain="Z", light="#654533", mid="#3b261a",
                        dark="#21150e", space="world", roughness=0.45),
        "trim": L.wood("Hand polished moulding", grain="X", light="#81563a", mid="#573721",
                      dark="#312016", space="world", roughness=0.33),
        "oak": [L.wood("Old oak " + light, grain="X", light=light, mid=mid, dark=dark,
                       space="world", roughness=0.38) for light, mid, dark in (
                           ("#ae8256", "#785232", "#452d1c"),
                           ("#9a7049", "#69462e", "#402a19"),
                           ("#ba9368", "#825d3c", "#50341f"),
                           ("#aa7a4d", "#735035", "#482d1f"),
                           ("#9d7753", "#73553b", "#463120"))],
        "iron": L.metal("Blackened old iron", color="#403935", roughness=0.42, smudge=0.13),
        "brass": L.metal("Tarnished brass", color="#95764b", roughness=0.46, smudge=0.15),
        "wall": L.plaster("Aged lime plaster", color="#a99b83"),
        "books": [textured("Binding " + light, dark, light, roughness, 210.0, 0.00055)
                  for dark, light, roughness in (
                      ("#351e1d", "#79423b", 0.57), ("#31382c", "#65694c", 0.82),
                      ("#282d38", "#505d6d", 0.80), ("#58402a", "#987550", 0.69),
                      ("#33241b", "#634330", 0.61), ("#584f41", "#a4997d", 0.89),
                      ("#42312c", "#78554d", 0.83), ("#383631", "#5e5a50", 0.72),
                      ("#524629", "#8d794b", 0.80), ("#433e32", "#73674c", 0.85))],
        "paper": textured("Aged fore edges", "#897251", "#b6a281", 0.91, 310.0, 0.0004),
        "foil": textured("Rubbed spine gilding", "#786348", "#ae9366", 0.62, 350.0, 0.00018),
    }


def make_room(m, rng):
    r = FACTS["room_radius_m"]
    h = FACTS["story_height_m"]
    walls = MeshBatch()
    for j in range(112):
        a, b = (math.tau * k / 112 for k in (j, j + 1))
        walls.sector(r, r + 0.22, a, b, -0.12, h * FACTS["shelves"]["count"] + 0.29, segments=1)
    room = walls.make("Circular plaster shell", [m["wall"]])

    floor = MeshBatch()
    floor.box((0, 0, -0.083), (2 * r + 0.5, 2 * r + 0.5, 0.10),
              material=len(m["floor_oak"]))
    board_width = 0.205
    row_count = math.ceil((r + 0.15) / board_width)
    for row in range(-row_count, row_count + 1):
        y = row * board_width
        limit = math.sqrt(max(0.0, (r + 0.15) ** 2 - y * y))
        x = -limit
        length = min(limit * 2, rng.uniform(0.45, 2.35))
        while x + 0.01 < limit:
            end = min(limit, x + length)
            floor.box(((x + end) * 0.5, y, -0.012),
                      (end - x - 0.006, board_width - 0.005, 0.024),
                      material=rng.randrange(len(m["floor_oak"])))
            x = end
            length = rng.uniform(1.10, 3.05)
    return room, floor.make("Staggered oak floor", [*m["floor_oak"], m["walnut"]], 0.0013)


def make_shelves(m, rng):
    h = FACTS["story_height_m"]
    front, back = (FACTS[key] for key in ("shelf_front_m", "shelf_back_m"))
    n = FACTS["bays_per_story"]
    rows = FACTS["rows_per_bay"]
    story_objects = []
    books = MeshBatch()
    paper = len(m["books"])
    foil = paper + 1
    tier_height = 0.426

    for level in range(FACTS["shelves"]["count"]):
        z0 = level * h
        cases = MeshBatch()
        for bay in range(n):
            a = bay * math.tau / n
            b = (bay + 1) * math.tau / n
            cases.sector(back - 0.054, back, a, b, z0 + 0.10, h - 0.17)
            for width, depth, z, height in ((0.0095, 0.11, 0.10, h - 0.21),
                                             (0.0125, 0.15, 0.13, 0.17),
                                             (0.0130, 0.15, h - 0.32, 0.15)):
                cases.sector(front - depth, back, a - width, a + width, z0 + z, height, 1, 2)
            for inner, high, thickness in ((front - 0.055, 0.08, 0.075),
                                            (front - 0.07, h - 0.21, 0.062),
                                            (front - 0.115, h - 0.133, 0.065),
                                            (front - 0.13, h - 0.068, 0.068)):
                cases.sector(inner, back, a, b, z0 + high, thickness, 1)
            for row in range(rows + 1):
                shelf_z = z0 + 0.237 + row * tier_height
                cases.sector(front - 0.014, back, a + 0.008, b - 0.008, shelf_z - 0.037, 0.037, 1)
                if row == rows:
                    continue
                run = a + 0.012 + rng.uniform(0.000, 0.018)
                end = b - 0.013 - rng.uniform(0.000, 0.019)
                family = rng.randrange(paper)
                family_left = 0
                family_height = 0.29
                while run < end - 0.005:
                    if family_left == 0 and rng.random() < 0.17:
                        family_left = rng.randint(3, 7)
                        family = rng.randrange(paper)
                        family_height = rng.uniform(0.255, 0.365)
                    width = rng.uniform(0.030, 0.068)
                    radius = front + rng.uniform(0.010, 0.062)
                    if run + width / radius > end:
                        break
                    angle = run + width * 0.5 / radius
                    depth = rng.uniform(0.135, 0.285)
                    if family_left:
                        height = family_height + rng.uniform(-0.009, 0.009)
                        color = family
                        family_left -= 1
                    else:
                        height = rng.uniform(0.178, 0.369)
                        color = rng.randrange(paper)
                    c, s = math.cos(angle), math.sin(angle)
                    half_width = width * 0.5
                    spine_rounding = min(0.005, width * 0.14)
                    profile = [
                        (spine_rounding, -half_width),
                        (depth, -half_width),
                        (depth, half_width),
                        (spine_rounding, half_width),
                        (0.0, half_width * 0.56),
                        (0.0, -half_width * 0.56),
                    ]
                    lower = [((radius + u) * c - v * s, (radius + u) * s + v * c, shelf_z)
                             for u, v in profile]
                    books.prism(lower, [(x, y, z + height) for x, y, z in lower], color)
                    books.box(point(radius + depth * 0.54, angle, shelf_z + height + 0.0008),
                              (depth * 0.81, width * 0.77, 0.0016), angle, paper)
                    if rng.random() < 0.73:
                        for fraction in (0.13, 0.20, 0.68, 0.86):
                            books.box(point(radius - 0.0011, angle, shelf_z + height * fraction),
                                      (0.0025, width * 0.82, 0.0034), angle, foil)
                        if rng.random() < 0.70:
                            for line in range(rng.randint(2, 4)):
                                books.box(point(radius - 0.0012, angle,
                                                shelf_z + height * 0.74 + line * 0.006),
                                          (0.0025, width * rng.uniform(0.28, 0.68), 0.0017), angle, foil)
                    run += (width + rng.uniform(0.0018, 0.0066)) / radius
                    if rng.random() < 0.035:
                        run += rng.uniform(0.005, 0.014)
        story_objects.append(cases.make(f"Curved bookcases, story {level + 1}",
                                        [m["walnut"], m["trim"]], 0.005))
    return story_objects, books.make("Leather and cloth volumes", [*m["books"], m["paper"], m["foil"]])


def make_galleries(m, exit_angle):
    h = FACTS["story_height_m"]
    inner = FACTS["gallery_inner_m"]
    outer = FACTS["room_radius_m"]
    carpentry = MeshBatch()
    balusters = []
    grips = []
    forgings = []
    for level in range(1, FACTS["shelves"]["count"]):
        z = level * h
        opening = 0.125 if level == FACTS["shelves"]["count"] - 1 else 0.0
        a, b = exit_angle + opening, exit_angle + math.tau - opening
        grips.append(arc(inner + 0.025, a, b, z + 0.90))
        forgings.append(arc(inner + 0.025, a, b, z + 0.14))
        for j in range(104):
            x, y = (math.tau * k / 104 for k in (j, j + 1))
            carpentry.sector(inner, outer, x, y, z - 0.135, 0.135, segments=2)
            carpentry.sector(inner - 0.040, inner + 0.063, x, y, z - 0.20, 0.065, 1, 2)
            carpentry.sector(inner - 0.047, inner + 0.062, x, y, z - 0.053, 0.053, 1, 2)
        for i in range(151):
            angle = a + (b - a) * i / 150
            balusters.append([point(inner + 0.025, angle, z + dz) for dz in (0.02, 0.91)])
        for i in range(26):
            angle = math.tau * i / 26
            forgings.append([point(inner + 0.14, angle, z - 0.15),
                             point(inner + 0.54, angle, z - 0.33),
                             point(inner + 1.35, angle, z - 0.58)])
    carpentry.make("Gallery decks and carved fascias", [m["walnut"], m["trim"]])
    pipes("Gallery iron balusters", balusters, 0.009, m["iron"], 1)
    pipes("Gallery rails and supporting brackets", forgings, 0.019, m["iron"])
    pipes("Gallery handrails", grips, 0.039, m["trim"])


def make_stair(m):
    f = FACTS
    n = f["treads"]["count"]
    top = (f["shelves"]["count"] - 1) * f["story_height_m"]
    rise = top / n
    a0 = math.radians(f["stair_start_deg"])
    sweep = math.radians(f["stair_sweep_deg"])
    step = sweep / n
    ri, ro = f["tread_inner_m"], f["tread_outer_m"]
    hand = f["stair_rail_height_m"]
    depth = f["tread_depth_m"]
    root = L.link(bpy.data.objects.new("Open spiral stair", None))
    root.location = (*f["stair_center_xy_m"], 0.0)
    treads = []
    for i in range(n):
        tread = MeshBatch()
        a = a0 + step * i
        tread.sector(ri, ro, a + 0.018, a + step - 0.018,
                     rise * (i + 1) - depth, depth, segments=7)
        obj = tread.make(f"Oak tread {i + 1:02d}", [m["oak"][i % len(m["oak"])]], 0.008)
        obj.parent = root
        treads.append(obj)

    exit_angle = a0 + sweep
    bridge_angle = exit_angle + 0.23
    landing_radius = f["gallery_inner_m"] + 0.045
    # The landing begins across the final radial edge and continues as a narrow bridge.
    outline = [point(ri, exit_angle - 0.012, top - 0.13),
               point(ro, exit_angle - 0.012, top - 0.13),
               point(landing_radius, bridge_angle - 0.113, top - 0.13),
               point(landing_radius, bridge_angle + 0.113, top - 0.13),
               point(ro, exit_angle + 0.245, top - 0.13),
               point(ri, exit_angle + 0.245, top - 0.13)]
    deck = MeshBatch()
    deck.prism(outline, [(x, y, top) for x, y, _ in outline])
    landing = deck.make("Upper oak landing and bridge", [m["oak"][2]], 0.009)

    def helix_height(u):
        return rise * min(n, max(0.5, n * u + 0.48))

    def helix(radius, lift):
        return [point(radius, a0 + sweep * u, helix_height(u) + lift)
                for u in np.linspace(0.0, 1.0, 170)]

    stringer_drop = depth + 0.040
    strings = [helix(ri + 0.074, -stringer_drop), helix(ro - 0.107, -stringer_drop)]
    grips = [helix(ri + 0.030, hand), helix(ro - 0.040, hand)]
    lower_rails = [helix(ri + 0.030, 0.18), helix(ro - 0.040, 0.18)]
    verticals = []
    brackets = []
    for i in range(n):
        u = (i + 0.52) / n
        a = a0 + sweep * u
        z = rise * (i + 1)
        rail_z = helix_height(u) + hand
        for r in (ri + 0.030, ro - 0.040):
            verticals.append([point(r, a, z - 0.014), point(r, a, rail_z)])
        brackets.append([point(ri + 0.071, a, z - depth - 0.017),
                         point(ro - 0.107, a, z - depth - 0.017)])

    for r in (ri + 0.074, ro - 0.107):
        x, y, _ = point(r, a0, 0.0)
        strings.append([(x, y, 0.021), point(r, a0 + step * 0.45, rise - 0.09)])
        brackets.append([(x - 0.08, y, 0.017), (x + 0.08, y, 0.017)])
    bridge_girders = MeshBatch()
    for edge_start, edge_end in ((outline[1], outline[2]), (outline[4], outline[3])):
        x0, y0, _ = edge_start
        x1, y1, _ = edge_end
        grips.append([(x0, y0, top + hand), (x1, y1, top + hand)])
        lower_rails.append([(x0, y0, top + 0.18), (x1, y1, top + 0.18)])
        girder_length = math.hypot(x1 - x0, y1 - y0)
        bridge_girders.box(((x0 + x1) / 2, (y0 + y1) / 2, top - 0.26),
                           (girder_length, 0.085, 0.28),
                           math.atan2(y1 - y0, x1 - x0))
        for i in range(13):
            u = i / 12
            x, y = (1 - u) * x0 + u * x1, (1 - u) * y0 + u * y1
            verticals.append([(x, y, top + 0.012), (x, y, top + hand)])
    bridge_girders.make("Iron bridge girders", [m["iron"]], 0.004).parent = root
    for name, paths, radius, material in (
        ("Twin helical stringers", strings, 0.044, m["iron"]),
        ("Underside tread brackets", brackets, 0.017, m["iron"]),
        ("Slender staircase balusters", verticals, 0.012, m["iron"]),
        ("Stair guard rails", lower_rails, 0.009, m["iron"]),
        ("Polished helical handrails", grips, 0.029, m["trim"]),
    ):
        pipes(name, paths, radius, material).parent = root
    return root, treads, landing, bridge_angle


def make_roof(m):
    radius = FACTS["room_radius_m"]
    spring = FACTS["shelves"]["count"] * FACTS["story_height_m"] + 0.27
    rise = FACTS["roof_rise_m"]
    count = FACTS["roof_sectors"]

    def dome(a, u):
        return point(radius * math.sin(u), a, spring + rise * math.cos(u))

    divisions = (0.073, 0.27, 0.48, 0.70, 0.91, 1.13, 1.34, math.pi / 2)
    glass = bpy.data.materials.new("Slightly uneven old roof glass")
    glass.use_nodes = True
    nodes, links = glass.node_tree.nodes, glass.node_tree.links
    clear = nodes.new("ShaderNodeBsdfTransparent")
    clear.inputs["Color"].default_value = (0.89, 0.94, 0.95, 1)
    reflection = nodes.new("ShaderNodeBsdfGlossy")
    reflection.inputs["Color"].default_value = (0.89, 0.93, 0.95, 1)
    reflection.inputs["Roughness"].default_value = 0.13
    mix = nodes.new("ShaderNodeMixShader")
    fresnel = nodes.new("ShaderNodeFresnel")
    fresnel.inputs["IOR"].default_value = 1.24
    links.new(fresnel.outputs[0], mix.inputs[0])
    links.new(clear.outputs[0], mix.inputs[1])
    links.new(reflection.outputs[0], mix.inputs[2])
    # Let direct sunlight reach the interior through the clear panes.
    shadow = nodes.new("ShaderNodeLightPath")
    surface = nodes.new("ShaderNodeMixShader")
    links.new(shadow.outputs["Is Shadow Ray"], surface.inputs[0])
    links.new(mix.outputs[0], surface.inputs[1])
    links.new(clear.outputs[0], surface.inputs[2])
    links.new(surface.outputs[0], nodes.get("Material Output").inputs["Surface"])

    panes = MeshBatch()
    ribs = []
    for j in range(count):
        a, b = (math.tau * i / count for i in (j, j + 1))
        ribs.append([dome(a, u) for u in np.linspace(divisions[0], divisions[-1], 36)])
        for low, high in zip(divisions, divisions[1:]):
            for k in range(3):
                u = low + (high - low) * k / 3
                v = low + (high - low) * (k + 1) / 3
                for l in range(3):
                    p, q = (a + (b - a) * i / 3 for i in (l, l + 1))
                    panes.face([dome(p, u), dome(p, v), dome(q, v), dome(q, u)])
        panes.face([(0, 0, spring + rise), dome(a, divisions[0]), dome(b, divisions[0])])
    roof = panes.make("Circular glazed roof", [glass])
    ribs_obj = pipes("Radial iron roof ribs", ribs, 0.042, m["iron"])
    ribs_obj.parent = roof
    rings = [arc(radius * math.sin(u), 0, math.tau, spring + rise * math.cos(u), 144)
             for u in divisions]
    pipes("Circular glazing bars", rings, 0.026, m["iron"]).parent = roof
    cornice = MeshBatch()
    for j in range(96):
        a, b = (math.tau * i / 96 for i in (j, j + 1))
        cornice.sector(radius - 0.24, radius + 0.04, a, b, spring - 0.20, 0.18, segments=2)
        cornice.sector(radius - 0.29, radius + 0.04, a, b, spring - 0.040, 0.058, 1, 2)
    cornice.make("Dome springing cornice", [m["walnut"], m["trim"]])
    return roof


def light(name, kind, location, target, color, power):
    data = bpy.data.lights.new(name, kind)
    data.color = color
    data.energy = power
    obj = L.link(bpy.data.objects.new(name, data))
    obj.location = location
    L.look_at(obj, target)
    return data


def atmosphere():
    scene = bpy.context.scene
    L.outdoor(sun_elevation=54.0, sun_azimuth=120.0, sun_power=0.0, sky_strength=0.17, haze=2.0)
    scene.view_settings.exposure = 0.10

    entry, aim = FACTS["sun_entry_m"], FACTS["sun_target_m"]
    sun = light("Sunlight through the west glazing", "SUN", entry, aim,
                (1.0, 0.72, 0.45), 8.0)
    sun.angle = math.radians(0.35)
    for name, location, target, rgb, power, size in (
        ("Soft daylight beneath the dome", (0.0, -1.4, 9.4), (0, 2.0, 2.8),
         (0.94, 0.96, 1.0), 175, 7.0),
        ("Diffuse light on the rear shelves", (0, 1.0, 7.35), (0, 8.2, 3.7),
         (0.92, 0.95, 1.0), 360, 5.2),
        ("Reflected daylight at gallery level", (4.1, -2.7, 4.2), (-5.5, 3.8, 2.4),
         (1.0, 0.90, 0.80), 185, 5.3),
        ("Floor and staircase bounce", (-2.4, -4.6, 2.25), (0.0, 0.0, 2.8),
         (1.0, 0.90, 0.80), 180, 3.9),
    ):
        source = light(name, "AREA", location, target, rgb, power)
        source.shape = "DISK"
        source.size = size

    haze = bpy.data.materials.new("Fine suspended dust")
    haze.use_nodes = True
    nodes, links = haze.node_tree.nodes, haze.node_tree.links
    out = nodes.get("Material Output")
    nodes.remove(nodes.get("Principled BSDF"))
    scatter = nodes.new("ShaderNodeVolumeScatter")
    scatter.inputs["Color"].default_value = (0.85, 0.79, 0.69, 1.0)
    scatter.inputs["Anisotropy"].default_value = 0.29
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1.25
    noise.inputs["Detail"].default_value = 2.0
    links.new(nodes.new("ShaderNodeTexCoord").outputs["Object"], noise.inputs["Vector"])
    density = nodes.new("ShaderNodeMapRange")
    density.inputs["To Min"].default_value = 0.002
    density.inputs["To Max"].default_value = 0.012
    links.new(noise.outputs["Fac"], density.inputs["Value"])
    links.new(density.outputs["Result"], scatter.inputs["Density"])
    links.new(scatter.outputs[0], out.inputs["Volume"])
    air = MeshBatch()
    air.box((0.0, 0.0, 5.32), (17.24, 17.24, 10.62))
    air.make("Quiet dusty air inside the rotunda", [haze])


def build_scene():
    random.seed(SEED)
    rng = random.Random(SEED)
    materials = make_materials()
    room, floor = make_room(materials, rng)
    shelves, books = make_shelves(materials, rng)
    stair, treads, landing, exit_angle = make_stair(materials)
    make_galleries(materials, exit_angle)
    roof = make_roof(materials)
    atmosphere()
    cam = L.camera("cam_main", FACTS["camera_location_m"], FACTS["camera_target_m"],
                   lens=FACTS["camera_lens_mm"], fstop=11.0, focus=(0.0, 0.3, 3.25))
    bpy.context.scene.camera = cam
    return {"room": room, "floor": floor, "shelves": shelves, "books": books,
            "stair": stair, "treads": treads, "landing": landing, "roof": roof,
            "cam_main": cam}


def synth_audio(events, t0, t1, sr=48000):
    return np.zeros(max(0, round((t1 - t0) * sr)), dtype=np.float32)


ITEMS = [
    {"type": "text", "draft": 0,
     "text": f"The floor-level view looks up into an old circular library. "
             f"Curved walnut bookshelves wrap around all {FACTS['shelves']['count']} stories."},
    {"type": "image", "camera": "cam_main", "t": 0.0, "res": 1280,
     "samples": 128, "aspect": "4:3"},
    {"type": "text", "draft": 1,
     "text": f"The central spiral staircase has exactly {FACTS['treads']['count']} oak steps "
             f"and rises to the upper gallery. Warm sunlight enters through the round glass roof."},
]
