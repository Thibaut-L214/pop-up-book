"""Étape 2 « Révéler » : à l'aube, les images deviennent publiques.

Usage (depuis la racine du dépôt) :
    /Applications/Blender.app/Contents/MacOS/Blender -b -P blender/scripts/build_reveler.py -- \
        --out renders/reveler_v1.png [--samples 384] [--res-scale 1.0] [--frame N] [--no-render]

D'après la maquette (artifact « De l'enquête à la loi », artboard Reveler) : soleil levant
en papier avec rayons en bandes, une de journal au centre, téléviseur à gauche, téléphones
en éventail à droite, talus gris au premier plan.

Éthique : les écrans et la une ne montrent aucune image, seulement des aplats de papier
(titre noir, bloc gris, colonnes). Aucun nom de journal ni de chaîne.
"""

import math
import os
import random
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from popup_common import *  # noqa: E402,F401,F403  (briques du livre, voir popup_common.py)

PAPER_T = 0.0003       # papier journal, collages
INK_T = 0.00015        # aplats collés sur la une

# Soleil sur la page du fond (repère page : u, v, w)
SUN_V = 0.122
SUN_R = 0.052
SUN_W = 0.018          # cale de mousse entre la page et le disque
SUN_DROP = 0.10        # course de la tirette : le soleil part de SUN_DROP plus bas
RAY_ANGLES = (-68, -35, 0, 35, 68)
TALUS_Y = (-0.135, -0.178)

NEWS = dict(loc=(0.0, -0.062, 0.0), rot_z=3.0, tilt=-4.0, w=0.068, h=0.090)
TV = dict(loc=(-0.041, -0.080, 0.0), rot_z=14.0, roll=-5.0)
PHONES = dict(loc=(0.043, -0.084, 0.0), rot_z=-12.0,
              fan=((-0.012, 0.004, -14.0), (0.0, 0.0, 4.0), (0.012, -0.004, 20.0)))


# ------------------------------------------------------------------------- helpers

def group(name, parent=None, matrix=None):
    g = link(bpy.data.objects.new(name, None))
    g.empty_display_size = 0.01
    if parent:
        g.parent = parent
    if matrix is not None:
        g.matrix_basis = matrix
    return g


def child(ob, parent, bake_size=None, rough=None, role=None):
    """Pièce construite en coordonnées locales du groupe (pas de parent inverse)."""
    ob.parent = parent
    if bake_size:
        ob["bake_size"] = bake_size
    if rough is not None:
        ob["rough"] = rough
    if role:
        ob["role"] = role
    return ob


def rrect(x0, x1, z0, z1, r, y=0.0, seg=5):
    """Rectangle arrondi dans le plan (x, z), face vers -y."""
    pts = []
    for cx, cz, a0 in ((x1 - r, z0 + r, -90), (x1 - r, z1 - r, 0),
                       (x0 + r, z1 - r, 90), (x0 + r, z0 + r, 180)):
        for i in range(seg + 1):
            a = math.radians(a0 + 90 * i / seg)
            pts.append(Vector((cx + r * math.cos(a), y, cz + r * math.sin(a))))
    return pts


def grid_rect(x0, x1, z0, z1, y_of_x, nu=1):
    """Bande subdivisée en x, posée sur la surface y = y_of_x(x) (papier cintré)."""
    xs = [x0 + (x1 - x0) * i / nu for i in range(nu + 1)]
    return [[Vector((a, y_of_x(a), z0)), Vector((b, y_of_x(b), z0)),
             Vector((b, y_of_x(b), z1)), Vector((a, y_of_x(a), z1))]
            for a, b in zip(xs[:-1], xs[1:])]


def add_glow(mat, color, strength=0.0):
    bsdf = next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    bsdf.inputs['Emission Color'].default_value = (*color, 1.0)
    bsdf.inputs['Emission Strength'].default_value = strength
    return bsdf.inputs['Emission Strength']


