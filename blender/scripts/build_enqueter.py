"""Étape 1 « Enquêter » : diorama pop-up de nuit, construit entièrement par script.

Usage (depuis la racine du dépôt) :
    /Applications/Blender.app/Contents/MacOS/Blender -b -P blender/scripts/build_enqueter.py -- \
        --out renders/enqueter_v1.png [--samples 384] [--res-scale 1.0] [--frame N] [--no-render]

Unités : mètres, échelle réelle (livre ouvert ~30 x 21 cm), pour que la profondeur
de champ et la diffusion de la lumière soient physiquement plausibles.

Repère : la page du bas est le plan z = 0, la pliure (gouttière) suit l'axe X en y = 0,
la page du fond remonte derrière (y > 0) inclinée de BACK_TILT par rapport à la verticale.
La caméra regarde vers +y.

Éthique : réalisme de la matière et de la lumière seulement. Le bâtiment est un volume
abstrait en carton (hangar d'élevage : long, bas, lanterneau, silo), sans animal, sans
enseigne, sans détail documentaire.
"""

import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from popup_common import *  # noqa: E402,F401,F403  (briques du livre, voir popup_common.py)

DOOR_T = 0.0006        # porte : papier plus fin, translucide

# Hangar d'élevage (volume abstrait) : long, bas, toit de tôle ondulée en carton cannelé,
# lanterneau au faîtage, fentes de ventilation sur le long pan, silo d'aliment contre le
# pignon. Construit dans son repère local (pignon en y = 0 face à -y, longueur vers +y,
# sol z = 0), puis tourné de trois quarts : le pignon et sa porte face au lecteur, le long
# pan qui fuit vers la page du fond.
HW = 0.052             # largeur (pignon)
HL = 0.100             # longueur
EAVE_H = 0.026         # hauteur à l'égout
PITCH = math.radians(21)
RIDGE_H = EAVE_H + HW / 2 * math.tan(PITCH)
SLOT_W = 0.0016        # demi-largeur de l'ouverture du lanterneau
SLOT_H = 0.0020        # jour entre le lanterneau et le toit
ROOF_OH = 0.004        # débord du toit (pente et pignons)
WAVE_P = 0.0028        # pas des ondes de la tôle
WAVE_A = 0.00028       # amplitude des ondes
DOOR_X0, DOOR_X1 = -0.007, 0.009
DOOR_H = 0.017
DOOR_OPEN = math.radians(-22.0)   # vu de la droite du pignon : face intérieure du battant et jour
SLITS = 7              # fentes de ventilation sur le long pan visible
SLIT_W, SLIT_H = 0.0062, 0.0015
SLIT_Z = EAVE_H - 0.0048
SILO_R = 0.0085
SILO_AT = (-HW / 2 - 0.0125, 0.010)   # repère local du hangar
HANGAR_ROT = math.radians(-44)        # autour de z : la longueur part en arrière à droite
HANGAR_X = -0.023                     # pied du pignon (milieu), x monde
HANGAR_BACK_Y = -0.013                # coin du hangar le plus proche de la pliure
TAB_D = 0.0065         # profondeur des languettes de collage
TALUS_Y = (-0.128, -0.175)


def build_sky_cutter(seed):
    """Découpes de la page du fond : lune + étoiles (un seul objet coupant)."""
    m_page = page_matrix()
    bm = bmesh.new()
    rng = random.Random(seed)
    holes = [(0.050, 0.165, 0.019, 64)]         # lune (u, v, rayon, segments)
    tries = 0
    while len(holes) < 14 and tries < 500:
        tries += 1
        u = rng.uniform(-0.085, 0.085)
        v = rng.uniform(0.10, 0.215)
        r = rng.uniform(0.0008, 0.0016)
        if (u - 0.050) ** 2 + (v - 0.165) ** 2 < 0.03 ** 2:
            continue
        if abs(u) < 0.05 and v < 0.105:        # derrière le toit
            continue
        if any((u - hu) ** 2 + (v - hv) ** 2 < 0.012 ** 2 for hu, hv, _, _ in holes):
            continue
        holes.append((u, v, r, 12))
    for u, v, r, seg in holes:
        mat = m_page @ Matrix.Translation((u, v, -0.01))
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg,
                              radius1=r, radius2=r, depth=0.06, matrix=mat)
    return cutter_object("SkyCutter", bm), m_page


