"""Build Claude-chan from the two supplied design sheets only.

Run in Blender 5.x:
  exec(compile(open(r'D:/桌宠/tools/blender/build_claude_chan.py', encoding='utf-8').read(), __file__, 'exec'))
All geometry is generated from an empty scene. No external model assets are used.
"""
# noinspection PyPackageRequirements
import bpy
import os
import random
# noinspection PyPackageRequirements
from mathutils import Vector
from math import sin, cos, pi, sqrt

OUT = r'D:/桌宠/assets3d/claude-chan'
os.makedirs(OUT, exist_ok=True)
random.seed(24)

# Empty scene: this task intentionally does not reuse any existing character.
if bpy.context.mode != 'OBJECT':
    bpy.ops.object.mode_set(mode='OBJECT')
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
for col in list(bpy.data.collections):
    if col.name != 'Collection':
        bpy.data.collections.remove(col)
base = bpy.data.collections.get('Collection')
if base is None:
    base = bpy.data.collections.new('Collection')
    bpy.context.scene.collection.children.link(base)
base.name = 'CLAUDE_CHAN'
COLS = {}
for name in ['01_Skin', '02_Face', '03_Hair', '04_Outfit', '05_Accessories', '06_Rig', '90_Studio']:
    c = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(c)
    COLS[name] = c
CHAR_COLS = [COLS[n] for n in COLS if not n.startswith('90') and not n.startswith('06')]


# noinspection PyShadowingNames
def move_to(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)
    return obj


# noinspection PyShadowingNames
def linear(v):
    return v / 12.92 if v < 0.04045 else ((v + 0.055) / 1.055) ** 2.4


# noinspection PyShadowingNames
def rgba(h):
    h = h.lstrip('#')
    return tuple(linear(int(h[i:i+2], 16) / 255) for i in (0, 2, 4)) + (1,)


# noinspection PyShadowingNames
def mat(name, color, rough=0.5, metal=0.0, subsurface=0.0, emission=0.0):
    m = bpy.data.materials.new(name)
    m.diffuse_color = rgba(color)
    m.use_nodes = True
    p = next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if p is None:
        p = m.node_tree.nodes.new('ShaderNodeBsdfPrincipled')
    output = next((n for n in m.node_tree.nodes if n.type == 'OUTPUT_MATERIAL'), None)
    if output is None:
        output = m.node_tree.nodes.new('ShaderNodeOutputMaterial')
    if not any(link.to_node == output and link.to_socket == output.inputs['Surface'] for link in m.node_tree.links):
        m.node_tree.links.new(p.outputs['BSDF'], output.inputs['Surface'])
    p.inputs['Base Color'].default_value = rgba(color)
    p.inputs['Roughness'].default_value = rough
    p.inputs['Metallic'].default_value = metal
    p.inputs['Specular IOR Level'].default_value = 0.32
    if subsurface:
        p.inputs['Subsurface Weight'].default_value = subsurface
        p.inputs['Subsurface Radius'].default_value = (1.0, 0.45, 0.25)
    if emission:
        p.inputs['Emission Color'].default_value = rgba(color)
        p.inputs['Emission Strength'].default_value = emission
    return m

M = {
    'skin': mat('Skin | warm porcelain', '#FFD8C4', .58, subsurface=.06),
    'skin_soft': mat('Skin | ear and fingertips', '#FFCBB6', .6, subsurface=.05),
    'blush': mat('Cheeks | soft peach', '#FFCBBD', .72, subsurface=.03),
    'mouth': mat('Mouth | rose brown', '#9C514B', .62),
    'hair': mat('Hair | tangerine silk', '#E86A1B', .43),
    'hair_light': mat('Hair | sunlit apricot', '#F47B28', .43),
    'hair_mid': mat('Hair | warm orange', '#D95A17', .44),
    'hair_dark': mat('Hair | copper shadow', '#A43C14', .48),
    'hair_glow': mat('Hair | fine highlight', '#FFAA55', .46),
    'eye_dark': mat('Eyes | dark umber', '#442319', .32),
    'eye_white': mat('Eyes | warm ivory', '#FFF9EC', .3),
    'iris_rim': mat('Iris | amber rim', '#8D430E', .3),
    'iris': mat('Iris | amber', '#E58A12', .28),
    'iris_gold': mat('Iris | honey gold', '#FFC532', .26, emission=.05),
    'iris_light': mat('Iris | golden lower glow', '#FFE16A', .28, emission=.08),
    'pupil': mat('Pupil | deep brown', '#2D170E', .25),
    'spark': mat('Eye highlights', '#FFFFFF', .2, emission=.25),
    'cream': mat('Hoodie | vanilla cream', '#FFF0D4', .78, subsurface=.025),
    'cream_shadow': mat('Hoodie | seam and cuff', '#E8D2B1', .8),
    'cream_light': mat('Hoodie | raised hood', '#FFF6E3', .75),
    'orange': mat('Accessories | marigold orange', '#F59A2E', .48),
    'orange_dark': mat('Accessories | ochre outline', '#B95B19', .5),
    'black': mat('Ribbon and tights | soft black', '#211D20', .62),
    'shoe': mat('Mary Jane | polished black', '#171518', .28),
    'sole': mat('Soles | charcoal', '#100F12', .72),
    'gold': mat('Buckles | warm gold', '#D6A13D', .26, metal=.62),
    'pearl': mat('Beads | ivory pearl', '#FFF1D6', .25, metal=.05),
    'stage': mat('Studio | warm blush', '#F2E4D8', .82),
}


# noinspection PyShadowingNames
def assign(obj, material):
    obj.data.materials.append(material)
    return obj


# noinspection PyShadowingNames
def smooth(obj):
    if obj.type == 'MESH':
        for p in obj.data.polygons:
            p.use_smooth = True
    return obj


# noinspection PyShadowingNames
def mesh(name, verts, faces, material, col):
    me = bpy.data.meshes.new(name + '_Mesh')
    me.from_pydata(verts, [], faces)
    me.update()
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    if material:
        assign(ob, material)
    smooth(ob)
    return ob


