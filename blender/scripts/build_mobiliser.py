"""Étape 3 « Mobiliser » : en plein jour, une foule de papier se lève.

Usage (depuis la racine du dépôt) :
    /Applications/Blender.app/Contents/MacOS/Blender -b -P blender/scripts/build_mobiliser.py -- \
        --out renders/mobiliser_v1.png [--samples 384] [--res-scale 1.0] [--frame N] [--no-render]

D'après la maquette (artboard Mobiliser) : trois rangs de silhouettes découpées, du plus
sombre (fond) au plus clair (devant), trois pancartes qui se lèvent au-dessus de la foule,
des pétitions qui s'envolent vers la page du fond, talus lavande au premier plan.

Charte : l'orange #ff6028 de la maquette est remplacé (réservé au don) par #c94417
(cœur, coches) et le jaune #fce283 (pancarte centrale).
Éthique : silhouettes humaines abstraites (tête et buste), aucun visage, aucun animal.
"""

import math
import os
import random
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from popup_common import *  # noqa: E402,F401,F403  (briques du livre, voir popup_common.py)

PAPER_T = 0.0003
CROWD_T = 0.0010       # carton des silhouettes

# Rangs : (nom, y, hauteur d'une silhouette, nombre, matière, images du dépliage)
ROWS = (
    ("RowBack", -0.030, 0.040, 10, 'crowd_back', (15, 60)),
    ("RowMid", -0.058, 0.044, 9, 'crowd_mid', (25, 70)),
    ("RowFront", -0.086, 0.048, 8, 'crowd_front', (35, 80)),
)
TALUS_Y = (-0.122, -0.168)

# Pancartes : rang porteur, x, hauteur du manche, largeur, hauteur, inclinaison, panneau, décor
SIGNS = (
    ("RowMid", -0.040, 0.050, 0.030, 0.020, -5, 'white', 'heart'),
    ("RowBack", 0.012, 0.056, 0.032, 0.020, 4, 'yellow', 'lines'),
    ("RowMid", 0.048, 0.046, 0.024, 0.017, 8, 'white', None),
)

# Pétitions : position finale (u, v sur la page du fond), rotation dans le plan
PETITIONS = ((-0.052, 0.112, -14), (0.056, 0.124, 12), (0.002, 0.152, -4))


# ----------------------------------------------------------------------- materials

def step_materials():
    P = paper_material
    crowd = dict(rough=0.86, tone_var=0.12, bump=0.6, bump_dist=0.0001, fiber_scale=900,
                 flecks=0.15, translucency=0.03, sss=0.0)
    return {
        'crowd_back': P("CrowdBack", (0.040, 0.041, 0.178), **crowd),      # #393a75
        'crowd_mid': P("CrowdMid", (0.078, 0.087, 0.392), **crowd),        # #4f53a8
        'crowd_front': P("CrowdFront", (0.115, 0.138, 0.693), **crowd),    # #5f68d9
        'white': P("SignWhite", (0.85, 0.85, 0.83), rough=0.88, tone_var=0.04, bump=0.35,
                   translucency=0.08, sss=0.0),
        'yellow': P("SignYellow", (0.97, 0.76, 0.23), rough=0.88, tone_var=0.06, bump=0.35,
                    translucency=0.08, sss=0.0),
        'red': P("HeartRed", (0.58, 0.058, 0.008), rough=0.85, tone_var=0.06, bump=0.3,
                 translucency=0.03, sss=0.0),                               # #c94417
        'ink': P("SignInk", (0.03, 0.03, 0.035), rough=0.7, tone_var=0.08, bump=0.2,
                 translucency=0.0, sss=0.0),
        'stick': P("StickCard", (0.05, 0.045, 0.04), rough=0.8, tone_var=0.1, bump=0.4,
                   translucency=0.0, sss=0.0),
        'grey': P("LineGrey", (0.55, 0.55, 0.57), rough=0.8, tone_var=0.04, bump=0.2,
                  translucency=0.0, sss=0.0),
        'talus': P("LavenderTalus", (0.35, 0.38, 0.85), rough=0.84, tone_var=0.08, bump=0.5,
                   translucency=0.04, sss=0.0),                              # #a0a6ee
        'talus2': P("LavenderTalus2", (0.24, 0.26, 0.66), rough=0.84, tone_var=0.08, bump=0.5,
                    translucency=0.03, sss=0.0),
    }


# ------------------------------------------------------------------------ geometry

