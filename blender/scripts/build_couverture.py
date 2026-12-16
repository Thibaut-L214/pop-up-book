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
    25-95   la couverture pivote de 180° sur le dos ; la caméra glisse vers la plongée
    80-94   les marque-pages rentrent dans la tranche (l'étape 1 n'en a pas)
    95-120  la première double page s'entrouvre à 15° (pose de l'image 1 d'« Enquêter »),
            la caméra arrive en plongée (BRIDGE_CAMERA), la lampe s'éteint : reste la lune
Le livre fermé contient la double page d'Enquêter, construite par build_enqueter.build_spread
et figée dans sa pose de l'image 1 (pièces couchées, porte close, lumières éteintes) : la
dernière image de la couverture est l'image 1 d'Enquêter, la page coupe de l'une à l'autre.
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
import build_enqueter as enqueter  # noqa: E402  (la double page que le livre fermé contient)

# Marque-pages (couleurs : STEP_COLORS) : x, hauteur dans la tranche, dépassement
TABS = ((-0.112, -0.005, 0.026), (-0.056, 0.004, 0.032), (0.000, 0.009, 0.024),
        (0.056, 0.017, 0.030), (0.112, 0.022, 0.027))

# Assez près pour que le livre fermé occupe l'écran d'un téléphone, marque-pages compris
CAM_START = dict(location=(0.041, -0.808, 0.607), target=(0.0, -0.118, 0.0))


# ------------------------------------------------------------------------- helpers

# ----------------------------------------------------------------------- materials

def step_materials():
    P = paper_material
    return {
        **tab_materials(),
    }


# ------------------------------------------------------------------------ geometry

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
        # Ils rentrent dans le livre avant la coupe vers l'étape 1, qui n'en a pas (vus
        # d'en haut, ils y apparaîtraient puis disparaîtraient)
        # : glissés dans la tranche, puis descendus dans le bloc du bas, livre encore fermé
        # (entre les deux moitiés entrouvertes, ou à travers le trou de la lune, on les verrait)
        rest = Vector()
        inside = Vector((0.0, out + 0.006, 0.0))
        for f, loc in ((1, rest), (80, rest), (90, inside),
                       (94, inside + Vector((0.0, 0.02, -z - 0.006)))):
            tab.location = loc
            tab.keyframe_insert('location', frame=f)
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
    key(cover, 'rotation_euler', [(1, 0.0), (25, 0.0), (95, OPEN_COVER)], 0)

    # Caméra : trois quarts sur le livre fermé → plongée sur le livre ouvert, d'où l'étape 1
    # part (même objectif, 52 mm)
    camera_keys(cam, ((1, CAM_START), (35, CAM_START), (118, BRIDGE_CAMERA)))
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


def report_anchors(scene, cam):
    """Positions des repères du titre et des marque-pages dans le rendu de référence
    (image 1), en fractions de l'image : les --u / --v de web/index.html, qui placent le
    titre et le menu avant que la 3D soit prête. À recopier si la caméra de départ change."""
    from bpy_extras.object_utils import world_to_camera_view
    r = scene.render
    size = (r.resolution_x, r.resolution_y)
    r.resolution_x, r.resolution_y = 1080, 1920      # format de référence (9:16)
    scene.frame_set(1)
    for name in ["CoverCenter"] + [f"TabAnchor{i}" for i in range(len(TABS))]:
        co = world_to_camera_view(scene, cam, bpy.data.objects[name].matrix_world.translation)
        print(f"[anchor] {name}: --u:{co.x:.4f}; --v:{1 - co.y:.4f}")
    r.resolution_x, r.resolution_y = size


# --------------------------------------------------------------------------- main

def main():
    args = parse_args("couverture")
    if not args.frame:
        args.frame = 1                 # l'image de référence est le livre fermé
    scene = reset()
    scene["tex_scale"] = 0.5           # bake : livre fermé, vu de loin ; textures à demi-taille

    mats = book_materials()
    mats.update(step_materials())
    mats.update(enqueter.enqueter_materials())

    # La double page d'Enquêter, repliée dans le livre fermé (pose de son image 1). Ses
    # textures gardent la taille de l'étape 1 (tex_scale 1) : on coupe de l'une à l'autre.
    before = set(bpy.data.objects)
    back_children, _, _, talus = enqueter.build_spread(mats, args.seed)
    for ob in set(bpy.data.objects) - before:
        if ob.type == 'MESH':
            ob["tex_scale"] = 1.0
    enqueter.fold_hangar()                              # le hangar : patron à plat
    for pv in talus:
        folded(pv)
    O = bpy.data.objects
    O["Door"].rotation_euler.z = 0.0                    # porte close
    O["InteriorWarm"].data.energy = 0.0                 # lumière du hangar éteinte
    O["MoonBacklight"].data.energy = 0.0                # lune pas encore éclairée par derrière

    back = back_page(back_children, opening=False)
    back.rotation_euler.x = CLOSED
    cover = build_binding(mats, back, back_children[2])   # CoverBack, dos du 1er feuillet
    build_tabs(mats)
    lamp, fill, moon, world_strength = build_lights_world(scene)
    focus = group("FocusCover")
    cam = macro_camera(scene, focus, 52, 5.6)       # même objectif que l'étape 1
    animate(back, cover, cam, focus, lamp, fill, moon, world_strength)
    report_anchors(scene, cam)
    finish(scene, args)


if __name__ == "__main__":
    main()