# noinspection PyShadowingNames
def uv(name, loc, scale, material, col, seg=40, rings=24):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=rings, location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.scale = scale
    move_to(ob, col)
    assign(ob, material)
    smooth(ob)
    return ob


# noinspection PyShadowingNames
def curve(name, pts, radius, material, col, cyclic=False, resolution=3):
    cu = bpy.data.curves.new(name + '_Curve', 'CURVE')
    cu.dimensions = '3D'
    cu.resolution_u = 16
    cu.bevel_depth = radius
    cu.bevel_resolution = resolution
    sp = cu.splines.new('BEZIER')
    sp.bezier_points.add(len(pts) - 1)
    for p, co in zip(sp.bezier_points, pts):
        p.co = co
        p.handle_left_type = 'AUTO'
        p.handle_right_type = 'AUTO'
    sp.use_cyclic_u = cyclic
    ob = bpy.data.objects.new(name, cu)
    col.objects.link(ob)
    assign(ob, material)
    return ob


# noinspection PyShadowingNames,DuplicatedCode
def catmull(points, steps=8):
    p = [Vector(v) for v in points]
    result = []
    for i in range(len(p) - 1):
        a, b, c, d = p[max(i-1, 0)], p[i], p[i+1], p[min(i+2, len(p)-1)]
        for j in range(steps):
            t = j / steps
            result.append(.5 * ((2*b) + (-a+c)*t + (2*a-5*b+4*c-d)*t*t + (-a+3*b-3*c+d)*t*t*t))
    result.append(p[-1])
    return result


# noinspection PyShadowingNames
def interp_profile(values, t):
    q = t * (len(values) - 1)
    i = min(int(q), len(values) - 2)
    f = q - i
    return values[i] * (1-f) + values[i+1] * f


# noinspection PyShadowingNames,DuplicatedCode
def lock(name, points, widths, depths, material, col=COLS['03_Hair'], steps=8, sides=12):
    centers = catmull(points, steps)
    verts, faces = [], []
    n = len(centers)
    for i, c in enumerate(centers):
        t = i / (n - 1)
        tangent = (centers[min(i+1, n-1)] - centers[max(i-1, 0)]).normalized()
        deep = Vector((0, 1, 0)) - tangent * tangent.dot(Vector((0, 1, 0)))
        if deep.length < .05:
            deep = Vector((1, 0, 0)) - tangent * tangent.x
        deep.normalize()
        wide = tangent.cross(deep).normalized()
        w = max(.008, interp_profile(widths, t))
        d = max(.006, interp_profile(depths, t))
        for j in range(sides):
            a = 2*pi*j/sides
            verts.append(c + wide*(cos(a)*w) + deep*(sin(a)*d))
    for i in range(n-1):
        for j in range(sides):
            a = i*sides+j
            b = i*sides+(j+1)%sides
            faces.append((a, b, b+sides, a+sides))
    faces.append(tuple(reversed(range(sides))))
    faces.append(tuple((n-1)*sides+j for j in range(sides)))
    ob = mesh(name, verts, faces, material, col)
    sub = ob.modifiers.new('Silky continuous surface', 'SUBSURF')
    sub.levels = 1
    sub.render_levels = 1
    return ob


# -----------------------------------------------------------------------------
# Head: custom horizontal sections give a round forehead and a small soft chin.
# -----------------------------------------------------------------------------
skin_col = COLS['01_Skin']
face_col = COLS['02_Face']
head_sections = [
    (3.82, .16, .18, .00), (3.88, .43, .34, -.015),
    (4.02, .72, .52, -.005), (4.22, .94, .66, .00),
    (4.50, 1.075, .75, .015), (4.82, 1.12, .79, .025),
    (5.15, 1.11, .79, .035), (5.48, 1.055, .75, .05),
    (5.78, .94, .66, .07), (6.02, .68, .49, .08),
    (6.18, .30, .25, .07), (6.22, .03, .04, .06),
]
verts, faces = [], []
N = 64
for z, rx, ry, yc in head_sections:
    for j in range(N):
        a = 2*pi*j/N
        verts.append((rx*cos(a), yc+ry*sin(a), z))
# noinspection DuplicatedCode
for i in range(len(head_sections)-1):
    for j in range(N):
        faces.append((i*N+j, i*N+(j+1)%N, (i+1)*N+(j+1)%N, (i+1)*N+j))
faces.append(tuple(reversed(range(N))))
faces.append(tuple((len(head_sections)-1)*N+j for j in range(N)))
head = mesh('Head | round cheeks and petite chin', verts, faces, M['skin'], skin_col)
sub = head.modifiers.new('Porcelain smooth head', 'SUBSURF')
sub.levels = 2
sub.render_levels = 2


# noinspection PyShadowingNames
def section_at(z):
    for i in range(len(head_sections)-1):
        a, b = head_sections[i], head_sections[i+1]
        if a[0] <= z <= b[0]:
            t = (z-a[0])/(b[0]-a[0])
            return tuple(a[k]*(1-t)+b[k]*t for k in range(1,4))
    return head_sections[0][1:] if z < head_sections[0][0] else head_sections[-1][1:]


# noinspection PyShadowingNames
def face_y(x, z, offset=.02):
    rx, ry, yc = section_at(z)
    q = max(.02, 1 - (x/max(rx, .01))**2)
    return yc - ry*sqrt(q) - offset