def key_socket(sock, frames_values):
    for f, v in frames_values:
        sock.default_value = v
        sock.keyframe_insert('default_value', frame=f)


# ----------------------------------------------------------------------- materials

def step_materials():
    P = paper_material
    return {
        'news': P("Newsprint", (0.70, 0.68, 0.62), rough=0.88, tone_var=0.06, bump=0.4,
                  fiber_scale=1100, flecks=0.1, translucency=0.18, sss=0.04),
        'ink': P("InkBlack", (0.02, 0.02, 0.022), rough=0.6, tone_var=0.1, bump=0.2,
                 translucency=0.0, sss=0.0),
        'photo': P("PhotoGrey", (0.30, 0.30, 0.31), rough=0.8, tone_var=0.08, bump=0.3,
                   translucency=0.02, sss=0.0),
        'line': P("LineGrey", (0.22, 0.22, 0.23), rough=0.75, tone_var=0.05, bump=0.2,
                  translucency=0.0, sss=0.0),
        'sun': P("SunPaper", (0.90, 0.33, 0.045), rough=0.88, tone_var=0.10, bump=0.6,
                 bump_dist=0.0001, fiber_scale=900, flecks=0.15, translucency=0.08, sss=0.05),
        'ray': P("RayPaper", (0.92, 0.72, 0.22), rough=0.88, tone_var=0.08, bump=0.5,
                 flecks=0.1, translucency=0.10, sss=0.04),
        'dark': P("DarkCard", (0.03, 0.03, 0.033), rough=0.8, tone_var=0.2, bump=0.6,
                  bump_dist=0.0001, fiber_scale=800, flecks=0.2, translucency=0.0, sss=0.0,
                  sheen=0.25),
        'tvscreen': P("TvScreen", (0.20, 0.21, 0.23), rough=0.7, tone_var=0.06, bump=0.3,
                      translucency=0.0, sss=0.0),
        'play': P("PlayRed", (0.58, 0.058, 0.008), rough=0.85, tone_var=0.08, bump=0.4,
                  translucency=0.02, sss=0.0),
        'phonescreen': P("PhoneScreen", (0.11, 0.14, 0.69), rough=0.7, tone_var=0.06, bump=0.3,
                         translucency=0.0, sss=0.0),
        'phoneoff': P("PhoneOff", (0.05, 0.05, 0.06), rough=0.65, tone_var=0.05, bump=0.2,
                      translucency=0.0, sss=0.0),
        'white': P("WhitePaper", (0.85, 0.85, 0.83), rough=0.88, tone_var=0.04, bump=0.3,
                   translucency=0.05, sss=0.0),
        'talus': P("GreyTalus", (0.055, 0.055, 0.060), rough=0.8, tone_var=0.15, bump=0.5,
                   translucency=0.0, sss=0.0, sheen=0.25),
        'talus2': P("GreyTalus2", (0.085, 0.085, 0.090), rough=0.82, tone_var=0.15, bump=0.5,
                    translucency=0.0, sss=0.0, sheen=0.2),
    }


# ------------------------------------------------------------------------ geometry