def person_outline(h, head_jitter=0.0):
    """Silhouette d'après le symbole « perso » de la maquette (tête r=9, buste de 30 de large),
    tête reliée au buste par un cou (une seule découpe). Points (x, z), base à z=0."""
    s = h / 43.0
    P = lambda u, v: (u * s, (34.0 - v) * s)      # noqa: E731  (repère SVG, y vers le bas)
    r = 9.0 * (1.0 + head_jitter)
    hc = 4.0                                       # tête abaissée : cou court
    neck = 4.6
    # épaules plus carrées qu'une demi-ellipse (superellipse)
    sx = lambda a: 15.0 * math.cos(a) ** 0.55      # noqa: E731
    sy = lambda a: 34.0 - 21.0 * math.sin(a) ** 1.2   # noqa: E731
    a_n = math.acos((neck / 15.0) ** (1 / 0.55))
    pts = [P(-15.0, 34.0)]
    pts += [P(-sx(a), sy(a)) for a in (a_n * k / 10 for k in range(1, 11))]
    yn = math.sqrt(r * r - neck * neck)
    a0 = math.atan2(yn, -neck)                     # sous la tête, côté gauche
    a1 = math.atan2(yn, neck) + math.tau           # sous la tête, côté droit
    pts += [P(r * math.cos(a), hc + r * math.sin(a)) for a in
            (a0 + (a1 - a0) * k / 24 for k in range(25))]
    pts += [P(sx(a), sy(a)) for a in (a_n * (10 - k) / 10 for k in range(0, 10))]
    pts.append(P(15.0, 34.0))
    return pts


def build_row(name, y, h, count, mat, rng):
    """Un rang de foule : une bande de pied + des silhouettes légèrement décalées en profondeur
    (couches de papier collées, pas de faces coplanaires). Construit autour de son pivot."""
    pv = link(bpy.data.objects.new(name + "Pivot", None))
    pv.empty_display_size = 0.01
    pv.location = (0.0, y, 0.0)
    band_h = 0.006
    x0, x1 = -0.125, 0.125
    polys = [[Vector((x0, 0.0, 0.0)), Vector((x1, 0.0, 0.0)),
              Vector((x1, 0.0, band_h)), Vector((x0, 0.0, band_h))]]
    step = (x1 - x0 - 0.02) / (count - 1)
    for i in range(count):
        cx = x0 + 0.01 + i * step + rng.uniform(-0.003, 0.003)
        hh = h * rng.uniform(0.9, 1.08)
        dy = 0.0006 * (1 if i % 2 else -1) + rng.uniform(-0.0002, 0.0002)
        outline = person_outline(hh, rng.uniform(-0.08, 0.1))
        polys.append([Vector((cx + px, dy, band_h * 0.6 + pz)) for px, pz in outline])
    ob = mesh_from_polys(name, polys, mat, normal_hint=(0, -1, 0))
    solidify(ob, CROWD_T, -1)
    ob.parent = pv
    ob["bake_size"] = 1024
    ob["rough"] = 0.86
    return pv


def build_sign(mats, row_pivot, i, x, stick_h, w, h, tilt, board, deco):
    """Pancarte : manche en carton + panneau + décor collé. Le groupe monte depuis le rang."""
    g = link(bpy.data.objects.new(f"Sign{i}", None))
    g.empty_display_size = 0.01
    g.parent = row_pivot
    g.location = (x, -0.0015, 0.0)
    g.rotation_euler.y = math.radians(tilt)

    stick = box(f"SignStick{i}", -0.0013, 0.0013, -0.0006, 0.0006, 0.004, stick_h, mats['stick'])
    stick.parent = g
    stick["bake_size"] = 256
    z0 = stick_h - h * 0.3
    b = box(f"SignBoard{i}", -w / 2, w / 2, -0.0016, -0.0006, z0, z0 + h, mats[board])
    bevel(b, 0.0002)
    b.parent = g
    b["bake_size"] = 512
    b["rough"] = 0.88
    zc, yf = z0 + h / 2, -0.0018
    if deco == 'heart':
        r = h * 0.22
        pts = []
        for k in range(48):           # cœur paramétrique
            t = math.tau * k / 48
            hx = 16 * math.sin(t) ** 3
            hz = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
            pts.append(Vector((hx / 16 * r * 1.1, yf, zc + hz / 16 * r)))
        d = mesh_from_polys(f"SignHeart{i}", [pts], mats['red'], normal_hint=(0, -1, 0))
    elif deco == 'lines':
        lw = w * 0.62
        d = mesh_from_polys(f"SignLines{i}", [
            [Vector((-lw / 2, yf, zc + 0.002)), Vector((lw / 2, yf, zc + 0.002)),
             Vector((lw / 2, yf, zc + 0.0048)), Vector((-lw / 2, yf, zc + 0.0048))],
            [Vector((-lw * 0.38, yf, zc - 0.0045)), Vector((lw * 0.38, yf, zc - 0.0045)),
             Vector((lw * 0.38, yf, zc - 0.0017)), Vector((-lw * 0.38, yf, zc - 0.0017))],
        ], mats['ink'], normal_hint=(0, -1, 0))
    else:
        return g
    solidify(d, PAPER_T * 0.6, -1)
    d.parent = g
    d["bake_size"] = 256
    return g


