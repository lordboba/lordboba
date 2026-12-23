#!/usr/bin/env python3
"""Lord Boba in 3D: models the profile picture in Blender and renders one loop per mood.
fluid.py works out how he moves and how the tea and pearls slosh; this draws it.

    pip install bpy pillow
    python model.py thrilled --out frames          # every frame of one mood
    python model.py focused --out frames --only 0  # a single frame
    python model.py focused --face locked          # one of his changing expressions, on its own

When he is focused his face keeps changing, so the cup is rendered without one and each face in FACES is a
separate see-through layer, which card.py lays on top.
"""
import argparse, math, os, sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fluid import CUP_H, LEVEL, SECONDS, cup_r, motion, simulate, surface, times

TAU = 2 * math.pi
W, H = 480, 560                      # one frame, twice its size on the card
SHELL = 0.055                        # the clear cup sits this far outside the tea


def rgb(code):
    """#hex to the linear color Blender works in."""
    c = [int(code[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return (*[v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c], 1)


# ------------------------------------------------------------------ materials
def material(name, color, rough=0.35, **more):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = rgb(color)
    p.inputs["Roughness"].default_value = rough
    for key, value in more.items():
        p.inputs[key.replace("_", " ")].default_value = value
    return m


def tea():
    """Milk tea: cream in the middle, brown sugar running down from the rim and pooled at the bottom."""
    m = material("tea", "#f7e7ca", 0.45, Subsurface_Weight=0.15, Subsurface_Scale=0.12)
    t = m.node_tree
    new, link = t.nodes.new, t.links.new
    pos, split = new("ShaderNodeAttribute"), new("ShaderNodeSeparateXYZ")
    pos.attribute_name = "rest"                      # where this bit of tea sits when still, so the pattern sloshes too
    stretch, noise = new("ShaderNodeMapping"), new("ShaderNodeTexNoise")
    stretch.inputs["Scale"].default_value = (1.7, 1.7, 0.7)
    noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value = 1.5, 1.5
    link(pos.outputs["Vector"], split.inputs[0])
    link(pos.outputs["Vector"], stretch.inputs[0])
    link(stretch.outputs[0], noise.inputs["Vector"])
    wave, add, ramp = new("ShaderNodeMath"), new("ShaderNodeMath"), new("ShaderNodeValToRGB")
    wave.operation, wave.inputs[1].default_value, wave.inputs[2].default_value = "MULTIPLY_ADD", 1.1, -0.55
    link(noise.outputs[0], wave.inputs[0])
    link(split.outputs["Z"], add.inputs[0])
    link(wave.outputs[0], add.inputs[1])
    scale = new("ShaderNodeMath")
    scale.operation, scale.inputs[1].default_value = "DIVIDE", LEVEL * 1.06
    link(add.outputs[0], scale.inputs[0])
    link(scale.outputs[0], ramp.inputs[0])
    stops = [(0.0, "#8a3d17"), (0.2, "#d07a3a"), (0.4, "#ffcf92"), (0.56, "#fff3da"), (0.78, "#ffe6bd"), (0.97, "#cf7c42")]
    ramp.color_ramp.interpolation = "EASE"
    while len(ramp.color_ramp.elements) < len(stops):
        ramp.color_ramp.elements.new(0.5)
    for e, (at, c) in zip(ramp.color_ramp.elements, stops):
        e.position, e.color = at, rgb(c)
    skin = t.nodes["Principled BSDF"]
    link(ramp.outputs[0], skin.inputs["Base Color"])
    link(ramp.outputs[0], skin.inputs["Emission Color"])          # a little glow, against the crown's shade
    skin.inputs["Emission Strength"].default_value = 0.22
    return m


def clear():
    """Clear plastic without refraction: see-through, with a sharp reflection on top."""
    m = bpy.data.materials.new("clear")
    m.use_nodes = True
    t = m.node_tree
    t.nodes.clear()
    out, mix = t.nodes.new("ShaderNodeOutputMaterial"), t.nodes.new("ShaderNodeMixShader")
    see, shine, edge = (t.nodes.new("ShaderNodeBsdf" + k) for k in ("Transparent", "Glossy", "Transparent"))
    shine.inputs["Roughness"].default_value = 0.06
    t.nodes.remove(edge)
    fresnel = t.nodes.new("ShaderNodeFresnel")
    fresnel.inputs[0].default_value = 1.22
    t.links.new(fresnel.outputs[0], mix.inputs[0])
    t.links.new(see.outputs[0], mix.inputs[1])
    t.links.new(shine.outputs[0], mix.inputs[2])
    t.links.new(mix.outputs[0], out.inputs[0])
    return m


# ------------------------------------------------------------------ shapes
def mesh(name, verts, faces, mat, parent, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    if smooth:
        me.shade_smooth()
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    ob.parent = parent
    bpy.context.collection.objects.link(ob)
    return ob


def lathe(name, profile, mat, parent, n=128):
    """Spin (radius, height) points around the middle."""
    verts = [(r * math.cos(i / n * TAU), r * math.sin(i / n * TAU), z) for r, z in profile for i in range(n)]
    faces = [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i)
             for j in range(len(profile) - 1) for i in range(n)]
    return mesh(name, verts, faces, mat, parent)


def ball(name, at, r, mat, parent, squash=1):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=40, ring_count=24, radius=r)
    ob = bpy.context.object
    ob.name, ob.parent, ob.location, ob.scale = name, parent, at, (1, 1, squash)
    ob.data.shade_smooth()
    ob.data.materials.append(mat)
    return ob


def empty(name, parent=None, at=(0, 0, 0)):
    ob = bpy.data.objects.new(name, None)
    ob.parent, ob.location = parent, at
    bpy.context.collection.objects.link(ob)
    return ob


def vessel(grow, top, curve=0.14):
    """The cup's profile, `grow` outside the tea, with a rounded foot."""
    foot = [(cup_r(0) + grow - curve + curve * math.sin(a), curve - grow - curve * math.cos(a))
            for a in (i / 10 * math.pi / 2 for i in range(11))]
    return [(0.001, -grow)] + foot + [(cup_r(z) + grow, z) for z in (curve + (top - curve) * i / 12 for i in range(1, 13))]


def stroke(points, r, mat, parent, out=0.0):
    """A brush stroke laid on the front of the cup: x across, z up."""
    cu = bpy.data.curves.new("stroke", "CURVE")
    cu.dimensions, cu.bevel_depth, cu.bevel_resolution = "3D", r, 6
    line = cu.splines.new("POLY")
    line.points.add(len(points) - 1)
    spots = [on_cup(x, z, out) for x, z in points]
    for p, at in zip(line.points, spots):
        p.co = (*at, 1)
    cu.materials.append(mat)
    ob = bpy.data.objects.new("stroke", cu)
    ob.parent = parent
    bpy.context.collection.objects.link(ob)
    for at in (spots[0], spots[-1]):
        ball("cap", at, r, mat, parent)


def on_cup(x, z, out=0.0):
    r = cup_r(z) + SHELL + out
    return (x, -math.sqrt(r * r - x * x), z)


def arc(cx, cz, w, h, n=16):
    """A shallow curve, w to each side; h above 0 is a smile, below 0 a frown."""
    return [(cx + w * t, cz - h * (1 - t * t)) for t in (i / n * 2 - 1 for i in range(n + 1))]


def patch(points, mat, parent, out=0.012):
    """A filled shape laid on the cup, drawn around its middle."""
    n, rings = len(points), 6
    cx, cz = (sum(p[k] for p in points) / n for k in (0, 1))
    verts = [on_cup(cx + (x - cx) * j / rings, cz + (z - cz) * j / rings, out) for j in range(1, rings + 1) for x, z in points]
    verts.append(on_cup(cx, cz, out))
    faces = [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(rings - 1) for i in range(n)]
    faces += [(len(verts) - 1, (i + 1) % n, i) for i in range(n)]
    return mesh("patch", verts, faces, mat, parent)


def oval(cx, cz, w, h, n=48, power=2):
    """An ellipse; a higher power makes it squarer."""
    bend = lambda v: math.copysign(abs(v) ** (2 / power), v)
    return [(cx + w * bend(math.cos(i / n * TAU)), cz + h * bend(math.sin(i / n * TAU))) for i in range(n)]


def grin(cx, top, w, h, mat, ink, parent, tongue=None):
    """A wide open mouth with a flat top."""
    mouth = [(cx + w * math.cos(a), top + (h * math.sin(a) if math.sin(a) < 0 else 0)) for a in (i / 48 * TAU for i in range(48))]
    patch(mouth, mat, parent)
    if tongue:
        patch(oval(cx, top - h * 0.72, w * 0.5, h * 0.2), tongue, parent, 0.02)
    stroke(mouth + mouth[:1], 0.024, ink, parent, 0.012)


def locked(parent, ink, glint):
    """Brows down, staring straight ahead."""
    for side in (-1, 1):
        x = side * 0.25
        patch(oval(x, 1.29, 0.075, 0.095), ink, parent, 0.02)
        ball("glint", on_cup(x + 0.028, 1.33, 0.03), 0.024, glint, parent)
        stroke([(side * 0.12, 1.385), (side * 0.41, 1.485)], 0.036, ink, parent, 0.02)
    stroke([(-0.1, 1.09), (0.1, 1.09)], 0.029, ink, parent)


def coding(parent, ink, glint):
    """Round glasses lit by a screen, eyes running along the lines. The eyes are what moves."""
    lens = material("lens", "#a9e4ff", 0.1, Emission_Color=rgb("#8fdcff"), Emission_Strength=0.35)
    eyes = empty("eyes", parent)
    for side in (-1, 1):
        x = side * 0.25
        patch(oval(x, 1.31, 0.185, 0.185), lens, parent, 0.02)
        rim = oval(x, 1.31, 0.185, 0.185)
        stroke(rim + rim[:1], 0.026, ink, parent, 0.03)
        patch(oval(x, 1.31, 0.055, 0.075), ink, eyes, 0.03)
        stroke([(side * 0.435, 1.33), (side * 0.6, 1.37)], 0.022, ink, parent, 0.02)
    stroke([(-0.075, 1.335), (0, 1.355), (0.075, 1.335)], 0.024, ink, parent, 0.03)
    stroke(arc(0.02, 1.055, 0.07, 0.03), 0.027, ink, parent)
    return eyes


def building(parent, ink, glint):
    """Stars in his eyes and a huge grin."""
    gold = material("spark", "#ffd21f", 0.25, Emission_Color=rgb("#ffb800"), Emission_Strength=0.25)
    for side in (-1, 1):
        star = [(side * 0.27 + 0.165 * (1 if k % 2 == 0 else 0.5) * math.sin(k * TAU / 10),
                 1.33 + 0.165 * (1 if k % 2 == 0 else 0.5) * math.cos(k * TAU / 10)) for k in range(10)]
        patch(star, gold, parent, 0.02)
        stroke(star + star[:1], 0.022, ink, parent, 0.02)
    grin(0, 1.12, 0.19, 0.2, material("inside", "#7d2226", 0.5), ink, parent, material("tongue", "#ff8d94", 0.4))


def shades(parent, ink, glint):
    """Sunglasses and half a smile."""
    dark = material("shades", "#17131c", 0.07, Coat_Weight=1)
    for side in (-1, 1):
        x = side * 0.245
        lens = [(px + side * 0.03 * (pz - 1.32) / 0.135, pz) for px, pz in oval(x, 1.32, 0.205, 0.135, power=3.4)]
        patch(lens, dark, parent, 0.045)
        stroke(lens + lens[:1], 0.026, ink, parent, 0.04)
        for k, thick in ((-0.045, 0.016), (0.02, 0.009)):             # light catching the lens
            stroke([(x + k - 0.035, 1.27), (x + k + 0.035, 1.38)], thick, glint, parent, 0.05)
        stroke([(side * 0.46, 1.4), (side * 0.62, 1.42)], 0.026, ink, parent, 0.03)
    stroke([(-0.06, 1.41), (0.06, 1.41)], 0.03, ink, parent, 0.04)
    stroke([(-0.1 + 0.26 * t, 1.055 + 0.085 * t ** 2.4) for t in (i / 16 for i in range(17))], 0.029, ink, parent)


FACES = {"locked": locked, "coding": coding, "building": building, "shades": shades}


def face(mood, parent):
    ink = material("ink", "#120c0a", 0.3)
    glint = material("glint", "#ffffff", 0.2, Emission_Color=(1, 1, 1, 1), Emission_Strength=0.6)
    eye_x, eye_z, mouth_z = 0.285, 1.33, 1.09
    for side in (-1, 1):
        x = side * eye_x
        if mood == "thrilled":                       # the profile picture's own ^ ^
            stroke([(x - 0.125, eye_z - 0.075), (x - 0.06, eye_z + 0.01), (x, eye_z + 0.075), (x + 0.06, eye_z + 0.01),
                    (x + 0.125, eye_z - 0.075)], 0.031, ink, parent)
        elif mood == "napping":
            stroke(arc(x, eye_z, 0.13, 0.07), 0.029, ink, parent)
        else:                                        # open eyes, looking somewhere
            r = 0.115 if mood == "curious" else 0.095
            eye = ball("eye", on_cup(x, eye_z, -0.015), r, ink, parent, 1.15)
            eye.scale[1] = 0.35
            eye.rotation_euler[2] = math.asin(x / (cup_r(eye_z) + SHELL))
            dx, dz = (0.03, 0.045) if mood == "curious" else (-0.032, 0.045)
            ball("glint", on_cup(x + dx, eye_z + dz, 0.022), r * 0.3, glint, parent)
    if mood == "thrilled":                           # mouth open
        mouth = [(0.15 * math.cos(a), mouth_z + 0.045 + (0.17 if math.sin(a) < 0 else 0.0) * math.sin(a))
                 for a in (i / 40 * TAU for i in range(40))]
        verts = [on_cup(x, z, 0.012) for x, z in mouth] + [on_cup(0, mouth_z - 0.02, 0.012)]
        mesh("mouth", verts, [(i, (i + 1) % 40, 40) for i in range(40)], material("inside", "#7d2226", 0.5), parent)
        stroke(mouth + mouth[:1], 0.024, ink, parent)
    elif mood == "curious":
        stroke([(0.05 * math.cos(a), mouth_z + 0.06 * math.sin(a)) for a in (i / 24 * TAU for i in range(25))], 0.026, ink, parent)
    else:
        w = {"napping": 0.08, "daydreaming": 0.1}[mood]
        stroke(arc(0, mouth_z + 0.03, w, 0.085 * w / 0.14), 0.029, ink, parent)


class Tea:
    """The milk tea: a mesh whose top is wherever the simulation says the surface is."""
    n, up, across = 128, 26, 10

    def __init__(self, parent):
        n, rings = self.n, 6 + self.up + self.across
        self.a = np.arange(n) / n * TAU
        verts = np.zeros((rings * n + 2, 3))
        faces = [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(rings - 1) for i in range(n)]
        faces += [(rings * n, (i + 1) % n, i) for i in range(n)]
        faces += [(rings * n + 1, (rings - 1) * n + i, (rings - 1) * n + (i + 1) % n) for i in range(n)]
        self.ob = mesh("tea", verts.tolist(), faces, tea(), parent)
        self.ob.data.attributes.new("rest", "FLOAT_VECTOR", "POINT")

    def shape(self, state):
        a, curve, at, was = self.a, 0.14, [], []
        def ring(r, z, r0, z0):
            at.append(np.stack([r * np.cos(a), r * np.sin(a), z + 0 * a], 1))
            b = a - state["spin"]
            was.append(np.stack([r0 * np.cos(b), r0 * np.sin(b), z0 + 0 * a], 1))
        for k in range(6):
            q = k / 5 * math.pi / 2
            r, z = cup_r(0) - curve + curve * math.sin(q), curve - curve * math.cos(q)
            ring(r, z, r, z)
        edge = LEVEL + surface(state, np.full(self.n, cup_r(LEVEL)), a)
        for k in range(1, self.up + 1):
            f = k / self.up
            z, z0 = curve + (edge - curve) * f, curve + (LEVEL - curve) * f
            ring(cup_r(z), z, cup_r(z0), z0)
        for k in range(1, self.across + 1):          # the top gets lighter towards the middle, like foam
            f = 1 - k / (self.across + 1)
            ring(cup_r(edge) * f, LEVEL + surface(state, np.full(self.n, cup_r(LEVEL) * f), a), cup_r(LEVEL) * f, LEVEL * (0.8 + 0.2 * f ** 4))
        mid = LEVEL + float(surface(state, np.zeros(1), np.zeros(1))[0])
        at.append([[0, 0, 0], [0, 0, mid]])
        was.append([[0, 0, 0], [0, 0, LEVEL * 0.8]])
        me = self.ob.data
        me.vertices.foreach_set("co", np.concatenate(at).astype("f").ravel())
        me.attributes["rest"].data.foreach_set("vector", np.concatenate(was).astype("f").ravel())
        me.update()


def crown(parent):
    gold = material("gold", "#ffc800", 0.24, Metallic=0.42, Coat_Weight=0.6, Coat_Roughness=0.08)
    base, tall, low, n, m = 0.98, 1.1, 0.34, 360, 14
    top = lambda a: low + (tall - low) * (1 - min(abs((a * 5 / TAU + 0.5) % 1 - 0.5) * 2, 1)) ** 1.15
    flare = lambda z: base + 0.19 * (z / tall) ** 1.2
    spin = lambda r, a, z: (r * math.sin(a), -r * math.cos(a), z)        # angle 0 faces the camera
    verts = [spin(flare(top(i / n * TAU) * j / m), i / n * TAU, top(i / n * TAU) * j / m) for j in range(m + 1) for i in range(n)]
    faces = [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(m) for i in range(n)]
    wall = mesh("wall", verts, faces, gold, parent)
    thick = wall.modifiers.new("thick", "SOLIDIFY")
    thick.thickness, thick.offset = 0.09, 0
    soft = wall.modifiers.new("soft", "BEVEL")
    soft.width, soft.segments, soft.limit_method = 0.025, 3, "ANGLE"
    band = [(base + 0.085 * math.cos(a), 0.0 + 0.1 * math.sin(a)) for a in (i / 24 * TAU for i in range(25))]
    lathe("band", band, gold, parent)
    for i in range(5):
        ball("tip", spin(flare(tall), i * TAU / 5, tall + 0.05), 0.15, gold, parent)
    gems = ["#2f5fe0", "#6cbf3a", "#9b3fd0", "#e0313a", "#2436c8"]
    for i in range(10):                                                  # around the wall, clear of the star
        a = (i + 0.5) * TAU / 10
        gem = material("gem", gems[i % 5], 0.08, Coat_Weight=1)
        ball("gem", spin(flare(0.2) + 0.045, a, 0.21), 0.085, gem, parent)
    red = material("ruby", "#d3121f", 0.35)
    flat = [(0.2 * (1 if k % 2 == 0 else 0.46) * math.sin(k * TAU / 10), 0.2 * (1 if k % 2 == 0 else 0.46) * math.cos(k * TAU / 10)) for k in range(10)]
    seat = empty("seat", parent, spin(flare(0.52) + 0.05, 0, 0.52))
    seat.rotation_euler[0] = math.radians(14)
    mesh("star", [(x, 0, z) for x, z in flat] + [(0, -0.085, 0)], [(k, (k + 1) % 10, 10) for k in range(10)], red, seat, smooth=False)


# ------------------------------------------------------------------ the scene
def light(name, at, size, power, color="#ffffff", aim=(0, 0, 1.3)):
    from mathutils import Vector
    data = bpy.data.lights.new(name, "AREA")
    data.shape, data.size, data.size_y, data.energy = "RECTANGLE", size[0], size[1], power
    data.color = rgb(color)[:3]
    ob = bpy.data.objects.new(name, data)
    ob.location = at
    ob.rotation_euler = (Vector(aim) - Vector(at)).to_track_quat("-Z", "Y").to_euler()
    bpy.context.collection.objects.link(ob)


def build(mood, sizes, samples, scale, only_face=None):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.engine, s.cycles.device, s.cycles.samples = "CYCLES", "CPU", samples
    s.cycles.use_denoising, s.cycles.max_bounces, s.cycles.transparent_max_bounces = True, 5, 12
    s.render.use_persistent_data = True
    s.render.film_transparent = True
    s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = W, H, scale
    s.render.image_settings.file_format, s.render.image_settings.color_mode = "PNG", "RGBA"
    s.view_settings.view_transform = "Standard"
    s.world = bpy.data.worlds.new("sky")
    s.world.use_nodes = True
    s.world.node_tree.nodes["Background"].inputs[0].default_value = rgb("#dcebf7")
    s.world.node_tree.nodes["Background"].inputs[1].default_value = 0.55

    root = empty("root")
    lean = empty("lean", root)
    body = empty("body", lean)
    drink = Tea(lean)                                # it isn't fixed to the cup, so it doesn't turn with it
    lathe("cup", vessel(SHELL, CUP_H + 0.05), clear(), body)
    boba = material("boba", "#5a2a14", 0.16, Coat_Weight=0.7)
    pearls = [ball("pearl", (0, 0, 0), size, boba, lean) for size in sizes]
    looks, eyes = empty("looks", body), None
    if only_face:
        eyes = FACES[only_face](looks, material("ink", "#120c0a", 0.3), material("glint", "#ffffff", 0.2, Emission_Color=(1, 1, 1, 1), Emission_Strength=0.6))
    elif mood != "focused":
        face(mood, looks)
    head = empty("head", body, (0, 0, CUP_H))
    crown(head)
    hands = [ball("hand", (side * 1.16, -0.12, 0.98), 0.2, boba, lean) for side in (-1, 1)]

    bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 0, -SHELL))
    bpy.context.object.is_shadow_catcher = True

    if only_face:
        worn = set(looks.children_recursive)
        for ob in s.objects:
            ob.hide_render = ob not in worn

    light("key", (-3.2, -4.2, 5.2), (2.6, 2.6), 330, "#fff3e2")
    light("front", (0.6, -7, 1.2), (3, 2), 110, "#fff6ea", (0, 0, 0.9))
    light("strip", (3.4, -3.4, 2.4), (0.5, 3.4), 95)
    light("rim", (1.5, 4.2, 4.2), (3, 1.5), 260, "#cfe6ff")

    cam = bpy.data.cameras.new("cam")
    cam.lens, cam.sensor_fit = 85, "VERTICAL"
    ob = bpy.data.objects.new("cam", cam)
    ob.location, ob.rotation_euler = (0, -15.4, 4.35), (math.radians(80.6), 0, 0)
    bpy.context.collection.objects.link(ob)
    s.camera = ob
    return (root, lean, body, head, hands, drink, pearls), eyes


