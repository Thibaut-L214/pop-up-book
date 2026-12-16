"""Page don « La prochaine page s'écrit avec vous » : la page blanche, puis la découpe.

Usage (depuis la racine du dépôt) :
    /Applications/Blender.app/Contents/MacOS/Blender -b -P blender/scripts/build_don.py -- \
        --out renders/don_v1.png [--samples 384] [--res-scale 1.0] [--frame N] [--no-render]

D'après la maquette (artboard Don) : le livre ouvert sur une feuille blanche, la prochaine
pièce à découper tracée en pointillés (un cochon debout, libre), des ciseaux de papier, les
cinq marque-pages des étapes qui dépassent du livre. Même lampe de bureau que la
couverture : l'expérience se referme là où elle a commencé.

Puis les ciseaux suivent le tracé, la pièce se détache de la feuille et se pose dans une
prairie de papier qui se lève sur la page du bas. Une fois posé, le cochon gambade seul :
c'est three.js qui l'anime (web/src/steps.js, objet PigHop), pas ce script.

Timeline (24 fps) :
      1-60   la page du fond se relève (feuille entière, ciseaux cachés)
     62-89   le tracé se dessine en 8 tronçons, puis l'œil
     80-88   les ciseaux arrivent à l'amorce
     88-106  découpe : les ciseaux suivent le contour, la fente apparaît derrière eux
    100-114  les rangs d'herbe se lèvent sur la page du bas
    96-118   la caméra descend vers la prairie
    106      la feuille entière passe derrière la page : restent la feuille évidée et la pièce
   107-120   la pièce sort du trou, retombe debout dans l'herbe, petit rebond

Découpe sans booléen animé (impossible en glTF) : la feuille entière masque, jusqu'à
l'image 106, une feuille évidée et la pièce posée dans son trou. Chaque pointillé est
coupé en deux sur le contour : une moitié reste sur la feuille, l'autre part avec la pièce.

Charte : seule page où l'orange #ff6028 est employé (ciseaux), comme le veut la maquette.
Éthique : l'animal n'est qu'une silhouette de papier découpé, jamais une image réaliste.
"""

import math
import os
import random
import re
import sys

from mathutils import Matrix, Quaternion, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from popup_common import *  # noqa: E402,F401,F403  (briques du livre, voir popup_common.py)


# Contour de la maquette (repère SVG, y vers le bas), queue en boucle reprise dans le
# contour pour être découpée d'un seul trait ; départ à l'arrière de la patte arrière
OUTLINE = ("M96 248 L96 214 Q95 205 95 201 Q83 201 80 190 Q78 176 89 174 Q97 174 97 181 "
           "L93 182 Q92 178 89 178 Q84 179 85 188 Q87 195 96 195 Q100 160 150 150 "
           "L232 146 Q262 120 276 136 Q300 144 300 176 Q314 188 306 204 Q296 214 282 210 "
           "L280 248 L256 248 L254 214 L138 214 L132 248 Z")
EYE = (284.0, 168.0, 3.5)
PIG_FOOT = (197.0, 248.0)      # repère de la pièce : sous les pattes, au milieu
SVG_CENTER = (197.0, 186.0)
SVG_SCALE = 0.00046            # m par unité SVG : silhouette d'environ 11 cm de long
DASH, GAP, STROKE = 7.0, 5.5, 3.4
SHEET = dict(v=0.092, w=0.150, h=0.110)
GROUPS = 8                     # le tracé apparaît en 8 tronçons
CUTS = 24                      # la fente apparaît en 24 tronçons
SLIT_W = 0.0004                # largeur de la fente (m)

# Marque-pages (couleurs : STEP_COLORS, comme sur la couverture) : position u sur la page
TABS = (0.035, 0.052, 0.069, 0.086, 0.103)

# Timeline
F_SCISSORS_IN, F_CUT0, F_CUT1 = 80, 88, 106
F_FLY0, F_LAND = 107, 117
F_CAM0, F_CAM1 = 96, 118

