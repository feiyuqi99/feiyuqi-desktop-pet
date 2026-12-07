# Run in Blender 5.2: build the casual model first, then run rig_casual.py in the same session.
# noinspection PyPackageRequirements
import bpy
# noinspection PyPackageRequirements
import bmesh
import math
import os
import tempfile
# noinspection PyPackageRequirements
from mathutils import Vector, Matrix

OUT_DIR = os.path.join(tempfile.gettempdir(), "xiaoju_casual_wip")
os.makedirs(OUT_DIR, exist_ok=True)
TAU = math.tau
PREVIEW = True


# noinspection PyShadowingNames
def srgb(hexstr):
    h = hexstr.lstrip("#")
    vals = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in vals)


# noinspection PyShadowingNames
def mat(name, hexstr, rough=0.62, metallic=0.0, spec=0.2):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        bsdf = m.node_tree.nodes.new("ShaderNodeBsdfPrincipled")
        out = next((n for n in m.node_tree.nodes if n.type == "OUTPUT_MATERIAL"), None)
        if out is None:
            out = m.node_tree.nodes.new("ShaderNodeOutputMaterial")
        m.node_tree.links.new(bsdf.outputs[0], out.inputs["Surface"])
    color = (*srgb(hexstr), 1.0)
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metallic
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = spec
    m.diffuse_color = color
    return m


# noinspection PyShadowingNames
def iris_material():
    m = mat("Iris", "#E8912F", rough=0.34, spec=0.32)
    nodes = m.node_tree.nodes
    links = m.node_tree.links
    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    coord = nodes.new("ShaderNodeTexCoord")
    separate = nodes.new("ShaderNodeSeparateXYZ")
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "EASE"
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (*srgb("#FFD568"), 1.0)
    ramp.color_ramp.elements[1].position = 1.0
    ramp.color_ramp.elements[1].color = (*srgb("#7D361B"), 1.0)
    mid = ramp.color_ramp.elements.new(0.48)
    mid.color = (*srgb("#E88A27"), 1.0)
    links.new(coord.outputs["Generated"], separate.inputs[0])
    links.new(separate.outputs["Z"], ramp.inputs[0])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    return m


# noinspection PyShadowingNames
def clear_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for coll in list(bpy.data.collections):
        bpy.data.collections.remove(coll)
    for action in list(bpy.data.actions):
        if action.name.startswith("Idle"):
            bpy.data.actions.remove(action)
    bpy.data.orphans_purge(do_recursive=True)


# noinspection PyShadowingNames
def new_collection(name):
    coll = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(coll)
    bpy.context.view_layer.active_layer_collection = bpy.context.view_layer.layer_collection.children[coll.name]
    return coll


# noinspection PyShadowingNames
def finish(obj, name, material, smooth=True):
    obj.name = name
    obj.data.name = name
    if material:
        obj.data.materials.append(material)
    if smooth:
        for poly in obj.data.polygons:
            poly.use_smooth = True
    return obj


# noinspection PyShadowingNames
def sphere(name, loc, scale, material, seg=48, ring=24, rot=(0.0, 0.0, 0.0), smooth=True):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=ring, radius=1.0, location=loc)
    obj = bpy.context.active_object
    obj.scale = scale
    if any(rot):
        obj.rotation_euler = rot
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(obj, name, material, smooth)


# noinspection PyShadowingNames
def tapered(name, p1, p2, r1, r2, material, verts=32, bevel=0.006, smooth=True):
    a, b = Vector(p1), Vector(p2)
    vec = b - a
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r1, radius2=r2, depth=vec.length, location=(a + b) / 2)
    obj = bpy.context.active_object
    obj.rotation_euler = vec.to_track_quat("Z", "Y").to_euler()
    if bevel:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width = bevel
        mod.segments = 3
        mod.limit_method = "ANGLE"
    return finish(obj, name, material, smooth)


# noinspection PyShadowingNames,DuplicatedCode
def lathe(name, profile, material, segments=64, y_scale=1.0):
    verts = []
    faces = []
    n = len(profile)
    for r, z in profile:
        for j in range(segments):
            a = TAU * j / segments
            verts.append((r * math.cos(a), r * math.sin(a) * y_scale, z))
    for i in range(n - 1):
        for j in range(segments):
            a = i * segments + j
            b = i * segments + (j + 1) % segments
            c = (i + 1) * segments + (j + 1) % segments
            d = (i + 1) * segments + j
            faces.append((a, b, c, d))
    faces.append(tuple(range(segments - 1, -1, -1)))
    top = (n - 1) * segments
    faces.append(tuple(top + j for j in range(segments)))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return finish(obj, name, material, smooth=True)