def build_sun(mats):
    """Disque sur cale + cinq rayons en bandes, dans le repère de la page du fond.
    Retourne le groupe (à rattacher à la charnière de la page) et les pivots des rayons."""
    sun = group("Sun", matrix=page_matrix() @ Matrix.Translation((0.0, SUN_V, 0.0)))
    # disque légèrement bombé (carton cintré) : anneaux concentriques, centre avancé de 3 mm
    n, rings = 96, 8
    pt = lambda r, i: Vector((r * math.cos(math.tau * i / n), r * math.sin(math.tau * i / n),  # noqa: E731
                              SUN_W + 0.003 * (1 - (r / SUN_R) ** 2)))
    polys = [[pt(0.0, 0), pt(SUN_R / rings, i), pt(SUN_R / rings, i + 1)] for i in range(n)]
    for k in range(1, rings):
        r0, r1 = SUN_R * k / rings, SUN_R * (k + 1) / rings
        polys += [[pt(r0, i), pt(r1, i), pt(r1, i + 1), pt(r0, i + 1)] for i in range(n)]
    disc = mesh_from_polys("SunDisc", polys, mats['sun'], normal_hint=(0, 0, 1))
    solidify(disc, CARD_T * 0.8, -1)
    bevel(disc, 0.0002)
    child(disc, sun, rough=0.88)
    # cale cylindrique sombre derrière le disque (visible seulement par la tranche)
    spacer = mesh_from_polys("SunSpacer", [[Vector((0.012 * math.cos(math.tau * i / 24),
                                                    0.012 * math.sin(math.tau * i / 24), SUN_W - 0.0012))
                                            for i in range(24)]], mats['dark'], normal_hint=(0, 0, 1))
    solidify(spacer, SUN_W - 0.0015, -1)
    child(spacer, sun, bake_size=256)

    rays = []
    for i, ang in enumerate(RAY_ANGLES):
        rp = group(f"RayPivot{i}", parent=sun)
        rp.rotation_euler.z = math.radians(ang)
        r0, r1 = SUN_R * 0.55, SUN_R + (0.042 if ang == 0 else 0.034)
        w0, w1 = 0.011, 0.007
        ray = mesh_from_polys(f"Ray{i}", [[Vector((-w0 / 2, r0, 0.009)), Vector((w0 / 2, r0, 0.009)),
                                           Vector((w1 / 2, r1, 0.009)), Vector((-w1 / 2, r1, 0.009))]],
                              mats['ray'], normal_hint=(0, 0, 1))
        solidify(ray, PAPER_T * 1.5, -1)
        child(ray, rp, bake_size=512)
        rays.append(rp)
    return sun, rays


def build_newspaper(mats):
    """La une : feuille cintrée, titre noir, sous-titre, bloc photo gris, deux colonnes."""
    g = group("NewsPivot")
    g.location = NEWS['loc']
    g.rotation_euler = (math.radians(NEWS['tilt']), 0.0, math.radians(NEWS['rot_z']))
    W, H = NEWS['w'], NEWS['h']
    bow = lambda x: 0.0016 * (1 - (2 * x / W) ** 2)          # noqa: E731  creux du papier
    front = lambda dy: (lambda x: bow(x) - dy)              # noqa: E731

    sheet = mesh_from_polys("NewsSheet", grid_rect(-W / 2, W / 2, 0.002, 0.002 + H, bow, 12),
                            mats['news'], normal_hint=(0, -1, 0))
    solidify(sheet, PAPER_T, -1)
    child(sheet, g, bake_size=1024, rough=0.88)

    m = 0.006                       # marge
    x0, x1 = -W / 2 + m, W / 2 - m
    top = 0.002 + H - m
    y1 = front(0.00025)
    ink = grid_rect(x0, x1, top - 0.010, top, y1, 8) + grid_rect(x0, x0 + 0.040, top - 0.016, top - 0.0135, y1, 4)
    o = mesh_from_polys("NewsHeadline", ink, mats['ink'], normal_hint=(0, -1, 0))
    solidify(o, INK_T, -1)
    child(o, g, bake_size=512, rough=0.6)

    o = mesh_from_polys("NewsPhoto", grid_rect(x0, x1, top - 0.046, top - 0.020, y1, 8),
                        mats['photo'], normal_hint=(0, -1, 0))
    solidify(o, INK_T, -1)
    child(o, g, bake_size=512, rough=0.8)

    lines = []
    col_w = (x1 - x0 - 0.004) / 2
    for c in range(2):
        cx0 = x0 + c * (col_w + 0.004)
        for k in range(5):
            z = top - 0.052 - k * 0.0052
            ln = col_w * (0.6 if k == 4 else 1.0)
            lines += grid_rect(cx0, cx0 + ln, z - 0.0022, z, y1, 3)
    o = mesh_from_polys("NewsColumns", lines, mats['line'], normal_hint=(0, -1, 0))
    solidify(o, INK_T, -1)
    child(o, g, bake_size=512, rough=0.75)

    # pied replié collé sur la page (fixe, ne suit pas le pivot)
    foot_poly = [Vector((-W / 2 + 0.004, 0.0, 0.00005)), Vector((W / 2 - 0.004, 0.0, 0.00005)),
               Vector((W / 2 - 0.008, 0.009, 0.00005)), Vector((-W / 2 + 0.008, 0.009, 0.00005))]
    foot = mesh_from_polys("NewsFoot", [foot_poly], mats['news'], normal_hint=(0, 0, 1))
    solidify(foot, PAPER_T, +1)
    foot.matrix_world = Matrix.Translation(NEWS['loc']) @ Matrix.Rotation(math.radians(NEWS['rot_z']), 4, 'Z')
    foot["bake_size"] = 256

    focus = link(bpy.data.objects.new("FocusNews", None))
    focus.location = (NEWS['loc'][0], NEWS['loc'][1] - 0.002, 0.05)
    return g, focus