def build_vellum_and_backlight(mats, m_page):
    # Calque collé au dos de la feuille kraft (à l'intérieur du bloc, visible seulement
    # à travers les découpes).
    v = mesh_from_polys("Vellum", [[
        Vector((-0.11, 0.08, -SHEET_T - 0.0002)), Vector((0.11, 0.08, -SHEET_T - 0.0002)),
        Vector((0.11, 0.225, -SHEET_T - 0.0002)), Vector((-0.11, 0.225, -SHEET_T - 0.0002)),
    ]], mats['vellum'], normal_hint=(0, 0, 1))
    v.matrix_world = m_page
    tag(v, bake_size=512, role="glow")

    # Lumière froide derrière la page du fond (« la lune »)
    ld = bpy.data.lights.new("MoonBacklight", 'AREA')
    ld.shape = 'DISK'
    ld.size = 0.22
    ld.color = (0.62, 0.76, 1.0)
    ld.energy = 0.16
    lo = link(bpy.data.objects.new("MoonBacklight", ld))
    n = back_frame()[2]
    lo.matrix_world = m_page @ Matrix.Translation((0.02, 0.165, -0.06))
    # la lampe éclaire le long de son -Z : vers la caméra (+n)
    lo.rotation_euler = (-n).to_track_quat('Z', 'Y').to_euler()
    return [v, lo]


def hangar_matrix():
    """Repère local du hangar → monde (rotation de trois quarts, coin arrière contre
    HANGAR_BACK_Y)."""
    rot = Matrix.Rotation(HANGAR_ROT, 4, 'Z')
    back = max((rot @ Vector((x, y, 0))).y for x in (-HW / 2, HW / 2) for y in (0, HL))
    return Matrix.Translation((HANGAR_X, HANGAR_BACK_Y - back, 0)) @ rot


def holed_wall(u0, u1, z0, z1, holes, to3d):
    """Paroi plane percée de trous rectangulaires (ua, ub, za, zb), maillée en grille
    (pas de T-junction). to3d(u, z) -> Vector. Retourne (faces, abscisses de la grille)."""
    us = sorted({u0, u1, *(h[0] for h in holes), *(h[1] for h in holes)})
    zs = sorted({z0, z1, *(h[2] for h in holes), *(h[3] for h in holes)})
    polys = []
    for ua, ub in zip(us[:-1], us[1:]):
        for za, zb in zip(zs[:-1], zs[1:]):
            um, zm = (ua + ub) / 2, (za + zb) / 2
            if any(h[0] < um < h[1] and h[2] < zm < h[3] for h in holes):
                continue
            polys.append([to3d(ua, za), to3d(ub, za), to3d(ub, zb), to3d(ua, zb)])
    return polys, us


def gable(name, y, holes, mat, normal_y):
    """Pignon : rectangle (percé) jusqu'à l'égout, triangle jusqu'au faîtage."""
    polys, us = holed_wall(-HW / 2, HW / 2, 0, EAVE_H, holes, lambda u, z: Vector((u, y, z)))
    polys.append([Vector((u, y, EAVE_H)) for u in us] + [Vector((0, y, RIDGE_H))])
    ob = mesh_from_polys(name, polys, mat, normal_hint=(0, normal_y, 0))
    solidify(ob, CARD_T, -1)
    bevel(ob, 0.00025)
    return ob


def corrugated(name, side, x_in, x_out, z_in, z_out, y0, y1, mat, phase=0.0):
    """Pan de tôle ondulée : bande pliée en ondes le long de y, de (x_in, z_in) à
    (x_out, z_out) ; side = ±1 (pan droit ou gauche)."""
    a = Vector((side * x_in, 0, z_in))
    b = Vector((side * x_out, 0, z_out))
    n = Vector((0, 1, 0)).cross(b - a).normalized() * side
    if n.z < 0:
        n = -n
    steps = max(8, round((y1 - y0) / WAVE_P * 8))
    ys = [y0 + (y1 - y0) * i / steps for i in range(steps + 1)]
    off = [n * WAVE_A * math.sin(math.tau * (yy - y0) / WAVE_P + phase) for yy in ys]
    polys = []
    for (ya, oa), (yb, ob_) in zip(zip(ys[:-1], off[:-1]), zip(ys[1:], off[1:])):
        polys.append([a + Vector((0, ya, 0)) + oa, b + Vector((0, ya, 0)) + oa,
                      b + Vector((0, yb, 0)) + ob_, a + Vector((0, yb, 0)) + ob_])
    ob = mesh_from_polys(name, polys, mat, normal_hint=tuple(n))
    solidify(ob, CARD_T * 0.8, +1)
    return ob


