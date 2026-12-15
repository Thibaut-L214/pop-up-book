"""Page don « La prochaine page s'écrit avec vous » : la page encore blanche.

Usage (depuis la racine du dépôt) :
    /Applications/Blender.app/Contents/MacOS/Blender -b -P blender/scripts/build_don.py -- \
        --out renders/don_v1.png [--samples 384] [--res-scale 1.0] [--frame N] [--no-render]

D'après la maquette (artboard Don) : le livre ouvert sur une feuille blanche, la prochaine
pièce à découper tracée en pointillés (un cochon debout, libre), des ciseaux de papier à
l'amorce du tracé, les cinq marque-pages des étapes qui dépassent du livre. Même lampe de
bureau que la couverture : l'expérience se referme là où elle a commencé.

Charte : seule page où l'orange #ff6028 est employé (ciseaux), comme le veut la maquette.
Éthique : l'animal n'est qu'un tracé en pointillés sur papier, jamais une image réaliste.
"""

import math
import os
import re
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from popup_common import *  # noqa: E402,F401,F403  (briques du livre, voir popup_common.py)

PAPER_T = 0.0003

# Tracé de la maquette (repère SVG, y vers le bas) : silhouette, queue, œil
PIG_PATH = ("M96 248 L96 216 Q92 160 150 150 L232 146 Q262 120 276 136 Q300 144 300 176 "
            "Q314 188 306 204 Q296 214 282 210 L280 248 L256 248 L254 214 L138 214 L132 248 Z")
TAIL_PATH = "M96 196 Q78 190 84 176 Q92 168 98 180"
EYE = (284.0, 168.0, 3.5)
SVG_CENTER = (197.0, 186.0)
SVG_SCALE = 0.00052            # m par unité SVG : silhouette d'environ 11 cm de long
DASH, GAP, STROKE = 7.0, 5.5, 3.4
SHEET = dict(v=0.115, w=0.150, h=0.110)
GROUPS = 8                     # le tracé apparaît en 8 tronçons

# Marque-pages : couleurs des étapes (comme sur la couverture), sortent du haut de la page
TABS = ((0.035, (0.58, 0.058, 0.008)), (0.052, (0.11, 0.14, 0.69)), (0.069, (0.86, 0.86, 0.84)),
        (0.086, (0.97, 0.76, 0.23)), (0.103, (0.22, 0.25, 0.82)))


# ----------------------------------------------------------------------- materials

def step_materials():
    P = paper_material
    mats = {
        'sheet': P("BlankSheet", (0.86, 0.85, 0.82), rough=0.88, tone_var=0.05, bump=0.4,
                   fiber_scale=1100, flecks=0.05, translucency=0.08, sss=0.03),
        'ink': P("DashInk", (0.06, 0.058, 0.064), rough=0.7, tone_var=0.06, bump=0.1,
                 translucency=0.0, sss=0.0),                         # #454447
        'orange': P("ScissorsOrange", (0.62, 0.055, 0.008), rough=0.82, tone_var=0.06, bump=0.4,
                    translucency=0.04, sss=0.0),                     # #ff6028 (don)
        'rivet': P("Rivet", (0.02, 0.02, 0.022), rough=0.5, tone_var=0.05, bump=0.1,
                   translucency=0.0, sss=0.0),
    }
    for i, (_, col) in enumerate(TABS):
        mats[f'tab{i}'] = P(f"TabPaper{i}", col, rough=0.82, tone_var=0.06, bump=0.3,
                            translucency=0.08, sss=0.0)
    return mats


# ------------------------------------------------------------------------ geometry