def build_tv(mats):
    g = group("TvPivot")
    g.location = TV['loc']
    g.rotation_euler = (0.0, math.radians(TV['roll']), math.radians(TV['rot_z']))
    z0, z1, w = 0.022, 0.056, 0.046
    cab = mesh_from_polys("TvCabinet", [rrect(-w / 2, w / 2, z0, z1, 0.003)], mats['dark'],
                          normal_hint=(0, -1, 0))
    solidify(cab, 0.014, -1)
    bevel(cab, 0.0004)
    child(cab, g, bake_size=512, rough=0.8)

    sw, sh = 0.037, 0.025
    zc = (z0 + z1) / 2
    scr = mesh_from_polys("TvScreen", [rrect(-sw / 2, sw / 2, zc - sh / 2, zc + sh / 2, 0.0015, y=-0.0003)],
                          mats['tvscreen'], normal_hint=(0, -1, 0))
    solidify(scr, PAPER_T, -1)
    child(scr, g, bake_size=512, rough=0.7, role="glow")

    tri = mesh_from_polys("TvPlay", [[Vector((-0.004, -0.0007, zc - 0.0055)),
                                      Vector((0.0055, -0.0007, zc)),
                                      Vector((-0.004, -0.0007, zc + 0.0055))]],
                          mats['play'], normal_hint=(0, -1, 0))
    solidify(tri, PAPER_T, -1)
    child(tri, g, bake_size=256, rough=0.85)

    post = box("TvPost", -0.003, 0.003, 0.004, 0.010, 0.0, z0, mats['dark'])
    child(post, g, bake_size=256, rough=0.8)
    plate = box("TvPlate", -0.013, 0.013, -0.002, 0.016, 0.0, 0.0015, mats['dark'])
    bevel(plate, 0.0003)
    child(plate, g, bake_size=256, rough=0.8)
    return g