# Prairie et atterrissage (repère monde : y vers la pliure, z vers le haut)
LAND = Vector((0.0, -0.070, 0.0003))
# (y, hauteur min, hauteur max, matière, graine, image de départ du dépliage)
GRASS_ROWS = (
    (-0.026, 0.024, 0.032, 'grass_dark', 3, 100),
    (-0.040, 0.018, 0.026, 'grass_mid', 5, 101),
    (-0.054, 0.013, 0.020, 'grass_dark', 13, 102),
    (-0.084, 0.016, 0.024, 'grass_light', 7, 103),
    (-0.100, 0.012, 0.018, 'grass_mid', 11, 104),
    (-0.117, 0.009, 0.014, 'grass_light', 17, 105),
    (-0.134, 0.006, 0.010, 'grass_mid', 19, 106),
)

# Cadrages : feuille (comme avant), puis prairie
CAM_SHEET = dict(location=(0.0, -0.42, 0.12), target=(0.0, -0.01, 0.094))
CAM_MEADOW = dict(location=(0.0, -0.46, 0.20), target=(0.0, -0.080, 0.014))


# ----------------------------------------------------------------------- materials

def step_materials():
    P = paper_material
    return {
        'sheet': P("BlankSheet", (0.86, 0.85, 0.82), rough=0.88, tone_var=0.05, bump=0.4,
                   fiber_scale=1100, flecks=0.05, translucency=0.08, sss=0.03),
        'ink': P("DashInk", (0.06, 0.058, 0.064), rough=0.7, tone_var=0.06, bump=0.1,
                 translucency=0.0, sss=0.0),                         # #454447
        'slit': P("Slit", (0.012, 0.010, 0.010), rough=0.9, tone_var=0.0, bump=0.0,
                  translucency=0.0, sss=0.0),
        'orange': P("ScissorsOrange", (1.0, 0.117, 0.021), rough=0.82, tone_var=0.06, bump=0.4,
                    translucency=0.04, sss=0.0),                     # #ff6028 (don)
        'rivet': P("Rivet", (0.02, 0.02, 0.022), rough=0.5, tone_var=0.05, bump=0.1,
                   translucency=0.0, sss=0.0),
        # pas plus sombre : dans l'ombre du cochon, three.js (sans lumière rebondie) le noircit
        'grass_dark': P("GrassDark", (0.060, 0.170, 0.060), rough=0.9, tone_var=0.12, bump=0.5),
        'grass_mid': P("GrassMid", (0.085, 0.230, 0.070), rough=0.9, tone_var=0.12, bump=0.5),
        'grass_light': P("GrassLight", (0.190, 0.380, 0.100), rough=0.9, tone_var=0.12, bump=0.5),
        **tab_materials(),
    }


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
                pts.append(quad_bezier(p0, c1, p2, k / steps))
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


def outline_svg():
    """Contour fermé, sans point répété (repère SVG)."""
    pts = []
    for p in svg_polyline(OUTLINE):
        if not pts or (Vector(p) - Vector(pts[-1])).length > 1e-6:
            pts.append(p)
    if (Vector(pts[0]) - Vector(pts[-1])).length < 1e-6:
        pts.pop()
    return pts


def inside(pt, poly):
    """Point dans le polygone (pair-impair)."""
    x, y = pt
    res = False
    for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            res = not res
    return res


def flat_fill(name, loops, mat):
    """Face plane (z = 0) bordée par des boucles fermées ; une boucle dans une autre est un
    trou (remplissage de courbe 2D de Blender)."""
    cu = bpy.data.curves.new(name, 'CURVE')
    cu.dimensions = '2D'
    cu.fill_mode = 'BOTH'
    for loop in loops:
        sp = cu.splines.new('POLY')
        sp.points.add(len(loop) - 1)
        for p, v in zip(sp.points, loop):
            p.co = (v.x, v.y, 0.0, 1.0)
        sp.use_cyclic_u = True
    tmp = link(bpy.data.objects.new(name + "Curve", cu))
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(tmp, do_unlink=True)
    bpy.data.curves.remove(cu)
    me.name = name
    ob = link(bpy.data.objects.new(name, me))
    me.materials.append(mat)
    return ob


def strip_polys(pts, width, z):
    """Bande de largeur width le long d'une polyligne (repère de la feuille)."""
    polys = []
    for a, b in zip(pts[:-1], pts[1:]):
        d = (b - a)
        if d.length < 1e-9:
            continue
        n = Vector((-d.y, d.x, 0.0)).normalized() * width / 2
        polys.append([a - n + Vector((0, 0, z)), b - n + Vector((0, 0, z)),
                      b + n + Vector((0, 0, z)), a + n + Vector((0, 0, z))])
    return polys