def svg_polyline(d, steps=14):
    """Chemin SVG absolu (M, L, Q, Z) → liste de points (u, v)."""
    toks = re.findall(r"[MLQZ]|-?\d+(?:\.\d+)?", d)
    pts, i, cur, start = [], 0, None, None
    while i < len(toks):
        c = toks[i]
        if c == 'M':
            cur = (float(toks[i + 1]), float(toks[i + 2]))
            start = cur
            pts.append(cur)
            i += 3
        elif c == 'L':
            cur = (float(toks[i + 1]), float(toks[i + 2]))
            pts.append(cur)
            i += 3
        elif c == 'Q':
            c1 = (float(toks[i + 1]), float(toks[i + 2]))
            p2 = (float(toks[i + 3]), float(toks[i + 4]))
            p0 = cur
            for k in range(1, steps + 1):
                t = k / steps
                pts.append(((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * c1[0] + t * t * p2[0],
                            (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * c1[1] + t * t * p2[1]))
            cur = p2
            i += 5
        elif c == 'Z':
            pts.append(start)
            cur = start
            i += 1
        else:
            i += 1
    return pts


def dashes_along(pts):
    """Pointillés le long d'une polyligne : liste de (milieu, direction, longueur) en SVG."""
    out, carry, on = [], 0.0, True
    for a, b in zip(pts[:-1], pts[1:]):
        seg = Vector((b[0] - a[0], b[1] - a[1]))
        L = seg.length
        if L < 1e-6:
            continue
        d = seg / L
        pos = 0.0
        while pos < L:
            span = (DASH if on else GAP) - carry
            take = min(span, L - pos)
            if on:
                p0 = Vector(a) + d * pos
                out.append((p0 + d * take / 2, d, take))
            pos += take
            if take < span:
                carry += take
            else:
                carry, on = 0.0, not on
    return out


def to_page(u, v):
    """SVG → repère local de la feuille (x à droite, y vers le haut de la page)."""
    return Vector(((u - SVG_CENTER[0]) * SVG_SCALE, (SVG_CENTER[1] - v) * SVG_SCALE, 0.0))


def build_sheet(mats):
    """Feuille blanche collée sur la page du fond, tracé en pointillés imprimé dessus."""
    g = group("BlankPage", matrix=page_matrix() @ Matrix.Translation((0.0, SHEET['v'], 0.0008)))
    W, H = SHEET['w'], SHEET['h']
    sh = box("BlankSheet", -W / 2, W / 2, -H / 2, H / 2, -0.0003, 0.0, mats['sheet'])
    child(sh, g, bake_size=1024, rough=0.88)

    dashes = dashes_along(svg_polyline(PIG_PATH)) + dashes_along(svg_polyline(TAIL_PATH))
    per = math.ceil(len(dashes) / GROUPS)
    groups = []
    for gi in range(GROUPS):
        chunk = dashes[gi * per:(gi + 1) * per]
        if not chunk:
            continue
        polys = []
        for mid, d, length in chunk:
            n = Vector((-d.y, d.x)) * STROKE / 2
            for corner in (mid - d * length / 2 - n, mid + d * length / 2 - n,
                           mid + d * length / 2 + n, mid - d * length / 2 + n):
                polys.append(corner)
        quads = [[to_page(*polys[k + j]) for j in range(4)] for k in range(0, len(polys), 4)]
        centroid = sum((p for q in quads for p in q), Vector()) / (4 * len(quads))
        quads = [[p - centroid + Vector((0, 0, 0.00015)) for p in q] for q in quads]
        ob = mesh_from_polys(f"Dashes{gi}", quads, mats['ink'], normal_hint=(0, 0, 1))
        solidify(ob, PAPER_T * 0.4, -1)
        child(ob, g, bake_size=256)
        ob.location = centroid
        groups.append(ob)
    # œil
    ex, ey, er = EYE
    c = to_page(ex, ey)
    eye = mesh_from_polys("PigEye", [[c + Vector((er * SVG_SCALE * math.cos(math.tau * k / 16),
                                                  er * SVG_SCALE * math.sin(math.tau * k / 16), 0.00015))
                                      for k in range(16)]], mats['ink'], normal_hint=(0, 0, 1))
    solidify(eye, PAPER_T * 0.4, -1)
    child(eye, g, bake_size=256)
    return g, groups, eye


def build_scissors(mats, parent):
    """Ciseaux de papier découpé (orange), posés à l'amorce du tracé, cale de 2 mm.
    Repère : celui de la feuille (x, y dans le plan, z vers la caméra)."""
    sg = group("Scissors", parent=parent)
    start = to_page(96.0, 248.0)
    sg.location = start + Vector((-0.004, -0.010, 0.002))
    sg.rotation_euler.z = math.radians(-30 + 90)
    s = 0.0008
    parts = []
    for side in (-1, 1):
        # lame : longue pointe ; anneau : cercle évidé (deux demi-couronnes)
        blade = [Vector((side * 2.2 * s, 0.0, 0.0)), Vector((-side * 9.5 * s, 28.0 * s, 0.0)),
                 Vector((-side * 7.0 * s, 29.0 * s, 0.0)), Vector((side * 5.0 * s, 0.0, 0.0))]
        parts.append(blade)
        cx, cy, ro, ri = side * 9.0 * s, -10.5 * s, 7.0 * s, 4.2 * s
        for k in range(24):
            a0, a1 = math.tau * k / 24, math.tau * (k + 1) / 24
            parts.append([Vector((cx + ri * math.cos(a0), cy + ri * math.sin(a0), 0.0)),
                          Vector((cx + ro * math.cos(a0), cy + ro * math.sin(a0), 0.0)),
                          Vector((cx + ro * math.cos(a1), cy + ro * math.sin(a1), 0.0)),
                          Vector((cx + ri * math.cos(a1), cy + ri * math.sin(a1), 0.0))])
        parts.append([Vector((side * 2.2 * s, 0.0, 0.0)), Vector((side * 5.0 * s, 0.0, 0.0)),
                      Vector((cx + side * 0.5 * s, cy + ro * 0.85, 0.0)),
                      Vector((cx - side * 2.0 * s, cy + ro * 0.95, 0.0))])
    sc = mesh_from_polys("ScissorsPaper", parts, mats['orange'], normal_hint=(0, 0, 1))
    solidify(sc, 0.0009, -1)
    child(sc, sg, bake_size=512, rough=0.82)
    rv = mesh_from_polys("ScissorsRivet", [[Vector((1.3 * s * math.cos(math.tau * k / 12),
                                                    2.0 * s + 1.3 * s * math.sin(math.tau * k / 12), 0.0004))
                                            for k in range(12)]], mats['rivet'], normal_hint=(0, 0, 1))
    solidify(rv, 0.0004, -1)
    child(rv, sg, bake_size=256)
    return sg


def build_tabs(mats):
    """Les cinq marque-pages sortent du haut de la page du fond, côté droit."""
    m = page_matrix()
    objs = []
    for i, (u, _) in enumerate(TABS):
        w, top = 0.011, PAGE_D - 0.011 + 0.018 + 0.004 * (i % 3)
        v0 = PAGE_D - 0.040
        z = -SHEET_T - 0.0015 - 0.0018 * i          # glissés entre les pages du bloc
        tilt = math.radians((-4, -2, 0, 3, 6)[i])
        ob = mesh_from_polys(f"Bookmark{i}", [[Vector((u - w / 2, v0, z)), Vector((u + w / 2, v0, z)),
                                               Vector((u + w / 2, top, z)), Vector((u - w / 2, top, z))]],
                             mats[f'tab{i}'], normal_hint=(0, 0, 1))
        solidify(ob, 0.00035, -1)
        ob.data.transform(Matrix.Translation((u, v0, 0)) @ Matrix.Rotation(tilt, 4, 'Z')
                          @ Matrix.Translation((-u, -v0, 0)))
        ob.matrix_world = m
        ob["bake_size"] = 256
        ob["rough"] = 0.82
        objs.append(ob)
    return objs


# --------------------------------------------------------------------- light, camera

def build_lights_world(scene):
    # La lampe de bureau de la couverture, rallumée ; nuit froide autour
    ld = bpy.data.lights.new("DeskLamp", 'SPOT')
    ld.color = (1.0, 0.76, 0.52)
    ld.energy = 40.0
    ld.spot_size = math.radians(28)
    ld.spot_blend = 0.8
    ld.shadow_soft_size = 0.03
    lo = link(bpy.data.objects.new("DeskLamp", ld))
    lo.location = (-0.42, -0.40, 0.36)
    look_at(lo, (0.0, 0.0, 0.11))

    fd = bpy.data.lights.new("SkyFill", 'AREA')
    fd.shape = 'DISK'
    fd.size = 0.5
    fd.color = (0.36, 0.50, 0.95)
    fd.energy = 0.35
    fo = link(bpy.data.objects.new("SkyFill", fd))
    fo.location = (0.30, -0.22, 0.30)
    look_at(fo, (0.0, -0.05, 0.05))

    world = bpy.data.worlds.new("Night")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get('Background') or nt.nodes.new('ShaderNodeBackground')
    bg.inputs['Color'].default_value = (0.006, 0.010, 0.032, 1)
    bg.inputs['Strength'].default_value = 0.5
    out = nt.nodes.get('World Output') or nt.nodes.new('ShaderNodeOutputWorld')
    nt.links.new(bg.outputs['Background'], out.inputs['Surface'])


def build_camera(scene, focus):
    cd = bpy.data.cameras.new("Macro")
    cd.lens = 48
    cd.sensor_fit = 'VERTICAL'
    cd.sensor_height = 36
    cd.clip_start = 0.005
    cd.dof.use_dof = True
    cd.dof.focus_object = focus
    cd.dof.aperture_fstop = 5.6
    cd.dof.aperture_blades = 7
    co = link(bpy.data.objects.new("Macro", cd))
    co.location = (0.0, -0.42, 0.13)
    look_at(co, (0.0, -0.01, 0.105))
    scene.camera = co


# ----------------------------------------------------------------------- animation

def animate(scene, back_parts, sheet, dash_groups, eye, scissors, tabs):
    _, _, _, center = back_frame()
    back = pivot("BackPagePivot", (0, center.y, center.z), back_parts + [sheet] + tabs)
    key(back, 'rotation_euler', [(1, math.radians(85)), (60, 0.0)], 0)

    # Le tracé se dessine tronçon après tronçon, puis l'œil
    for k, ob in enumerate(dash_groups):
        f0 = 62 + 5 * k
        for f, sc in ((1, 0.02), (f0, 0.02), (f0 + 6, 1.0)):
            ob.scale = (sc,) * 3
            ob.keyframe_insert('scale', frame=f)
    f_eye = 62 + 5 * len(dash_groups)
    for f, sc in ((1, 0.02), (f_eye, 0.02), (f_eye + 4, 1.0)):
        eye.scale = (sc,) * 3
        eye.keyframe_insert('scale', frame=f)

    # Les ciseaux glissent jusqu'à l'amorce et s'ouvrent un peu
    end = scissors.location.copy()
    for f, off, sc in ((1, -0.05, 0.02), (100, -0.05, 0.02), (106, -0.02, 1.0), (116, 0.0, 1.0)):
        scissors.location = end + Vector((off, off * 0.4, 0.0))
        scissors.scale = (sc,) * 3
        scissors.keyframe_insert('location', frame=f)
        scissors.keyframe_insert('scale', frame=f)

    scene.render.fps = FPS
    scene.frame_start = 1
    scene.frame_end = FRAME_END


# --------------------------------------------------------------------------- main

def main():
    args = parse_args("renders/don_v1.png", "blender/don.blend")
    scene = reset()

    mats = book_materials()
    mats.update(step_materials())

    back_parts = build_book(mats)
    sheet, dash_groups, eye = build_sheet(mats)
    scissors = build_scissors(mats, sheet)
    tabs = build_tabs(mats)

    focus = link(bpy.data.objects.new("FocusPage", None))
    focus.location = (0.0, 0.0, 0.10)
    build_lights_world(scene)
    build_camera(scene, focus)
    animate(scene, back_parts, sheet, dash_groups, eye, scissors, tabs)
    finish(scene, args)


if __name__ == "__main__":
    main()
