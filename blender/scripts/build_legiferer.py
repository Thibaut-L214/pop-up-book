"""Étape 5 « Changer la loi » : l'hémicycle se lève, le texte voté se déroule.

Usage (depuis la racine du dépôt) :
    /Applications/Blender.app/Contents/MacOS/Blender -b -P blender/scripts/build_legiferer.py -- \
        --out renders/legiferer_v1.png [--samples 384] [--res-scale 1.0] [--frame N] [--no-render]

D'après la maquette (artboard Legiferer) : quatre gradins en demi-anneaux de papier, du plus
sombre au fond au plus clair devant, trois allées claires, tribune au centre ; au-dessus,
le texte voté se déroule entre deux rouleaux et reçoit un sceau ; rayons de plein jour en
papier jaune ; talus jaune au premier plan.

Charte : le sceau de la maquette (#ff6028, réservé au don) devient #c94417.
Éthique : aucun texte de loi lisible ni symbole officiel : titre et lignes en aplats.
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
TALUS_Y = (-0.130, -0.172)

# Gradins : rayon extérieur, y, matière, images du dépliage (fond → devant)
RING_W = 0.0105
TIERS = (
    (0.076, -0.018, 'tier0', (14, 54)),
    (0.0635, -0.036, 'tier1', (21, 61)),
    (0.051, -0.054, 'tier2', (28, 68)),
    (0.0385, -0.072, 'tier3', (35, 75)),
)
AISLES = (45.0, 90.0, 135.0)       # allées : angle depuis la droite
RAYS = (-62, -36, -12, 12, 36, 62)  # rayons : angle depuis la verticale
SCROLL = dict(u=0.0, v=0.170, w=0.074, h=0.044)


# ----------------------------------------------------------------------- materials

def step_materials():
    P = paper_material
    card = dict(rough=0.86, tone_var=0.12, bump=0.6, bump_dist=0.0001, fiber_scale=900,
                flecks=0.15, translucency=0.03, sss=0.0)
    return {
        'tier0': P("Tier0", (0.040, 0.041, 0.178), **card),         # #393a75
        'tier1': P("Tier1", (0.078, 0.087, 0.392), **card),         # #4f53a8
        'tier2': P("Tier2", (0.115, 0.138, 0.693), **card),         # #5f68d9
        'tier3': P("Tier3", (0.223, 0.254, 0.823), **card),         # #828aea
        'aisle': P("AisleCream", (0.95, 0.89, 0.72), rough=0.86, tone_var=0.05, bump=0.3,
                   translucency=0.05, sss=0.0),                      # #fef7e2
        'tribune': P("TribuneDark", (0.014, 0.013, 0.016), rough=0.78, tone_var=0.15, bump=0.5,
                     translucency=0.0, sss=0.0, sheen=0.3),          # #201f22
        'tribune_top': P("TribuneTop", (0.059, 0.058, 0.064), rough=0.8, tone_var=0.1, bump=0.4,
                         translucency=0.0, sss=0.0),                 # #454447
        'sheet': P("ScrollPaper", (0.86, 0.86, 0.84), rough=0.88, tone_var=0.04, bump=0.3,
                   translucency=0.08, sss=0.0),
        'roller': P("RollerPaper", (0.84, 0.79, 0.73), rough=0.8, tone_var=0.06, bump=0.4,
                    translucency=0.03, sss=0.0),                     # #ece6df
        'ink': P("TitleInk", (0.014, 0.013, 0.016), rough=0.7, tone_var=0.08, bump=0.2,
                 translucency=0.0, sss=0.0),
        'line': P("LineGrey", (0.61, 0.61, 0.62), rough=0.8, tone_var=0.04, bump=0.2,
                  translucency=0.0, sss=0.0),                        # #cdcdce
        'seal': P("SealRed", (0.58, 0.058, 0.008), rough=0.45, tone_var=0.12, bump=0.6,
                  translucency=0.0, sss=0.0),                        # #c94417
        'white': P("CheckWhite", (0.9, 0.9, 0.88), rough=0.85, tone_var=0.03, bump=0.2,
                   translucency=0.05, sss=0.0),
        'ray': P("RayYellow", (0.97, 0.76, 0.23), rough=0.88, tone_var=0.06, bump=0.4,
                 translucency=0.08, sss=0.0),                        # #fce283
        'talus': P("YellowTalus", (0.97, 0.76, 0.23), rough=0.86, tone_var=0.06, bump=0.5,
                   translucency=0.05, sss=0.0),
        'talus2': P("YellowTalus2", (0.80, 0.55, 0.12), rough=0.86, tone_var=0.06, bump=0.5,
                    translucency=0.04, sss=0.0),
    }


# ------------------------------------------------------------------------ geometry

def half_ring(r_out, r_in, n=48, y=0.0):
    """Demi-anneau dans le plan (x, z), base sur z=0 : une seule face en C."""
    outer = [Vector((r_out * math.cos(math.pi * k / n), y, r_out * math.sin(math.pi * k / n)))
             for k in range(n + 1)]
    inner = [Vector((r_in * math.cos(math.pi * k / n), y, r_in * math.sin(math.pi * k / n)))
             for k in range(n, -1, -1)]
    return outer + inner


def build_tier(mats, i, r_out, y, mat):
    pv = group(f"Tier{i}Pivot")
    pv.location = (0.0, y, 0.0)
    r_in = r_out - RING_W
    ring = mesh_from_polys(f"Tier{i}", [half_ring(r_out, r_in)], mats[mat], normal_hint=(0, -1, 0))
    solidify(ring, 0.0012, -1)
    bevel(ring, 0.0002)
    child(ring, pv, bake_size=1024 if i < 2 else 512, rough=0.86)
    # allées : bandes claires radiales collées sur le gradin
    polys = []
    for a in (math.radians(d) for d in AISLES):
        c, s = math.cos(a), math.sin(a)
        nx, nz = -s * 0.0009, c * 0.0009
        r0, r1 = r_in + 0.0006, r_out - 0.0006
        polys.append([Vector((r0 * c - nx, -0.0002, r0 * s - nz)), Vector((r1 * c - nx, -0.0002, r1 * s - nz)),
                      Vector((r1 * c + nx, -0.0002, r1 * s + nz)), Vector((r0 * c + nx, -0.0002, r0 * s + nz))])
    al = mesh_from_polys(f"Aisles{i}", polys, mats['aisle'], normal_hint=(0, -1, 0))
    solidify(al, PAPER_T * 0.5, -1)
    child(al, pv, bake_size=256)
    return pv


def build_tribune(mats):
    pv = group("TribunePivot")
    pv.location = (0.0, -0.090, 0.0)
    w0, w1, h, d = 0.0125, 0.0095, 0.018, 0.012     # demi-largeurs bas / haut, hauteur, profondeur
    front = mesh_from_polys("Tribune", [[Vector((-w0, 0.0, 0.0)), Vector((w0, 0.0, 0.0)),
                                         Vector((w1, 0.0, h)), Vector((-w1, 0.0, h))]],
                            mats['tribune'], normal_hint=(0, -1, 0))
    solidify(front, d, -1)
    child(front, pv, bake_size=512, rough=0.78)
    top = box("TribuneTop", -0.0125, 0.0125, -0.001, d + 0.001, h, h + 0.0035, mats['tribune_top'])
    bevel(top, 0.0003)
    child(top, pv, bake_size=256, rough=0.8)
    return pv


def build_scroll(mats):
    """Le texte voté : feuille entre deux rouleaux, collée sur la page du fond (cale 7 mm).
    Repère local : x = largeur, y = hauteur sur la page, z = vers la caméra."""
    W, H = SCROLL['w'], SCROLL['h']
    g = group("Scroll", matrix=page_matrix() @ Matrix.Translation((SCROLL['u'] - W / 2, SCROLL['v'], 0.007)))
    sheet_g = group("ScrollSheet", parent=g)          # origine au bord gauche : se déroule en x
    sheet = box("ScrollPaperSheet", 0.0, W, -H / 2, H / 2, -0.0002, 0.0, mats['sheet'])
    child(sheet, sheet_g, bake_size=512, rough=0.88)
    zf = 0.0002
    ink = mesh_from_polys("ScrollTitle", [[Vector((0.010, H / 2 - 0.0095, zf)), Vector((0.044, H / 2 - 0.0095, zf)),
                                            Vector((0.044, H / 2 - 0.0055, zf)), Vector((0.010, H / 2 - 0.0055, zf))]],
                          mats['ink'], normal_hint=(0, 0, 1))
    solidify(ink, PAPER_T * 0.5, -1)
    child(ink, sheet_g, bake_size=256)
    lines = []
    for k, ln in enumerate((0.054, 0.054, 0.047, 0.039)):
        z = H / 2 - 0.0145 - k * 0.0052
        lines.append([Vector((0.010, z - 0.002, zf)), Vector((0.010 + ln, z - 0.002, zf)),
                      Vector((0.010 + ln, z, zf)), Vector((0.010, z, zf))])
    lo = mesh_from_polys("ScrollLines", lines, mats['line'], normal_hint=(0, 0, 1))
    solidify(lo, PAPER_T * 0.5, -1)
    child(lo, sheet_g, bake_size=256)

    for name, x in (("RollerLeft", 0.0), ("RollerRight", W)):
        rg = group(name + "Pivot", parent=g)
        rg.location = (x, 0.0, 0.002)
        bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.0032, depth=H + 0.008,
                                            rotation=(math.radians(90), 0.0, 0.0))
        r = bpy.context.active_object
        r.name = name
        r.data.materials.append(mats['roller'])
        bevel(r, 0.0006, 2)
        child(r, rg, bake_size=256, rough=0.8)

    seal_g = group("ScrollSeal", parent=g)
    seal_g.location = (W - 0.015, -H / 2 + 0.010, 0.0012)
    rng = random.Random(11)
    pts = [Vector(((0.0068 + rng.uniform(-0.0004, 0.0004)) * math.cos(math.tau * k / 32),
                   (0.0068 + rng.uniform(-0.0004, 0.0004)) * math.sin(math.tau * k / 32), 0.0))
           for k in range(32)]
    seal = mesh_from_polys("ScrollSealWax", [pts], mats['seal'], normal_hint=(0, 0, 1))
    solidify(seal, 0.0013, -1)
    bevel(seal, 0.0004, 3)
    child(seal, seal_g, bake_size=256, rough=0.45)
    t = 0.0012
    a, b, c = Vector((-0.003, 0.0, 0.0004)), Vector((-0.0008, -0.0022, 0.0004)), Vector((0.0032, 0.0026, 0.0004))
    def seg(p, q):                       # noqa: E306
        d = (q - p).normalized()
        n = Vector((-d.y, d.x, 0.0)) * t / 2
        return [p - n, q - n, q + n, p + n]
    chk = mesh_from_polys("ScrollSealCheck", [seg(a, b), seg(b, c)], mats['white'], normal_hint=(0, 0, 1))
    solidify(chk, PAPER_T * 0.5, -1)
    child(chk, seal_g, bake_size=256)
    return g, sheet_g, bpy.data.objects["RollerRightPivot"], seal_g


def build_rays(mats):
    """Rayons de plein jour en papier jaune, collés sur la page du fond, partant de
    derrière l'hémicycle. Chaque rayon tourne autour de son pied."""
    origin = page_matrix() @ Matrix.Translation((0.0, 0.035, 0.003))
    hub = group("RaysHub", matrix=origin)
    pivots = []
    for i, ang in enumerate(RAYS):
        rp = group(f"RayPivot{i}", parent=hub)
        rp.rotation_euler.z = math.radians(ang)
        L = 0.098 if abs(ang) < 30 else 0.135      # les rayons centraux s'arrêtent sous le texte
        tri = mesh_from_polys(f"Ray{i}", [[Vector((-0.0015, 0.05, 0.0)), Vector((0.0015, 0.05, 0.0)),
                                           Vector((0.010, L, 0.0)), Vector((-0.010, L, 0.0))]],
                              mats['ray'], normal_hint=(0, 0, 1))
        solidify(tri, PAPER_T * 1.5, -1)
        child(tri, rp, bake_size=512, rough=0.88)
        pivots.append((rp, ang))
    return hub, pivots


