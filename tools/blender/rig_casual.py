# Run in Blender 5.2 after build_casual.py in the same session: rig, animate, render previews, export GLB.
# noinspection PyPackageRequirements
import bpy
import math
import os
# noinspection PyPackageRequirements
from mathutils import Matrix, Vector

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(REPO, "assets3d", "casual")
PREVIEW_DIR = os.path.join(OUT, "previews")
os.makedirs(PREVIEW_DIR, exist_ok=True)

scene = bpy.context.scene
bpy.context.view_layer.update()

arm = bpy.data.objects.get("CasualRig")
if arm:
    raise RuntimeError("CasualRig already exists; rebuild the model before rigging again")
for old_action in list(bpy.data.actions):
    if old_action.name.startswith("Idle"):
        bpy.data.actions.remove(old_action)

bpy.context.view_layer.active_layer_collection = bpy.context.view_layer.layer_collection.children["Casual3D"]

lid_positions = {}
for name in ("Eyelid_L", "Eyelid_R"):
    lid_positions[name] = bpy.data.objects[name].matrix_world.translation.copy()

bpy.ops.object.select_all(action="DESELECT")
bpy.ops.object.armature_add(enter_editmode=True, location=(0.0, 0.0, 0.0))
arm = bpy.context.active_object
arm.name = "CasualRig"
arm.data.name = "CasualRig"
arm.show_in_front = True

edit_bones = arm.data.edit_bones
for bone in list(edit_bones):
    edit_bones.remove(bone)


# noinspection PyShadowingNames
def add_bone(name, head, tail, parent=None, connected=False):
    bone = edit_bones.new(name)
    bone.head = head
    bone.tail = tail
    bone.roll = 0.0
    bone.use_deform = True
    if parent:
        bone.parent = edit_bones[parent]
        bone.use_connect = connected
    return bone


add_bone("root", (0, 0, 0.0), (0, 0, 0.05))
add_bone("hips", (0, 0, 0.145), (0, 0, 0.175), "root")
add_bone("spine", (0, 0, 0.175), (0, 0, 0.220), "hips", True)
add_bone("chest", (0, 0, 0.220), (0, 0, 0.262), "spine", True)
add_bone("neck", (0, 0, 0.262), (0, 0, 0.290), "chest", True)
add_bone("head", (0, 0, 0.290), (0, 0, 0.500), "neck", True)
for side, tag in ((1, "L"), (-1, "R")):
    add_bone(f"shoulder.{tag}", (0.018 * side, 0, 0.258), (0.066 * side, 0, 0.260), "chest")
    add_bone(f"upper_arm.{tag}", (0.066 * side, 0, 0.260), (0.098 * side, -0.004, 0.204), f"shoulder.{tag}", True)
    add_bone(f"forearm.{tag}", (0.098 * side, -0.004, 0.204), (0.104 * side, -0.006, 0.178), f"upper_arm.{tag}", True)
    add_bone(f"hand.{tag}", (0.104 * side, -0.006, 0.178), (0.108 * side, -0.008, 0.160), f"forearm.{tag}", True)
    add_bone(f"thigh.{tag}", (0.031 * side, 0, 0.132), (0.030 * side, 0, 0.085), "hips")
    add_bone(f"shin.{tag}", (0.030 * side, 0, 0.085), (0.030 * side, 0, 0.032), f"thigh.{tag}", True)
    add_bone(f"foot.{tag}", (0.030 * side, 0, 0.032), (0.030 * side, -0.040, 0.022), f"shin.{tag}", True)

for name, tag in (("Eyelid_L", "L"), ("Eyelid_R", "R")):
    top = lid_positions[name]
    add_bone(f"eyelid.{tag}", top, top + Vector((0, 0, -0.079)), "head")

bpy.ops.object.mode_set(mode="OBJECT")
arm.data.display_type = "OCTAHEDRAL"


# noinspection PyShadowingNames
def bone_parent(obj, bone_name):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    arm.data.bones.active = arm.data.bones[bone_name]
    bpy.ops.object.parent_set(type="BONE", keep_transform=True)