def sheet_matrix():
    """Repère de la feuille quand la page du fond est relevée (images 60 à 120)."""
    return page_matrix() @ Matrix.Translation((0.0, SHEET['v'], 0.0008))


def build_sheet(mats):
    """Feuille collée sur la page du fond : entière (devant), évidée et pièce (dessous),
    tracé imprimé dessus, fente qui se dessine derrière les ciseaux."""
    g = group("BlankPage", matrix=sheet_matrix())
    W, H = SHEET['w'], SHEET['h']
    whole = box("BlankSheet", -W / 2, W / 2, -H / 2, H / 2, -0.0003, 0.0, mats['sheet'])
    child(whole, g, bake_size=1024, rough=0.88)

    out_svg = outline_svg()
    outline = [to_page(*p) for p in out_svg]
    rect = [Vector((-W / 2, -H / 2, 0)), Vector((W / 2, -H / 2, 0)),
            Vector((W / 2, H / 2, 0)), Vector((-W / 2, H / 2, 0))]
    # Dessous, 0,1 mm en retrait : la feuille entière les cache jusqu'à la découpe
    holed = flat_fill("SheetHoled", [rect, outline], mats['sheet'])
    holed.location.z = -0.0001
    solidify(holed, 0.0003, -1)
    child(holed, g, bake_size=1024, rough=0.88)

    foot = to_page(*PIG_FOOT)
    piece = group("PigPiece", parent=g, location=foot)
    hop = group("PigHop", parent=piece)               # animé par three.js : la gambade
    paper = flat_fill("PigPaper", [[p - foot for p in outline]], mats['sheet'])
    paper.location.z = -0.0001
    solidify(paper, 0.0003, -1)
    child(paper, hop, bake_size=512, rough=0.88)

    # Tracé : chaque pointillé coupé en deux sur le contour, une moitié par côté
    dashes = dashes_along(svg_polyline(OUTLINE))
    per = math.ceil(len(dashes) / GROUPS)
    dash_groups = []
    for gi in range(GROUPS):
        chunk = dashes[gi * per:(gi + 1) * per]
        if not chunk:
            continue
        halves = {True: [], False: []}
        for mid, d, length in chunk:
            n = Vector((-d.y, d.x)) * STROKE / 2
            is_in = inside(tuple(mid + n * 0.5), out_svg)
            for side, flag in ((n, is_in), (-n, not is_in)):
                a, b = mid - d * length / 2, mid + d * length / 2
                halves[flag].append([to_page(*q) for q in (a, b, b + side, a + side)])
        pair = []
        for flag, quads in halves.items():
            if not quads:
                continue
            origin = foot if flag else Vector()
            name = f"Dashes{gi}{'In' if flag else 'Out'}"
            centroid = sum((p for q in quads for p in q), Vector()) / (4 * len(quads))
            quads = [[p - centroid + Vector((0, 0, 0.00015)) for p in q] for q in quads]
            ob = mesh_from_polys(name, quads, mats['ink'], normal_hint=(0, 0, 1))
            solidify(ob, PAPER_T * 0.4, -1)
            child(ob, hop if flag else g, bake_size=256)
            ob.location = centroid - origin
            pair.append(ob)
        dash_groups.append(pair)

    # Œil, imprimé des deux côtés de la pièce (il se retourne en gambadant)
    ex, ey, er = EYE
    c = to_page(ex, ey) - foot
    eyes = []
    for name, z, hint in (("PigEye", 0.00015, 1), ("PigEyeBack", -0.00055, -1)):
        eye = mesh_from_polys(name, [circle(er * SVG_SCALE, 16, c.x, c.y, 0.0)], mats['ink'],
                              normal_hint=(0, 0, hint))
        solidify(eye, PAPER_T * 0.4, -1)
        child(eye, hop, bake_size=256)
        eye.location = (0.0, 0.0, z)
        eyes.append(eye)

    # Fente, par tronçons le long du contour (sur la feuille entière, partie avec elle)
    closed = outline + outline[:1]
    lens = [0.0]
    for a, b in zip(closed[:-1], closed[1:]):
        lens.append(lens[-1] + (b - a).length)
    total = lens[-1]
    cuts = []
    for k in range(CUTS):
        s0, s1 = total * k / CUTS, total * (k + 1) / CUTS
        pts = [point_at(closed, lens, s0)]
        pts += [p for p, L in zip(closed, lens) if s0 < L < s1]
        pts.append(point_at(closed, lens, s1))
        centroid = sum(pts, Vector()) / len(pts)
        polys = strip_polys([p - centroid for p in pts], SLIT_W, 0.00005)
        ob = mesh_from_polys(f"Slit{k}", polys, mats['slit'], normal_hint=(0, 0, 1))
        child(ob, whole, bake_size=128)
        ob.location = centroid
        cuts.append(ob)

    return g, whole, piece, dash_groups, eyes[0], cuts, (closed, lens)