# --------------------------------------------------------------------- light, camera

def build_lights_world(scene):
    # Plein jour : soleil chaud depuis l'avant-gauche, haut
    sd = bpy.data.lights.new("NoonSun", 'SUN')
    sd.color = (1.0, 0.93, 0.80)
    sd.energy = 3.4
    sd.angle = math.radians(4.0)
    so = link(bpy.data.objects.new("NoonSun", sd))
    so.rotation_euler = Vector((0.50, 0.45, -0.74)).normalized().to_track_quat('-Z', 'Y').to_euler()

    fd = bpy.data.lights.new("SkyFill", 'AREA')
    fd.shape = 'DISK'
    fd.size = 0.6
    fd.color = (0.85, 0.90, 1.0)
    fd.energy = 1.4
    fo = link(bpy.data.objects.new("SkyFill", fd))
    fo.location = (0.12, -0.30, 0.36)
    look_at(fo, (0.0, -0.05, 0.05))

    world = bpy.data.worlds.new("Noon")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get('Background') or nt.nodes.new('ShaderNodeBackground')
    bg.inputs['Color'].default_value = (0.24, 0.24, 0.26, 1)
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
    cd.dof.aperture_fstop = 5.6
    cd.dof.aperture_blades = 7
    co = link(bpy.data.objects.new("Macro", cd))
    co.location = (0.0, -0.36, 0.15)
    look_at(co, (0.0, -0.035, 0.075))
    scene.camera = co