def build_petition(mats, i):
    """Feuille de pétition : papier blanc, coche #c94417, ligne de signature grise.
    Construite dans le plan (x, z), face vers -y ; placée et animée par son groupe."""
    g = link(bpy.data.objects.new(f"Petition{i}", None))
    g.empty_display_size = 0.01
    w, h = 0.022, 0.029
    sheet = box(f"PetitionSheet{i}", -w / 2, w / 2, -0.0002, 0.0001, -h / 2, h / 2, mats['white'])
    sheet.parent = g
    sheet["bake_size"] = 256
    yf = -0.0004
    t = 0.0014                        # épaisseur du trait de la coche
    a, b, c = Vector((-0.005, yf, 0.0)), Vector((-0.0015, yf, -0.004)), Vector((0.006, yf, 0.0055))
    def seg(p, q):                    # noqa: E306
        d = (q - p).normalized()
        n = Vector((-d.z, 0.0, d.x)) * t / 2
        return [p - n, q - n, q + n, p + n]
    chk = mesh_from_polys(f"PetitionCheck{i}", [seg(a, b), seg(b, c)], mats['red'], normal_hint=(0, -1, 0))
    solidify(chk, PAPER_T * 0.5, -1)
    chk.parent = g
    chk["bake_size"] = 256
    ln = mesh_from_polys(f"PetitionLine{i}", [[Vector((-0.0065, yf, -0.0095)), Vector((0.0065, yf, -0.0095)),
                                               Vector((0.0065, yf, -0.008)), Vector((-0.0065, yf, -0.008))]],
                         mats['grey'], normal_hint=(0, -1, 0))
    solidify(ln, PAPER_T * 0.5, -1)
    ln.parent = g
    ln["bake_size"] = 256
    return g


# --------------------------------------------------------------------- light, camera

def build_lights_world(scene):
    # Plein jour : soleil franc depuis l'avant-gauche, assez haut ; ombres vers la page du fond
    sd = bpy.data.lights.new("DaySun", 'SUN')
    sd.color = (1.0, 0.94, 0.84)
    sd.energy = 3.2
    sd.angle = math.radians(6.0)
    so = link(bpy.data.objects.new("DaySun", sd))
    so.rotation_euler = Vector((0.45, 0.50, -0.74)).normalized().to_track_quat('-Z', 'Y').to_euler()

    fd = bpy.data.lights.new("SkyFill", 'AREA')
    fd.shape = 'DISK'
    fd.size = 0.6
    fd.color = (0.80, 0.88, 1.0)
    fd.energy = 1.6
    fo = link(bpy.data.objects.new("SkyFill", fd))
    fo.location = (0.05, -0.32, 0.38)
    look_at(fo, (0.0, -0.05, 0.05))

    world = bpy.data.worlds.new("Day")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get('Background') or nt.nodes.new('ShaderNodeBackground')
    bg.inputs['Color'].default_value = (0.20, 0.23, 0.28, 1)
    bg.inputs['Strength'].default_value = 1.0
    out = nt.nodes.get('World Output') or nt.nodes.new('ShaderNodeOutputWorld')
    nt.links.new(bg.outputs['Background'], out.inputs['Surface'])
    return so


def build_camera(scene, focus):
    cd = bpy.data.cameras.new("Macro")
    cd.lens = 46
    cd.sensor_fit = 'VERTICAL'
    cd.sensor_height = 36
    cd.clip_start = 0.005
    cd.dof.use_dof = True
    cd.dof.focus_object = focus
    cd.dof.aperture_fstop = 4.5
    cd.dof.aperture_blades = 7
    co = link(bpy.data.objects.new("Macro", cd))
    co.location = (0.0, -0.35, 0.17)
    look_at(co, (0.0, -0.035, 0.068))
    scene.camera = co