# noinspection PyShadowingNames
def strap(name, loc, scale, material, rot=(0.0, 0.0, 0.0)):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
    obj = bpy.context.active_object
    obj.scale = scale
    obj.rotation_euler = rot
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    mod = obj.modifiers.new("Bevel", "BEVEL")
    mod.width = min(scale) * 0.4
    mod.segments = 3
    return finish(obj, name, material, smooth=True)


# noinspection PyShadowingNames
def hair_strand(name, pts, radii, material, flatten=0.5, bevel_res=3):
    y0 = sum(p[1] for p in pts) / len(pts)
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.resolution_u = 12
    cu.twist_mode = "Z_UP"
    spline = cu.splines.new("BEZIER")
    spline.bezier_points.add(len(pts) - 1)
    for i, (p, r) in enumerate(zip(pts, radii)):
        bp = spline.bezier_points[i]
        bp.co = (p[0], p[1] - y0, p[2])
        bp.handle_left_type = "AUTO"
        bp.handle_right_type = "AUTO"
        bp.radius = r
    cu.bevel_depth = 1.0
    cu.bevel_resolution = bevel_res
    cu.use_fill_caps = True
    obj = bpy.data.objects.new(name, cu)
    bpy.context.collection.objects.link(obj)
    obj.location = (0.0, y0, 0.0)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.convert(target="MESH")
    obj = bpy.context.active_object
    obj.scale.y = flatten
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(obj, name, material, smooth=True)


# noinspection PyShadowingNames,DuplicatedCode
def catmull(a, b, c, d, t):
    return 0.5 * ((2 * b) + (-a + c) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (-a + 3 * b - 3 * c + d) * t * t * t)


# noinspection PyShadowingNames,DuplicatedCode
def hair_lock(name, pts, widths, depths, material, normal=(0.0, -1.0, 0.0), steps=7, sides=12):
    points = [Vector(p) for p in pts]
    samples = []
    for i in range(len(points) - 1):
        p0 = points[max(0, i - 1)]
        p1 = points[i]
        p2 = points[i + 1]
        p3 = points[min(len(points) - 1, i + 2)]
        for j in range(steps):
            t = j / steps
            samples.append((
                catmull(p0, p1, p2, p3, t),
                max(0.00015, catmull(widths[max(0, i - 1)], widths[i], widths[i + 1], widths[min(len(points) - 1, i + 2)], t)),
                max(0.00015, catmull(depths[max(0, i - 1)], depths[i], depths[i + 1], depths[min(len(points) - 1, i + 2)], t)),
            ))
    samples.append((points[-1], max(0.00015, widths[-1]), max(0.00015, depths[-1])))
    verts = []
    for i, (p, width, depth) in enumerate(samples):
        tangent = (samples[min(i + 1, len(samples) - 1)][0] - samples[max(0, i - 1)][0]).normalized()
        n = Vector(normal)
        n = (n - tangent * n.dot(tangent)).normalized()
        w = tangent.cross(n).normalized()
        for j in range(sides):
            a = TAU * j / sides
            verts.append(tuple(p + w * (math.cos(a) * width) + n * (math.sin(a) * depth)))
    faces = []
    for i in range(len(samples) - 1):
        for j in range(sides):
            a = i * sides + j
            b = i * sides + (j + 1) % sides
            faces.append((a, b, b + sides, a + sides))
    faces.append(tuple(range(sides - 1, -1, -1)))
    end = (len(samples) - 1) * sides
    faces.append(tuple(end + j for j in range(sides)))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return finish(obj, name, material, smooth=True)


# noinspection PyShadowingNames
def ribbon(name, pts, width_start, width_end, material, u=(1.0, 0.0, 0.0)):
    u = Vector(u).normalized()
    verts = []
    for i, p in enumerate(pts):
        t = i / max(1, len(pts) - 1)
        w = width_start * (1 - t) + width_end * t
        p = Vector(p)
        verts.append(tuple(p - u * (w / 2)))
        verts.append(tuple(p + u * (w / 2)))
    faces = []
    for i in range(len(pts) - 1):
        a = i * 2
        faces.append((a, a + 1, a + 3, a + 2))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    solid = obj.modifiers.new("Solidify", "SOLIDIFY")
    solid.thickness = 0.0016
    solid.offset = 0.0
    bevel = obj.modifiers.new("Bevel", "BEVEL")
    bevel.width = 0.0007
    bevel.segments = 2
    return finish(obj, name, material, smooth=False)