# noinspection PyShadowingNames
def clear_parent_keep(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")


head_group = bpy.data.objects["HeadGroup"]
bone_parent(head_group, "head")

body_map = {
    "Hoodie_Body": "chest",
    "Hoodie_Hem": "chest",
    "Hood_Back": "chest",
    "Hood_Collar": "chest",
    "Hoodie_Pocket": "chest",
    "Neck": "neck",
    "Sleeve_L": "upper_arm.L",
    "Sleeve_R": "upper_arm.R",
    "Sleeve_Cuff_L": "forearm.L",
    "Sleeve_Cuff_R": "forearm.R",
    "Hand_L": "hand.L",
    "Hand_R": "hand.R",
    "Leg_L": "thigh.L",
    "Leg_R": "thigh.R",
    "Cord_L": "chest",
    "Cord_R": "chest",
    "Cord_Tip_L": "chest",
    "Cord_Tip_R": "chest",
}
for name, bone in body_map.items():
    obj = bpy.data.objects.get(name)
    if obj:
        bone_parent(obj, bone)

for obj in bpy.data.objects:
    if obj.name.startswith("Chest_Flower"):
        bone_parent(obj, "chest")
    elif obj.name.startswith("Shoe_"):
        bone = "foot.L" if obj.name.endswith("_L") else "foot.R"
        bone_parent(obj, bone)

# noinspection PyShadowingNames
def make_lash(name, lid, material, points, radius):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.resolution_u = 8
    spline = cu.splines.new("BEZIER")
    spline.bezier_points.add(2)
    for i, point in enumerate(points):
        bp = spline.bezier_points[i]
        bp.co = point
        bp.handle_left_type = "AUTO"
        bp.handle_right_type = "AUTO"
        bp.radius = 1.0
    cu.bevel_depth = radius
    cu.bevel_resolution = 2
    cu.use_fill_caps = True
    obj = bpy.data.objects.new(name, cu)
    bpy.context.collection.objects.link(obj)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.convert(target="MESH")
    obj = bpy.context.active_object
    obj.data.materials.append(material)
    for poly in obj.data.polygons:
        poly.use_smooth = True
    obj.parent = lid
    obj.matrix_parent_inverse = Matrix.Identity(4)
    return obj


lash_mat = bpy.data.materials.get("Eye_Dark")
crease_mat = bpy.data.materials.get("Skin_Shadow")
for name, bone in (("Eyelid_L", "eyelid.L"), ("Eyelid_R", "eyelid.R")):
    lid = bpy.data.objects[name]
    clear_parent_keep(lid)
    lid.scale = (1.0, 1.0, 1.0)
    bone_parent(lid, bone)
    make_lash(f"{name}_Lash", lid, lash_mat, [(-0.025, -0.0045, -0.032), (0.0, -0.0048, -0.036), (0.025, -0.0045, -0.032)], 0.0010)
    make_lash(f"{name}_Crease", lid, crease_mat, [(-0.022, -0.0042, -0.024), (0.0, -0.0045, -0.028), (0.022, -0.0042, -0.024)], 0.0006)

for pb in arm.pose.bones:
    pb.rotation_mode = "XYZ"
arm.pose.bones["eyelid.L"].scale = (0.001, 0.001, 0.001)
arm.pose.bones["eyelid.R"].scale = (0.001, 0.001, 0.001)

scene.render.fps = 25
scene.frame_start = 1
scene.frame_end = 90


# noinspection PyShadowingNames
def key_rot(bone, frame, xyz_deg):
    pb = arm.pose.bones[bone]
    pb.rotation_euler = (math.radians(xyz_deg[0]), math.radians(xyz_deg[1]), math.radians(xyz_deg[2]))
    pb.keyframe_insert(data_path="rotation_euler", frame=frame)


# noinspection PyShadowingNames
def key_scale(bone, frame, scale):
    pb = arm.pose.bones[bone]
    pb.scale = scale
    pb.keyframe_insert(data_path="scale", frame=frame)


for frame, chest, head_x, head_y, arm_x in (
    (1, 0.0, 0.0, 0.0, 0.0),
    (23, -0.7, 0.4, 1.5, 0.6),
    (45, -1.2, 0.8, 0.0, 1.0),
    (68, -0.7, 0.4, -1.5, 0.6),
    (90, 0.0, 0.0, 0.0, 0.0),
):
    key_rot("chest", frame, (chest, 0.0, 0.0))
    key_rot("head", frame, (head_x, head_y, 0.0))
    key_rot("upper_arm.L", frame, (arm_x, 0.0, 0.0))
    key_rot("upper_arm.R", frame, (-arm_x, 0.0, 0.0))

for frame, value in ((1, 0.001), (40, 0.001), (43, 1.0), (46, 0.001), (90, 0.001)):
    key_scale("eyelid.L", frame, (value, value, value))
    key_scale("eyelid.R", frame, (value, value, value))

action = arm.animation_data.action
action.name = "Idle"
action.use_fake_user = True
fcurves = []
try:
    fcurves = list(action.fcurves)
except Exception:
    pass
if not fcurves and hasattr(action, "layers"):
    for layer in action.layers:
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []):
                fcurves.extend(bag.fcurves)