def point_at(closed, lens, s):
    """Point du contour à l'abscisse curviligne s."""
    for (a, b), L0, L1 in zip(zip(closed[:-1], closed[1:]), lens[:-1], lens[1:]):
        if L0 <= s <= L1:
            return a.lerp(b, (s - L0) / (L1 - L0) if L1 > L0 else 0.0)
    return closed[-1].copy()


def tangent_at(closed, lens, s, ds=0.004):
    a = point_at(closed, lens, max(0.0, s - ds))
    b = point_at(closed, lens, min(lens[-1], s + ds))
    return (b - a).normalized()


def build_scissors(mats, parent):
    """Ciseaux de papier découpé (orange) : deux moitiés sur une charnière (le rivet), pour
    couper. Repère : celui de la feuille (x, y dans le plan, z vers la caméra) ; leur
    pointe va vers +y."""
    sg = group("Scissors", parent=parent)
    s = 0.0008
    halves = []
    for side in (-1, 1):
        parts = []
        # lame : longue pointe ; anneau : cercle évidé
        parts.append([Vector((side * 2.2 * s, 0.0, 0.0)), Vector((-side * 9.5 * s, 28.0 * s, 0.0)),
                      Vector((-side * 7.0 * s, 29.0 * s, 0.0)), Vector((side * 5.0 * s, 0.0, 0.0))])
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
        hv = group(f"ScissorsHalf{'L' if side < 0 else 'R'}", parent=sg)
        # une moitié sur l'autre : 0,9 mm d'écart, comme deux pièces de papier superposées
        z = 0.0 if side < 0 else 0.0009
        sc = mesh_from_polys(f"ScissorsPaper{'L' if side < 0 else 'R'}",
                             [[v + Vector((0, 0, z)) for v in poly] for poly in parts],
                             mats['orange'], normal_hint=(0, 0, 1))
        solidify(sc, 0.0009, -1)
        child(sc, hv, bake_size=512, rough=0.82)
        halves.append((side, hv))
    rv = mesh_from_polys("ScissorsRivet", [circle(1.3 * s, 12, cy=2.0 * s, z=0.0013)], mats['rivet'],
                         normal_hint=(0, 0, 1))
    solidify(rv, 0.0004, -1)
    child(rv, sg, bake_size=256)
    return sg, halves


def build_tabs(mats):
    """Les cinq marque-pages sortent du haut de la page du fond, côté droit."""
    m = page_matrix()
    objs = []
    for i, u in enumerate(TABS):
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
        objs.append(tag(ob, bake_size=256, rough=0.82))
    return objs


def build_grass(mats):
    """Rangs d'herbe en papier découpé (bandes dentelées), couchés sur la page du bas,
    chacun sur sa charnière ; ils se relèvent autour du cochon."""
    rows = []
    for y, h0, h1, mat, seed, f0 in GRASS_ROWS:
        rng = random.Random(seed)
        x, x_end = -PAGE_W / 2 + 0.012, PAGE_W / 2 - 0.012
        polys, valley = [], rng.uniform(0.25, 0.4) * h0
        while x < x_end:
            w = rng.uniform(0.006, 0.011)
            xb = min(x + w, x_end)
            h = rng.uniform(h0, h1)
            lean = rng.uniform(-0.35, 0.35) * w
            vb = rng.uniform(0.25, 0.45) * h0
            polys.append([Vector((x, y, 0.0)), Vector((xb, y, 0.0)), Vector((xb, y, vb)),
                          Vector(((x + xb) / 2 + lean, y, h)), Vector((x, y, valley))])
            x, valley = xb, vb
        ob = mesh_from_polys(f"Grass{len(rows)}", polys, mats[mat], normal_hint=(0, -1, 0))
        solidify(ob, 0.0004, -1)
        tag(ob, bake_size=512, rough=0.88)
        pv = pivot(f"GrassHinge{len(rows)}", (0.0, y, 0.0), [ob])
        # couché vers le lecteur (vers l'arrière, il passerait sous la pliure)
        key(pv, 'rotation_euler', [(1, -FOLDED_ANGLE), (f0, -FOLDED_ANGLE), (f0 + 9, 0.0)], 0)
        rows.append(pv)
    return rows