# noinspection PyShadowingNames,DuplicatedCode
def face_patch(name, cx, cz, rx, rz, material, offset=.025, shape='ellipse', tilt=0, rings=4, segments=64):
    verts = [(cx, face_y(cx, cz, offset), cz)]
    for r in range(1, rings+1):
        f = r/rings
        for j in range(segments):
            a = 2*pi*j/segments
            xx = rx*cos(a)*f
            zz = rz*sin(a)*f
            if shape == 'almond':
                zz *= .88 + .12*abs(sin(a))
                zz += tilt*(xx/rx)
            x, z = cx+xx, cz+zz
            verts.append((x, face_y(x, z, offset), z))
    faces = []
    for j in range(segments):
        faces.append((0, 1+j, 1+(j+1)%segments))
    for r in range(1, rings):
        a0, b0 = 1+(r-1)*segments, 1+r*segments
        for j in range(segments):
            faces.append((a0+j, b0+j, b0+(j+1)%segments, a0+(j+1)%segments))
    ob = mesh(name, verts, faces, material, face_col)
    ob['blink_center_z'] = cz
    return ob


# Ears are small and mostly hidden by side locks.
for s in (-1, 1):
    uv(('L' if s < 0 else 'R') + ' Ear', (s*1.055, -.015, 4.70), (.19, .13, .28), M['skin_soft'], skin_col)
    uv(('L' if s < 0 else 'R') + ' Ear soft inner', (s*1.105, -.12, 4.70), (.085, .025, .15), M['blush'], skin_col, 28, 16)

# Large amber anime eyes: every layer follows the head surface.
for s, side in [(-1, 'L'), (1, 'R')]:
    cx, cz = s*.475, 4.79
    face_patch(side+' Eye socket warm shadow', cx, cz, .365, .365, M['skin_soft'], .014, 'almond', s*.055)
    face_patch(side+' Eye dark almond outline', cx, cz, .340, .325, M['eye_white'], .024, 'almond', s*.060)
    face_patch(side+' Eye white', cx, cz-.006, .318, .295, M['eye_white'], .033, 'almond', s*.052)
    face_patch(side+' Iris dark limbal ring', cx-s*.012, cz+.015, .207, .270, M['iris_rim'], .044)
    face_patch(side+' Iris amber', cx-s*.012, cz+.010, .183, .243, M['iris'], .050)
    face_patch(side+' Iris honey inner', cx-s*.012, cz-.030, .137, .190, M['iris_gold'], .055)
    face_patch(side+' Iris lower golden glow', cx-s*.012, cz-.120, .125, .078, M['iris_light'], .060)
    face_patch(side+' Pupil', cx-s*.012, cz+.025, .077, .159, M['pupil'], .065)
    face_patch(side+' Eye main catchlight', cx-.064, cz+.106, .052, .067, M['spark'], .075, segments=36)
    face_patch(side+' Eye small catchlight', cx+.075, cz-.067, .025, .033, M['spark'], .076, segments=28)
    # A few short outer iris filaments add detail without crossing the pupil.
    for j in range(10):
        a = 2*pi*j/10 + .1
        pts = []
        for r in (.158, .174, .187):
            x = cx-s*.012 + cos(a)*r
            z = cz+.010 + sin(a)*r*1.29
            pts.append((x, face_y(x, z, .068), z))
        ob = curve(side+' Iris filament %02d'%j, pts, .0025, M['iris_gold'], face_col, resolution=1)
        ob['blink_center_z'] = cz
    # Upper lash is an expressive tapered dark ribbon plus a small outer wing.
    lash_pts = []
    for j in range(9):
        u = -1 + 2*j/8
        x = cx + .326*u
        z = cz + .265*sqrt(max(0, 1-u*u)) + s*.052*u + .008
        lash_pts.append((x, face_y(x, z, .070), z))
    lash = curve(side+' Upper eyelash', lash_pts, .032, M['eye_dark'], face_col, resolution=3)
    lash['blink_center_z'] = cz
    outer = cx+s*.315
    wing = [(outer-s*.02, face_y(outer, cz+.11, .07), cz+.11),
            (outer+s*.10, face_y(outer+s*.10, cz+.15, .07), cz+.15),
            (outer+s*.15, face_y(outer+s*.15, cz+.20, .07), cz+.20)]
    ob = curve(side+' Outer eyelash wing', wing, .018, M['eye_dark'], face_col)
    ob['blink_center_z'] = cz
    # Lower lid is restrained and warm.
    pts = []
    for j in range(7):
        u = -.82 + 1.64*j/6
        x = cx + .30*u
        z = cz - .245*sqrt(max(0, 1-u*u)) + s*.04*u
        pts.append((x, face_y(x,z,.043), z))
    ob = curve(side+' Lower lash', pts, .006, M['mouth'], face_col, resolution=2)
    ob['blink_center_z'] = cz
    # Soft eyebrow, visible between fringe locks.
    pts = []
    for j in range(5):
        x = cx + (j-2)*.105
        z = 5.265 + .045*(1-((j-2)/2)**2) + s*(j-2)*.010
        pts.append((x, face_y(x,z,.035), z))
    curve(side+' Soft eyebrow', pts, .021, M['hair_dark'], face_col)
    face_patch(side+' Peach cheek', s*.72, 4.38, .17, .055, M['blush'], .018, segments=40)

uv('Tiny button nose', (0, face_y(0,4.43,.025), 4.43), (.045,.030,.038), M['skin_soft'], face_col, 28, 16)
curve('Small neutral smile', [(-.075,face_y(-.075,4.245,.036),4.25), (0,face_y(0,4.23,.038),4.225), (.075,face_y(.075,4.245,.036),4.25)], .010, M['mouth'], face_col)

# -----------------------------------------------------------------------------
# Hair cap: open at the face, continuous around the sides and back.
# -----------------------------------------------------------------------------
hair_col = COLS['03_Hair']
verts, faces = [], []
AZ, POLAR = 72, 28
for i in range(POLAR+1):
    t = i/POLAR
    for j in range(AZ):
        phi = 2*pi*j/AZ
        frontness = max(0, -sin(phi))
        backness = max(0, sin(phi))
        theta_max = 1.90 - .78*frontness + .55*backness
        theta = .008 + (theta_max-.008)*t
        rx, ry, rz = 1.17, .845, 1.245
        verts.append((rx*sin(theta)*cos(phi), .06+ry*sin(theta)*sin(phi), 5.00+rz*cos(theta)))