# ----------------------------------------------------------------------- animation

def animate(scene, back_parts, hub, tiers, tribune, scroll, sheet_g, roller_r, seal_g, rays):
    _, _, _, center = back_frame()
    O = bpy.data.objects
    # rayons et texte sont collés sur la page du fond : ils suivent sa charnière
    back = pivot("BackPagePivot", (0, center.y, center.z), back_parts + [hub, scroll])
    key(back, 'rotation_euler', [(1, math.radians(85)), (60, 0.0)], 0)

    for pv, (*_, (f0, f1)) in zip(tiers, TIERS):
        key(pv, 'rotation_euler', [(1, math.radians(-89)), (f0, math.radians(-89)), (f1, 0.0)], 0)
    key(tribune, 'rotation_euler', [(1, math.radians(-89)), (45, math.radians(-89)), (80, 0.0)], 0)
    key(tribune, 'scale', [(1, 0.06), (45, 0.06), (80, 1.0)], 1)

    # Le texte se déroule (feuille étirée depuis le bord gauche, rouleau droit qui glisse)
    W = SCROLL['w']
    key(sheet_g, 'scale', [(1, 0.02), (70, 0.02), (95, 1.0)], 0)
    key(roller_r, 'location', [(1, W * 0.02), (70, W * 0.02), (95, W)], 0)
    for f, sc in ((1, 0.02), (95, 0.02), (101, 1.15), (105, 1.0)):     # puis le sceau
        seal_g.scale = (sc,) * 3
        seal_g.keyframe_insert('scale', frame=f)
    # Les rayons s'ouvrent pour finir
    for rp, ang in rays:            # ils poussent depuis l'hémicycle en s'ouvrant
        key(rp, 'rotation_euler', [(1, 0.0), (96, 0.0), (116, math.radians(ang))], 2)
        key(rp, 'scale', [(1, 0.02), (96, 0.02), (116, 1.0)], 1)

    for name, y, f0, f1 in (("TalusBack", TALUS_Y[0], 30, 80), ("TalusFront", TALUS_Y[1], 40, 88)):
        tp = pivot(name + "Pivot", (0, y, 0), [O[name]])
        key(tp, 'rotation_euler', [(1, math.radians(-89)), (f0, math.radians(-89)), (f1, 0.0)], 0)

    scene.render.fps = FPS
    scene.frame_start = 1
    scene.frame_end = FRAME_END


