"""Builds the Clawd desk scene in Blender (bpy as a module). Units: metres.

build() returns a dict of handles; shots.py animates them.
"""
import math
import os
from pathlib import Path

import bpy
from mathutils import Vector, Matrix

STL = os.environ.get("CLAWD_STL", str(Path(__file__).resolve().parents[2] / "upstream/clawd-mochi/models/clawd_mochi/clawd_mochi_v1.stl"))
MM = 0.001

# Screen geometry (mm, world): window centre and depth, from raycasts of the STL
SCREEN_Z = 29.67 * MM
FRONT_Y = -20 * MM
GLASS_Y = (-20 + 2.4) * MM
ACTIVE = 27.72 * MM   # ST7789 1.54" active area
GLASS = 31.0 * MM


def srgb(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(((v + 0.055) / 1.055) ** 2.4 if v > 0.04045 else v / 12.92 for v in c) + (1.0,)


def node_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    return m, nt, nt.nodes, nt.links, nt.nodes["Principled BSDF"]


def pla_material():
    m, nt, N, L, p = node_mat("PLA")
    p.inputs["Base Color"].default_value = srgb("F26A12")
    p.inputs["Roughness"].default_value = 0.46
    p.inputs["Specular IOR Level"].default_value = 0.45
    # soft printed edges
    # layer lines: 0.2 mm layers, along the print axis (world Y once standing)
    tc = N.new("ShaderNodeTexCoord")
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(tc.outputs["Object"], sep.inputs[0])
    mul = N.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.inputs[1].default_value = 1 / (0.2 * MM) * 2 * math.pi
    L.new(sep.outputs["Y"], mul.inputs[0])
    sn = N.new("ShaderNodeMath"); sn.operation = "SINE"
    L.new(mul.outputs[0], sn.inputs[0])
    noise = N.new("ShaderNodeTexNoise"); noise.inputs["Scale"].default_value = 900; noise.inputs["Detail"].default_value = 2
    L.new(tc.outputs["Object"], noise.inputs["Vector"])
    add = N.new("ShaderNodeMath"); add.operation = "MULTIPLY_ADD"; add.inputs[1].default_value = 0.25
    L.new(noise.outputs["Fac"], add.inputs[0]); L.new(sn.outputs[0], add.inputs[2])
    bump = N.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.35
    bump.inputs["Distance"].default_value = 0.012 * MM
    L.new(add.outputs[0], bump.inputs["Height"])
    L.new(bump.outputs["Normal"], p.inputs["Normal"])
    return m


def screen_material(img):
    m, nt, N, L, p = node_mat("Screen")
    tex = N.new("ShaderNodeTexImage")
    tex.image = img
    tex.interpolation = "Cubic"
    tex.extension = "EXTEND"
    tex.image_user.use_auto_refresh = True
    p.inputs["Base Color"].default_value = (0.004, 0.004, 0.004, 1)
    p.inputs["Roughness"].default_value = 0.08
    p.inputs["Specular IOR Level"].default_value = 0.5
    L.new(tex.outputs["Color"], p.inputs["Emission Color"])
    p.inputs["Emission Strength"].default_value = 1.6
    return m, tex, p


def glass_material():
    m, nt, N, L, p = node_mat("Bezel")
    p.inputs["Base Color"].default_value = (0.006, 0.006, 0.007, 1)
    p.inputs["Roughness"].default_value = 0.07
    return m


def mat_simple(name, col, rough, **kw):
    m, nt, N, L, p = node_mat(name)
    p.inputs["Base Color"].default_value = col
    p.inputs["Roughness"].default_value = rough
    for k, v in kw.items():
        p.inputs[k].default_value = v
    return m


def felt_material():
    m, nt, N, L, p = node_mat("Felt")
    p.inputs["Base Color"].default_value = srgb("3A3836")
    p.inputs["Roughness"].default_value = 0.95
    p.inputs["Specular IOR Level"].default_value = 0.2
    noise = N.new("ShaderNodeTexNoise"); noise.inputs["Scale"].default_value = 2400; noise.inputs["Detail"].default_value = 6
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.3; bump.inputs["Distance"].default_value = 0.2 * MM
    L.new(noise.outputs["Fac"], bump.inputs["Height"]); L.new(bump.outputs["Normal"], p.inputs["Normal"])
    # faint colour variation
    ramp = N.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = srgb("2E2C2B"); ramp.color_ramp.elements[1].color = srgb("4A4744")
    L.new(noise.outputs["Fac"], ramp.inputs[0]); L.new(ramp.outputs[0], p.inputs["Base Color"])
    return m


def wood_material():
    m, nt, N, L, p = node_mat("Wood")
    tc = N.new("ShaderNodeTexCoord")
    mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (2.0, 40.0, 2.0)
    L.new(tc.outputs["Object"], mp.inputs[0])
    wave = N.new("ShaderNodeTexWave"); wave.wave_type = "BANDS"; wave.bands_direction = "Y"
    wave.inputs["Scale"].default_value = 3; wave.inputs["Distortion"].default_value = 9
    wave.inputs["Detail"].default_value = 4; wave.inputs["Detail Scale"].default_value = 1.6
    L.new(mp.outputs[0], wave.inputs["Vector"])
    ramp = N.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = srgb("2A160B"); ramp.color_ramp.elements[1].color = srgb("6B3E21")
    L.new(wave.outputs["Fac"], ramp.inputs[0]); L.new(ramp.outputs[0], p.inputs["Base Color"])
    p.inputs["Roughness"].default_value = 0.38
    return m


def add_box(name, size, loc, mat, bevel=0.0, segs=3):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.active_object
    o.name = name
    o.scale = size
    bpy.ops.object.transform_apply(scale=True)
    if bevel:
        b = o.modifiers.new("bev", "BEVEL"); b.width = bevel; b.segments = segs
        o.data.polygons.foreach_set("use_smooth", [True] * len(o.data.polygons))
    o.data.materials.append(mat)
    return o


def add_plane(name, w, h, loc, rot, mat):
    bpy.ops.mesh.primitive_plane_add(size=1, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    o.scale = (w, h, 1)
    bpy.ops.object.transform_apply(scale=True)
    o.data.materials.append(mat)
    return o


def import_case(pla):
    bpy.ops.wm.stl_import(filepath=STL)
    o = bpy.context.selected_objects[0]
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=0.001)
    bpy.ops.mesh.separate(type="LOOSE")
    bpy.ops.object.mode_set(mode="OBJECT")
    parts = sorted(bpy.context.selected_objects, key=lambda p: -len(p.data.vertices))
    # body has the highest Y in print coordinates
    def ymax(p):
        return max(v.co.y for v in p.data.vertices)
    body = max(parts, key=ymax)
    plate = min(parts, key=ymax)
    # print -> world: x' = x-126, y' = z-20, z' = 138.87-y  (mm), then to metres
    M = Matrix(((1, 0, 0, -126), (0, 0, 1, -20), (0, -1, 0, 138.87), (0, 0, 0, 1)))
    S = Matrix.Scale(MM, 4)
    body.data.transform(S @ M)
    plate.data.transform(S @ M @ Matrix.Translation((0, 49.12, 38)))
    for p in (body, plate):
        p.data.materials.clear()
        p.data.materials.append(pla)
        p.data.polygons.foreach_set("use_smooth", [False] * len(p.data.polygons))
    bpy.ops.object.select_all(action="SELECT")
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.join()
    body.name = "Clawd"
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.dissolve_limited(angle_limit=0.02)
    bpy.ops.object.mode_set(mode="OBJECT")
    b = body.modifiers.new("bev", "BEVEL")
    b.width = 0.4 * MM; b.segments = 2; b.limit_method = "ANGLE"; b.angle_limit = math.radians(40)
    b.harden_normals = True
    body.data.polygons.foreach_set("use_smooth", [True] * len(body.data.polygons))
    return body


def keyboard(parent_loc, cap_mat, n_rows=4, n_cols=15):
    pitch = 19.05 * MM
    caps = []
    for r in range(n_rows):
        for c in range(n_cols - (r == 3) * 3):
            x = parent_loc[0] + (c - n_cols / 2) * pitch + (r * 0.25 * pitch)
            y = parent_loc[1] - r * pitch
            z = parent_loc[2] + 0.004 + r * 0.0018
            caps.append(add_box(f"cap{r}_{c}", (17.6 * MM, 17.6 * MM, 9 * MM), (x, y, z), cap_mat, bevel=1.4 * MM, segs=3))
    return caps


def cable(dark):
    # from the USB slot at the back, down to the desk and away
    cu = bpy.data.curves.new("cable", "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = 1.9 * MM
    cu.bevel_resolution = 4
    sp = cu.splines.new("BEZIER")
    pts = [(0, 21 * MM, 15.2 * MM), (0, 38 * MM, 6 * MM), (12 * MM, 70 * MM, 1.9 * MM), (90 * MM, 160 * MM, 1.9 * MM),
           (60 * MM, 380 * MM, 1.9 * MM)]
    sp.bezier_points.add(len(pts) - 1)
    for bp, p in zip(sp.bezier_points, pts):
        bp.co = p
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    o = bpy.data.objects.new("Cable", cu)
    bpy.context.scene.collection.objects.link(o)
    o.data.materials.append(dark)
    # USB-C plug shell
    add_box("Plug", (8.6 * MM, 7 * MM, 3.2 * MM), (0, 23 * MM, 15.2 * MM), dark, bevel=1.2 * MM)
    return o


def area(name, loc, target, size, energy, color, shape="RECTANGLE", size_y=None):
    L = bpy.data.lights.new(name, "AREA")
    L.shape = shape
    L.size = size
    if size_y:
        L.size_y = size_y
    L.energy = energy
    L.color = color
    o = bpy.data.objects.new(name, L)
    bpy.context.scene.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o


def build(screen_path, res=(1920, 1080), samples=64):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    # CLAWD_DEVICE=OPTIX|CUDA|HIP|METAL renders on the GPU; anything else (or none found) stays on the CPU.
    gpu = os.environ.get("CLAWD_DEVICE", "").upper()
    if gpu and gpu != "CPU":
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = gpu
        prefs.get_devices()
        devs = [d for d in prefs.devices if d.type == gpu]
        for d in prefs.devices:
            d.use = d in devs
        if devs:
            sc.cycles.device = "GPU"
        print("cycles device:", sc.cycles.device, [d.name for d in devs], flush=True)
    sc.cycles.samples = samples
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.04
    sc.cycles.use_denoising = True
    sc.cycles.denoiser = "OPTIX" if sc.cycles.device == "GPU" and gpu == "OPTIX" else "OPENIMAGEDENOISE"
    sc.cycles.max_bounces = 4
    sc.cycles.glossy_bounces = 3
    sc.cycles.transmission_bounces = 2
    sc.cycles.transparent_max_bounces = 2
    sc.cycles.caustics_reflective = sc.cycles.caustics_refractive = False
    sc.cycles.blur_glossy = 1.0
    sc.render.use_persistent_data = True
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    sc.render.fps = 24
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Punchy"
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"

    # world: very dim warm
    w = bpy.data.worlds.new("W")
    sc.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = srgb("1A120E")
    w.node_tree.nodes["Background"].inputs[1].default_value = 0.12

    pla = pla_material()
    clawd = import_case(pla)

    img = bpy.data.images.load(screen_path)
    img.source = "SEQUENCE"
    smat, stex, sprinc = screen_material(img)
    add_plane("Bezel", GLASS, GLASS, (0, GLASS_Y + 0.05 * MM, SCREEN_Z), (math.pi / 2, 0, 0), glass_material())
    scr = add_plane("Screen", ACTIVE, ACTIVE, (0, GLASS_Y, SCREEN_Z), (math.pi / 2, 0, 0), smat)
    # plane UVs: rotated +90 about X so the image reads upright from the front
    for o in (scr,):
        o.parent = clawd
    bpy.data.objects["Bezel"].parent = clawd

    dark = mat_simple("Cable", srgb("1C1A19"), 0.55)
    cable(dark)

    # desk + mat
    add_box("Desk", (2.4, 1.6, 0.03), (0, 0.25, -0.015 - 0.003), wood_material())
    add_box("Mat", (0.9, 0.42, 0.003), (0, 0.06, -0.0015), felt_material(), bevel=1.2 * MM, segs=2)
    # the mat surface is at z=0 (box top) -> lift everything else
    for name in ("Clawd", "Cable", "Plug"):
        bpy.data.objects[name].location.z += 0.0

    caps = keyboard((0.0, -0.11, 0.0), mat_simple("Keycap", srgb("EFEAE2"), 0.5))

    # back wall with a warm LED glow and a monitor silhouette
    wall = add_plane("Wall", 3.0, 1.4, (0, 0.85, 0.6), (math.pi / 2, 0, 0), mat_simple("WallM", srgb("C8622A"), 0.9))
    add_box("Monitor", (0.72, 0.03, 0.42), (0, 0.55, 0.43), mat_simple("MonM", srgb("0B0B0C"), 0.35))
    mon_scr = node_mat("MonScreen")
    mon_scr[4].inputs["Base Color"].default_value = (0, 0, 0, 1)
    mon_scr[4].inputs["Emission Color"].default_value = srgb("1D3A8A")
    mon_scr[4].inputs["Emission Strength"].default_value = 1.2
    add_plane("MonScreen", 0.69, 0.37, (0, 0.534, 0.45), (math.pi / 2, 0, 0), mon_scr[0])
    add_box("Stand", (0.06, 0.06, 0.24), (0, 0.6, 0.12), mat_simple("StandM", srgb("2A2A2C"), 0.3, **{"Metallic": 1.0}))
    # LED strip under the monitor shelf, lighting the wall
    led = area("LED", (0, 0.80, 0.18), (0, 0.85, 0.5), 1.4, 9, (1.0, 0.45, 0.12), size_y=0.02)

    # lights
    key = area("Key", (-0.28, -0.32, 0.30), (0, 0, 0.025), 0.35, 5.5, (1.0, 0.93, 0.85))
    fill = area("Fill", (0.38, -0.20, 0.12), (0, 0, 0.025), 0.5, 1.2, (0.85, 0.9, 1.0))
    rim = area("Rim", (0.18, 0.30, 0.20), (0, 0, 0.03), 0.25, 5, (1.0, 0.7, 0.45))

    cam_data = bpy.data.cameras.new("Cam")
    cam = bpy.data.objects.new("Cam", cam_data)
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam_data.lens = 70
    cam_data.sensor_width = 36
    cam_data.clip_start = 0.005
    cam_data.dof.use_dof = True
    cam_data.dof.aperture_fstop = 4.0
    focus = bpy.data.objects.new("Focus", None)
    sc.collection.objects.link(focus)
    focus.location = (0, -0.02, 0.028)
    cam_data.dof.focus_object = focus

    return dict(scene=sc, clawd=clawd, cam=cam, focus=focus, screen_img=img, screen_tex=stex,
                screen_bsdf=sprinc, key=key, fill=fill, rim=rim, led=led, wall=wall,
                caps=caps)


def look(cam, loc, target):
    cam.location = loc
    cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
