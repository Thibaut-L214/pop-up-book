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
abstrait en carton, sans fenêtres ni détail documentaire.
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

# Bâtiment (hangar abstrait, pignon face caméra)
BX0, BX1 = -0.046, 0.046
YF, YB = -0.072, -0.016
WALL_H = 0.050
RIDGE_H = 0.080
DOOR_X0, DOOR_X1 = -0.008, 0.016
DOOR_H = 0.034
DOOR_OPEN = math.radians(-38.0)
TAB_D = 0.0065         # profondeur des languettes de collage



def build_sky_cutter(seed):
    """Découpes de la page du fond : lune + étoiles (un seul objet coupant)."""
    t2, d, n, _ = back_frame()
    rot = Matrix((
        (1.0, 0.0, 0.0),
        (0.0, d.y, n.y),
        (0.0, d.z, n.z),
    )).to_4x4()
    m_page = Matrix.Translation(t2) @ rot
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
    me = bpy.data.meshes.new("SkyCutter")
    bm.to_mesh(me)
    bm.free()
    ob = link(bpy.data.objects.new("SkyCutter", me))
    ob.hide_render = True
    ob.display_type = 'WIRE'
    return ob, m_page, holes


def build_vellum_and_backlight(mats, m_page):
    # Calque collé au dos de la feuille kraft (à l'intérieur du bloc, visible seulement
    # à travers les découpes).
    v = mesh_from_polys("Vellum", [[
        Vector((-0.11, 0.08, -SHEET_T - 0.0002)), Vector((0.11, 0.08, -SHEET_T - 0.0002)),
        Vector((0.11, 0.225, -SHEET_T - 0.0002)), Vector((-0.11, 0.225, -SHEET_T - 0.0002)),
    ]], mats['vellum'], normal_hint=(0, 0, 1))
    v.matrix_world = m_page
    v.name = "Vellum"
    v["role"] = "glow"
    v["bake_size"] = 512

    # Lumière froide derrière la page du fond (« la lune »)
    ld = bpy.data.lights.new("MoonBacklight", 'AREA')
    ld.shape = 'DISK'
    ld.size = 0.22
    ld.color = (0.62, 0.76, 1.0)
    ld.energy = 0.16
    lo = link(bpy.data.objects.new("MoonBacklight", ld))
    t2, d, n, _ = back_frame()
    lo.matrix_world = m_page @ Matrix.Translation((0.02, 0.165, -0.06))
    # la lampe éclaire le long de son -Z : vers la caméra (+n)
    lo.rotation_euler = (-n).to_track_quat('Z', 'Y').to_euler()
    return [v, lo]