# noinspection DuplicatedCode
for i in range(POLAR):
    # noinspection DuplicatedCode
    for j in range(AZ):
        # noinspection DuplicatedCode
        faces.append((i*AZ+j, i*AZ+(j+1)%AZ, (i+1)*AZ+(j+1)%AZ, (i+1)*AZ+j))
cap = mesh('Hair cap | clean curved hairline', verts, faces, M['hair'], hair_col)
sub = cap.modifiers.new('Smooth scalp', 'SUBSURF')
sub.levels = 1
sub.render_levels = 1

# A solid, continuous rear mantle prevents the curled locks from separating.
rows = [
    (5.98,.61,.38), (5.65,1.03,.69), (5.10,1.18,.82),
    (4.45,1.24,.91), (3.75,1.31,.97), (3.05,1.40,1.00),
    (2.38,1.47,.96), (1.83,1.42,.85), (1.54,1.25,.70), (1.48,1.08,.58),
]
verts, faces = [], []
BN = 48
for i, (z, rx, ry) in enumerate(rows):
    for j in range(BN+1):
        a = pi*j/BN
        wave = (i/9)**3 * (.12*cos(a*9)+.06*sin(a*5))
        verts.append((rx*cos(a), .07+ry*sin(a), z+wave))
for i in range(len(rows)-1):
    for j in range(BN):
        a = i*(BN+1)+j
        faces.append((a,a+1,a+1+BN+1,a+BN+1))
back = mesh('Rear hair | unified flowing mantle', verts, faces, M['hair_mid'], hair_col)
sol = back.modifiers.new('Hair volume', 'SOLIDIFY')
sol.thickness = .10
sub = back.modifiers.new('Soft mantle', 'SUBSURF')
sub.levels = 2
sub.render_levels = 2

# Layered fringe: broad, flattened locks with clean pointed ends.
bang_specs = [
    ('Far left fringe', [(-.28,-.33,6.12),(-.70,-.61,5.91),(-.96,-.61,5.48),(-.96,-.49,5.18)], [.13,.25,.23,.008]),
    ('Left sweeping fringe', [(-.08,-.37,6.16),(-.37,-.72,5.93),(-.62,-.75,5.52),(-.70,-.67,5.20)], [.14,.28,.23,.008]),
    ('Left centre fringe', [( .07,-.36,6.18),(-.12,-.75,5.93),(-.32,-.82,5.52),(-.36,-.78,5.16)], [.12,.27,.24,.007]),
    ('Centre fine fringe', [( .19,-.31,6.17),( .14,-.77,5.91),( .02,-.85,5.51),( .04,-.81,5.22)], [.10,.24,.19,.006]),
    ('Right centre fringe', [( .26,-.26,6.13),( .43,-.68,5.88),( .44,-.79,5.50),( .39,-.79,5.20)], [.12,.26,.22,.007]),
    ('Right sweeping fringe', [( .34,-.19,6.08),( .70,-.52,5.83),( .76,-.67,5.48),( .72,-.66,5.25)], [.13,.28,.22,.007]),
    ('Far right fringe', [( .42,-.11,6.00),( .91,-.34,5.71),(1.00,-.47,5.36),( .92,-.47,5.12)], [.13,.25,.19,.007]),
]
for i, (name, pts, ws) in enumerate(bang_specs):
    lock('Bangs | '+name, pts, [w*.86 for w in ws], [.050,.072,.060,.005], M['hair_light'] if i in (1,4) else M['hair'])
    groove = []
    for p in catmull(pts[:3], 6)[3:-2]:
        groove.append((p.x, p.y-.078, p.z))
    curve('Bangs fine strand %02d'%i, groove, .006, M['hair_mid'], hair_col, resolution=2)

# Fine part and crown seams, understated and fitted to the cap.
curve('Crown part left', [(.08,-.18,6.23),(-.18,-.39,6.16),(-.48,-.51,6.00),(-.69,-.56,5.82)], .013, M['hair_dark'], hair_col)
curve('Crown part right', [(.10,-.17,6.23),(.38,-.30,6.13),(.65,-.39,5.94),(.82,-.40,5.76)], .012, M['hair_dark'], hair_col)

# Back locks: broad S-curves with varied curled tips, continuous from crown to hem.
for j in range(11):
    u = (j-5)/5
    x0 = u*.78
    x1 = u*1.12 + .22*sin(j*1.8)
    x2 = u*1.28 - .22*cos(j*1.3)
    x3 = u*1.40 + .20*sin(j*1.5)
    tipx = x3 + (.17 if u >= 0 else -.17)*(0.5+abs(u))
    zend = 1.28 + .18*(j%3) + .12*(1-abs(u))
    pts = [
        (x0,.63,5.82-abs(u)*.12),
        (x0*.98,.88,4.95),
        (x1,.99,4.03),
        (x2,1.00,3.15),
        (x3,.88,2.28),
        (x3-.10*sin(j),.73,1.70),
        (tipx,.55,zend+.20),
        (tipx+(.10 if u>=0 else -.10),.42,zend),
    ]
    lock('Back wave %02d | continuous curled lock'%j, pts,
         [.18,.31,.34,.35,.32,.25,.13,.008],
         [.09,.13,.15,.15,.14,.11,.07,.005],
         M['hair'] if j%3 else M['hair_light'], steps=7)
    if j in (1,3,5,7,9):
        hp = [(p[0]-.035,p[1]+.135,p[2]+.02) for p in pts[1:7]]
        curve('Back wave fine sheen %02d'%j, hp, .010, M['hair_glow'], hair_col, resolution=2)