def build_phones(mats):
    g = group("PhonesPivot")
    g.location = PHONES['loc']
    g.rotation_euler.z = math.radians(PHONES['rot_z'])
    fans = []
    for i, (dx, dy, ang) in enumerate(PHONES['fan']):
        fp = group(f"PhoneFan{i}", parent=g)
        fp.location = (dx, dy, 0.0)
        fp.rotation_euler.y = math.radians(ang)
        w, h, z0 = 0.019, 0.036, 0.002
        body = mesh_from_polys(f"Phone{i}", [rrect(-w / 2, w / 2, z0, z0 + h, 0.0032)], mats['dark'],
                               normal_hint=(0, -1, 0))
        solidify(body, 0.0025, -1)
        bevel(body, 0.0003)
        child(body, fp, bake_size=256, rough=0.8)
        on = i == 1
        sw, sh = 0.015, 0.028
        zc = z0 + h / 2
        scr = mesh_from_polys(f"PhoneScreen{i}", [rrect(-sw / 2, sw / 2, zc - sh / 2, zc + sh / 2, 0.002, y=-0.0003)],
                              mats['phonescreen' if on else 'phoneoff'], normal_hint=(0, -1, 0))
        solidify(scr, PAPER_T, -1)
        child(scr, fp, bake_size=256, rough=0.7, role="glow" if on else None)
        if on:
            tri = mesh_from_polys("PhonePlay", [[Vector((-0.0028, -0.0007, zc - 0.004)),
                                                 Vector((0.0042, -0.0007, zc)),
                                                 Vector((-0.0028, -0.0007, zc + 0.004))]],
                                  mats['white'], normal_hint=(0, -1, 0))
            solidify(tri, PAPER_T, -1)
            child(tri, fp, bake_size=256, rough=0.88)
        fans.append((fp, ang))
    return g, fans


# --------------------------------------------------------------------- light, camera

def build_lights_world(scene):
    # Soleil levant : rasant, depuis la gauche et un peu de l'avant, pour que la page du fond
    # reçoive la lumière de face (ombre portée du disque sur sa cale, relief du kraft)
    # Spot plutôt que Sun : la lumière tombe sur les bords de la page (aube, pas plein jour)
    sd = bpy.data.lights.new("DawnKey", 'SPOT')
    sd.color = (1.0, 0.68, 0.42)
    sd.energy = 18.0
    sd.spot_size = math.radians(36)
    sd.spot_blend = 0.9
    sd.shadow_soft_size = 0.008
    so = link(bpy.data.objects.new("DawnKey", sd))
    target = Vector((0.0, -0.05, 0.07))
    so.location = target - Vector((0.86, 0.26, -0.44)).normalized() * 0.6
    look_at(so, target)

    # Ciel d'aube : grande source froide et douce côté caméra
    fd = bpy.data.lights.new("SkyFill", 'AREA')
    fd.shape = 'DISK'
    fd.size = 0.5
    fd.color = (0.50, 0.62, 1.0)
    fd.energy = 0.45
    fo = link(bpy.data.objects.new("SkyFill", fd))
    fo.location = (0.10, -0.30, 0.35)
    look_at(fo, (0.0, -0.05, 0.05))

    # Rebond chaud de la page éclairée, à droite
    bd = bpy.data.lights.new("WarmBounce", 'AREA')
    bd.size = 0.25
    bd.color = (1.0, 0.75, 0.55)
    bd.energy = 0.35
    bo = link(bpy.data.objects.new("WarmBounce", bd))
    bo.location = (0.30, -0.10, 0.06)
    look_at(bo, (0.0, -0.06, 0.05))

    world = bpy.data.worlds.new("Dawn")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get('Background') or nt.nodes.new('ShaderNodeBackground')
    bg.inputs['Color'].default_value = (0.016, 0.020, 0.045, 1)
    bg.inputs['Strength'].default_value = 1.0
    out = nt.nodes.get('World Output') or nt.nodes.new('ShaderNodeOutputWorld')
    nt.links.new(bg.outputs['Background'], out.inputs['Surface'])
    return so


def build_camera(scene, focus):
    cd = bpy.data.cameras.new("Macro")
    cd.lens = 42
    cd.sensor_fit = 'VERTICAL'
    cd.sensor_height = 36
    cd.clip_start = 0.005
    cd.dof.use_dof = True
    cd.dof.focus_object = focus
    cd.dof.aperture_fstop = 4.5
    cd.dof.aperture_blades = 7
    co = link(bpy.data.objects.new("Macro", cd))
    co.location = (0.0, -0.36, 0.12)
    look_at(co, (0.0, -0.03, 0.070))
    scene.camera = co