def pose(p, state, rig, spinning):
    """Put him where motion() says, with the tea and pearls where simulate() says."""
    root, lean, body, head, hands, drink, pearls = rig
    r = math.radians
    root.location[0] = p["x"]
    lean.location[2], lean.rotation_euler = p["lift"], (r(p["pitch"]), r(p["roll"]), 0)
    wide = 1 / math.sqrt(p["stretch"])
    lean.scale = (wide, wide, p["stretch"])
    body.rotation_euler[2] = r(p["yaw"])
    head.location[2] = CUP_H + p["cap"]
    drink.shape(state)
    for ob, (a, z) in zip(pearls, state["pearls"]):
        d = cup_r(z) - 0.05
        ob.location = (d * math.cos(a), d * math.sin(a), z)
    # the hands follow a turn, but not all the way unless he is spinning
    a = r(p["yaw"] * (1 if spinning else 0.6))
    for side, hand, up in zip((-1, 1), hands, p["hands"]):
        x, y = side * 1.16, -0.12
        hand.location = (x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a), 0.98 + up)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("mood", choices=SECONDS)
    p.add_argument("--out", default="frames")
    p.add_argument("--face", choices=FACES, help="just this face, for focused")
    p.add_argument("--only", type=int, nargs="*", help="just these frames")
    p.add_argument("--samples", type=int, default=24)
    p.add_argument("--scale", type=int, default=100, help="percent of full size")
    a = p.parse_args()
    track, sizes, _ = simulate(a.mood)
    rig, eyes = build(a.mood, sizes, a.samples, a.scale, a.face)
    if a.mood == "focused":                          # his faces vary, so no pearl may drift behind his mouth
        for k, ob in enumerate(rig[-1]):
            for state, t in zip(track, times(a.mood)):
                off = state["pearls"][k, 0] + math.pi / 2 - math.radians(motion(a.mood, t)["yaw"])
                if state["pearls"][k, 1] > 0.93 and abs((off + math.pi) % TAU - math.pi) < 0.36:
                    ob.hide_render = True
    folder = a.mood + ("-" + a.face if a.face else "")
    for i in range(len(track)) if a.only is None else a.only:
        pose(motion(a.mood, times(a.mood)[i]), track[i], rig, a.mood == "thrilled")
        if eyes:                                     # along a line, back, and along the next, three times a loop
            line = i / len(track) * 3 % 1
            eyes.rotation_euler[2] = math.radians(-4.5 + 9 * (line / 0.8 if line < 0.8 else (1 - line) / 0.2))
        bpy.context.scene.render.filepath = os.path.abspath(os.path.join(a.out, folder, "%02d.png" % i))
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