# noinspection PyShadowingNames
def flower(name, center, normal, diameter, petal_w, petal_thick, material, center_mat, count=10):
    center = Vector(center)
    n = Vector(normal).normalized()
    helper = Vector((0.0, 1.0, 0.0)) if abs(n.y) < 0.85 else Vector((1.0, 0.0, 0.0))
    u = (helper - n * helper.dot(n)).normalized()
    v = n.cross(u).normalized()
    petal_len = diameter * 0.28
    radius = diameter * 0.27
    for i in range(count):
        ang = TAU * i / count
        d = (u * math.cos(ang) + v * math.sin(ang)).normalized()
        side = d.cross(n).normalized()
        c = center + d * radius
        boundary = [
            c - d * (petal_len * 0.70) - side * (petal_w * 0.25),
            c - d * (petal_len * 0.05) - side * petal_w,
            c + d * (petal_len * 0.55) - side * (petal_w * 0.52),
            c + d * (petal_len * 1.08),
            c + d * (petal_len * 0.55) + side * (petal_w * 0.52),
            c - d * (petal_len * 0.05) + side * petal_w,
        ]
        ridge = c + n * (petal_thick * 1.8)
        verts = [tuple(p) for p in boundary] + [tuple(ridge)]
        faces = [(j, (j + 1) % 6, 6) for j in range(6)]
        mesh = bpy.data.meshes.new(f"{name}_Petal{i:02d}")
        mesh.from_pydata(verts, [], faces)
        mesh.update()
        obj = bpy.data.objects.new(f"{name}_Petal{i:02d}", mesh)
        bpy.context.collection.objects.link(obj)
        solid = obj.modifiers.new("Solidify", "SOLIDIFY")
        solid.thickness = petal_thick
        solid.offset = 0.0
        finish(obj, f"{name}_Petal{i:02d}", material, smooth=True)
    rot = Matrix((u, v, n)).transposed().to_euler()
    sphere(f"{name}_Center", center + n * 0.002, (diameter * 0.155, diameter * 0.155, petal_thick * 1.3), center_mat, seg=20, ring=10, rot=rot)
    sphere(f"{name}_CenterHi", center + n * (petal_thick * 1.7), (diameter * 0.055, diameter * 0.055, petal_thick * 0.8), mat("Flower_Hi", "#F2A64B"), seg=14, ring=8, rot=rot)


# noinspection PyShadowingNames
def bow(name, center, normal, material):
    center = Vector(center)
    n = Vector(normal).normalized()
    helper = Vector((1.0, 0.0, 0.0)) if abs(n.x) < 0.85 else Vector((0.0, 0.0, 1.0))
    u = (helper - n * helper.dot(n)).normalized()
    v = n.cross(u).normalized()
    for idx, sign in enumerate((-1, 1)):
        local = [
            (0.004 * sign, 0.007, 0.002),
            (0.026 * sign, 0.023, 0.000),
            (0.047 * sign, 0.017, -0.003),
            (0.043 * sign, -0.016, -0.002),
            (0.022 * sign, -0.013, 0.003),
            (0.004 * sign, -0.006, 0.004),
        ]
        verts = [tuple(center + u * x + v * y + n * z) for x, y, z in local]
        mesh = bpy.data.meshes.new(f"{name}_Loop{idx}")
        mesh.from_pydata(verts, [], [(0, 1, 2, 3, 4, 5)])
        mesh.update()
        obj = bpy.data.objects.new(f"{name}_Loop{idx}", mesh)
        bpy.context.collection.objects.link(obj)
        solid = obj.modifiers.new("Solidify", "SOLIDIFY")
        solid.thickness = 0.0025
        bevel = obj.modifiers.new("Bevel", "BEVEL")
        bevel.width = 0.0012
        bevel.segments = 3
        finish(obj, f"{name}_Loop{idx}", material, smooth=False)
    rot = Matrix((u, v, n)).transposed().to_euler()
    sphere(f"{name}_Knot", center + n * 0.006, (0.008, 0.011, 0.005), material, seg=24, ring=12, rot=rot)


# noinspection PyShadowingNames
def look_at(obj, target):
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


