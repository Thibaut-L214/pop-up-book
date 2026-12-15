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

import argparse
import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# --------------------------------------------------------------------------- args


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", default="renders/enqueter_v1.png")
    p.add_argument("--blend", default="blender/enqueter.blend")
    p.add_argument("--samples", type=int, default=384)
    p.add_argument("--res-scale", type=float, default=1.0)
    p.add_argument("--seed", type=int, default=214)
    p.add_argument("--no-render", action="store_true")
    p.add_argument("--frame", type=int, default=0, help="image à rendre (défaut : la dernière)")
    return p.parse_args(argv)


def abspath(p):
    return p if os.path.isabs(p) else os.path.join(ROOT, p)


# ----------------------------------------------------------------------- scene dims

PAGE_W = 0.30          # longueur le long de la pliure (x)
PAGE_D = 0.24          # profondeur d'une page (de la pliure au bord)
SHEET_T = 0.0004       # feuille kraft de surface
BLOCK_T = 0.011        # épaisseur du bloc de pages (carton contrecollé)
COVER_T = 0.0025       # plat de couverture
BACK_TILT = math.radians(10.0)   # page du fond : 10° au-delà de la verticale
GUTTER_R = 0.007       # rayon de la pliure

CARD_T = 0.0014        # carton gris
DOOR_T = 0.0006        # porte : papier plus fin, translucide
BLACK_T = 0.0005       # papier noir du talus

# Bâtiment (hangar abstrait, pignon face caméra)
BX0, BX1 = -0.046, 0.046
YF, YB = -0.072, -0.016
WALL_H = 0.050
RIDGE_H = 0.080
DOOR_X0, DOOR_X1 = -0.008, 0.016
DOOR_H = 0.034
DOOR_OPEN = math.radians(-38.0)
TAB_D = 0.0065         # profondeur des languettes de collage


# ------------------------------------------------------------------------- helpers

def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return bpy.context.scene


def link(ob):
    bpy.context.scene.collection.objects.link(ob)
    return ob


def mesh_from_polys(name, polys, mat=None, normal_hint=None):
    """polys : liste de listes de Vector. Les sommets identiques sont fusionnés.
    normal_hint : si donné, les faces sont orientées pour que leur normale aille dans ce sens."""
    bm = bmesh.new()
    cache = {}

    def vert(v):
        key = (round(v.x, 7), round(v.y, 7), round(v.z, 7))
        if key not in cache:
            cache[key] = bm.verts.new(v)
        return cache[key]

    for poly in polys:
        bm.faces.new([vert(Vector(v)) for v in poly])
    bm.normal_update()
    if normal_hint is not None:
        hint = Vector(normal_hint)
        flip = [f for f in bm.faces if f.normal.dot(hint) < 0]
        if flip:
            bmesh.ops.reverse_faces(bm, faces=flip)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = link(bpy.data.objects.new(name, me))
    if mat:
        me.materials.append(mat)
    return ob