# Side face-framing strands and outer curls.
for s, side in [(-1,'L'),(1,'R')]:
    lock(side+' Face framing long lock', [
        (s*.90,-.24,5.86),(s*1.08,-.38,5.20),(s*1.16,-.43,4.55),
        (s*.99,-.42,3.93),(s*1.28,-.50,3.36),(s*1.08,-.48,2.92),
        (s*1.26,-.42,2.64)], [.15,.23,.24,.22,.18,.12,.007], [.08,.12,.13,.12,.10,.07,.005], M['hair_light'])
    lock(side+' Front shoulder curl', [
        (s*1.03,-.04,4.95),(s*1.40,-.16,4.29),(s*1.16,-.28,3.70),
        (s*1.55,-.30,3.06),(s*1.30,-.29,2.46),(s*1.58,-.36,2.10),
        (s*1.43,-.38,1.89)], [.18,.27,.28,.25,.20,.13,.007], [.10,.15,.15,.13,.11,.08,.005], M['hair'])
    lock(side+' Outer floating curl', [
        (s*1.06,.17,4.80),(s*1.55,.13,4.13),(s*1.36,.07,3.52),
        (s*1.75,-.01,2.88),(s*1.48,-.07,2.25),(s*1.78,-.09,1.85),
        (s*1.60,-.10,1.64)], [.15,.24,.26,.23,.17,.10,.006], [.09,.13,.14,.12,.09,.06,.004], M['hair_mid'])
    # Small airy loop near the temple, characteristic of the reference silhouette.
    pts = [(s*.92,.03,5.90),(s*1.28,.02,5.73),(s*1.40,-.01,5.34),
           (s*1.36,-.07,5.02),(s*1.18,-.11,4.98)]
    curve(side+' Temple loop', pts, .042, M['hair'], hair_col, resolution=4)

# -----------------------------------------------------------------------------
# Outfit: soft oversized hoodie, short black tights and rounded Mary Janes.
# -----------------------------------------------------------------------------
out = COLS['04_Outfit']
body_rows = [(1.98,.77,.44),(2.06,.84,.49),(2.28,.85,.52),(2.60,.81,.53),
             (2.92,.75,.50),(3.18,.68,.44),(3.38,.57,.38),(3.51,.40,.30),(3.57,.31,.26)]
verts, faces = [], []
RN = 64
for z,rx,ry in body_rows:
    for j in range(RN):
        a = 2*pi*j/RN
        wrinkle = .013*sin(5*a+z*2) * (1 if z<2.5 else .4)
        verts.append(((rx+wrinkle)*cos(a),(ry+wrinkle)*sin(a),z))
# noinspection DuplicatedCode
for i in range(len(body_rows)-1):
    for j in range(RN):
        faces.append((i*RN+j,i*RN+(j+1)%RN,(i+1)*RN+(j+1)%RN,(i+1)*RN+j))
faces.append(tuple(reversed(range(RN))))
faces.append(tuple((len(body_rows)-1)*RN+j for j in range(RN)))
hoodie = mesh('Hoodie | oversized soft body', verts, faces, M['cream'], out)
sub = hoodie.modifiers.new('Soft cloth smoothing', 'SUBSURF'); sub.levels=2; sub.render_levels=2

# Hem band follows the body and reads as cloth rather than a hard belt.
lock('Hoodie | thick ribbed hem', [(0,0,2.035)], [.1], [.1], M['cream_shadow'], out) if False else None
hem_rows=[(1.99,.79,.455),(2.04,.845,.495),(2.13,.845,.50)]
v=[]; f=[]
for z,rx,ry in hem_rows:
    for j in range(RN):
        a=2*pi*j/RN; v.append((rx*cos(a),ry*sin(a),z))
# noinspection DuplicatedCode
for i in range(2):
    # noinspection DuplicatedCode
    for j in range(RN): f.append((i*RN+j,i*RN+(j+1)%RN,(i+1)*RN+(j+1)%RN,(i+1)*RN+j))
mesh('Hoodie | cream hem band',v,f,M['cream_shadow'],out)

# Hood volume and rolled opening behind the neck.
uv('Hoodie | folded hood behind neck', (0,.25,3.52), (.61,.36,.32), M['cream_shadow'], out)
curve('Hoodie | rolled hood opening', [(-.43,-.10,3.52),(-.31,-.31,3.54),(0,-.37,3.45),(.31,-.31,3.54),(.43,-.10,3.52)], .068, M['cream_light'], out, resolution=5)

# Puffy sleeves with softly tapered cuffs.
for s, side in [(-1,'L'),(1,'R')]:
    sleeve = lock(side+' Sleeve | oversized puff', [(s*.53,.0,3.30),(s*.79,-.005,3.06),(s*.91,-.04,2.72),(s*.87,-.09,2.38),(s*.82,-.12,2.25)],
         [.27,.36,.35,.27,.23], [.25,.31,.30,.23,.20], M['cream'], out, steps=9, sides=20)
    sleeve['rig_group'] = 'upper_arm.'+side
    cuff = lock(side+' Sleeve | rib cuff', [(s*.845,-.11,2.34),(s*.81,-.13,2.22)], [.235,.22], [.205,.19], M['cream_shadow'], out, steps=5, sides=20)
    cuff['rig_group'] = 'forearm.'+side
    hand = uv(side+' Hand | small rounded fingers', (s*.82,-.14,2.13), (.19,.16,.23), M['skin'], skin_col, 36,20)
    hand['rig_group']='hand.'+side
    for k in range(3):
        x=s*(.75+.06*k)
        curve(side+' Hand finger crease %d'%k, [(x,-.285,2.11),(x,-.278,2.04)], .005, M['skin_soft'], skin_col, resolution=1)

# Kangaroo pocket seams fitted to the front of the hoodie.
curve('Pocket | left diagonal seam', [(-.57,-.405,2.52),(-.45,-.50,2.36),(-.34,-.515,2.25)], .013, M['cream_shadow'], out)
curve('Pocket | right diagonal seam', [( .57,-.405,2.52),( .45,-.50,2.36),( .34,-.515,2.25)], .013, M['cream_shadow'], out)
curve('Pocket | lower curve', [(-.34,-.515,2.25),(0,-.535,2.20),(.34,-.515,2.25)], .010, M['cream_shadow'], out)