# noinspection PyShadowingNames
def setup_studio(scene, studio_coll, casual_coll):
    world = bpy.data.worlds.new("StudioWorld")
    world.use_nodes = True
    bg = next((n for n in world.node_tree.nodes if n.type == "BACKGROUND"), None)
    if bg is None:
        bg = world.node_tree.nodes.new("ShaderNodeBackground")
        out = next((n for n in world.node_tree.nodes if n.type == "OUTPUT_WORLD"), None)
        if out is None:
            out = world.node_tree.nodes.new("ShaderNodeOutputWorld")
        world.node_tree.links.new(bg.outputs[0], out.inputs["Surface"])
    bg.inputs["Color"].default_value = (*srgb("#F6E7DE"), 1.0)
    bg.inputs["Strength"].default_value = 0.80
    scene.world = world

    bpy.ops.mesh.primitive_plane_add(size=8.0, location=(0.0, 0.0, 0.0))
    ground = bpy.context.active_object
    finish(ground, "Studio_Ground", mat("Studio_Ground", "#F0E1D6", rough=0.95))

    sun_data = bpy.data.lights.new("Key_Sun", "SUN")
    sun_data.energy = 1.7
    sun_data.angle = math.radians(22)
    sun_data.color = srgb("#FFF6E8")
    sun = bpy.data.objects.new("Key_Sun", sun_data)
    studio_coll.objects.link(sun)
    sun.location = (-0.5, -1.0, 1.2)
    look_at(sun, (0.0, 0.0, 0.25))

    def area(name, loc, energy, size, color):
        data = bpy.data.lights.new(name, "AREA")
        data.energy = energy
        data.shape = "DISK"
        data.size = size
        data.color = srgb(color)
        obj = bpy.data.objects.new(name, data)
        studio_coll.objects.link(obj)
        obj.location = loc
        look_at(obj, (0.0, 0.0, 0.26))
        return obj

    area("Fill", (0.2, -1.1, 0.38), 16.0, 1.3, "#FFF4EC")
    area("Rim", (0.25, 1.1, 1.0), 28.0, 1.1, "#FFE8CC")

    cam_data = bpy.data.cameras.new("Camera")
    cam = bpy.data.objects.new("Camera", cam_data)
    studio_coll.objects.link(cam)
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = 0.60
    scene.camera = cam

    scene.render.use_freestyle = False
    scene.render.line_thickness = 1.0
    vl = scene.view_layers[0]
    vl.use_freestyle = True
    fs = vl.freestyle_settings
    if fs.linesets:
        ls = fs.linesets[0]
        ls.linestyle.color = (0.09, 0.05, 0.035)
        ls.linestyle.thickness = 1.8
        ls.select_silhouette = True
        ls.select_border = False
        ls.select_crease = False
        ls.select_contour = False
        ls.select_external_contour = False
        ls.select_material_boundary = False
        ls.select_edge_mark = False
        try:
            ls.linestyle.use_chaining = True
        except Exception:
            pass
        try:
            ls.select_by_collection = True
            ls.collection = casual_coll
            ls.collection_negation = "INCLUSIVE"
        except Exception as exc:
            print("FREESTYLE_COLLECTION_FILTER_FAILED", exc)
    return cam


# noinspection PyShadowingNames
def configure_render(scene):
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 24 if PREVIEW else 48
    scene.eevee.use_raytracing = True
    scene.eevee.use_shadows = True
    scene.render.resolution_x = 800 if PREVIEW else 1024
    scene.render.resolution_y = 800 if PREVIEW else 1024
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = -0.30


