"""Étape 0 « Couverture » : le livre fermé sur la table, la couverture s'ouvre.

Usage (depuis la racine du dépôt) :
    /Applications/Blender.app/Contents/MacOS/Blender -b -P blender/scripts/build_couverture.py -- \
        --out renders/couverture_v1.png [--frame 1] [--samples 384] [--res-scale 1.0] [--no-render]

Même livre que les étapes (popup_common.build_book), refermé : la moitié du fond est rabattue
sur la page du bas (charnière à +100°), une couverture toilée vient dessus, un dos arrondi
ferme le côté de la pliure. Des marque-pages en papier, aux couleurs des cinq étapes,
dépassent de la tranche. Le titre n'est PAS dans la 3D : c'est le <h1> HTML de la page.

Timeline (24 fps, 120 images) :
    1-25    repos, livre fermé, lampe de bureau allumée
    25-95   la couverture pivote de 180° sur le dos ; la caméra commence à descendre
    95-120  la première double page s'entrouvre à 15° (pose de l'image 1 d'« Enquêter »),
            la caméra arrive au cadrage de l'étape 1, la lampe s'éteint : reste la lune
L'image rendue par défaut est l'image 1 (livre fermé), qui sert aussi d'image de repli.
"""

import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from popup_common import *  # noqa: E402,F401,F403  (briques du livre, voir popup_common.py)
from build_enqueter import CAMERA as CAM_END  # noqa: E402  (la descente finit au cadrage de l'étape 1)

CLOSED = math.radians(100)        # moitié du fond rabattue à plat
SPINE_Y = 0.004                   # arrière du livre (côté pliure)
COVER_X = PAGE_W / 2 + 0.004
COVER_Y0 = -PAGE_D - 0.006        # bord avant de la couverture (côté caméra)
DEBOSS_INSET = 0.018              # cadre gaufré : retrait depuis le bord
DEBOSS_W = 0.0026                 # largeur du sillon
DEBOSS_D = 0.0005                 # profondeur

# Marque-pages (couleurs : STEP_COLORS) : x, hauteur dans la tranche, dépassement
TABS = ((-0.112, -0.005, 0.026), (-0.056, 0.004, 0.032), (0.000, 0.009, 0.024),
        (0.056, 0.017, 0.030), (0.112, 0.022, 0.027))

CAM_START = dict(location=(0.05, -0.96, 0.74), target=(0.0, -0.118, 0.0))


# ------------------------------------------------------------------------- helpers

def world_bbox_max_z(ob):
    deps = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(deps)
    return max((ev.matrix_world @ Vector(c)).z for c in ev.bound_box)


# ----------------------------------------------------------------------- materials

def step_materials():
    P = paper_material
    return {
        # dos du premier feuillet : papier de garde, kraft plus clair et plus lisse
        'endpaper': P("Endpaper", (0.42, 0.28, 0.15), rough=0.85, tone_var=0.12, bump=0.5,
                      bump_dist=0.0001, fiber_scale=1000, tone_scale=90, flecks=0.2,
                      translucency=0.04, sss=0.03),
        'cover': P("CoverCloth", (0.010, 0.020, 0.070), rough=0.93, tone_var=0.18, fiber=0.7,
                   bump=0.7, bump_dist=0.00012, fiber_scale=1600, tone_scale=80,
                   translucency=0.0, sss=0.0, sheen=0.5),
        **tab_materials(),
    }


# ------------------------------------------------------------------------ geometry

def build_cover(mats, z_top):
    """Couverture toilée posée sur le livre fermé, charnière le long du dos.
    Construite en coordonnées locales du pivot (charnière = origine)."""
    cp = group("CoverPivot", location=(0.0, SPINE_Y, z_top + COVER_T))   # charnière

    y0, y1 = COVER_Y0 - SPINE_Y, 0.0        # local : la couverture s'étend vers -y
    cover = box("FrontCover", -COVER_X, COVER_X, y0, y1, -COVER_T, 0.0, mats['cover'])
    cover.data.materials.append(mats['endpaper'])
    for p in cover.data.polygons:          # face intérieure (dessous) = papier de garde
        if p.normal.z < -0.5:
            p.material_index = 1
    child(cover, cp, bake_size=2048, rough=0.93)

    # Cadre gaufré : sillon creusé dans la toile (Boolean), il accroche la lumière rasante
    bm = bmesh.new()
    xo, yo0, yo1 = COVER_X - DEBOSS_INSET, y0 + DEBOSS_INSET, y1 - DEBOSS_INSET
    xi, yi0, yi1 = xo - DEBOSS_W, yo0 + DEBOSS_W, yo1 - DEBOSS_W
    for (ax0, ax1, ay0, ay1) in ((-xo, xo, yo0, yi0), (-xo, xo, yi1, yo1),
                                 (-xo, -xi, yi0, yi1), (xi, xo, yi0, yi1)):
        bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation(((ax0 + ax1) / 2, (ay0 + ay1) / 2, 0.0))
                              @ Matrix.Diagonal(((ax1 - ax0), (ay1 - ay0), 2 * DEBOSS_D, 1.0)))
    bool_cut(cover, cutter_object("DebossCutter", bm, parent=cp)).use_self = True
    bevel(cover, 0.0007, 3)

    # repère pour le titre HTML : centre de la couverture
    group("CoverCenter", parent=cp, location=(0.0, (y0 + y1) / 2, 0.0))
    return cp