# Orange drawcords, eyelets, rounded aglets.
for s, side in [(-1,'L'),(1,'R')]:
    uv(side+' Drawcord eyelet', (s*.22,-.355,3.43), (.055,.024,.055), M['orange_dark'], out, 24,16)
    curve(side+' Orange hoodie drawstring', [(s*.22,-.39,3.43),(s*.23,-.51,3.25),(s*.20,-.535,3.04)], .025, M['orange'], out, resolution=4)
    uv(side+' Drawstring rounded aglet', (s*.20,-.535,3.015), (.043,.037,.075), M['orange'], out, 28,16)

# Legs are deliberately short to retain the 2.5-head silhouette.
for s, side in [(-1,'L'),(1,'R')]:
    ob = lock(side+' Leg | black tights', [(s*.32,.02,2.04),(s*.34,.015,1.62),(s*.33,.00,1.12),(s*.34,-.015,.62),(s*.34,-.03,.40)],
              [.255,.26,.22,.19,.17], [.23,.235,.20,.18,.17], M['black'], out, steps=8, sides=20)
    ob['rig_group']='thigh.'+side
    uv(side+' Shoe | rounded black Mary Jane', (s*.34,-.145,.30), (.30,.46,.235), M['shoe'], out, 48,24)
    uv(side+' Shoe | low charcoal sole', (s*.34,-.16,.155), (.315,.475,.10), M['sole'], out, 48,20)
    # Mary Jane strap follows the instep across X.
    curve(side+' Shoe | instep strap', [(s*.34-.25,-.015,.36),(s*.34-.18,-.02,.48),(s*.34,-.02,.525),(s*.34+.18,-.02,.48),(s*.34+.25,-.015,.36)], .052, M['shoe'], out, resolution=4)
    # Buckle on the outer side, gold rounded rectangular torus.
    pts=[(s*.34+s*.255,-.11,.43),(s*.34+s*.278,-.10,.49),(s*.34+s*.26,.005,.51),(s*.34+s*.235,.02,.43)]
    curve(side+' Shoe | gold buckle',pts,.018,M['gold'],COLS['05_Accessories'],cyclic=True,resolution=3)
    curve(side+' Shoe | toe seam',[(s*.34-.19,-.43,.32),(s*.34,-.51,.36),(s*.34+.19,-.43,.32)],.009,M['sole'],out,resolution=2)

# -----------------------------------------------------------------------------
# Sunflowers, black bow, cream streamers and bead chain.
# -----------------------------------------------------------------------------
acc = COLS['05_Accessories']

# noinspection PyShadowingNames
def sunflower(name, center, radius, col=acc, petals=10):
    cx,cy,cz=center
    for j in range(petals):
        a=2*pi*j/petals
        rr=radius*.54
        x=cx+sin(a)*rr; z=cz+cos(a)*rr
        ob=uv(name+' | petal outline %02d'%j,(x,cy+.018,z),(radius*.185,radius*.09,radius*.39),M['orange_dark'],col,28,16)
        ob.rotation_euler[1]=a
        ob=uv(name+' | golden petal %02d'%j,(x,cy-.022,z),(radius*.155,radius*.075,radius*.355),M['orange'],col,28,16)
        ob.rotation_euler[1]=a
    uv(name+' | ochre centre rim',(cx,cy-.055,cz),(radius*.285,radius*.12,radius*.285),M['orange_dark'],col,36,20)
    uv(name+' | honey centre',(cx,cy-.105,cz),(radius*.235,radius*.10,radius*.235),M['iris_gold'],col,36,20)
    for j in range(12):
        a=2*pi*j/12; r=radius*.14
        uv(name+' | seed %02d'%j,(cx+sin(a)*r,cy-.195,cz+cos(a)*r),(radius*.022,radius*.018,radius*.022),M['orange_dark'],col,16,10)


# noinspection PyShadowingNames
def ribbon(name, points, material, thickness=.035, bevel=.025):
    ob=mesh(name,points,[tuple(range(len(points)))],material,acc)
    sol=ob.modifiers.new('Ribbon thickness','SOLIDIFY'); sol.thickness=thickness
    be=ob.modifiers.new('Soft folded edges','BEVEL'); be.width=bevel; be.segments=3
    return ob

# Large bow sits behind the flower on the viewer's right.
ribbon('Hair bow | left folded loop',[(1.00,.01,5.91),(.72,.00,5.77),(.74,-.03,5.48),(1.08,-.08,5.63),(1.16,-.03,5.87)],M['black'])
ribbon('Hair bow | right folded loop',[(1.08,.01,5.90),(1.43,.03,5.99),(1.53,.00,5.67),(1.21,-.09,5.56),(1.07,-.07,5.77)],M['black'])
uv('Hair bow | centre knot',(1.09,-.09,5.76),(.15,.12,.17),M['black'],acc,32,20)
ribbon('Hair bow | black tail front',[(1.04,-.01,5.67),(1.29,-.03,5.56),(1.38,-.09,5.02),(1.14,-.13,5.12),(.98,-.08,5.54)],M['black'])
ribbon('Hair bow | black tail back',[(1.11,.10,5.66),(1.38,.12,5.50),(1.50,.06,5.10),(1.30,.02,5.16),(1.07,.04,5.51)],M['black'])
# Cream ribbons are longer, warm white, and end in clean V cuts.
ribbon('Ivory streamer | front',[(1.08,.10,5.54),(1.31,.08,5.42),(1.41,-.01,4.77),(1.25,-.02,4.87),(1.14,-.02,4.73),(1.04,.05,5.39)],M['cream_light'])
ribbon('Ivory streamer | back',[(1.19,.21,5.51),(1.41,.19,5.35),(1.49,.15,4.87),(1.35,.13,4.95),(1.23,.12,4.82),(1.09,.15,5.36)],M['cream'])
# Flower in front of bow.
sunflower('Hair sunflower',(1.00,-.43,5.96),.49,petals=10)
# Alternating orange and pearl beads below the streamer knot.
for j in range(7):
    z=5.47-j*.105; x=1.13+.025*sin(j*.9)
    uv('Hair bead chain | %02d'%j,(x,-.28,z),(.046,.042,.052),M['pearl'] if j%2 else M['orange'],acc,24,14)
    if j<6:
        curve('Hair bead link | %02d'%j,[(x,-.28,z-.04),(x,-.28,z-.07)],.010,M['gold'],acc,resolution=2)