# ----------------------------------------------------------------------- animation

def animate(scene, back_parts, rows, signs, petitions):
    _, _, _, center = back_frame()
    O = bpy.data.objects
    back = pivot("BackPagePivot", (0, center.y, center.z), back_parts)
    key(back, 'rotation_euler', [(1, math.radians(85)), (60, 0.0)], 0)

    for (name, *_, (f0, f1)), pv in zip(ROWS, rows):
        key(pv, 'rotation_euler', [(1, math.radians(-89)), (f0, math.radians(-89)), (f1, 0.0)], 0)

    # Les pancartes se lèvent au-dessus de la foule, l'une après l'autre
    for k, g in enumerate(signs):
        f0 = 76 + 5 * k
        key(g, 'location', [(1, -0.035), (f0, -0.035), (f0 + 16, 0.0)], 2)

    # Les pétitions sortent de la foule et montent se coller sur la page du fond
    m_page = page_matrix()
    for k, (g, (u, v, rot)) in enumerate(zip(petitions, PETITIONS)):
        end = m_page @ Vector((u, v, 0.006))
        start = Vector((u * 0.6, -0.07, 0.03))
        mid = start.lerp(end, 0.55) + Vector((0.012 * (1 if k % 2 else -1), -0.01, 0.02))
        f0 = 84 + 6 * k
        g.rotation_mode = 'XYZ'
        frames = ((1, start, 0.0), (f0, start, 0.0), (f0 + 12, mid, 0.6), (f0 + 26, end, 1.0))
        for f, loc, sc in frames:
            g.location = loc
            # jamais 0 : l'export glTF inverse la matrice du parent à l'image 1
            g.scale = (max(sc, 0.02),) * 3
            g.rotation_euler = (math.radians(-BACK_TILT_DEG * sc), 0.0, 0.0)
            g.rotation_euler.y = math.radians(rot * sc + (1 - sc) * 25 * (1 if k % 2 else -1))
            g.keyframe_insert('location', frame=f)
            g.keyframe_insert('scale', frame=f)
            g.keyframe_insert('rotation_euler', frame=f)

    for name, y, f0, f1 in (("TalusBack", TALUS_Y[0], 30, 80), ("TalusFront", TALUS_Y[1], 40, 88)):
        tp = pivot(name + "Pivot", (0, y, 0), [O[name]])
        key(tp, 'rotation_euler', [(1, math.radians(-89)), (f0, math.radians(-89)), (f1, 0.0)], 0)

    scene.render.fps = FPS
    scene.frame_start = 1
    scene.frame_end = FRAME_END


BACK_TILT_DEG = math.degrees(BACK_TILT)


# --------------------------------------------------------------------------- main

def main():
    args = parse_args("renders/mobiliser_v1.png", "blender/mobiliser.blend")
    scene = reset()
    rng = random.Random(args.seed + 3)

    mats = book_materials()
    mats.update(step_materials())

    back_parts = build_book(mats)
    rows = [build_row(name, y, h, n, mats[m], rng) for name, y, h, n, m, _ in ROWS]
    by_name = {pv.name[:-5]: pv for pv in rows}
    signs = [build_sign(mats, by_name[row], i, x, sh, w, h, tilt, board, deco)
             for i, (row, x, sh, w, h, tilt, board, deco) in enumerate(SIGNS)]
    petitions = [build_petition(mats, i) for i in range(len(PETITIONS))]
    build_talus(mats, rng, y=TALUS_Y[0], base_h=0.010, amp=0.004, mat=mats['talus2'], name="TalusBack",
                bow=0.003, valley=0.0)
    build_talus(mats, rng, y=TALUS_Y[1], base_h=0.018, amp=0.007, mat=mats['talus'], name="TalusFront",
                bow=0.005, valley=0.35, valley_x=0.0, valley_w=0.08)

    focus = link(bpy.data.objects.new("FocusCrowd", None))
    focus.location = (0.0, -0.058, 0.035)
    build_lights_world(scene)
    build_camera(scene, focus)
    animate(scene, back_parts, rows, signs, petitions)
    finish(scene, args)


if __name__ == "__main__":
    main()