# noinspection PyShadowingNames
def main():
    clear_scene()
    scene = bpy.context.scene
    scene.render.fps = 25
    scene.frame_start = 1
    scene.frame_end = 90

    casual = new_collection("Casual3D")
    studio = new_collection("Studio")
    bpy.context.view_layer.active_layer_collection = bpy.context.view_layer.layer_collection.children["Casual3D"]

    skin = mat("Skin", "#FFE1CF", rough=0.72, spec=0.16)
    skin_shadow = mat("Skin_Shadow", "#EFC0A6", rough=0.72, spec=0.15)
    blush = mat("Blush", "#F2A99C", rough=0.75, spec=0.1)
    hair = mat("Hair", "#ED8B3D", rough=0.72, spec=0.12)
    hair_light = mat("Hair_Light", "#F8AC61", rough=0.70, spec=0.12)
    hair_dark = mat("Hair_Dark", "#DF7E32", rough=0.76, spec=0.08)
    eye_dark = mat("Eye_Dark", "#542D20", rough=0.42, spec=0.24)
    iris = iris_material()
    white = mat("Eye_White", "#FFF8EE", rough=0.3, spec=0.4)
    hoodie = mat("Hoodie", "#F5EBDD", rough=0.78, spec=0.12)
    hoodie_shadow = mat("Hoodie_Shadow", "#DCCDB6", rough=0.8, spec=0.1)
    cord = mat("Cord", "#D9782C", rough=0.6, spec=0.2)
    tights = mat("Tights", "#2C2A2E", rough=0.75, spec=0.15)
    shoe = mat("Shoe", "#1C1A1D", rough=0.62, spec=0.2)
    sole = mat("Shoe_Sole", "#3A3033", rough=0.7, spec=0.1)
    black = mat("Bow_Black", "#1E1B1E", rough=0.55, spec=0.2)
    ribbon_white = mat("Ribbon_White", "#FBF4E8", rough=0.7, spec=0.1)
    gold = mat("Gold", "#D9A03C", rough=0.35, spec=0.4, metallic=0.5)

    # ---- body ----
    sphere("Neck", (0.0, 0.0, 0.280), (0.027, 0.027, 0.038), skin_shadow, seg=24, ring=12)
    profile = [
        (0.062, 0.268),
        (0.066, 0.260),
        (0.070, 0.248),
        (0.074, 0.230),
        (0.078, 0.210),
        (0.083, 0.190),
        (0.085, 0.172),
        (0.086, 0.158),
        (0.086, 0.146),
        (0.084, 0.134),
        (0.081, 0.125),
    ]
    lathe("Hoodie_Body", profile, hoodie, segments=64, y_scale=0.82)

    bpy.ops.mesh.primitive_torus_add(major_radius=0.081, minor_radius=0.0045, major_segments=48, minor_segments=8, location=(0.0, 0.0, 0.126))
    hem = bpy.context.active_object
    hem.scale.y = 0.82
    finish(hem, "Hoodie_Hem", hoodie_shadow)

    sphere("Hood_Back", (0.0, 0.048, 0.252), (0.078, 0.040, 0.032), hoodie, seg=40, ring=20)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.054, minor_radius=0.015, major_segments=40, minor_segments=10, location=(0.0, 0.006, 0.257))
    collar = bpy.context.active_object
    collar.scale.y = 0.9
    finish(collar, "Hood_Collar", hoodie_shadow)

    for side, tag in ((1, "L"), (-1, "R")):
        sleeve_pts = [
            (0.066 * side, 0.0, 0.262),
            (0.084 * side, -0.002, 0.232),
            (0.098 * side, -0.004, 0.202),
            (0.104 * side, -0.006, 0.178),
        ]
        hair_strand(f"Sleeve_{tag}", sleeve_pts, [0.044, 0.042, 0.037, 0.031], hoodie, flatten=1.0)
        direction = (Vector(sleeve_pts[-1]) - Vector(sleeve_pts[-2])).normalized()
        end_v = Vector(sleeve_pts[-1])
        tapered(f"Sleeve_Cuff_{tag}", end_v - direction * 0.012, end_v + direction * 0.004, 0.029, 0.029, hoodie_shadow, verts=28, bevel=0.003)
        sphere(f"Hand_{tag}", end_v + direction * 0.017, (0.014, 0.017, 0.018), skin, seg=28, ring=14)

    for side, tag in ((1, "L"), (-1, "R")):
        points = [
            (0.020 * side, -0.047, 0.262),
            (0.024 * side, -0.056, 0.242),
            (0.026 * side, -0.058, 0.220),
            (0.028 * side, -0.057, 0.199),
        ]
        hair_strand(f"Cord_{tag}", points, [0.0028, 0.0027, 0.0026, 0.0025], cord, flatten=1.0, bevel_res=2)
        sphere(f"Cord_Tip_{tag}", (0.028 * side, -0.057, 0.195), (0.0035, 0.0035, 0.005), mat("Cord_Tip", "#B86A28"), seg=16, ring=8)

    flower("Chest_Flower", (0.042, -0.055, 0.225), (0.18, -1.0, 0.10), 0.024, 0.006, 0.0016, cord, mat("Chest_Flower_Center", "#9A4F18"), count=8)
    pocket_mesh = bpy.data.meshes.new("Hoodie_Pocket")
    pocket_mesh.from_pydata([
        (-0.036, -0.065, 0.195), (0.036, -0.065, 0.195),
        (0.045, -0.067, 0.160), (0.026, -0.068, 0.151),
        (-0.026, -0.068, 0.151), (-0.045, -0.067, 0.160),
    ], [], [(0, 1, 2, 3, 4, 5)])
    pocket_mesh.update()
    pocket = bpy.data.objects.new("Hoodie_Pocket", pocket_mesh)
    bpy.context.collection.objects.link(pocket)
    pocket_solid = pocket.modifiers.new("Solidify", "SOLIDIFY")
    pocket_solid.thickness = 0.0012
    finish(pocket, "Hoodie_Pocket", hoodie, smooth=False)

    for side, tag in ((1, "L"), (-1, "R")):
        tapered(f"Leg_{tag}", (0.031 * side, 0.0, 0.135), (0.030 * side, 0.0, 0.030), 0.026, 0.019, tights, verts=28, bevel=0.004)
        sphere(f"Shoe_{tag}", (0.031 * side, -0.012, 0.024), (0.029, 0.045, 0.021), shoe, seg=32, ring=16)
        sphere(f"Shoe_Sole_{tag}", (0.031 * side, -0.012, 0.008), (0.031, 0.047, 0.009), sole, seg=32, ring=12)
        strap(f"Shoe_Strap_{tag}", (0.031 * side, -0.021, 0.036), (0.052, 0.012, 0.0040), black, rot=(math.radians(-8), 0.0, 0.0))
        bpy.ops.mesh.primitive_torus_add(major_radius=0.0040, minor_radius=0.0008, major_segments=20, minor_segments=8, location=(0.031 * side + 0.020 * side, -0.026, 0.038), rotation=(math.radians(90), 0.0, 0.0))
        buckle = bpy.context.active_object
        buckle.scale = (0.85, 1.0, 1.15)
        finish(buckle, f"Shoe_Buckle_{tag}", gold)

    # ---- head ----
    head = sphere("Head", (0.0, 0.0, 0.377), (0.110, 0.099, 0.100), skin, seg=64, ring=32)
    bm = bmesh.new()
    bm.from_mesh(head.data)
    for v in bm.verts:
        if v.co.z < -0.025:
            t = min(1.0, (-0.025 - v.co.z) / 0.087)
            v.co.x *= 1.0 - 0.15 * t
            v.co.y *= 1.0 - 0.06 * t
    bm.to_mesh(head.data)
    bm.free()

    for side, tag in ((1, "L"), (-1, "R")):
        sphere(f"Ear_{tag}", (0.107 * side, -0.002, 0.369), (0.009, 0.013, 0.020), skin, seg=24, ring=12)

    eye_x = 0.045
    eye_y = -0.086
    eye_z = 0.368
    eye_rot = math.radians(12)
    for side, tag in ((1, "L"), (-1, "R")):
        rot = Matrix.Rotation(eye_rot * side, 4, "Z")
        base = Vector((eye_x * side, eye_y, eye_z))

        def place(dy, dx=0.0, dz=0.0):
            return base + (rot @ Vector((dx, dy, dz))).to_3d()

        er = (0.0, 0.0, eye_rot * side)
        sphere(f"Eye_Outline_{tag}", place(0.000), (0.0295, 0.0032, 0.0305), eye_dark, seg=48, ring=24, rot=er)
        sphere(f"Eye_White_{tag}", place(-0.0018), (0.0280, 0.0028, 0.0292), white, seg=48, ring=24, rot=er)
        sphere(f"Eye_Iris_{tag}", place(-0.0048), (0.0248, 0.0025, 0.0287), iris, seg=48, ring=24, rot=er)
        sphere(f"Eye_Pupil_{tag}", place(-0.0075, 0.0, 0.001), (0.0075, 0.0018, 0.0170), eye_dark, seg=32, ring=16, rot=er)
        sphere(f"Eye_High_{tag}", place(-0.0090, 0.0065, 0.0120), (0.0048, 0.0015, 0.0062), white, seg=24, ring=12, rot=er)
        sphere(f"Eye_HighSmall_{tag}", place(-0.0090, -0.0070, -0.0110), (0.0026, 0.0013, 0.0030), white, seg=20, ring=10, rot=er)
        hair_strand(f"Eye_Lash_{tag}", [place(-0.0080, -0.025, 0.017), place(-0.0090, -0.012, 0.0275), place(-0.0090, 0.011, 0.0275), place(-0.0080, 0.028, 0.016)], [0.0008, 0.0025, 0.0028, 0.0007], eye_dark, flatten=1.0, bevel_res=3)
        hair_strand(f"Eye_Wing_{tag}", [place(-0.0100, 0.025 * side, 0.020), place(-0.0100, 0.032 * side, 0.024)], [0.0013, 0.0002], eye_dark, flatten=1.0, bevel_res=2)

        lid = sphere(f"Eyelid_{tag}", place(-0.011), (0.0300, 0.0028, 0.0315), skin, seg=40, ring=20, rot=er)
        for v in lid.data.vertices:
            v.co.z -= 0.0315
        lid.location = place(-0.011, 0.0, 0.0315)
        lid.rotation_euler = er
        lid.scale = (1.0, 1.0, 0.001)

    for side, tag in ((1, "L"), (-1, "R")):
        sphere(f"Brow_{tag}", (0.045 * side, -0.083, 0.416), (0.010, 0.0014, 0.0012), mat("Brow", "#C68B62", rough=0.7, spec=0.1), seg=24, ring=12, rot=(0.0, 0.0, math.radians(-5) * side))
        sphere(f"Blush_{tag}", (0.070 * side, -0.071, 0.343), (0.013, 0.0015, 0.0048), blush, seg=24, ring=12, rot=(0.0, 0.0, math.radians(28) * side))
    sphere("Nose", (0.0, -0.0940, 0.343), (0.0020, 0.0010, 0.0014), skin_shadow, seg=16, ring=8)
    hair_strand("Mouth", [(-0.0050, -0.0865, 0.326), (0.0, -0.0870, 0.3245), (0.0050, -0.0865, 0.326)], [0.0008, 0.0010, 0.0008], mat("Mouth", "#8A4A3A", rough=0.6, spec=0.1), flatten=1.0, bevel_res=2)

    # ---- hair ----
    bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, radius=1.0, location=(0.0, 0.012, 0.386))
    cap = bpy.context.active_object
    cap.scale = (0.117, 0.103, 0.116)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bm = bmesh.new()
    bm.from_mesh(cap.data)
    for f in list(bm.faces):
        c = f.calc_center_median()
        if c.y < -0.044 and c.z < 0.035:
            bm.faces.remove(f)
    bm.to_mesh(cap.data)
    bm.free()
    solid = cap.modifiers.new("Solidify", "SOLIDIFY")
    solid.thickness = 0.003
    solid.offset = 0.0
    finish(cap, "Hair_Cap", hair)

    back_mass = lathe("Back_Hair_Mass", [
        (0.022, 0.132), (0.058, 0.143), (0.088, 0.174), (0.110, 0.225),
        (0.121, 0.295), (0.116, 0.365), (0.098, 0.425), (0.064, 0.468), (0.018, 0.487),
    ], hair_dark, segments=64, y_scale=0.48)
    back_mass.location.y = 0.065

    bangs = [
        ("Bang_L_Outer", [(-0.034, -0.035, 0.480), (-0.073, -0.078, 0.454), (-0.099, -0.096, 0.414), (-0.104, -0.089, 0.372)], [0.017, 0.025, 0.017, 0.0002]),
        ("Bang_L1", [(-0.020, -0.044, 0.483), (-0.053, -0.088, 0.458), (-0.073, -0.105, 0.427), (-0.083, -0.103, 0.398)], [0.017, 0.024, 0.015, 0.0002]),
        ("Bang_L2", [(-0.006, -0.051, 0.484), (-0.032, -0.096, 0.455), (-0.047, -0.110, 0.423), (-0.055, -0.108, 0.402)], [0.016, 0.023, 0.014, 0.0002]),
        ("Bang_C", [(0.008, -0.052, 0.484), (0.002, -0.098, 0.456), (-0.006, -0.112, 0.429), (-0.012, -0.110, 0.407)], [0.015, 0.021, 0.013, 0.0002]),
        ("Bang_R1", [(0.020, -0.045, 0.483), (0.037, -0.091, 0.455), (0.053, -0.107, 0.421), (0.061, -0.103, 0.391)], [0.019, 0.027, 0.017, 0.0002]),
        ("Bang_R_Outer", [(0.030, -0.036, 0.481), (0.066, -0.080, 0.455), (0.091, -0.096, 0.414), (0.104, -0.087, 0.372)], [0.017, 0.025, 0.017, 0.0002]),
    ]
    for name, pts, widths in bangs:
        hair_lock(name, pts, widths, [0.004, 0.007, 0.005, 0.0002], hair)

    hair_lock("Highlight_L", [(-0.028, -0.047, 0.486), (-0.054, -0.094, 0.456), (-0.071, -0.111, 0.428)], [0.0025, 0.0035, 0.0002], [0.0010, 0.0012, 0.0002], hair_light)
    hair_lock("Highlight_R", [(0.026, -0.043, 0.485), (0.052, -0.091, 0.455), (0.070, -0.108, 0.428)], [0.0025, 0.0035, 0.0002], [0.0010, 0.0012, 0.0002], hair_light)

    for side, tag in ((-1, "L"), (1, "R")):
        hair_lock(f"Side_{tag}_Front", [
            (0.083 * side, -0.054, 0.447), (0.105 * side, -0.061, 0.397),
            (0.096 * side, -0.058, 0.337), (0.113 * side, -0.049, 0.276),
            (0.103 * side, -0.042, 0.214), (0.090 * side, -0.047, 0.172),
            (0.105 * side, -0.052, 0.155),
        ], [0.015, 0.020, 0.018, 0.017, 0.014, 0.009, 0.0002], [0.006, 0.009, 0.008, 0.007, 0.006, 0.004, 0.0002], hair, normal=(0.35 * side, -1.0, 0.0))
        hair_lock(f"Side_{tag}_Wave", [
            (0.098 * side, -0.020, 0.439), (0.122 * side, -0.018, 0.382),
            (0.133 * side, -0.006, 0.318), (0.125 * side, 0.002, 0.257),
            (0.140 * side, -0.005, 0.210), (0.132 * side, -0.014, 0.177),
        ], [0.013, 0.017, 0.016, 0.014, 0.010, 0.0002], [0.005, 0.008, 0.007, 0.006, 0.004, 0.0002], hair, normal=(0.6 * side, -0.8, 0.0))
        hair_lock(f"Side_{tag}_Back", [
            (0.088 * side, 0.070, 0.455), (0.117 * side, 0.094, 0.397),
            (0.125 * side, 0.115, 0.330), (0.118 * side, 0.096, 0.260),
            (0.130 * side, 0.110, 0.200), (0.121 * side, 0.085, 0.155),
            (0.134 * side, 0.076, 0.150),
        ], [0.014, 0.020, 0.019, 0.017, 0.013, 0.007, 0.0002], [0.005, 0.008, 0.008, 0.007, 0.006, 0.003, 0.0002], hair, normal=(side, 0.25, 0.0))
    for i, x in enumerate((-0.090, -0.060, -0.030, 0.0, 0.030, 0.060, 0.090)):
        side = -1 if x < 0 else 1
        wave = 0.018
        end_z = 0.138 + 0.008 * (i % 3)
        end_x = x + side * (0.014 + 0.004 * (i % 2))
        pts = [
            (x * 0.70, 0.076, 0.466),
            (x + wave * 0.5, 0.117, 0.397),
            (x - wave, 0.128, 0.315),
            (x + wave, 0.121, 0.238),
            (x - wave * 0.7, 0.125, 0.178),
            (end_x, 0.103, end_z),
            (end_x + side * 0.015, 0.092, end_z + 0.014),
        ]
        widths = [0.018, 0.027, 0.026, 0.024, 0.017, 0.008, 0.0002]
        depths = [0.006, 0.009, 0.009, 0.008, 0.006, 0.003, 0.0002]
        hair_lock(f"Back_Wave_{i:02d}", pts, widths, depths, hair, normal=(0.0, 1.0, 0.0))

    # ---- accessories ----
    flower("Hair_Flower", (0.108, -0.061, 0.443), (0.40, -0.86, 0.30), 0.064, 0.0100, 0.0022, mat("Flower_Petal", "#F4A13E", rough=0.65), mat("Hair_Flower_Center", "#B66A28", rough=0.7), count=11)
    bow("Hair_Bow", (0.122, -0.041, 0.407), (0.35, -0.90, 0.20), black)
    ribbon("Hair_Bow_Tail_L", [(0.115, -0.037, 0.400), (0.108, -0.036, 0.374), (0.111, -0.035, 0.345), (0.106, -0.034, 0.329)], 0.018, 0.015, black)
    ribbon("Hair_Bow_Tail_R", [(0.130, -0.035, 0.399), (0.138, -0.034, 0.372), (0.134, -0.033, 0.346), (0.140, -0.032, 0.331)], 0.018, 0.014, black)
    ribbon("Hair_Ribbon_L", [(0.115, -0.046, 0.390), (0.107, -0.047, 0.360), (0.113, -0.046, 0.327), (0.108, -0.045, 0.304)], 0.014, 0.010, ribbon_white)
    ribbon("Hair_Ribbon_R", [(0.132, -0.044, 0.388), (0.140, -0.045, 0.360), (0.135, -0.044, 0.331), (0.141, -0.043, 0.311)], 0.013, 0.010, ribbon_white)
    ribbon("Hair_Ribbon_Tip_L", [(0.108, -0.045, 0.305), (0.107, -0.045, 0.296)], 0.010, 0.009, black)
    ribbon("Hair_Ribbon_Tip_R", [(0.141, -0.043, 0.312), (0.142, -0.043, 0.303)], 0.010, 0.009, black)
    sphere("Earring_Bead1", (0.104, -0.073, 0.363), (0.0032, 0.0032, 0.0032), gold, seg=16, ring=8)
    sphere("Earring_Bead2", (0.103, -0.074, 0.355), (0.0038, 0.0038, 0.0038), white, seg=16, ring=8)
    sphere("Earring_Bead3", (0.102, -0.074, 0.347), (0.0034, 0.0034, 0.0034), white, seg=16, ring=8)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.0052, location=(0.101, -0.075, 0.337))
    earring = bpy.context.active_object
    earring.scale = (0.7, 0.7, 1.4)
    finish(earring, "Earring_Gem", gold)

    head_group = bpy.data.objects.new("HeadGroup", None)
    bpy.context.collection.objects.link(head_group)
    head_prefixes = ("Head", "Ear_", "Earring_", "Eye_", "Eyelid_", "Brow_", "Blush_", "Nose", "Mouth", "Hair", "Bang", "Side_", "Back_", "Highlight_")
    head_objs = [obj for obj in bpy.data.objects if obj.name.startswith(head_prefixes) and obj is not head_group]
    for obj in head_objs:
        obj.parent = head_group
    head_group.location = (0.0, 0.0, 0.006)

    # ---- studio + render ----
    bpy.context.view_layer.active_layer_collection = bpy.context.view_layer.layer_collection.children["Studio"]
    cam = setup_studio(scene, studio, casual)
    configure_render(scene)

    views = {
        "front": (0.0, -1.5, 0.26),
        "three_quarter": (0.42, -1.35, 0.30),
        "side": (1.5, 0.0, 0.26),
        "back": (0.0, 1.5, 0.26),
    }
    for name, loc in views.items():
        cam.location = loc
        look_at(cam, (0.0, 0.0, 0.25))
        scene.render.filepath = os.path.join(OUT_DIR, f"casual_{name}.png")
        bpy.ops.render.render(write_still=True)
        print("RENDERED", scene.render.filepath)

    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT_DIR, "casual_wip.blend"))
    print("OBJECTS", len(bpy.data.objects))


main()