# Small sunflower badge on the chest.
sunflower('Hoodie sunflower badge',(.40,-.505,2.91),.25,petals=9)

# -----------------------------------------------------------------------------
# Convert decorative curves for reliable GLB export, then add a compact basic rig.
# -----------------------------------------------------------------------------
bpy.ops.object.select_all(action='DESELECT')
for col in CHAR_COLS:
    for ob in list(col.objects):
        if ob.type == 'CURVE':
            bpy.context.view_layer.objects.active=ob
            ob.select_set(True)
            bpy.ops.object.convert(target='MESH')
            ob.select_set(False)

arm_data=bpy.data.armatures.new('ClaudeChan_BasicSkeleton')
rig=bpy.data.objects.new('ClaudeChan_Rig',arm_data)
COLS['06_Rig'].objects.link(rig)
bpy.context.view_layer.objects.active=rig
rig.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')

# noinspection PyShadowingNames
def bone(name, head, tail, parent=None):
    b=arm_data.edit_bones.new(name); b.head=head; b.tail=tail
    if parent: b.parent=arm_data.edit_bones[parent]
    return b

bone('root',(0,0,0),(0,0,.5))
bone('spine',(0,0,1.55),(0,0,3.52),'root')
bone('head',(0,0,3.52),(0,0,6.20),'spine')
for s,side in [(-1,'L'),(1,'R')]:
    bone('upper_arm.'+side,(s*.50,0,3.30),(s*.88,-.04,2.72),'spine')
    bone('forearm.'+side,(s*.88,-.04,2.72),(s*.81,-.13,2.25),'upper_arm.'+side)
    bone('hand.'+side,(s*.81,-.13,2.25),(s*.81,-.14,2.03),'forearm.'+side)
    bone('thigh.'+side,(s*.32,0,2.03),(s*.34,0,1.12),'root')
    bone('shin.'+side,(s*.34,0,1.12),(s*.34,-.03,.42),'thigh.'+side)
    bone('foot.'+side,(s*.34,-.03,.42),(s*.34,-.42,.25),'shin.'+side)
bpy.ops.object.mode_set(mode='OBJECT')
rig.show_in_front=True
rig.display_type='WIRE'

for col in CHAR_COLS:
    for ob in list(col.objects):
        if ob.type!='MESH': continue
        name=ob.name
        if name.startswith('L ') or name.startswith('R '):
            side=name[0]
        else: side=None
        group=ob.get('rig_group')
        if not group:
            if col in (COLS['01_Skin'],COLS['02_Face'],COLS['03_Hair']) or name.startswith(('Hair ','Ivory streamer')):
                group='head'
            elif 'Shoe' in name and side:
                group='foot.'+side
            elif 'Leg |' in name and side:
                group='thigh.'+side
            elif side and ('Sleeve' in name or 'Hand' in name):
                group='forearm.'+side
            else:
                group='spine'
        vg=ob.vertex_groups.new(name=group)
        vg.add(list(range(len(ob.data.vertices))),1.0,'REPLACE')
        mod=ob.modifiers.new('Basic rigid skin','ARMATURE'); mod.object=rig
        ob.parent=rig

# Blink shape keys collapse each fitted eye layer towards its own centre.
for ob in list(COLS['02_Face'].objects):
    if ob.type=='MESH' and 'blink_center_z' in ob and 'Peach cheek' not in ob.name and 'Eye socket' not in ob.name:
        ob.shape_key_add(name='Basis')
        key=ob.shape_key_add(name='Blink')
        cz=ob['blink_center_z']
        is_lash = 'Upper eyelash' in ob.name or 'Outer eyelash wing' in ob.name
        for i, v in enumerate(key.data):
            if is_lash:
                v.co.z=cz+(v.co.z-cz)*.045
            else:
                # Auxiliary iris/white/detail layers disappear behind the face,
                # leaving one clean closed-lash line instead of stacked slivers.
                v.co.y += .60
        for frame,value in [(1,0),(46,0),(50,1),(54,0),(96,0),(100,1),(104,0),(121,0)]:
            key.value=value; key.keyframe_insert('value',frame=frame)
        if ob.data.shape_keys.animation_data and ob.data.shape_keys.animation_data.action:
            ob.data.shape_keys.animation_data.action.name='ClaudeChan_Blink'

# Gentle idle; the static frame remains the neutral design-sheet stance.
rig.animation_data_create()
action=bpy.data.actions.new('ClaudeChan_Idle')
rig.animation_data.action=action
for frame in [1,31,61,91,121]:
    t=2*pi*(frame-1)/120
    for bn in rig.pose.bones:
        bn.rotation_mode='XYZ'
        bn.rotation_euler=(0,0,0)
    rig.pose.bones['spine'].rotation_euler[1]=.018*sin(t)
    rig.pose.bones['head'].rotation_euler[1]=-.022*sin(t+.25)
    rig.pose.bones['head'].rotation_euler[0]=.010*sin(t)
    rig.pose.bones['upper_arm.L'].rotation_euler[1]=.025*sin(t)
    rig.pose.bones['upper_arm.R'].rotation_euler[1]=-.025*sin(t)
    for bn in rig.pose.bones:
        bn.keyframe_insert('rotation_euler',frame=frame,group=bn.name)
scene=bpy.context.scene
scene.name='ClaudeChan_Studio'
scene.frame_start=1; scene.frame_end=120; scene.render.fps=24
scene.frame_set(1)