def build_silo(mat):
    """Silo d'aliment : toit conique, fût, trémie, quatre pieds (un seul objet)."""
    bm = bmesh.new()
    sx, sy = SILO_AT
    leg_h, hop_h, body_h, top_h = 0.011, 0.010, 0.044, 0.009
    z = leg_h
    for r1, r2, h in ((0.0018, SILO_R, hop_h), (SILO_R, SILO_R, body_h), (SILO_R + 0.0006, 0.0006, top_h)):
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=40,
                              radius1=r1, radius2=r2, depth=h,
                              matrix=Matrix.Translation((sx, sy, z + h / 2)))
        z += h
    for k in range(4):
        a = math.tau * (k + 0.5) / 4
        lx, ly = sx + 0.62 * SILO_R * math.cos(a), sy + 0.62 * SILO_R * math.sin(a)
        bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((lx, ly, (leg_h + 0.002) / 2))
                              @ Matrix.Diagonal((0.0013, 0.0013, leg_h + 0.002, 1)))
    # vis d'alimentation : tube incliné de la trémie au long pan gauche
    p0 = Vector((sx + 0.002, sy, leg_h + 0.001))
    p1 = Vector((-HW / 2, sy + 0.012, 0.016))
    d = p1 - p0
    rot = Vector((0, 0, 1)).rotation_difference(d.normalized()).to_matrix().to_4x4()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=10, radius1=0.0009,
                          radius2=0.0009, depth=d.length,
                          matrix=Matrix.Translation((p0 + p1) / 2) @ rot)
    me = bpy.data.meshes.new("Silo")
    bm.to_mesh(me)
    bm.free()
    ob = link(bpy.data.objects.new("Silo", me))
    me.materials.append(mat)
    for f in me.polygons:
        f.use_smooth = True
    me.set_sharp_from_angle(angle=math.radians(35))   # fût lisse, arêtes et fonds nets
    return ob