def box(name, x0, x1, y0, y1, z0, z1, mat=None):
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
         (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(v, [], f)
    me.update()
    ob = link(bpy.data.objects.new(name, me))
    if mat:
        me.materials.append(mat)
    return ob


def solidify(ob, t, offset=-1.0):
    m = ob.modifiers.new("Solidify", 'SOLIDIFY')
    m.thickness = t
    m.offset = offset
    m.use_even_offset = True
    m.use_rim = True
    return m


def bevel(ob, width, segments=2):
    m = ob.modifiers.new("Bevel", 'BEVEL')
    m.width = width
    m.segments = segments
    m.limit_method = 'ANGLE'
    m.angle_limit = math.radians(30)
    return m


def look_at(ob, target):
    d = Vector(target) - ob.location
    ob.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()


def set_in(node, name, value):
    if name in node.inputs:
        node.inputs[name].default_value = value
    else:
        print(f"[warn] {node.bl_idname} has no input {name!r}")


# ----------------------------------------------------------------------- materials

def paper_material(name, base, *, rough=0.9, tone_var=0.10, fiber=1.0, bump=0.35,
                   bump_dist=0.00008, flecks=0.0, translucency=0.06, sss=0.06,
                   sheen=0.0, trans_tint=1.15, fiber_scale=1400.0, tone_scale=60.0):
    """Papier procédural : Principled BSDF + variation de ton + fibres en bump
    + translucency (Translucent BSDF mélangé) pour la lumière qui traverse.
    Coordonnées Object : les échelles de bruit sont en mètres réels."""
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    N, L = nt.nodes, nt.links
    N.clear()

    out = N.new('ShaderNodeOutputMaterial')
    bsdf = N.new('ShaderNodeBsdfPrincipled')
    tc = N.new('ShaderNodeTexCoord')

    # Variation de ton large (nuages du papier, ~1-3 cm)
    n_tone = N.new('ShaderNodeTexNoise')
    set_in(n_tone, 'Scale', tone_scale)
    set_in(n_tone, 'Detail', 6.0)
    set_in(n_tone, 'Roughness', 0.55)
    L.new(tc.outputs['Object'], n_tone.inputs['Vector'])

    ramp = N.new('ShaderNodeValToRGB')
    lo = [c * (1.0 - tone_var) for c in base]
    hi = [min(1.0, c * (1.0 + tone_var)) for c in base]
    ramp.color_ramp.elements[0].position = 0.3
    ramp.color_ramp.elements[0].color = (*lo, 1.0)
    ramp.color_ramp.elements[1].position = 0.7
    ramp.color_ramp.elements[1].color = (*hi, 1.0)
    L.new(n_tone.outputs['Fac'], ramp.inputs['Fac'])
    color_out = ramp.outputs['Color']

    # Fibres : bruit fin étiré dans le sens machine (y) + bruit isotrope très fin
    fmap = N.new('ShaderNodeMapping')
    fmap.inputs['Scale'].default_value = (1.0, 0.18, 1.0)
    L.new(tc.outputs['Object'], fmap.inputs['Vector'])
    n_fib = N.new('ShaderNodeTexNoise')
    set_in(n_fib, 'Scale', fiber_scale)
    set_in(n_fib, 'Detail', 3.0)
    set_in(n_fib, 'Roughness', 0.6)
    L.new(fmap.outputs['Vector'], n_fib.inputs['Vector'])

    n_fine = N.new('ShaderNodeTexNoise')
    set_in(n_fine, 'Scale', 3200.0)
    set_in(n_fine, 'Detail', 2.0)
    L.new(tc.outputs['Object'], n_fine.inputs['Vector'])

    h_mix = N.new('ShaderNodeMath')
    h_mix.operation = 'MULTIPLY_ADD'
    h_mix.inputs[1].default_value = fiber
    L.new(n_fib.outputs['Fac'], h_mix.inputs[0])
    L.new(n_fine.outputs['Fac'], h_mix.inputs[2])

    # Mouchetures (carton recyclé) : voronoi seuillé qui assombrit la couleur
    if flecks > 0:
        vor = N.new('ShaderNodeTexVoronoi')
        set_in(vor, 'Scale', 900.0)
        L.new(tc.outputs['Object'], vor.inputs['Vector'])
        thr = N.new('ShaderNodeMath')
        thr.operation = 'LESS_THAN'
        thr.inputs[1].default_value = 0.08
        L.new(vor.outputs['Distance'], thr.inputs[0])
        k = N.new('ShaderNodeMath')
        k.operation = 'MULTIPLY_ADD'      # 1 - flecks * mask
        k.inputs[1].default_value = -flecks
        k.inputs[2].default_value = 1.0
        L.new(thr.outputs[0], k.inputs[0])
        sc = N.new('ShaderNodeVectorMath')
        sc.operation = 'SCALE'
        L.new(color_out, sc.inputs[0])
        L.new(k.outputs[0], sc.inputs['Scale'])
        color_out = sc.outputs['Vector']

    L.new(color_out, bsdf.inputs['Base Color'])

    # Roughness légèrement variable
    r_map = N.new('ShaderNodeMapRange')
    r_map.inputs['To Min'].default_value = rough - 0.05
    r_map.inputs['To Max'].default_value = min(1.0, rough + 0.05)
    L.new(n_tone.outputs['Fac'], r_map.inputs['Value'])
    L.new(r_map.outputs['Result'], bsdf.inputs['Roughness'])

    bmp = N.new('ShaderNodeBump')
    set_in(bmp, 'Strength', bump)
    set_in(bmp, 'Distance', bump_dist)
    L.new(h_mix.outputs[0], bmp.inputs['Height'])
    L.new(bmp.outputs['Normal'], bsdf.inputs['Normal'])

    set_in(bsdf, 'Specular IOR Level', 0.35)
    if sss > 0:
        set_in(bsdf, 'Subsurface Weight', sss)
        set_in(bsdf, 'Subsurface Scale', 0.0008)
        set_in(bsdf, 'Subsurface Radius', (1.0, 0.6, 0.35))
    if sheen > 0:
        set_in(bsdf, 'Sheen Weight', sheen)
        set_in(bsdf, 'Sheen Roughness', 0.45)

    shader = bsdf.outputs['BSDF']
    if translucency > 0:
        tr = N.new('ShaderNodeBsdfTranslucent')
        tcol = [min(1.0, c * trans_tint) for c in base]
        tr.inputs['Color'].default_value = (*tcol, 1.0)
        L.new(bmp.outputs['Normal'], tr.inputs['Normal'])
        mix = N.new('ShaderNodeMixShader')
        mix.inputs['Fac'].default_value = translucency
        L.new(bsdf.outputs['BSDF'], mix.inputs[1])
        L.new(tr.outputs['BSDF'], mix.inputs[2])
        shader = mix.outputs['Shader']

    L.new(shader, out.inputs['Surface'])
    return mat


def page_edge_material():
    """Tranche du bloc de pages : strates crème."""
    mat = bpy.data.materials.new("PageEdge")
    nt = mat.node_tree
    N, L = nt.nodes, nt.links
    N.clear()
    out = N.new('ShaderNodeOutputMaterial')
    bsdf = N.new('ShaderNodeBsdfPrincipled')
    tc = N.new('ShaderNodeTexCoord')
    wave = N.new('ShaderNodeTexWave')
    wave.wave_type = 'BANDS'
    wave.bands_direction = 'Z'
    set_in(wave, 'Scale', 900.0)
    set_in(wave, 'Distortion', 2.0)
    set_in(wave, 'Detail', 2.0)
    L.new(tc.outputs['Object'], wave.inputs['Vector'])
    ramp = N.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].color = (0.42, 0.34, 0.24, 1)
    ramp.color_ramp.elements[1].color = (0.62, 0.52, 0.38, 1)
    L.new(wave.outputs['Fac'], ramp.inputs['Fac'])
    L.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.92
    set_in(bsdf, 'Specular IOR Level', 0.3)
    L.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat


def cloth_material():
    """Toile de couverture bleu nuit."""
    return paper_material("Cloth", (0.018, 0.024, 0.040), rough=0.95, tone_var=0.15,
                          fiber=0.6, bump=0.5, bump_dist=0.00012, translucency=0.0,
                          sss=0.0, sheen=0.4)


def table_material():
    mat = bpy.data.materials.new("Table")
    nt = mat.node_tree
    N, L = nt.nodes, nt.links
    N.clear()
    out = N.new('ShaderNodeOutputMaterial')
    bsdf = N.new('ShaderNodeBsdfPrincipled')
    tc = N.new('ShaderNodeTexCoord')
    mp = N.new('ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (1.0, 12.0, 1.0)
    L.new(tc.outputs['Object'], mp.inputs['Vector'])
    n = N.new('ShaderNodeTexNoise')
    set_in(n, 'Scale', 40.0)
    set_in(n, 'Detail', 8.0)
    set_in(n, 'Distortion', 1.5)
    L.new(mp.outputs['Vector'], n.inputs['Vector'])
    ramp = N.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].color = (0.020, 0.012, 0.008, 1)
    ramp.color_ramp.elements[1].color = (0.060, 0.036, 0.022, 1)
    L.new(n.outputs['Fac'], ramp.inputs['Fac'])
    L.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.55
    L.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat


def vellum_material():
    """Papier calque derrière les découpes (lune, étoiles)."""
    return paper_material("Vellum", (0.80, 0.86, 0.95), rough=0.6, tone_var=0.30, tone_scale=90,
                          fiber=0.5, bump=0.15, translucency=0.75, sss=0.0,
                          trans_tint=1.0)


# ------------------------------------------------------------------------ geometry

def back_frame():
    """Repère de la page du fond : origine au point de tangence haut de la pliure,
    u = x, v = remonte le long de la page, n = normale vers la caméra."""
    s, c = math.sin(BACK_TILT), math.cos(BACK_TILT)
    d = Vector((0.0, s, c))
    n = Vector((0.0, -c, s))
    # Centre du congé tangent à z=0 et à la page du fond (passant par l'origine)
    cy = -(GUTTER_R - s * GUTTER_R) / c
    center = Vector((0.0, cy, GUTTER_R))
    t2 = center - GUTTER_R * n
    return t2, d, n, center