# --------------------------------------------------------------------- light, camera

def build_lights_world(scene):
    # La lampe de bureau de la couverture, rallumée ; nuit froide autour. Elle vise entre
    # la feuille et la prairie, qui doivent toutes deux rester dans le cône.
    spot_light("DeskLamp", (1.0, 0.76, 0.52), 40.0, 32, 0.8, 0.03, (-0.42, -0.40, 0.36), (0.0, -0.03, 0.08))
    area_light("SkyFill", (0.36, 0.50, 0.95), 0.35, 0.5, (0.30, -0.22, 0.30), (0.0, -0.05, 0.05))
    world(scene, "Night", (0.006, 0.010, 0.032), strength=0.5)


# ----------------------------------------------------------------------- animation

def smooth(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def animate_cut(sheet, whole, dash_groups, eye, cuts, path, scissors, halves):
    closed, lens = path
    total = lens[-1]

    # Le tracé se dessine tronçon après tronçon (les deux moitiés ensemble), puis l'œil
    for k, pair in enumerate(dash_groups):
        f0 = 62 + 3 * k
        for ob in pair:
            key(ob, 'scale', [(1, 0.02), (f0, 0.02), (f0 + 5, 1.0)])
    f_eye = 62 + 3 * len(dash_groups)
    key(eye, 'scale', [(1, 0.02), (f_eye, 0.02), (f_eye + 4, 1.0)])

    # Ciseaux : pointe dans le sens de la coupe, rivet 6 mm derrière le point coupé
    lead, lift = 0.0064, Vector((0, 0, 0.0021))

    def pose_on(s):
        p, t = point_at(closed, lens, s), tangent_at(closed, lens, s)
        return p - t * lead + lift, math.atan2(t.y, t.x) - math.pi / 2

    start_loc, start_rot = pose_on(0.0)
    rest_loc, rest_rot = to_page(64.0, 266.0) + lift, math.radians(60)
    rot_prev = start_rot
    frames = [(1, start_loc + Vector((-0.05, -0.02, 0)), start_rot, 0.02),
              (F_SCISSORS_IN, start_loc + Vector((-0.05, -0.02, 0)), start_rot, 0.02),
              (F_SCISSORS_IN + 2, start_loc + Vector((-0.035, -0.014, 0)), start_rot, 1.0),
              (F_CUT0, start_loc, start_rot, 1.0)]
    for f in range(F_CUT0 + 1, F_CUT1 + 1):
        loc, rot = pose_on(total * (f - F_CUT0) / (F_CUT1 - F_CUT0))
        rot = rot_prev + (rot - rot_prev + math.pi) % math.tau - math.pi   # angle continu
        frames.append((f, loc, rot, 1.0))
        rot_prev = rot
    end_rot = rot_prev + (rest_rot - rot_prev + math.pi) % math.tau - math.pi
    frames += [(F_CUT1 + 6, rest_loc, end_rot, 1.0)]
    for f, loc, rot, sc in frames:
        scissors.location = loc
        scissors.rotation_euler = (0.0, 0.0, rot)
        scissors.scale = (sc,) * 3
        for path_ in ('location', 'rotation_euler', 'scale'):
            scissors.keyframe_insert(path_, frame=f)

    # Coups de ciseaux : les lames s'ouvrent et se ferment toutes les deux images
    for side, hv in halves:
        keys = [(1, side * math.radians(-8)), (F_CUT0, side * math.radians(-8))]
        for f in range(F_CUT0 + 1, F_CUT1 + 1):
            keys.append((f, side * math.radians(4 if (f - F_CUT0) % 2 else -14)))
        keys.append((F_CUT1 + 6, side * math.radians(-10)))
        key(hv, 'rotation_euler', keys, 2)

    # La fente suit les ciseaux ; puis la feuille entière passe derrière la page
    for k, ob in enumerate(cuts):
        f = F_CUT0 + (F_CUT1 - F_CUT0) * (k + 1) / CUTS
        key(ob, 'scale', [(1, 0.02), (math.floor(f), 0.02), (math.floor(f) + 1, 1.0)])
    key(whole, 'location', [(1, 0.0), (F_CUT1, 0.0), (F_CUT1 + 1, -0.006)], 2)


def animate_piece(piece):
    """La pièce sort du trou vers le lecteur, retombe debout sur la page du bas, rebondit.
    Clés image par image dans le repère de la feuille (fixe après l'image 60)."""
    sheet_inv = sheet_matrix().inverted()
    hole = sheet_matrix() @ Matrix.Translation(piece.location)
    land_rot = Matrix(((1, 0, 0), (0, 0, -1), (0, 1, 0))).to_4x4()      # debout, face au lecteur
    q0, q1 = hole.to_quaternion(), land_rot.to_quaternion()
    p0, p2 = hole.to_translation(), LAND
    normal = hole.to_3x3() @ Vector((0, 0, 1))
    c = p0 + normal * 0.07 + Vector((0, 0, 0.035))

    piece.keyframe_insert('location', frame=1)
    piece.keyframe_insert('rotation_euler', frame=1)
    piece.keyframe_insert('location', frame=F_FLY0 - 1)
    piece.keyframe_insert('rotation_euler', frame=F_FLY0 - 1)
    prev = piece.rotation_euler.copy()
    for f in range(F_FLY0, FRAME_END + 1):
        if f <= F_LAND:
            u = smooth((f - F_FLY0 + 1) / (F_LAND - F_FLY0 + 1))
            pos = (1 - u) ** 2 * p0 + 2 * (1 - u) * u * c + u * u * p2
            wobble = Quaternion((0, 0, 1), math.radians(28) * math.sin(math.pi * u))
            rot = wobble @ q0.slerp(q1, u)
        else:
            pos = p2 + Vector((0, 0, 0.006 * math.sin(math.pi * (f - F_LAND) / (FRAME_END - F_LAND))))
            rot = q1
        local = sheet_inv @ (Matrix.Translation(pos) @ rot.to_matrix().to_4x4())
        piece.location = local.to_translation()
        piece.rotation_euler = local.to_euler('XYZ', prev)
        prev = piece.rotation_euler.copy()
        piece.keyframe_insert('location', frame=f)
        piece.keyframe_insert('rotation_euler', frame=f)


def animate_camera(cam, focus):
    """La caméra quitte la feuille pour la prairie ; la mise au point suit le cochon."""
    a, b = CAM_SHEET, CAM_MEADOW
    for f in [1, F_CAM0] + list(range(F_CAM0 + 2, F_CAM1, 2)) + [F_CAM1]:
        u = smooth((f - F_CAM0) / (F_CAM1 - F_CAM0))
        cam.location = Vector(a['location']).lerp(Vector(b['location']), u)
        look_at(cam, Vector(a['target']).lerp(Vector(b['target']), u))
        cam.keyframe_insert('location', frame=f)
        cam.keyframe_insert('rotation_euler', frame=f)
    for f, loc in ((1, (0.0, 0.0, 0.09)), (F_CAM0, (0.0, 0.0, 0.09)), (F_CAM1, LAND + Vector((0, 0, 0.03)))):
        focus.location = loc
        focus.keyframe_insert('location', frame=f)


# --------------------------------------------------------------------------- main

def main():
    args = parse_args("don")
    scene = reset()

    mats = book_materials()
    mats.update(step_materials())

    back_parts = build_book(mats)
    sheet, whole, piece, dash_groups, eye, cuts, path = build_sheet(mats)
    scissors, halves = build_scissors(mats, sheet)
    tabs = build_tabs(mats)
    build_grass(mats)

    focus = group("FocusPage", location=(0.0, 0.0, 0.09))
    build_lights_world(scene)
    cam = macro_camera(scene, focus, 48, 5.6)
    back_page(back_parts + [sheet] + tabs)
    animate_cut(sheet, whole, dash_groups, eye, cuts, path, scissors, halves)
    animate_piece(piece)
    animate_camera(cam, focus)
    finish(scene, args)


if __name__ == "__main__":
    main()