def build_building(mats):
    card, roofm, tabm, door = mats['card'], mats['roof'], mats['tab'], mats['door']
    y = YF
    P = lambda x, z, yy=y: Vector((x, yy, z))

    # Façade (pignon) avec découpe de porte, en 4 faces sans T-junction
    front = [
        [P(BX0, 0), P(DOOR_X0, 0), P(DOOR_X0, DOOR_H), P(DOOR_X0, WALL_H), P(BX0, WALL_H)],
        [P(DOOR_X1, 0), P(BX1, 0), P(BX1, WALL_H), P(DOOR_X1, WALL_H), P(DOOR_X1, DOOR_H)],
        [P(DOOR_X0, DOOR_H), P(DOOR_X1, DOOR_H), P(DOOR_X1, WALL_H), P(DOOR_X0, WALL_H)],
        [P(BX0, WALL_H), P(DOOR_X0, WALL_H), P(DOOR_X1, WALL_H), P(BX1, WALL_H), P(0, RIDGE_H)],
    ]
    fw = mesh_from_polys("FrontWall", front, card, normal_hint=(0, -1, 0))
    solidify(fw, CARD_T, -1)
    bevel(fw, 0.00025)

    back = [[P(BX0, 0, YB), P(BX1, 0, YB), P(BX1, WALL_H, YB), P(0, RIDGE_H, YB), P(BX0, WALL_H, YB)]]
    bw = mesh_from_polys("BackWall", back, card, normal_hint=(0, 1, 0))
    solidify(bw, CARD_T, -1)

    for name, x, nx in (("SideL", BX0, -1), ("SideR", BX1, 1)):
        ya, yb = YF + CARD_T, YB - CARD_T
        s = mesh_from_polys(name, [[Vector((x, ya, 0)), Vector((x, yb, 0)),
                                    Vector((x, yb, WALL_H)), Vector((x, ya, WALL_H))]],
                            card, normal_hint=(nx, 0, 0))
        solidify(s, CARD_T, -1)
        bevel(s, 0.00025)

    # Toit : une seule pièce pliée au faîtage, débord de 5 mm
    oh = 0.005
    slope = Vector((BX1 - 0, 0, WALL_H - RIDGE_H)).normalized()
    eave_r = Vector((BX1, 0, WALL_H)) + slope * oh
    eave_l = Vector((-eave_r.x, 0, eave_r.z))
    yf, yb = YF - 0.004, YB + 0.003
    ridge_f, ridge_b = Vector((0, yf, RIDGE_H)), Vector((0, yb, RIDGE_H))
    roof = mesh_from_polys("Roof", [
        [ridge_f, Vector((eave_r.x, yf, eave_r.z)), Vector((eave_r.x, yb, eave_r.z)), ridge_b],
        [ridge_f, ridge_b, Vector((eave_l.x, yb, eave_l.z)), Vector((eave_l.x, yf, eave_l.z))],
    ], roofm, normal_hint=(0, 0, 1))
    solidify(roof, CARD_T, +1)
    bevel(roof, 0.0002)

    # Imperfections d'assemblage à la main (le parfait fait « 3D »)
    fw.rotation_euler.x = math.radians(-0.6)
    fw.location.z = 0.0004        # jour sous la façade : fuite de lumière chaude sur la page
    bpy.data.objects["SideR"].rotation_euler.z = math.radians(0.35)
    roof.rotation_euler.z = math.radians(0.7)
    roof.location.x = 0.0007

    # Porte entrouverte, charnière à gauche, ouverte vers l'extérieur
    dw = DOOR_X1 - DOOR_X0 - 0.0006
    dp = mesh_from_polys("Door", [[Vector((0, 0, 0.0003)), Vector((dw, 0, 0.0003)),
                                   Vector((dw, 0, DOOR_H - 0.0006)), Vector((0, 0, DOOR_H - 0.0006))]],
                         door, normal_hint=(0, -1, 0))
    solidify(dp, DOOR_T, +1)
    dp.location = (DOOR_X0 + 0.0003, YF, 0)
    dp.rotation_euler = (0, 0, DOOR_OPEN)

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

    tab("TabFrontL", Vector((BX0 + 0.001, YF, 0)), Vector((DOOR_X0 - 0.001, YF, 0)), Vector((0, -1, 0)), 4)
    tab("TabFrontR", Vector((DOOR_X1 + 0.001, YF, 0)), Vector((BX1 - 0.001, YF, 0)), Vector((0, -1, 0)), 6)
    tab("TabSideL", Vector((BX0, YF + 0.002, 0)), Vector((BX0, YB - 0.002, 0)), Vector((-1, 0, 0)), 3)
    tab("TabSideR", Vector((BX1, YF + 0.002, 0)), Vector((BX1, YB - 0.002, 0)), Vector((1, 0, 0)), 5)

    # Lumière chaude à l'intérieur
    ld = bpy.data.lights.new("InteriorWarm", 'POINT')
    ld.color = (1.0, 0.45, 0.14)
    ld.energy = 0.16
    ld.shadow_soft_size = 0.006
    lo = link(bpy.data.objects.new("InteriorWarm", ld))
    lo.location = ((DOOR_X0 + DOOR_X1) / 2 + 0.006, (YF + YB) / 2 + 0.006, 0.026)

    # Cible de mise au point : la fente de la porte
    foc = link(bpy.data.objects.new("FocusDoor", None))
    foc.location = (DOOR_X0 + 0.004, YF - 0.006, DOOR_H * 0.5)
    return foc



# ----------------------------------------------------------------------- animation
#
# Dépliage piloté plus tard par le scroll (three.js : AnimationMixer.setTime).
# Image 1 = livre presque fermé, FRAME_END = pose du rendu de référence.


def animate(scene, back_parts, back_extra):
    _, _, _, center = back_frame()
    O = bpy.data.objects
    # Page du fond : charnière au centre de la pliure, 85° → 0 (ouverte à 100°)
    back = pivot("BackPagePivot", (0, center.y, center.z),
                 back_parts + back_extra + [O["SkyCutter"]])
    key(back, 'rotation_euler', [(1, math.radians(85)), (60, 0.0)], 0)

    # Bâtiment : se relève autour du pied de façade, profondeur qui se déplie
    bld = pivot("BuildingPivot", (0, YF, 0),
                [O[n] for n in ("FrontWall", "BackWall", "SideL", "SideR", "Roof", "Door",
                                "InteriorWarm")])
    key(bld, 'rotation_euler', [(1, math.radians(-89)), (18, math.radians(-89)), (72, 0.0)], 0)
    key(bld, 'scale', [(1, 0.06), (18, 0.06), (72, 1.0)], 1)

    for name, y, f0, f1 in (("TalusBack", -0.128, 30, 80), ("TalusFront", -0.175, 40, 88)):
        tp = pivot(name + "Pivot", (0, y, 0), [O[name]])
        key(tp, 'rotation_euler', [(1, math.radians(-89)), (f0, math.radians(-89)), (f1, 0.0)], 0)

    # La porte s'entrouvre en dernier, la lumière s'allume avec elle
    key(O["Door"], 'rotation_euler', [(1, 0.0), (88, 0.0), (108, DOOR_OPEN)], 2)
    key(O["InteriorWarm"], 'energy', [(1, 0.0), (86, 0.0), (104, O["InteriorWarm"].data.energy)])
    key(O["MoonBacklight"], 'energy', [(1, 0.0), (60, O["MoonBacklight"].data.energy)])

    scene.render.fps = FPS
    scene.frame_start = 1
    scene.frame_end = FRAME_END