def spread_profile():
    """Profil (y, z) de la feuille de surface : page du bas → congé → page du fond."""
    t2, d, n, center = back_frame()
    pts = [Vector((0, -PAGE_D, 0.0))]
    pts.append(Vector((0, center.y, 0.0)))
    a0 = -math.pi / 2
    a1 = math.atan2(-n.z, -n.y)   # direction centre → t2 dans le plan (y, z)
    for i in range(1, 10):
        a = a0 + (a1 - a0) * i / 10
        pts.append(Vector((0, center.y + GUTTER_R * math.cos(a), center.z + GUTTER_R * math.sin(a))))
    pts.append(t2)
    pts.append(t2 + d * (PAGE_D - 0.01))
    return pts


def build_book(mats, cutter):
    t2, d, n, _ = back_frame()
    prof = spread_profile()
    x0, x1 = -PAGE_W / 2, PAGE_W / 2

    def strip(name, pts):
        polys = []
        for a, b in zip(pts[:-1], pts[1:]):
            polys.append([Vector((x0, a.y, a.z)), Vector((x1, a.y, a.z)),
                          Vector((x1, b.y, b.z)), Vector((x0, b.y, b.z))])
        # winding : normale vers l'intérieur du livre (haut / vers la caméra)
        ob = mesh_from_polys(name, polys, mats['kraft'])
        solidify(ob, SHEET_T, offset=-1.0)
        return ob

    # Deux pièces pour l'animation : page du bas fixe, pliure + page du fond mobiles
    strip("SheetBottom", prof[:2])
    sheet_back = strip("SheetBack", prof[1:])
    bool_cut(sheet_back, cutter)

    # Bloc de pages du bas
    top = -SHEET_T
    box("BlockBottom", x0 + 0.002, x1 - 0.002, -PAGE_D + 0.001, -0.004,
        top - BLOCK_T, top, mats['edge'])
    box("CoverBottom", x0 - 0.004, x1 + 0.004, -PAGE_D - 0.004, 0.004,
        top - BLOCK_T - COVER_T, top - BLOCK_T, mats['cloth'])

    # Bloc de pages du fond : construit dans le repère (u, v, w) puis placé
    rot = Matrix((
        (1.0, 0.0, 0.0),
        (0.0, d.y, n.y),
        (0.0, d.z, n.z),
    )).to_4x4()
    m = Matrix.Translation(t2) @ rot
    bb = box("BlockBack", x0 + 0.002, x1 - 0.002, 0.004, PAGE_D - 0.011,
             -SHEET_T - BLOCK_T, -SHEET_T, mats['edge'])
    bb.matrix_world = m
    cb = box("CoverBack", x0 - 0.004, x1 + 0.004, -0.004, PAGE_D - 0.006,
             -SHEET_T - BLOCK_T - COVER_T, -SHEET_T - BLOCK_T, mats['cloth'])
    cb.matrix_world = m
    bool_cut(bb, cutter)
    bool_cut(cb, cutter)
    back_parts = [sheet_back, bb, cb]

    # Dos (spine) arrondi sous la pliure
    spine = box("Spine", x0 - 0.004, x1 + 0.004, -0.010, 0.010,
                top - BLOCK_T - COVER_T - 0.002, -0.002, mats['cloth'])
    spine.location.y = 0.004

    # Table
    tbl = box("Table", -1.0, 1.0, -1.0, 1.0, -0.06, top - BLOCK_T - COVER_T - 0.0001,
              mats['table'])
    return back_parts


def bool_cut(ob, cutter):
    m = ob.modifiers.new("Cut", 'BOOLEAN')
    m.operation = 'DIFFERENCE'
    m.object = cutter
    m.solver = 'EXACT'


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


def talus_profile(rng, x0, x1, base_h, amp, n=90, blades=0, valley=0.0):
    xs = [x0 + (x1 - x0) * i / (n - 1) for i in range(n)]
    ph = [rng.uniform(0, math.tau) for _ in range(3)]
    hs = []
    for x in xs:
        h = base_h + amp * (0.55 * math.sin(x * 21 + ph[0]) + 0.3 * math.sin(x * 47 + ph[1])
                            + 0.15 * math.sin(x * 113 + ph[2]))
        h += rng.gauss(0.0, 0.00025)          # tremblé du ciseau
        # creux devant le bâtiment pour laisser voir la porte et les languettes
        t = min(1.0, abs(x - 0.004) / 0.075)
        h *= 1.0 - valley * (1.0 - t * t * (3 - 2 * t))
        hs.append(max(0.003, h))
    pts = list(zip(xs, hs))
    if blades:
        # quelques touffes d'herbe découpées (pointes), insérées dans le profil
        out = []
        for i, (x, h) in enumerate(pts):
            out.append((x, h))
            if i < len(pts) - 1 and rng.random() < blades:
                xm = (x + pts[i + 1][0]) / 2
                out.append((xm, h + rng.uniform(0.003, 0.008)))
        pts = out
    return pts