# -----------------------------------------------------------------------------
# Studio and rendering.
# -----------------------------------------------------------------------------
studio=COLS['90_Studio']
bpy.ops.mesh.primitive_plane_add(size=2000,location=(0,0,.035))
plane=bpy.context.object; plane.name='Studio cyclorama'; move_to(plane,studio); assign(plane,M['stage'])
world=bpy.data.worlds.new('ClaudeChan warm studio')
scene.world=world; world.use_nodes=True
bg = next((n for n in world.node_tree.nodes if n.type == 'BACKGROUND'), None)
if bg is None:
    bg = world.node_tree.nodes.new('ShaderNodeBackground')
wo = next((n for n in world.node_tree.nodes if n.type == 'OUTPUT_WORLD'), None)
if wo is None:
    wo = world.node_tree.nodes.new('ShaderNodeOutputWorld')
if not any(link.to_node == wo and link.to_socket == wo.inputs['Surface'] for link in world.node_tree.links):
    world.node_tree.links.new(bg.outputs['Background'], wo.inputs['Surface'])
bg.inputs['Color'].default_value=(1.0,.86,.74,1)
bg.inputs['Strength'].default_value=.55

# noinspection PyShadowingNames
def area(name,loc,energy,color,size,target):
    data=bpy.data.lights.new(name,'AREA'); data.energy=energy; data.color=color; data.shape='DISK'; data.size=size
    ob=bpy.data.objects.new(name,data); studio.objects.link(ob); ob.location=loc
    ob.rotation_euler=(Vector(target)-ob.location).to_track_quat('-Z','Y').to_euler()
    return ob
area('Key | large warm softbox',(-4.5,-6.0,9.0),850,(1.0,.88,.76),5.0,(0,0,3.6))
area('Fill | porcelain front',(4.0,-4.0,5.8),550,(.88,.93,1.0),4.0,(0,0,3.8))
area('Rim | hair separation',(1.0,4.5,7.2),900,(1.0,.78,.52),3.5,(0,0,4.0))
area('Front eye catchlight',(0,-5,5.8),130,(1.0,.95,.85),2.0,(0,0,4.8))

cam_data=bpy.data.cameras.new('ClaudeChan_Camera')
cam=bpy.data.objects.new('ClaudeChan_Camera',cam_data); studio.objects.link(cam)
scene.camera=cam; cam_data.type='ORTHO'; cam_data.lens=55
scene.render.engine='BLENDER_EEVEE'
scene.render.image_settings.file_format='PNG'
scene.render.image_settings.color_mode='RGBA'
scene.render.film_transparent=False
scene.render.resolution_percentage=100
scene.render.image_settings.color_depth='8'
scene.render.engine='BLENDER_EEVEE'
scene.render.fps=24
scene.view_settings.view_transform='AgX'
scene.view_settings.look='AgX - Medium High Contrast'
scene.render.image_settings.color_mode='RGB'
scene.render.use_file_extension=True
scene.render.resolution_x=900; scene.render.resolution_y=1000
scene.render.engine='BLENDER_EEVEE'

# Transparent material-free studio, clean contact shadow and a useful opening view.
for screen in bpy.data.screens:
    for ar in screen.areas:
        if ar.type=='VIEW_3D':
            ar.spaces.active.region_3d.view_distance=9
            ar.spaces.active.region_3d.view_location=Vector((0,0,3.3))

bpy.ops.object.select_all(action='DESELECT')
rig.select_set(True); bpy.context.view_layer.objects.active=rig
scene.frame_set(1)

# Save the complete editable source before export.
blend_path=os.path.join(OUT,'claude_chan.blend')
bpy.ops.wm.save_as_mainfile(filepath=blend_path)

bpy.ops.object.select_all(action='DESELECT')
rig.select_set(True)
for col in CHAR_COLS:
    for ob in col.objects: ob.select_set(True)
bpy.context.view_layer.objects.active=rig
glb_path=os.path.join(OUT,'claude_chan.glb')
bpy.ops.export_scene.gltf(filepath=glb_path,export_format='GLB',use_selection=True,
    export_animations=True,export_animation_mode='SCENE',export_anim_scene_split_object=False,
    export_nla_strips_merged_animation_name='ClaudeChan_Idle_Blink',
    export_skins=True,export_morph=True,export_morph_animation=True,export_yup=True,
    export_apply=False,export_extras=True)


# noinspection PyShadowingNames
def render_view(filename, position, target, scale, res=(900,1000)):
    cam.location=position
    cam.rotation_euler=(Vector(target)-cam.location).to_track_quat('-Z','Y').to_euler()
    cam_data.ortho_scale=scale
    scene.render.resolution_x,scene.render.resolution_y=res
    scene.render.filepath=os.path.join(OUT,filename)
    bpy.ops.render.render(write_still=True)

render_view('front.png',(0,-12,4.20),(0,0,3.20),7.05)
render_view('three_quarter.png',(8,-12,4.7),(0,0,3.20),7.10)
render_view('side.png',(12,0,4.20),(0,0,3.20),7.05)
render_view('back.png',(0,12,4.20),(0,0,3.20),7.05)
render_view('face.png',(0,-12,5.80),(0,-.02,4.98),3.30,(1000,1000))

# Restore a front camera and save the finished scene with final render settings.
cam.location=(0,-12,4.20)
cam.rotation_euler=(Vector((0,0,3.20))-cam.location).to_track_quat('-Z','Y').to_euler()
cam_data.ortho_scale=7.05
scene.render.resolution_x=900; scene.render.resolution_y=1000
scene.render.filepath=os.path.join(OUT,'front.png')
bpy.ops.wm.save_as_mainfile(filepath=blend_path)
print('CLAUDE_CHAN_BUILD_COMPLETE')
print('BLEND',blend_path)
print('GLB',glb_path)
print('MESHES',sum(1 for c in CHAR_COLS for o in c.objects if o.type=='MESH'))
print('BONES',len(rig.data.bones))