def build_building(mats):
    card, roofm, tabm, door = mats['card'], mats['roof'], mats['tab'], mats['door']
    hangar = group("Hangar", matrix=hangar_matrix())
    parts = []

    # Pignons : porte à l'avant, aveugle à l'arrière
    parts.append(gable("FrontWall", 0.0, [(DOOR_X0, DOOR_X1, 0.0, DOOR_H)], card, -1))
    parts.append(gable("BackWall", HL, [], card, 1))

    # Longs pans : fentes de ventilation sur le pan visible (droit)
    ya, yb = CARD_T, HL - CARD_T
    span = yb - ya
    gap = (span - SLITS * SLIT_W) / (SLITS + 1)
    slits = [(ya + gap + i * (SLIT_W + gap), ya + gap + i * (SLIT_W + gap) + SLIT_W,
              SLIT_Z, SLIT_Z + SLIT_H) for i in range(SLITS)]
    for name, x, nx, holes in (("SideL", -HW / 2, -1, []), ("SideR", HW / 2, 1, slits)):
        polys, _ = holed_wall(ya, yb, 0, EAVE_H, holes, lambda u, z, x=x: Vector((x, u, z)))
        s = mesh_from_polys(name, polys, card, normal_hint=(nx, 0, 0))
        solidify(s, CARD_T, -1)
        bevel(s, 0.00025)
        parts.append(s)

    # Toit en tôle ondulée : deux pans arrêtés sous le lanterneau, débords
    t = math.tan(PITCH)
    x_out = HW / 2 + ROOF_OH * math.cos(PITCH)
    z_at = lambda x: EAVE_H + (HW / 2 - x) * t
    y0, y1 = -ROOF_OH, HL + ROOF_OH
    for name, side in (("RoofR", 1), ("RoofL", -1)):
        parts.append(corrugated(name, side, SLOT_W, x_out, z_at(SLOT_W), z_at(x_out),
                                y0, y1, roofm, phase=0.0))
    # Lanterneau : chapeau à deux pans, posé au-dessus de l'ouverture du faîtage
    cap_x = SLOT_W + 0.0016
    cz = lambda x: RIDGE_H + SLOT_H - x * t
    for name, side in (("RidgeCapR", 1), ("RidgeCapL", -1)):
        parts.append(corrugated(name, side, 0.0, cap_x, cz(0.0), cz(cap_x),
                                y0 + 0.001, y1 - 0.001, roofm, phase=0.0))
    # Fond du lanterneau : bande fermée sous l'ouverture. Sans elle, la lumière intérieure
    # passe par le faîtage et trace une traînée sur la page du fond (dans three.js surtout).
    zb = z_at(SLOT_W) - 0.0006
    vb = mesh_from_polys("RidgeVentBase", [[Vector((-SLOT_W - 0.0015, 0.0, zb)),
                                            Vector((SLOT_W + 0.0015, 0.0, zb)),
                                            Vector((SLOT_W + 0.0015, HL, zb)),
                                            Vector((-SLOT_W - 0.0015, HL, zb))]],
                         roofm, normal_hint=(0, 0, 1))
    solidify(vb, CARD_T * 0.6, -1)
    parts.append(vb)
    # Joues du lanterneau aux deux pignons (ferment le jour au-dessus du triangle)
    for name, y, ny in (("RidgeEndF", 0.0, -1), ("RidgeEndB", HL, 1)):
        poly = [Vector((-SLOT_W, y, z_at(SLOT_W))), Vector((SLOT_W, y, z_at(SLOT_W))),
                Vector((SLOT_W, y, cz(SLOT_W))), Vector((0, y, cz(0.0))),
                Vector((-SLOT_W, y, cz(SLOT_W)))]
        e = mesh_from_polys(name, [poly], card, normal_hint=(0, ny, 0))
        solidify(e, CARD_T, -1)
        parts.append(e)

    # Imperfections d'assemblage à la main (le parfait fait « 3D »)
    fw = parts[0]
    fw.rotation_euler.x = math.radians(-0.5)
    fw.location.z = 0.0004        # jour sous le pignon : fuite de lumière chaude sur la page
    bpy.data.objects["SideR"].rotation_euler.y = math.radians(0.3)
    bpy.data.objects["RoofR"].location.y = 0.0006
    bpy.data.objects["RidgeCapR"].rotation_euler.y = math.radians(0.6)

    # Porte entrouverte, charnière à gauche, ouverte vers l'extérieur. La caméra voit le
    # pignon depuis sa droite : la face intérieure du battant, éclairée, puis le jour. Plus
    # ouverte, le battant passe sur la tranche et disparaît.
    dw = DOOR_X1 - DOOR_X0 - 0.0006
    dp = mesh_from_polys("Door", [[Vector((0, 0, 0.0003)), Vector((dw, 0, 0.0003)),
                                   Vector((dw, 0, DOOR_H - 0.0006)), Vector((0, 0, DOOR_H - 0.0006))]],
                         door, normal_hint=(0, -1, 0))
    solidify(dp, DOOR_T, +1)
    dp.location = (DOOR_X0 + 0.0003, 0.0, 0)
    dp.rotation_euler = (0, 0, DOOR_OPEN)
    parts.append(dp)

    parts.append(build_silo(mats['silo']))

    # Languettes de collage : trapèzes repliés à plat sur la page, légèrement soulevés
    def tab(name, a, b, out_dir, lift_deg):
        """a, b : extrémités du pied du mur (Vector, z=0). out_dir : vers l'extérieur."""
        along = (b - a).normalized()
        inset = TAB_D * 0.7
        o = out_dir * TAB_D
        poly = [a, b, b + o - along * inset, a + o + along * inset]
        t = mesh_from_polys(name, [poly], tabm, normal_hint=(0, 0, 1))
        solidify(t, CARD_T * 0.8, +1)
        # léger soulèvement autour du pli (le carton ne retombe jamais parfaitement à plat)
        axis = along
        t.data.transform(Matrix.Translation(-a))
        t.data.transform(Matrix.Rotation(math.radians(lift_deg), 4, axis if out_dir.cross(axis).z < 0 else -axis))
        t.data.transform(Matrix.Translation(a + Vector((0, 0, 0.00005))))
        return t

    V = Vector
    parts += [
        tab("TabFrontL", V((-HW / 2 + 0.001, 0, 0)), V((DOOR_X0 - 0.001, 0, 0)), V((0, -1, 0)), 4),
        tab("TabFrontR", V((DOOR_X1 + 0.001, 0, 0)), V((HW / 2 - 0.001, 0, 0)), V((0, -1, 0)), 6),
        tab("TabSideL", V((-HW / 2, 0.002, 0)), V((-HW / 2, HL - 0.002, 0)), V((-1, 0, 0)), 3),
        tab("TabSideR", V((HW / 2, 0.002, 0)), V((HW / 2, HL - 0.002, 0)), V((1, 0, 0)), 5),
    ]

    # Lumière chaude à l'intérieur, près de la porte (les fentes du fond restent plus sombres)
    ld = bpy.data.lights.new("InteriorWarm", 'POINT')
    ld.color = (1.0, 0.45, 0.14)
    ld.energy = 0.18
    ld.shadow_soft_size = 0.006
    lo = link(bpy.data.objects.new("InteriorWarm", ld))
    lo.location = (0.006, 0.020, 0.014)
    parts.append(lo)

    for ob in parts:
        child(ob, hangar)
    # Textures à la mesure de ce qu'on voit (sinon déduites de la plus grande dimension :
    # bandes longues et pans cachés cuits en 1024 px pour rien)
    for name, px in (("SideL", 256), ("RoofL", 512), ("RidgeCapR", 256), ("RidgeCapL", 256), ("RidgeVentBase", 128),
                     ("TabSideL", 256), ("TabSideR", 256), ("Silo", 512)):
        tag(bpy.data.objects[name], bake_size=px)

    # Cible de mise au point : la fente de la porte
    focus = hangar_matrix() @ Vector(((DOOR_X0 + DOOR_X1) / 2, -0.003, DOOR_H * 0.5))
    return group("FocusDoor", location=focus)