def build_talus(mats, rng, y, base_h, amp, mat, name, bow=0.004, blades=0.0, valley=0.0):
    x0, x1 = -PAGE_W / 2 + 0.004, PAGE_W / 2 - 0.004
    prof = talus_profile(rng, x0, x1, base_h, amp, blades=blades, valley=valley)
    # bande verticale découpée : une face par segment (pied à z=0)
    polys = []
    for (xa, ha), (xb, hb) in zip(prof[:-1], prof[1:]):
        ya = y + bow * math.cos(xa / (x1 - x0) * math.pi)   # légère courbure du papier
        yb = y + bow * math.cos(xb / (x1 - x0) * math.pi)
        polys.append([Vector((xa, ya, 0.0)), Vector((xb, yb, 0.0)),
                      Vector((xb, yb, hb)), Vector((xa, ya, ha))])
    t = mesh_from_polys(name, polys, mat, normal_hint=(0, -1, 0))
    solidify(t, BLACK_T, +1)
    # pied replié vers l'arrière (pli de maintien)
    foot = []
    for (xa, _), (xb, _) in zip(prof[:-1], prof[1:]):
        ya = y + bow * math.cos(xa / (x1 - x0) * math.pi)
        yb = y + bow * math.cos(xb / (x1 - x0) * math.pi)
        foot.append([Vector((xa, ya, 0.00005)), Vector((xb, yb, 0.00005)),
                     Vector((xb, yb + 0.008, 0.00005)), Vector((xa, ya + 0.008, 0.00005))])
    f = mesh_from_polys(name + "Foot", foot, mat, normal_hint=(0, 0, 1))
    solidify(f, BLACK_T, +1)
    return t


# ----------------------------------------------------------------------- animation
#
# Dépliage piloté plus tard par le scroll (three.js : AnimationMixer.setTime).
# Image 1 = livre presque fermé, FRAME_END = pose du rendu de référence.

FPS = 24
FRAME_END = 120


def pivot(name, location, children):
    """Empty-charnière ; les enfants gardent leur position monde (transforms locaux
    propres, sans matrix_parent_inverse, pour un glTF lisible)."""
    pv = link(bpy.data.objects.new(name, None))
    pv.empty_display_size = 0.01
    pv.location = location
    bpy.context.view_layer.update()
    for ch in children:
        mw = ch.matrix_world.copy()
        ch.parent = pv
        ch.matrix_world = mw
    return pv


def key(ob, path, frames_values, index=-1):
    """frames_values : [(frame, value)] ; value scalaire appliquée à path[index]."""
    for f, v in frames_values:
        if path == 'energy':
            ob.data.energy = v
            ob.data.keyframe_insert('energy', frame=f)
            continue
        getattr(ob, path)[index] = v
        ob.keyframe_insert(path, index=index, frame=f)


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


# ------------------------------------------------------------------------- render

def setup_render(scene, args):
    scene.render.engine = 'CYCLES'
    scene.render.resolution_x = 1080
    scene.render.resolution_y = 1920
    scene.render.resolution_percentage = int(round(100 * args.res_scale))
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.color_depth = '8'
    scene.render.film_transparent = False

    cy = scene.cycles
    try:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        prefs.compute_device_type = 'METAL'
        prefs.get_devices()
        for dev in prefs.devices:
            dev.use = dev.type == 'METAL'
        cy.device = 'GPU'
    except Exception as e:  # pragma: no cover
        print("[warn] GPU unavailable, CPU render:", e)
    cy.samples = args.samples
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.008
    cy.use_denoising = True
    try:
        cy.denoiser = 'OPENIMAGEDENOISE'
    except Exception:
        pass
    cy.seed = args.seed
    cy.max_bounces = 10
    cy.diffuse_bounces = 5
    cy.glossy_bounces = 3
    cy.transmission_bounces = 8
    cy.transparent_max_bounces = 8
    cy.caustics_reflective = False
    cy.caustics_refractive = False
    cy.sample_clamp_indirect = 8.0
    cy.blur_glossy = 1.0

    vs = scene.view_settings
    vs.view_transform = 'AgX'
    for look in ('AgX - Medium High Contrast', 'Medium High Contrast'):
        try:
            vs.look = look
            break
        except TypeError:
            continue
    vs.exposure = 0.3
    vs.gamma = 1.0