for fcurve in fcurves:
    for point in fcurve.keyframe_points:
        point.interpolation = "LINEAR" if "eyelid" in fcurve.data_path else "BEZIER"

scene.frame_set(1)


# noinspection PyShadowingNames
def look_at(obj, target):
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x = 1024
scene.render.resolution_y = 1024
scene.render.resolution_percentage = 100
scene.eevee.taa_render_samples = 40
scene.eevee.use_raytracing = True
scene.render.use_freestyle = False
scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"
scene.view_settings.exposure = -0.30

cam = bpy.data.objects["Camera"]
cam.data.ortho_scale = 0.60

views = {
    "front": ((0.0, -1.5, 0.26), (0.0, 0.0, 0.25)),
    "three_quarter": ((0.42, -1.35, 0.30), (0.0, 0.0, 0.25)),
    "side": ((1.5, 0.0, 0.26), (0.0, 0.0, 0.25)),
    "back": ((0.0, 1.5, 0.26), (0.0, 0.0, 0.25)),
}
for name, (loc, target) in views.items():
    cam.location = loc
    look_at(cam, target)
    scene.render.filepath = os.path.join(PREVIEW_DIR, f"{name}.png")
    bpy.ops.render.render(write_still=True)
    print("RENDERED", scene.render.filepath)

cam.data.ortho_scale = 0.32
cam.location = (0.10, -1.5, 0.385)
look_at(cam, (0.0, 0.0, 0.385))
scene.frame_set(1)
scene.render.filepath = os.path.join(PREVIEW_DIR, "portrait.png")
bpy.ops.render.render(write_still=True)
print("RENDERED", scene.render.filepath)

scene.frame_set(43)
scene.render.filepath = os.path.join(PREVIEW_DIR, "portrait_blink.png")
bpy.ops.render.render(write_still=True)
print("RENDERED", scene.render.filepath)

scene.frame_set(1)
cam.data.ortho_scale = 0.60
cam.location = (0.42, -1.35, 0.30)
look_at(cam, (0.0, 0.0, 0.25))

blend_path = os.path.join(OUT, "casual.blend")
bpy.ops.wm.save_as_mainfile(filepath=blend_path)
print("SAVED", blend_path)

casual = bpy.data.collections["Casual3D"]
bpy.ops.object.select_all(action="DESELECT")
for obj in casual.all_objects:
    obj.select_set(True)
bpy.context.view_layer.objects.active = arm
glb_path = os.path.join(OUT, "casual.glb")
bpy.ops.export_scene.gltf(
    filepath=glb_path,
    export_format="GLB",
    use_selection=True,
    export_apply=True,
    export_animations=True,
)
print("EXPORTED", glb_path, os.path.getsize(glb_path))
print("BONES", len(arm.data.bones))
print("CASUAL_OBJECTS", len(casual.all_objects))
print("ACTION", action.name)