# ----------------------------------------------------------------------- animation
#
# Dépliage piloté plus tard par le scroll (three.js : AnimationMixer.setTime).
# Image 1 = livre presque fermé, FRAME_END = pose du rendu de référence.


# Le hangar est un patron qui se plie : livre fermé, ses pièces sont à plat sur la page
# (pignons et longs pans couchés vers l'extérieur autour de leur pli de pied, pans de toit
# dans le prolongement des longs pans, chapeau du lanterneau rabattu sur le toit, silo
# couché en diagonale vers l'avant gauche, tube aplati, relevé après le long pan gauche
# qu'il touche). Chaque pièce tourne autour de son pli, en cascade sur l'ouverture
# de la page (1 → 60), avec un léger dépassement du carton avant de se poser. Aucune
# échelle, sauf le tube du silo qui reprend son volume.
EAVE_FLAT = math.radians(90) - PITCH - math.radians(5)   # toit : 5° de moins, son débord
                                                         # reste hors du mur
SILO_FLAT = 0.08                                         # tube aplati (jamais 0)
OVERSHOOT = math.radians(2.5)
# (charnière, axe, angle à plat, (début, fin))
HINGES = (
    ("HingeFront", 0, math.radians(90), (6, 44)),
    ("HingeBack", 0, math.radians(-90), (8, 46)),
    ("HingeSideR", 1, math.radians(90), (10, 50)),
    ("HingeSideL", 1, math.radians(-90), (12, 52)),
    ("HingeRoofR", 1, EAVE_FLAT, (28, 64)),
    ("HingeRoofL", 1, -EAVE_FLAT, (30, 66)),
    ("HingeLantern", 1, math.radians(180), (62, 80)),
    ("SiloHinge", 0, math.radians(90), (44, 76)),
)