def setup_compositor(scene):
    """Étalonnage léger : bloom doux sur la lumière de la porte (halation),
    légère dispersion chromatique. Grain : à faire (pas de nœud natif)."""
    try:
        tree = bpy.data.node_groups.new("Grade", 'CompositorNodeTree')
        tree.interface.new_socket("Image", in_out='OUTPUT', socket_type='NodeSocketColor')
        scene.compositing_node_group = tree
        N, L = tree.nodes, tree.links
        rl = N.new('CompositorNodeRLayers')
        gl = N.new('CompositorNodeGlare')
        for k, vals in (('Type', ('Bloom', 'BLOOM')), ('Quality', ('High', 'HIGH'))):
            for v in vals:
                try:
                    gl.inputs[k].default_value = v
                    break
                except Exception as e:
                    print("[warn] glare", k, v, e)
        set_in(gl, 'Threshold', 0.9)
        set_in(gl, 'Strength', 0.35)
        set_in(gl, 'Size', 0.6)
        ld = N.new('CompositorNodeLensdist')
        set_in(ld, 'Dispersion', 0.006)
        out = N.new('NodeGroupOutput')
        L.new(rl.outputs['Image'], gl.inputs['Image'])
        L.new(gl.outputs['Image'], ld.inputs['Image'])
        L.new(ld.outputs['Image'], out.inputs[0])
    except Exception as e:
        print("[warn] compositor skipped:", e)


def film_finish(path, amount=0.02, seed=0):
    """Finition film appliquée au PNG (espace d'affichage, après AgX) :
    split-tone (ombres froides, hautes lumières chaudes), vignettage doux,
    grain gaussien légèrement flouté, plus fort dans les tons moyens."""
    import numpy as np
    img = bpy.data.images.load(path)
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)
    rng = np.random.default_rng(seed)
    g = rng.normal(0.0, 1.0, (h, w)).astype(np.float32)
    # grain un peu plus gros qu'un pixel
    g = (g + np.roll(g, 1, 0) + np.roll(g, 1, 1) + np.roll(np.roll(g, 1, 0), 1, 1)) * 0.5
    luma = px[..., :3] @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    # split-tone
    sh = ((1.0 - luma) ** 2)[..., None]
    hi = (luma ** 2)[..., None]
    px[..., :3] += sh * np.array([-0.006, 0.002, 0.026], dtype=np.float32)
    px[..., :3] += hi * np.array([0.020, 0.006, -0.018], dtype=np.float32)
    # vignettage (image portrait : ellipse normalisée)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2) / math.sqrt(2)
    px[..., :3] *= (1.0 - 0.32 * r ** 2.2)[..., None]
    weight = 0.35 + 2.6 * luma * (1.0 - luma)
    px[..., :3] = np.clip(px[..., :3] + (amount * g * weight)[..., None], 0.0, 1.0)
    img.pixels.foreach_set(px.ravel())
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    bpy.data.images.remove(img)


# --------------------------------------------------------------------------- main

def main():
    args = parse_args()
    scene = reset()
    rng = random.Random(args.seed)

    mats = {
        'kraft': paper_material("Kraft", (0.36, 0.22, 0.11), rough=0.9, tone_var=0.18,
                                bump=0.8, bump_dist=0.00012, fiber_scale=900, tone_scale=110,
                                flecks=0.3, translucency=0.06, sss=0.05),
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
        'edge': page_edge_material(),
        'cloth': cloth_material(),
        'table': table_material(),
        'vellum': vellum_material(),
    }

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
    scene.frame_set(args.frame if args.frame else scene.frame_end)
    setup_render(scene, args)
    setup_compositor(scene)

    blend = abspath(args.blend)
    os.makedirs(os.path.dirname(blend), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=blend, compress=True)
    print("[ok] saved", blend)

    if not args.no_render:
        out = abspath(args.out)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        scene.render.filepath = out
        bpy.ops.render.render(write_still=True)
        film_finish(out, amount=0.022, seed=args.seed)
        print("[ok] rendered", out)


if __name__ == "__main__":
    main()
