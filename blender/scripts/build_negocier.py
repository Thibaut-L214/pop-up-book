"""Étape 4 « Négocier » : face à face, puis l'engagement scellé.

Usage (depuis la racine du dépôt) :
    /Applications/Blender.app/Contents/MacOS/Blender -b -P blender/scripts/build_negocier.py -- \
        --out renders/negocier_v1.png [--samples 384] [--res-scale 1.0] [--frame N] [--no-render]

D'après la maquette (artboard Negocier) : trois sièges d'entreprise en papier au fond,
deux personnes face à face (association en bleu, entreprise en gris), bulles de dialogue,
table sombre où l'engagement est signé et scellé, talus gris clair.

Charte : pas d'emplacement de logo (aucune marque réelle) ; le sceau de la maquette
(#ff6028, réservé au don) devient #c94417.
Éthique : silhouettes abstraites, bâtiments génériques sans enseigne.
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
TALUS_Y = (-0.128, -0.172)

# Sièges : nom, x0, x1, y avant, profondeur, hauteur, matière, décor, images du dépliage
TOWERS = (
    ("TowerLeft", -0.066, -0.031, -0.030, 0.018, 0.100, 'grey', 'windows', (10, 52)),
    ("TowerCenter", -0.026, 0.026, -0.022, 0.020, 0.140, 'white', 'bands', (16, 60)),
    ("TowerRight", 0.032, 0.067, -0.032, 0.018, 0.085, 'grey', 'windows', (22, 64)),
)
PEOPLE = (  # nom, x, y, rotation z, miroir, matière, images
    ("PersonLeft", -0.044, -0.066, -12.0, False, 'blue', (34, 74)),
    ("PersonRight", 0.044, -0.066, 12.0, True, 'darkgrey', (40, 80)),
)
BUBBLES = (  # u, v sur la page du fond, côté de la pointe, images d'apparition
    (-0.050, 0.150, -1, (78, 88, 92)),
    (0.052, 0.166, 1, (88, 98, 102)),
)
TABLE_Y = -0.098       # bord avant de la table
TABLE_H = 0.022


# ----------------------------------------------------------------------- materials

def step_materials():
    P = paper_material
    card = dict(rough=0.88, tone_var=0.08, bump=0.5, bump_dist=0.0001, fiber_scale=900,
                flecks=0.15, translucency=0.03, sss=0.0)
    return {
        'grey': P("TowerGrey", (0.61, 0.61, 0.62), **card),            # #cdcdce
        'white': P("TowerWhite", (0.85, 0.85, 0.84), **card),
        'window': P("WindowGrey", (0.34, 0.34, 0.34), **card),        # #9e9e9d
        'band': P("GlassBand", (0.74, 0.75, 0.96), **card),           # #dfe0fa
        'blue': P("PersonBlue", (0.115, 0.138, 0.693), **card),       # #5f68d9
        'darkgrey': P("PersonGrey", (0.059, 0.058, 0.064), **card),   # #454447
        'table': P("TableDark", (0.014, 0.013, 0.016), rough=0.78, tone_var=0.15, bump=0.5,
                   translucency=0.0, sss=0.0, sheen=0.3),             # #201f22
        'sheet': P("AgreementPaper", (0.86, 0.86, 0.84), rough=0.88, tone_var=0.04, bump=0.3,
                   translucency=0.08, sss=0.0),
        'line': P("LineGrey", (0.55, 0.55, 0.57), rough=0.8, tone_var=0.04, bump=0.2,
                  translucency=0.0, sss=0.0),
        'seal': P("SealRed", (0.58, 0.058, 0.008), rough=0.45, tone_var=0.12, bump=0.6,
                  translucency=0.0, sss=0.0),                         # #c94417, cire
        'pen': P("PenBlue", (0.115, 0.138, 0.693), rough=0.35, tone_var=0.04, bump=0.1,
                 translucency=0.0, sss=0.0),
        'talus': P("GreyTalus", (0.61, 0.61, 0.62), rough=0.86, tone_var=0.08, bump=0.5,
                   translucency=0.04, sss=0.0),
        'talus2': P("GreyTalus2", (0.42, 0.42, 0.44), rough=0.86, tone_var=0.08, bump=0.5,
                    translucency=0.03, sss=0.0),
    }


# ------------------------------------------------------------------------ geometry

def quad(p0, p1, p2, t):
    return ((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
            (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1])


def profile_outline(h, mirror=False):
    """Silhouette de trois quarts d'après la maquette (tête r=13 en (84, 222), buste
    asymétrique tourné vers la droite), une seule découpe avec un cou. Points (x, z)."""
    s = h / 91.0
    hx, hy, r, n0, n1 = 84.0, 226.0, 13.0, 79.0, 89.0   # tête abaissée : cou court
    left = [quad((60, 300), (60, 240), (84, 240), k / 16) for k in range(17)]
    left = [p for p in left if p[0] < n0] + [(n0, 241.0)]
    right = [quad((84, 240), (108, 240), (110, 266), k / 16) for k in range(17)]
    right = [(n1, 241.0)] + [p for p in right if p[0] > n1] + [(110, 300)]
    a0 = math.atan2(math.sqrt(r * r - (n0 - hx) ** 2), n0 - hx)
    a1 = math.atan2(math.sqrt(r * r - (n1 - hx) ** 2), n1 - hx) + math.tau
    head = [(hx + r * math.cos(a), hy + r * math.sin(a)) for a in
            (a0 + (a1 - a0) * k / 28 for k in range(29))]
    pts = left + head + right
    out = [((u - hx) * s, (300.0 - v) * s) for u, v in pts]
    if mirror:
        out = [(-x, z) for x, z in reversed(out)]
    return out


def build_tower(mats, name, x0, x1, yf, depth, h, mat, deco):
    pv = group(name + "Pivot")
    pv.location = (0.0, yf, 0.0)
    body = box(name, x0, x1, 0.0, depth, 0.0, h, mats[mat])
    bevel(body, 0.0004)
    child(body, pv, bake_size=1024 if h > 0.12 else 512, rough=0.88)
    polys, yfront = [], -0.0002
    w = x1 - x0
    if deco == 'windows':
        ww, wh = w * 0.22, 0.005
        for row in range(int((h - 0.03) / 0.011)):
            z = h - 0.012 - row * 0.011
            for cx in (x0 + w * 0.3, x0 + w * 0.7):
                polys.append([Vector((cx - ww / 2, yfront, z - wh)), Vector((cx + ww / 2, yfront, z - wh)),
                              Vector((cx + ww / 2, yfront, z)), Vector((cx - ww / 2, yfront, z))])
        dmat = mats['window']
    else:
        for k in range(6):
            z = h - 0.026 - k * 0.0135
            polys.append([Vector((x0 + w * 0.12, yfront, z - 0.0042)), Vector((x1 - w * 0.12, yfront, z - 0.0042)),
                          Vector((x1 - w * 0.12, yfront, z)), Vector((x0 + w * 0.12, yfront, z))])
        dmat = mats['band']
    d = mesh_from_polys(name + "Front", polys, dmat, normal_hint=(0, -1, 0))
    solidify(d, PAPER_T * 0.6, -1)
    child(d, pv, bake_size=512)
    return pv


def build_person(mats, name, x, y, rot, mirror, mat):
    pv = group(name + "Pivot")
    pv.location = (x, y, 0.0)
    pv.rotation_euler.z = math.radians(rot)
    pts = profile_outline(0.064, mirror)
    ob = mesh_from_polys(name, [[Vector((px, 0.0, pz)) for px, pz in pts]], mats[mat],
                         normal_hint=(0, -1, 0))
    solidify(ob, 0.001, -1)
    child(ob, pv, bake_size=512, rough=0.88)
    return pv


def build_table(mats):
    pv = group("TablePivot")
    pv.location = (0.0, TABLE_Y, 0.0)
    top = box("TableTop", -0.072, 0.072, 0.0, 0.028, TABLE_H, TABLE_H + 0.0016, mats['table'])
    bevel(top, 0.0003)
    child(top, pv, bake_size=1024, rough=0.78)
    apron = box("TableApron", -0.070, 0.070, 0.0, 0.0014, 0.0, TABLE_H, mats['table'])
    child(apron, pv, bake_size=512, rough=0.78)

    zt = TABLE_H + 0.0016
    # l'engagement : feuille posée, deux lignes, sceau de cire, stylo
    doc = group("Agreement", parent=pv)
    doc.location = (-0.002, 0.013, zt)
    doc.rotation_euler.z = math.radians(4)
    sheet = box("AgreementSheet", -0.017, 0.017, -0.011, 0.011, 0.0, 0.0003, mats['sheet'])
    child(sheet, doc, bake_size=256, rough=0.88)
    lines = mesh_from_polys("AgreementLines", [
        [Vector((-0.012, 0.004, 0.00035)), Vector((0.006, 0.004, 0.00035)),
         Vector((0.006, 0.0055, 0.00035)), Vector((-0.012, 0.0055, 0.00035))],
        [Vector((-0.012, -0.0005, 0.00035)), Vector((0.012, -0.0005, 0.00035)),
         Vector((0.012, 0.001, 0.00035)), Vector((-0.012, 0.001, 0.00035))],
    ], mats['line'], normal_hint=(0, 0, 1))
    solidify(lines, PAPER_T * 0.4, -1)
    child(lines, doc, bake_size=256)

    seal_g = group("Seal", parent=doc)
    seal_g.location = (0.0105, -0.0055, 0.0003)
    rng = random.Random(7)
    pts = [Vector(((0.0036 + rng.uniform(-0.0003, 0.0003)) * math.cos(math.tau * k / 28),
                   (0.0036 + rng.uniform(-0.0003, 0.0003)) * math.sin(math.tau * k / 28), 0.0012))
           for k in range(28)]
    seal = mesh_from_polys("SealWax", [pts], mats['seal'], normal_hint=(0, 0, 1))
    solidify(seal, 0.0012, -1)
    bevel(seal, 0.0004, 3)
    child(seal, seal_g, bake_size=256, rough=0.45)

    pen_g = group("Pen", parent=pv)
    pen_g.location = (0.030, 0.012, zt + 0.0011)
    pen_g.rotation_euler.z = math.radians(-18)
    bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.0011, depth=0.030,
                                        rotation=(0.0, math.radians(90), 0.0))
    pen = bpy.context.active_object
    pen.name = "PenBody"
    pen.data.materials.append(mats['pen'])
    child(pen, pen_g, bake_size=256, rough=0.35)
    return pv, seal_g, pen_g


def build_bubble(mats, i, u, v, side):
    """Bulle de dialogue en papier collée sur la page du fond (cale de 8 mm)."""
    g = group(f"Bubble{i}", matrix=page_matrix() @ Matrix.Translation((u, v, 0.008)))
    w, h, tail = 0.034, 0.018, 0.006
    x0, x1, z0, z1 = -w / 2, w / 2, -h / 2, h / 2
    tx = x0 + 0.007 if side < 0 else x1 - 0.007
    if side < 0:
        outline = [(x0, z0), (tx, z0), (tx - 0.006, z0 - tail), (tx + 0.004, z0),
                   (x1, z0), (x1, z1), (x0, z1)]
    else:
        outline = [(x0, z0), (tx - 0.004, z0), (tx + 0.006, z0 - tail), (tx, z0),
                   (x1, z0), (x1, z1), (x0, z1)]
    # repère page : x = u, y = v (vers le haut de la page), z = vers la caméra
    shape = mesh_from_polys(f"BubblePaper{i}", [[Vector((x, z, 0.0)) for x, z in outline]],
                            mats['sheet'], normal_hint=(0, 0, 1))
    solidify(shape, PAPER_T * 1.5, -1)
    child(shape, g, bake_size=256, rough=0.88)
    lines = mesh_from_polys(f"BubbleLines{i}", [
        [Vector((x0 + 0.005, 0.0025, 0.0003)), Vector((x1 - 0.005, 0.0025, 0.0003)),
         Vector((x1 - 0.005, 0.0045, 0.0003)), Vector((x0 + 0.005, 0.0045, 0.0003))],
        [Vector((x0 + 0.005, -0.0035, 0.0003)), Vector((x0 + 0.020, -0.0035, 0.0003)),
         Vector((x0 + 0.020, -0.0015, 0.0003)), Vector((x0 + 0.005, -0.0015, 0.0003))],
    ], mats['line'], normal_hint=(0, 0, 1))
    solidify(lines, PAPER_T * 0.4, -1)
    child(lines, g, bake_size=256)
    return g


# --------------------------------------------------------------------- light, camera

def build_lights_world(scene):
    # Lumière de bureau : soleil neutre depuis l'avant-droite, ombres vers la gauche et le fond
    sd = bpy.data.lights.new("OfficeSun", 'SUN')
    sd.color = (1.0, 0.97, 0.92)
    sd.energy = 3.2
    sd.angle = math.radians(4.0)
    so = link(bpy.data.objects.new("OfficeSun", sd))
    so.rotation_euler = Vector((-0.74, 0.36, -0.57)).normalized().to_track_quat('-Z', 'Y').to_euler()

    fd = bpy.data.lights.new("SoftFill", 'AREA')
    fd.shape = 'DISK'
    fd.size = 0.6
    fd.color = (0.92, 0.95, 1.0)
    fd.energy = 1.4
    fo = link(bpy.data.objects.new("SoftFill", fd))
    fo.location = (-0.18, -0.30, 0.34)
    look_at(fo, (0.0, -0.05, 0.05))

    world = bpy.data.worlds.new("Office")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get('Background') or nt.nodes.new('ShaderNodeBackground')
    bg.inputs['Color'].default_value = (0.22, 0.23, 0.25, 1)
    bg.inputs['Strength'].default_value = 1.0
    out = nt.nodes.get('World Output') or nt.nodes.new('ShaderNodeOutputWorld')
    nt.links.new(bg.outputs['Background'], out.inputs['Surface'])


def build_camera(scene, focus):
    cd = bpy.data.cameras.new("Macro")
    cd.lens = 42
    cd.sensor_fit = 'VERTICAL'
    cd.sensor_height = 36
    cd.clip_start = 0.005
    cd.dof.use_dof = True
    cd.dof.focus_object = focus
    cd.dof.aperture_fstop = 6.3
    cd.dof.aperture_blades = 7
    co = link(bpy.data.objects.new("Macro", cd))
    co.location = (0.0, -0.35, 0.178)
    look_at(co, (0.0, -0.042, 0.068))
    scene.camera = co


# ----------------------------------------------------------------------- animation

def pop_up(pv, f0, f1, depth_axis=None):
    key(pv, 'rotation_euler', [(1, math.radians(-89)), (f0, math.radians(-89)), (f1, 0.0)], 0)
    if depth_axis is not None:     # la profondeur se déplie avec la pièce (carton plié)
        key(pv, 'scale', [(1, 0.06), (f0, 0.06), (f1, 1.0)], depth_axis)


def animate(scene, back_parts, towers, people, table, seal, pen, bubbles):
    _, _, _, center = back_frame()
    O = bpy.data.objects
    back = pivot("BackPagePivot", (0, center.y, center.z), back_parts)
    key(back, 'rotation_euler', [(1, math.radians(85)), (60, 0.0)], 0)

    for pv, (*_, (f0, f1)) in zip(towers, TOWERS):
        pop_up(pv, f0, f1, depth_axis=1)
    for pv, (*_, (f0, f1)) in zip(people, PEOPLE):
        pop_up(pv, f0, f1)                 # ordre XYZ : la bascule se fait autour du pied tourné
    pop_up(table, 44, 82, depth_axis=1)

    # Le stylo glisse sur la table, puis le sceau tombe : l'engagement est scellé
    key(pen, 'location', [(1, pen.location.x + 0.03), (90, pen.location.x + 0.03), (100, pen.location.x)], 0)
    key(seal, 'location', [(1, 0.03), (100, 0.03), (108, 0.0003)], 2)

    # Les bulles s'ouvrent l'une après l'autre (léger rebond)
    for g, (*_, (f0, f1, f2)) in zip(bubbles, BUBBLES):
        for f, sc in ((1, 0.02), (f0, 0.02), (f1, 1.08), (f2, 1.0)):
            g.scale = (sc,) * 3
            g.keyframe_insert('scale', frame=f)

    for name, y, f0, f1 in (("TalusBack", TALUS_Y[0], 30, 80), ("TalusFront", TALUS_Y[1], 40, 88)):
        tp = pivot(name + "Pivot", (0, y, 0), [O[name]])
        key(tp, 'rotation_euler', [(1, math.radians(-89)), (f0, math.radians(-89)), (f1, 0.0)], 0)

    scene.render.fps = FPS
    scene.frame_start = 1
    scene.frame_end = FRAME_END


# --------------------------------------------------------------------------- main

def main():
    args = parse_args("renders/negocier_v1.png", "blender/negocier.blend")
    scene = reset()
    rng = random.Random(args.seed + 4)

    mats = book_materials()
    mats.update(step_materials())

    back_parts = build_book(mats)
    towers = [build_tower(mats, n, x0, x1, yf, d, h, m, deco)
              for n, x0, x1, yf, d, h, m, deco, _ in TOWERS]
    people = [build_person(mats, n, x, y, rot, mir, m) for n, x, y, rot, mir, m, _ in PEOPLE]
    table, seal, pen = build_table(mats)
    bubbles = [build_bubble(mats, i, u, v, side) for i, (u, v, side, _) in enumerate(BUBBLES)]
    build_talus(mats, rng, y=TALUS_Y[0], base_h=0.010, amp=0.004, mat=mats['talus2'], name="TalusBack",
                bow=0.003, valley=0.5, valley_x=0.0, valley_w=0.08)
    build_talus(mats, rng, y=TALUS_Y[1], base_h=0.018, amp=0.007, mat=mats['talus'], name="TalusFront",
                bow=0.005, valley=0.55, valley_x=0.0, valley_w=0.08)

    focus = link(bpy.data.objects.new("FocusTable", None))
    focus.location = (0.0, -0.074, 0.034)
    build_lights_world(scene)
    build_camera(scene, focus)
    animate(scene, back_parts, towers, people, table, seal, pen, bubbles)
    finish(scene, args)


if __name__ == "__main__":
    main()