# --------------------------------------------------------------------------- main

def main():
    args = parse_args("renders/legiferer_v1.png", "blender/legiferer.blend")
    scene = reset()
    rng = random.Random(args.seed + 5)

    mats = book_materials()
    mats.update(step_materials())

    back_parts = build_book(mats)
    hub, rays = build_rays(mats)
    tiers = [build_tier(mats, i, r, y, m) for i, (r, y, m, _) in enumerate(TIERS)]
    tribune = build_tribune(mats)
    scroll, sheet_g, roller_r, seal_g = build_scroll(mats)
    build_talus(mats, rng, y=TALUS_Y[0], base_h=0.010, amp=0.004, mat=mats['talus2'], name="TalusBack",
                bow=0.003, valley=0.5, valley_x=0.0, valley_w=0.08)
    build_talus(mats, rng, y=TALUS_Y[1], base_h=0.018, amp=0.007, mat=mats['talus'], name="TalusFront",
                bow=0.005, valley=0.55, valley_x=0.0, valley_w=0.08)

    focus = link(bpy.data.objects.new("FocusHemicycle", None))
    focus.location = (0.0, -0.06, 0.03)
    build_lights_world(scene)
    build_camera(scene, focus)
    animate(scene, back_parts, hub, tiers, tribune, scroll, sheet_g, roller_r, seal_g, rays)
    finish(scene, args)


if __name__ == "__main__":
    main()