# ----------------------------------------------------------------------- animation

def animate(scene, back_parts, sun, rays, news, tv, phones, fans, key_light, glows):
    _, d, _, center = back_frame()
    O = bpy.data.objects
    back = pivot("BackPagePivot", (0, center.y, center.z), back_parts + [sun])
    key(back, 'rotation_euler', [(1, math.radians(85)), (60, 0.0)], 0)

    # Le soleil monte par la fente de la pliure (tirette), puis les rayons s'ouvrent
    end = sun.location.copy()
    start = end - d * SUN_DROP
    for idx in (1, 2):
        key(sun, 'location', [(1, start[idx]), (55, start[idx]), (100, end[idx])], idx)
    for rp, ang in zip(rays, RAY_ANGLES):
        key(rp, 'rotation_euler', [(1, 0.0), (70, 0.0), (105, math.radians(ang))], 2)

    tilt = math.radians(NEWS['tilt'])
    key(news, 'rotation_euler', [(1, math.radians(-89)), (15, math.radians(-89)), (65, tilt)], 0)
    key(tv, 'rotation_euler', [(1, math.radians(-89)), (30, math.radians(-89)), (75, 0.0)], 0)
    key(phones, 'rotation_euler', [(1, math.radians(-89)), (38, math.radians(-89)), (82, 0.0)], 0)
    for fp, ang in fans:
        key(fp, 'rotation_euler', [(1, math.radians(4)), (82, math.radians(4)), (104, math.radians(ang))], 1)

    for name, y, f0, f1 in (("TalusBack", TALUS_Y[0], 30, 80), ("TalusFront", TALUS_Y[1], 40, 88)):
        tp = pivot(name + "Pivot", (0, y, 0), [O[name]])
        key(tp, 'rotation_euler', [(1, math.radians(-89)), (f0, math.radians(-89)), (f1, 0.0)], 0)

    # L'aube monte avec le soleil ; les écrans s'allument quand ils sont debout
    e = key_light.data.energy
    key(key_light, 'energy', [(1, e * 0.25), (55, e * 0.35), (100, e)])
    (tv_glow, tv_max), (ph_glow, ph_max) = glows
    key_socket(tv_glow, [(1, 0.0), (75, 0.0), (95, tv_max)])
    key_socket(ph_glow, [(1, 0.0), (90, 0.0), (105, ph_max)])

    scene.render.fps = FPS
    scene.frame_start = 1
    scene.frame_end = FRAME_END


# --------------------------------------------------------------------------- main

def main():
    args = parse_args("renders/reveler_v1.png", "blender/reveler.blend")
    scene = reset()
    rng = random.Random(args.seed + 2)

    mats = book_materials()
    mats.update(step_materials())
    tv_glow = add_glow(mats['tvscreen'], (0.55, 0.62, 0.78))
    ph_glow = add_glow(mats['phonescreen'], (0.25, 0.30, 1.0))

    back_parts = build_book(mats)
    sun, rays = build_sun(mats)
    news, focus = build_newspaper(mats)
    tv = build_tv(mats)
    phones, fans = build_phones(mats)
    build_talus(mats, rng, y=TALUS_Y[0], base_h=0.014, amp=0.006, mat=mats['talus2'], name="TalusBack",
                bow=0.003, valley=0.7, valley_x=0.0, valley_w=0.07)
    build_talus(mats, rng, y=TALUS_Y[1], base_h=0.024, amp=0.010, mat=mats['talus'], name="TalusFront",
                bow=0.005, valley=0.65, valley_x=0.0, valley_w=0.07)
    key_light = build_lights_world(scene)
    build_camera(scene, focus)
    animate(scene, back_parts, sun, rays, news, tv, phones, fans, key_light,
            ((tv_glow, 0.12), (ph_glow, 0.25)))
    finish(scene, args)


if __name__ == "__main__":
    main()