def build_spine(mats, z_bottom, z_top):
    """Dos arrondi qui ferme le livre côté pliure (toile)."""
    zc, r = (z_top + z_bottom) / 2, (z_top - z_bottom) / 2
    pts = [Vector((0.0, SPINE_Y + 0.45 * r * math.cos(a), zc + r * math.sin(a)))
           for a in (math.radians(-90 + 180 * i / 16) for i in range(17))]
    polys = [[Vector((-COVER_X, a.y, a.z)), Vector((COVER_X, a.y, a.z)),
              Vector((COVER_X, b.y, b.z)), Vector((-COVER_X, b.y, b.z))]
             for a, b in zip(pts[:-1], pts[1:])]
    sp = mesh_from_polys("SpineCloth", polys, mats['cover'], normal_hint=(0, 1, 0))
    solidify(sp, COVER_T * 0.8, -1)
    tag(sp, bake_size=512, rough=0.93)


def build_tabs(mats):
    """Marque-pages en papier qui dépassent de la tranche avant, pointe légèrement retombée."""
    edge_y = -PAGE_D
    for i, (x, z, out) in enumerate(TABS):
        w, n = 0.013, 10
        ys = [edge_y + 0.035 - (0.035 + out) * k / n for k in range(n + 1)]
        droop = lambda y: -0.0035 * max(0.0, (edge_y - y) / out) ** 2   # noqa: E731
        polys = [[Vector((x - w / 2, a, z + droop(a))), Vector((x + w / 2, a, z + droop(a))),
                  Vector((x + w / 2, b, z + droop(b))), Vector((x - w / 2, b, z + droop(b)))]
                 for a, b in zip(ys[:-1], ys[1:])]
        tab = mesh_from_polys(f"Tab{i}", polys, mats[f'tab{i}'], normal_hint=(0, 0, 1))
        solidify(tab, 0.00035, -1)
        tag(tab, bake_size=256, rough=0.82)
        # repère pour le lien HTML de l'étape, sous la pointe
        group(f"TabAnchor{i}", location=(x, edge_y - out, z + droop(edge_y - out)))


# --------------------------------------------------------------------- light, camera

def build_lights_world(scene):
    # Lampe de bureau : spot chaud, rasant depuis l'avant-gauche (s'éteint à la fin)
    lamp = spot_light("DeskLamp", (1.0, 0.76, 0.52), 60.0, 32, 0.8, 0.03,
                      (-0.56, -0.34, 0.24), (0.0, -0.12, 0.02))
    # Même lune et même ciel que l'étape 1 (raccord au fondu)
    moon, fill, world_strength = night_sky(scene)
    return lamp, fill, moon, world_strength


# ----------------------------------------------------------------------- animation

def animate(back, cover, cam, focus, lamp, fill, moon, world_strength):
    key(back, 'rotation_euler', [(1, CLOSED), (95, CLOSED), (120, BACK_START)], 0)
    key(cover, 'rotation_euler', [(1, 0.0), (25, 0.0), (95, math.radians(-180))], 0)

    # Caméra : plongée de trois quarts → cadrage de l'étape 1 (même objectif, 52 mm)
    for f, c in ((1, CAM_START), (35, CAM_START), (118, CAM_END)):
        cam.location = c['location']
        look_at(cam, c['target'])
        cam.keyframe_insert('location', frame=f)
        cam.keyframe_insert('rotation_euler', frame=f)
    for f, loc in ((1, (0.0, -0.13, 0.032)), (35, (0.0, -0.13, 0.032)), (118, (0.002, -0.078, 0.02))):
        focus.location = loc
        focus.keyframe_insert('location', frame=f)

    # Au début, la lampe seule (la table se perd dans le noir) ; à la fin, la nuit de l'étape 1
    e = lamp.data.energy
    key(lamp.data, 'energy', [(1, e), (85, e), (115, 0.0)])
    f = fill.data.energy
    key(fill.data, 'energy', [(1, f * 0.25), (60, f * 0.25), (115, f)])
    m = moon.data.energy
    key(moon.data, 'energy', [(1, m * 0.15), (60, m * 0.15), (115, m)])
    key(world_strength, 'default_value', [(1, 0.35), (60, 0.35), (115, 1.0)])


# --------------------------------------------------------------------------- main

def main():
    args = parse_args("couverture")
    if not args.frame:
        args.frame = 1                 # l'image de référence est le livre fermé
    scene = reset()
    scene["tex_scale"] = 0.5           # bake : livre fermé, vu de loin ; textures à demi-taille

    mats = book_materials()
    mats.update(step_materials())

    back_parts = build_book(mats)
    back_parts[2].data.materials[0] = mats['endpaper']      # CoverBack = dos du 1er feuillet
    back = back_page(back_parts, opening=False)
    back.rotation_euler.x = CLOSED
    bpy.context.view_layer.update()
    z_top = world_bbox_max_z(back_parts[2])
    z_bottom = world_bbox_max_z(bpy.data.objects["Table"])
    print(f"[info] livre fermé : dessus à z={z_top:.4f}, table à z={z_bottom:.4f}")

    cover = build_cover(mats, z_top)
    build_spine(mats, z_bottom, z_top + COVER_T)
    build_tabs(mats)
    lamp, fill, moon, world_strength = build_lights_world(scene)
    focus = group("FocusCover")
    cam = macro_camera(scene, focus, 52, 5.6)       # même objectif que l'étape 1
    animate(back, cover, cam, focus, lamp, fill, moon, world_strength)
    finish(scene, args)


if __name__ == "__main__":
    main()