# --------------------------------------------------------------------- light, camera

def build_lights_world(scene):
    # Lune : soleil froid haut derrière, à droite (côté de la lune découpée). Assez haut
    # pour passer au-dessus de la page du fond : contre-jour sur toits, arêtes et talus.
    sd = bpy.data.lights.new("MoonRim", 'SUN')
    sd.color = (0.60, 0.74, 1.0)
    sd.energy = 5.0
    sd.angle = math.radians(1.5)
    so = link(bpy.data.objects.new("MoonRim", sd))
    # direction de la lumière (vers où elle va) : vers -x, vers la caméra (-y), vers le bas
    light_dir = Vector((-0.30, -0.33, -0.89)).normalized()
    so.rotation_euler = (light_dir).to_track_quat('-Z', 'Y').to_euler()

    # Ciel de nuit : ambiance bleue très faible
    world = bpy.data.worlds.new("Night")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get('Background') or nt.nodes.new('ShaderNodeBackground')
    bg.inputs['Color'].default_value = (0.006, 0.010, 0.032, 1)
    bg.inputs['Strength'].default_value = 1.0
    out = nt.nodes.get('World Output') or nt.nodes.new('ShaderNodeOutputWorld')
    nt.links.new(bg.outputs['Background'], out.inputs['Surface'])

    # Ciel nocturne : grande source froide et douce au-dessus, côté caméra
    fd = bpy.data.lights.new("SkyFill", 'AREA')
    fd.shape = 'DISK'
    fd.size = 0.5
    fd.color = (0.36, 0.50, 0.95)
    fd.energy = 0.55
    fo = link(bpy.data.objects.new("SkyFill", fd))
    fo.location = (-0.30, -0.22, 0.30)
    look_at(fo, (0.0, -0.05, 0.05))


def build_camera(scene, focus):
    cd = bpy.data.cameras.new("Macro")
    cd.lens = 52
    cd.sensor_fit = 'VERTICAL'
    cd.sensor_height = 36
    cd.clip_start = 0.005
    cd.dof.use_dof = True
    cd.dof.focus_object = focus
    cd.dof.aperture_fstop = 4.0
    cd.dof.aperture_blades = 7
    cd.dof.aperture_ratio = 1.0
    co = link(bpy.data.objects.new("Macro", cd))
    co.location = (0.016, -0.40, 0.115)
    look_at(co, (0.004, -0.02, 0.070))
    scene.camera = co
    return co




def main():
    args = parse_args("renders/enqueter_v1.png", "blender/enqueter.blend")
    scene = reset()
    rng = random.Random(args.seed)

    mats = book_materials()
    mats.update({
        'card': paper_material("GreyCard", (0.36, 0.36, 0.35), rough=0.92, tone_var=0.14,
                               bump=0.9, bump_dist=0.00012, fiber_scale=800, tone_scale=140,
                               flecks=0.45, translucency=0.003, sss=0.0),
        'roof': paper_material("GreyCardDark", (0.22, 0.22, 0.22), rough=0.9, tone_var=0.14,
                               bump=0.9, bump_dist=0.00012, fiber_scale=800, tone_scale=140,
                               flecks=0.4, translucency=0.01, sss=0.0),
        'tab': paper_material("GreyCardTab", (0.31, 0.30, 0.28), rough=0.85, tone_var=0.16,
                              bump=0.8, bump_dist=0.00012, fiber_scale=800, tone_scale=140,
                              flecks=0.4, translucency=0.01, sss=0.0),
        'door': paper_material("DoorPaper", (0.55, 0.50, 0.44), rough=0.9, tone_var=0.06,
                               bump=0.3, translucency=0.35, sss=0.08, trans_tint=1.3),
        'black': paper_material("BlackPaper", (0.018, 0.018, 0.020), rough=0.75, tone_var=0.2,
                                bump=0.4, translucency=0.0, sss=0.0, sheen=0.35),
        'black2': paper_material("BlackPaper2", (0.030, 0.032, 0.036), rough=0.8, tone_var=0.2,
                                 bump=0.4, translucency=0.0, sss=0.0, sheen=0.3),
        'vellum': vellum_material(),
    })

    cutter, m_page, holes = build_sky_cutter(args.seed)
    back_parts = build_book(mats, cutter)
    back_extra = build_vellum_and_backlight(mats, m_page)
    focus = build_building(mats)
    build_talus(mats, rng, y=-0.128, base_h=0.016, amp=0.006, mat=mats['black2'], name="TalusBack",
                bow=0.003, blades=0.0, valley=0.6)
    build_talus(mats, rng, y=-0.175, base_h=0.026, amp=0.010, mat=mats['black'], name="TalusFront",
                bow=0.005, blades=0.0, valley=0.55)
    build_lights_world(scene)
    build_camera(scene, focus)
    animate(scene, back_parts, back_extra)
    finish(scene, args)


if __name__ == "__main__":
    main()