def build_hinges():
    """Charnières du patron, dans le repère du hangar. Chaque pièce garde sa place ; la
    charnière est posée sur son pli (pose dépliée = rotation nulle)."""
    O = bpy.data.objects
    hangar = O["Hangar"]
    bpy.context.view_layer.update()

    def hinge(name, parent, loc, names, turn=0.0):
        """turn : rotation du pli autour de z (charnière qui ne suit pas un axe du hangar)."""
        h = group(name, parent=parent)
        h.matrix_world = (hangar.matrix_world @ Matrix.Translation(loc)
                          @ Matrix.Rotation(turn, 4, 'Z'))
        bpy.context.view_layer.update()
        for n in names:
            ch = O[n]
            mw = ch.matrix_world.copy()
            ch.parent = h
            ch.matrix_world = mw
        bpy.context.view_layer.update()
        return h

    t = math.tan(PITCH)
    cap_x = SLOT_W + 0.0016
    hinge("HingeFront", hangar, (0, 0, 0), ["FrontWall", "RidgeEndF", "Door"])
    hinge("HingeBack", hangar, (0, HL, 0), ["BackWall", "RidgeEndB"])
    side_r = hinge("HingeSideR", hangar, (HW / 2, 0, 0), ["SideR"])
    side_l = hinge("HingeSideL", hangar, (-HW / 2, 0, 0), ["SideL"])
    roof_r = hinge("HingeRoofR", side_r, (HW / 2, 0, EAVE_H), ["RoofR", "RidgeVentBase"])
    hinge("HingeRoofL", side_l, (-HW / 2, 0, EAVE_H), ["RoofL"])
    # chapeau du lanterneau : plié sur son arête basse droite, rabattu sur le pan droit
    hinge("HingeLantern", roof_r, (cap_x, 0, RIDGE_H + SLOT_H - cap_x * t),
          ["RidgeCapR", "RidgeCapL"])
    # silo : couché en diagonale vers l'avant gauche (son -y local), autour du bord de son
    # pied ; à plat, il ne recouvre ni le pignon ni le long pan gauche et son toit
    d = Vector((-1, -1, 0)).normalized()
    hinge("SiloHinge", hangar, Vector((*SILO_AT, 0)) + d * SILO_R, ["Silo"],
          turn=math.radians(-45))
    return hangar


def fold_hangar():
    """Le patron à plat, sans clé (livre fermé : la couverture). Même pose que l'image 1
    d'animate_hangar. Le silo, aplati, est marqué « folded » pour la cuisson."""
    O = bpy.data.objects
    for name, axis, flat, _ in HINGES:
        O[name].rotation_euler[axis] = flat
    silo = O["SiloHinge"]
    silo.scale.y = SILO_FLAT
    silo["folded"] = True


def animate_hangar():
    O = bpy.data.objects
    for name, axis, flat, (f0, f1) in HINGES:
        over = -math.copysign(OVERSHOOT, flat)     # le carton dépasse un peu, puis se pose
        key(O[name], 'rotation_euler', [(1, flat), (f0, flat), (f1 - 6, over), (f1, 0.0)], axis)
    f0, f1 = dict((h[0], h[3]) for h in HINGES)["SiloHinge"]
    key(O["SiloHinge"], 'scale', [(1, SILO_FLAT), (f0, SILO_FLAT), (f0 + (f1 - f0) * 0.6, 1.0)], 1)


def animate(back, cover):
    O = bpy.data.objects
    # Page du fond : charnière au centre de la pliure (ouverte à 100°)
    open_back(back)

    # La reliure de la couverture se relâche pendant que la page se relève : le dos
    # s'aplatit contre la pliure, la couverture ouverte retombe à plat sur la table. Sinon
    # le dos reste en bande sombre au pied de la page du fond, et le bord de la couverture
    # dépasse à côté d'elle.
    key(O["SpineCloth"], 'scale', [(1, 1.0), (40, 0.05)], 2)
    table_top = world_bbox_max_z(O["Table"])
    key(cover, 'location', [(1, cover.location.z), (40, table_top + 0.0001)], 2)

    # Hangar : le patron se plie, pièce par pièce
    animate_hangar()

    # La porte s'entrouvre en dernier, la lumière s'allume avec elle
    key(O["Door"], 'rotation_euler', [(1, 0.0), (88, 0.0), (108, DOOR_OPEN)], 2)
    warm, backlight = O["InteriorWarm"].data, O["MoonBacklight"].data
    key(warm, 'energy', [(1, 0.0), (86, 0.0), (104, warm.energy)])
    key(backlight, 'energy', [(1, 0.0), (60, backlight.energy)])


def enqueter_materials():
    """Matières propres à l'étape (le livre : book_materials)."""
    return {
        'card': paper_material("GreyCard", (0.36, 0.36, 0.35), rough=0.92, tone_var=0.14,
                               bump=0.9, bump_dist=0.00012, fiber_scale=800, tone_scale=140,
                               flecks=0.45, translucency=0.003, sss=0.0),
        'roof': paper_material("GreyCardDark", (0.22, 0.22, 0.22), rough=0.9, tone_var=0.14,
                               bump=0.9, bump_dist=0.00012, fiber_scale=800, tone_scale=140,
                               flecks=0.4, translucency=0.01, sss=0.0),
        'tab': paper_material("GreyCardTab", (0.31, 0.30, 0.28), rough=0.85, tone_var=0.16,
                              bump=0.8, bump_dist=0.00012, fiber_scale=800, tone_scale=140,
                              flecks=0.4, translucency=0.01, sss=0.0),
        'silo': paper_material("SiloCard", (0.44, 0.44, 0.43), rough=0.88, tone_var=0.12,
                               bump=0.8, bump_dist=0.00012, fiber_scale=800, tone_scale=140,
                               flecks=0.4, translucency=0.003, sss=0.0),
        'door': paper_material("DoorPaper", (0.55, 0.50, 0.44), rough=0.9, tone_var=0.06,
                               bump=0.3, translucency=0.35, sss=0.08, trans_tint=1.3),
        'black': paper_material("BlackPaper", (0.018, 0.018, 0.020), rough=0.75, tone_var=0.2,
                                bump=0.4, translucency=0.0, sss=0.0, sheen=0.35),
        'black2': paper_material("BlackPaper2", (0.030, 0.032, 0.036), rough=0.8, tone_var=0.2,
                                 bump=0.4, translucency=0.0, sss=0.0, sheen=0.3),
        'vellum': vellum_material(),
    }


def build_spread(mats, seed):
    """La double page d'Enquêter, sans animation, caméra ni éclairage de scène : reprise
    telle quelle par la couverture (le livre fermé la contient), pour que la dernière image
    de la couverture soit l'image 1 de cette étape.
    Retourne (enfants de la page du fond, sujet, groupe du hangar, charnières des talus)."""
    rng = random.Random(seed)
    cutter, m_page = build_sky_cutter(seed)
    back_parts = build_book(mats, cutter)
    # dos du feuillet : le papier de garde que la couverture montre en s'ouvrant
    back_parts[2].data.materials[0] = mats['endpaper']
    back_extra = build_vellum_and_backlight(mats, m_page)
    focus = build_building(mats)
    # creux des talus devant la porte (la vue y passe)
    door_x = (hangar_matrix() @ Vector(((DOOR_X0 + DOOR_X1) / 2, 0, 0))).x
    talus = [
        build_talus(rng, "TalusBack", TALUS_Y[0], base_h=0.016, amp=0.006, mat=mats['black2'],
                    rise=(30, 80), bow=0.003, valley=0.6, valley_x=door_x),
        build_talus(rng, "TalusFront", TALUS_Y[1], base_h=0.026, amp=0.010, mat=mats['black'],
                    rise=(40, 88), bow=0.005, valley=0.6, valley_x=door_x),
    ]
    return back_parts + back_extra + [cutter], focus, build_hinges(), talus


def main():
    args = parse_args("enqueter")
    scene = reset()
    mats = book_materials()
    mats.update(enqueter_materials())
    back_children, focus, _, _ = build_spread(mats, args.seed)
    back = back_page(back_children, opening=False)
    # Reliure de la couverture, dans sa pose finale (couverture ouverte à plat derrière la
    # pliure) : l'image 1 est la dernière image de la couverture. Cachée ensuite par la
    # page du fond qui se relève. Textures cuites comme dans la couverture (tex_scale 0,5).
    cover = build_binding(mats, back, back_children[2], tex_scale=0.5)
    cover.rotation_euler.x = OPEN_COVER
    night_sky(scene)
    # Part de la plongée où finit la couverture, descend pendant que la page se relève
    cam = macro_camera(scene, focus, 52, 4.0)
    camera_keys(cam, ((1, BRIDGE_CAMERA), (56, NIGHT_CAMERA)))
    animate(back, cover)
    finish(scene, args)


if __name__ == "__main__":
    main()
