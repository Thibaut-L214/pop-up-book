"""Briques communes du livre pop-up : géométrie du livre, papiers procéduraux,
charnières animées, réglages Cycles et finition film.

Importé par les scripts d'étape (build_<etape>.py), exécutés par Blender sans fenêtre :
    Blender -b -P blender/scripts/build_<etape>.py -- [options]

Unités : mètres, échelle réelle. Repère : page du bas = plan z = 0, pliure le long de X
en y = 0, page du fond inclinée de BACK_TILT au-delà de la verticale, caméra vers +y.
"""

import argparse
import math
import os
import random
import re
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# --------------------------------------------------------------------------- args


def parse_args(step):
    """Options d'un script d'étape. Sans --out, le rendu va dans le prochain
    renders/<etape>_vN.png libre : un meilleur rendu n'est jamais écrasé par défaut."""
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--out", help="PNG de sortie (défaut : renders/<etape>_vN.png, N suivant)")
    p.add_argument("--force", action="store_true", help="écraser --out s'il existe")
    p.add_argument("--blend", default=f"blender/{step}.blend")
    p.add_argument("--samples", type=int, default=384)
    p.add_argument("--res-scale", type=float, default=1.0)
    p.add_argument("--seed", type=int, default=214)
    p.add_argument("--no-render", action="store_true")
    p.add_argument("--frame", type=int, default=0, help="image à rendre (défaut : la dernière)")
    args = p.parse_args(argv)
    if args.out is None:
        args.out = next_render(step)
    elif not args.no_render and not args.force and os.path.exists(abspath(args.out)):
        p.error(f"{args.out} existe déjà : choisir un autre --out, ou --force pour l'écraser")
    return args


def next_render(step):
    renders = abspath("renders")
    versions = [int(m[1]) for f in (os.listdir(renders) if os.path.isdir(renders) else [])
                if (m := re.fullmatch(rf"{step}_v(\d+)\.png", f))]
    return f"renders/{step}_v{max(versions, default=0) + 1}.png"


def abspath(p):
    return p if os.path.isabs(p) else os.path.join(ROOT, p)

# ------------------------------------------------------------------------ livre

PAGE_W = 0.30          # longueur le long de la pliure (x)
PAGE_D = 0.24          # profondeur d'une page (de la pliure au bord)
SHEET_T = 0.0004       # feuille kraft de surface
BLOCK_T = 0.011        # épaisseur du bloc de pages (carton contrecollé)
COVER_T = 0.0025       # plat de couverture
BACK_TILT = math.radians(10.0)   # page du fond : 10° au-delà de la verticale
GUTTER_R = 0.007       # rayon de la pliure

CARD_T = 0.0014        # carton gris
BLACK_T = 0.0005       # papier noir ou gris fin (talus)
PAPER_T = 0.0003       # papier fin (feuilles, pancartes, traits collés)

# Timeline commune : image 1 = livre presque fermé, FRAME_END = pose de référence
FPS = 24
FRAME_END = 120
BACK_START = math.radians(85)    # page du fond à l'image 1 : presque refermée

# Charte : couleurs linéaires (hex sRGB en commentaire). Aucun #ff6028, réservé au
# don : l'orange de la maquette devient RED partout ailleurs.
RED = (0.58, 0.058, 0.008)          # #c94417
BLUE = (0.115, 0.138, 0.693)        # #5f68d9
VIOLET = (0.223, 0.254, 0.823)      # #828aea
YELLOW = (0.97, 0.76, 0.23)         # #fce283
PAPER_WHITE = (0.86, 0.86, 0.84)

# Marque-pages des cinq étapes (couverture et page don)
STEP_COLORS = (
    RED,             # 1 Enquêter
    BLUE,            # 2 Révéler
    PAPER_WHITE,     # 3 Mobiliser
    YELLOW,          # 4 Négocier
    VIOLET,          # 5 Légiférer
)


# ------------------------------------------------------------------------- helpers

def reset():
    """Scène vide sur la timeline commune."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.frame_start = 1
    scene.frame_end = FRAME_END
    return scene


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


# ---------------------------------------------------------- pièces en repère local

def group(name, parent=None, matrix=None, location=None, rotation=None):
    """Empty : groupe, pivot animé ou repère (mise au point, ancre HTML).
    rotation : euler (radians)."""
    g = link(bpy.data.objects.new(name, None))
    g.empty_display_size = 0.01
    if parent:
        g.parent = parent
    if matrix is not None:
        g.matrix_basis = matrix
    if location is not None:
        g.location = location
    if rotation is not None:
        g.rotation_euler = rotation
    return g


def tag(ob, bake_size=None, rough=None, role=None):
    """Propriétés lues par bake_export.py : taille du bake, roughness, rôle."""
    if bake_size:
        ob["bake_size"] = bake_size
    if rough is not None:
        ob["rough"] = rough
    if role:
        ob["role"] = role
    return ob


def child(ob, parent, bake_size=None, rough=None, role=None):
    """Pièce construite en coordonnées locales du groupe (pas de parent inverse)."""
    ob.parent = parent
    return tag(ob, bake_size, rough, role)


def circle(r, n, cx=0.0, cy=0.0, z=0.0, jitter=0.0, rng=None):
    """Cercle de n points dans le plan (x, y) ; jitter : rayon tremblé (découpe à la main),
    tiré deux fois par point (x puis y)."""
    rad = (lambda: r + rng.uniform(-jitter, jitter)) if jitter else (lambda: r)
    return [Vector((cx + rad() * math.cos(math.tau * k / n), cy + rad() * math.sin(math.tau * k / n), z))
            for k in range(n)]


def quad_bezier(p0, p1, p2, t):
    """Point d'une courbe de Bézier quadratique en 2D (p1 : point de contrôle)."""
    return ((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
            (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1])


def stroke(p, q, width, normal):
    """Trait droit de p à q, de largeur width, dans le plan de normale normal."""
    n = Vector(normal).cross((q - p).normalized()) * width / 2
    return [p - n, q - n, q + n, p + n]


def check_mark(name, a, b, c, width, mat, normal):
    """Coche découpée (deux traits a→b→c) en papier fin, face vers normal."""
    ob = mesh_from_polys(name, [stroke(a, b, width, normal), stroke(b, c, width, normal)],
                         mat, normal_hint=normal)
    solidify(ob, PAPER_T * 0.5, -1)
    return ob


def wax_seal(name, parent, mat, radius, n, thickness, jitter, seed, z=0.0):
    """Sceau de cire : disque irrégulier, épais et arrondi, brillant."""
    pts = circle(radius, n, z=z, jitter=jitter, rng=random.Random(seed))
    seal = mesh_from_polys(name, [pts], mat, normal_hint=(0, 0, 1))
    solidify(seal, thickness, -1)
    bevel(seal, 0.0004, 3)
    child(seal, parent, bake_size=256, rough=0.45)
    return seal


def cutter_object(name, bm, parent=None):
    """Objet coupant (Boolean) tiré d'un bmesh : invisible au rendu, filaire dans la vue."""
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = link(bpy.data.objects.new(name, me))
    ob.parent = parent
    ob.hide_render = True
    ob.display_type = 'WIRE'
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


def wax_material():
    return paper_material("SealRed", RED, rough=0.45, tone_var=0.12, bump=0.6,
                          translucency=0.0, sss=0.0)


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


# Carton de couleur des pièces découpées (foule, gradins)
CARD = dict(rough=0.86, tone_var=0.12, bump=0.6, bump_dist=0.0001, fiber_scale=900,
            flecks=0.15, translucency=0.03, sss=0.0)


def tab_materials():
    """Papiers des cinq marque-pages, aux couleurs des étapes : {'tab0': …, 'tab4': …}."""
    return {f'tab{i}': paper_material(f"TabPaper{i}", col, rough=0.82, tone_var=0.06, bump=0.3,
                                      translucency=0.08, sss=0.0)
            for i, col in enumerate(STEP_COLORS)}


def book_materials():
    """Matières du livre lui-même, identiques à toutes les étapes."""
    return {
        'kraft': paper_material("Kraft", (0.36, 0.22, 0.11), rough=0.9, tone_var=0.18,
                                bump=0.8, bump_dist=0.00012, fiber_scale=900, tone_scale=110,
                                flecks=0.3, translucency=0.06, sss=0.05),
        'edge': page_edge_material(),
        'cloth': cloth_material(),
        'table': table_material(),
        # dos du premier feuillet (sous la couverture, puis dessus du livre presque fermé
        # au raccord couverture → Enquêter) : papier de garde, kraft plus clair et plus lisse
        # toile de la couverture rigide (reliure : build_binding)
        'cover_cloth': paper_material("CoverCloth", (0.010, 0.020, 0.070), rough=0.93,
                                      tone_var=0.18, fiber=0.7, bump=0.7, bump_dist=0.00012,
                                      fiber_scale=1600, tone_scale=80, translucency=0.0,
                                      sss=0.0, sheen=0.5),
        'endpaper': paper_material("Endpaper", (0.42, 0.28, 0.15), rough=0.85, tone_var=0.12,
                                   bump=0.5, bump_dist=0.0001, fiber_scale=1000, tone_scale=90,
                                   flecks=0.2, translucency=0.04, sss=0.03),
    }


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


def page_matrix():
    """Repère de la page du fond (u = x, v = vers le haut de la page, w = normale caméra)."""
    t2, d, n, _ = back_frame()
    rot = Matrix((
        (1.0, 0.0, 0.0),
        (0.0, d.y, n.y),
        (0.0, d.z, n.z),
    )).to_4x4()
    return Matrix.Translation(t2) @ rot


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


def build_book(mats, cutter=None):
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
    if cutter:
        bool_cut(sheet_back, cutter)

    # Bloc de pages du bas
    top = -SHEET_T
    tag(box("BlockBottom", x0 + 0.002, x1 - 0.002, -PAGE_D + 0.001, -0.004,
            top - BLOCK_T, top, mats['edge']), bake_size=512, rough=0.93)
    tag(box("CoverBottom", x0 - 0.004, x1 + 0.004, -PAGE_D - 0.004, 0.004,
            top - BLOCK_T - COVER_T, top - BLOCK_T, mats['cloth']), bake_size=512, rough=0.93)

    # Bloc de pages du fond : construit dans le repère (u, v, w) puis placé
    m = page_matrix()
    bb = box("BlockBack", x0 + 0.002, x1 - 0.002, 0.004, PAGE_D - 0.011,
             -SHEET_T - BLOCK_T, -SHEET_T, mats['edge'])
    bb.matrix_world = m
    cb = box("CoverBack", x0 - 0.004, x1 + 0.004, -0.004, PAGE_D - 0.006,
             -SHEET_T - BLOCK_T - COVER_T, -SHEET_T - BLOCK_T, mats['cloth'])
    cb.matrix_world = m
    for ob in (bb, cb):
        tag(ob, bake_size=512, rough=0.93)
        if cutter:
            bool_cut(ob, cutter)

    # Dos (spine) arrondi sous la pliure
    spine = box("Spine", x0 - 0.004, x1 + 0.004, -0.010, 0.010,
                top - BLOCK_T - COVER_T - 0.002, -0.002, mats['cloth'])
    spine.location.y = 0.004

    # Table
    box("Table", -1.0, 1.0, -1.0, 1.0, -0.06, top - BLOCK_T - COVER_T - 0.0001, mats['table'])
    return [sheet_back, bb, cb]


def bool_cut(ob, cutter):
    m = ob.modifiers.new("Cut", 'BOOLEAN')
    m.operation = 'DIFFERENCE'
    m.object = cutter
    m.solver = 'EXACT'
    return m


def talus_profile(rng, x0, x1, base_h, amp, valley=0.0, valley_x=0.004, valley_w=0.075, n=90):
    xs = [x0 + (x1 - x0) * i / (n - 1) for i in range(n)]
    ph = [rng.uniform(0, math.tau) for _ in range(3)]
    hs = []
    for x in xs:
        h = base_h + amp * (0.55 * math.sin(x * 21 + ph[0]) + 0.3 * math.sin(x * 47 + ph[1])
                            + 0.15 * math.sin(x * 113 + ph[2]))
        h += rng.gauss(0.0, 0.00025)          # tremblé du ciseau
        # creux devant le bâtiment pour laisser voir la porte et les languettes
        t = min(1.0, abs(x - valley_x) / valley_w)
        h *= 1.0 - valley * (1.0 - t * t * (3 - 2 * t))
        hs.append(max(0.003, h))
    return list(zip(xs, hs))


def build_talus(rng, name, y, base_h, amp, mat, rise, bow=0.004, valley=0.0,
                valley_x=0.004, valley_w=0.075):
    """Talus découpé au premier plan, pied replié collé sur la page. Il se relève entre
    les images rise = (f0, f1) autour de son pied ; retourne son pivot."""
    x0, x1 = -PAGE_W / 2 + 0.004, PAGE_W / 2 - 0.004
    prof = talus_profile(rng, x0, x1, base_h, amp, valley=valley,
                         valley_x=valley_x, valley_w=valley_w)
    # bande verticale découpée : une face par segment (pied à z=0)
    polys = []
    for (xa, ha), (xb, hb) in zip(prof[:-1], prof[1:]):
        ya = y + bow * math.cos(xa / (x1 - x0) * math.pi)   # légère courbure du papier
        yb = y + bow * math.cos(xb / (x1 - x0) * math.pi)
        polys.append([Vector((xa, ya, 0.0)), Vector((xb, yb, 0.0)),
                      Vector((xb, yb, hb)), Vector((xa, ya, ha))])
    t = mesh_from_polys(name, polys, mat, normal_hint=(0, -1, 0))
    solidify(t, BLACK_T, +1)
    tag(t, bake_size=1024, rough=0.8)
    # pied replié vers l'arrière (pli de maintien)
    foot = []
    for (xa, _), (xb, _) in zip(prof[:-1], prof[1:]):
        ya = y + bow * math.cos(xa / (x1 - x0) * math.pi)
        yb = y + bow * math.cos(xb / (x1 - x0) * math.pi)
        foot.append([Vector((xa, ya, 0.00005)), Vector((xb, yb, 0.00005)),
                     Vector((xb, yb + 0.008, 0.00005)), Vector((xa, ya + 0.008, 0.00005))])
    f = mesh_from_polys(name + "Foot", foot, mat, normal_hint=(0, 0, 1))
    solidify(f, BLACK_T, +1)
    tag(f, bake_size=256)
    pv = pivot(name + "Pivot", (0, y, 0), [t])
    pop_up(pv, *rise)
    return pv


# ------------------------------------------------------------------------ reliure
#
# Couverture rigide et dos toilé du livre fermé (étape 0). Enquêter, première double page,
# les garde dans leur pose finale de la couverture (couverture ouverte à plat derrière la
# pliure) : la dernière image de la couverture est son image 1.

CLOSED = math.radians(100)        # moitié du fond rabattue à plat
SPINE_Y = 0.004                   # arrière du livre (côté pliure)
COVER_X = PAGE_W / 2 + 0.004
COVER_Y0 = -PAGE_D - 0.006        # bord avant de la couverture (côté caméra)
DEBOSS_INSET = 0.018              # cadre gaufré : retrait depuis le bord
DEBOSS_W = 0.0026                 # largeur du sillon
DEBOSS_D = 0.0005                 # profondeur

OPEN_COVER = math.radians(-180)   # couverture ouverte, à plat derrière la pliure


def world_bbox_max_z(ob):
    deps = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(deps)
    return max((ev.matrix_world @ Vector(c)).z for c in ev.bound_box)


def build_cover(mats, z_top):
    """Couverture toilée posée sur le livre fermé, charnière le long du dos.
    Construite en coordonnées locales du pivot (charnière = origine)."""
    cp = group("CoverPivot", location=(0.0, SPINE_Y, z_top + COVER_T))   # charnière

    y0, y1 = COVER_Y0 - SPINE_Y, 0.0        # local : la couverture s'étend vers -y
    cover = box("FrontCover", -COVER_X, COVER_X, y0, y1, -COVER_T, 0.0, mats['cover_cloth'])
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
    sp = mesh_from_polys("SpineCloth", polys, mats['cover_cloth'], normal_hint=(0, 1, 0))
    solidify(sp, COVER_T * 0.8, -1)
    tag(sp, bake_size=512, rough=0.93)


def build_binding(mats, back, cover_back, tex_scale=None):
    """Couverture et dos autour du livre fermé : mesure le dessus du livre la page du fond
    rabattue (CLOSED), puis remet la charnière comme elle était. tex_scale : échelle de
    cuisson propre à la reliure (bake_export). Retourne la charnière de la couverture
    (fermée, sans clé)."""
    rest = back.rotation_euler.x
    back.rotation_euler.x = CLOSED
    bpy.context.view_layer.update()
    z_top = world_bbox_max_z(cover_back)
    z_bottom = world_bbox_max_z(bpy.data.objects["Table"])
    back.rotation_euler.x = rest
    print(f"[info] livre fermé : dessus à z={z_top:.4f}, table à z={z_bottom:.4f}")
    cover = build_cover(mats, z_top)
    build_spine(mats, z_bottom, z_top + COVER_T)
    if tex_scale is not None:
        for name in ("FrontCover", "SpineCloth"):
            bpy.data.objects[name]["tex_scale"] = tex_scale
    return cover


# ----------------------------------------------------------------------- animation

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


def key(target, path, frames_values, index=None):
    """Clés [(image, valeur)] sur target.path ; target : objet, ses données (ob.data.energy)
    ou un socket (default_value). Avec index, la valeur va dans path[index] ; sinon dans
    tout path (échelle uniforme). Jamais d'échelle à 0 : l'export glTF inverse la matrice
    du parent à l'image 1 ; descendre à 0,02.

    Les clés de lumière et d'émission ne passent pas dans le GLB (three.js recrée les
    lumières) : leurs images sont recopiées dans web/src/steps.js, à changer ensemble."""
    for f, v in frames_values:
        if index is None:
            cur = getattr(target, path)
            setattr(target, path, (v,) * len(cur) if hasattr(cur, '__len__') else v)
            target.keyframe_insert(path, frame=f)
        else:
            getattr(target, path)[index] = v
            target.keyframe_insert(path, index=index, frame=f)


FOLDED_ANGLE = math.radians(-89)   # pièce couchée sur la page
FOLDED_DEPTH = 0.06                # profondeur repliée (jamais 0 : piège d'export glTF)


def pop_up(pv, f0, f1, depth_axis=None, end=0.0):
    """La pièce, couchée sur la page jusqu'à l'image f0, se relève autour de son pied jusqu'à
    l'image f1 (angle final end) ; depth_axis : sa profondeur se déplie avec elle (carton plié)."""
    key(pv, 'rotation_euler', [(1, FOLDED_ANGLE), (f0, FOLDED_ANGLE), (f1, end)], 0)
    if depth_axis is not None:
        key(pv, 'scale', [(1, FOLDED_DEPTH), (f0, FOLDED_DEPTH), (f1, 1.0)], depth_axis)


def folded(pv, depth_axis=None):
    """La pose de l'image 1 de pop_up, sans clé : la pièce reste couchée (livre fermé).
    Marquée « folded » : bake_export la déplie le temps de la cuisson."""
    pv.animation_data_clear()
    pv.rotation_euler.x = FOLDED_ANGLE
    if depth_axis is not None:
        pv.scale[depth_axis] = FOLDED_DEPTH
    pv["folded"] = True


def back_page(children, opening=True):
    """Charnière de la page du fond, au centre de la pliure, avec ce qui y est collé.
    opening : elle se relève de BACK_START à 0 entre les images 1 et 60."""
    _, _, _, center = back_frame()
    back = pivot("BackPagePivot", (0, center.y, center.z), children)
    if opening:
        open_back(back)
    return back


def open_back(back):
    """La page du fond se relève de BACK_START à 0 entre les images 1 et 60."""
    key(back, 'rotation_euler', [(1, BACK_START), (60, 0.0)], 0)


# ----------------------------------------------------------------- lumière, caméra

def sun_light(name, color, energy, angle_deg, direction):
    """Soleil (ou lune) ; direction : sens de propagation de la lumière."""
    ld = bpy.data.lights.new(name, 'SUN')
    ld.color = color
    ld.energy = energy
    ld.angle = math.radians(angle_deg)
    ob = link(bpy.data.objects.new(name, ld))
    ob.rotation_euler = Vector(direction).normalized().to_track_quat('-Z', 'Y').to_euler()
    return ob


def area_light(name, color, energy, size, location, target, shape='DISK'):
    ld = bpy.data.lights.new(name, 'AREA')
    ld.shape = shape
    ld.size = size
    ld.color = color
    ld.energy = energy
    ob = link(bpy.data.objects.new(name, ld))
    ob.location = location
    look_at(ob, target)
    return ob


def spot_light(name, color, energy, size_deg, blend, soft, location, target):
    ld = bpy.data.lights.new(name, 'SPOT')
    ld.color = color
    ld.energy = energy
    ld.spot_size = math.radians(size_deg)
    ld.spot_blend = blend
    ld.shadow_soft_size = soft
    ob = link(bpy.data.objects.new(name, ld))
    ob.location = location
    look_at(ob, target)
    return ob


def world(scene, name, color, strength=1.0):
    """Fond uni ; retourne le socket Strength (animable)."""
    w = bpy.data.worlds.new(name)
    scene.world = w
    if w.node_tree is None:
        w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes.get('Background') or nt.nodes.new('ShaderNodeBackground')
    bg.inputs['Color'].default_value = (*color, 1)
    bg.inputs['Strength'].default_value = strength
    out = nt.nodes.get('World Output') or nt.nodes.new('ShaderNodeOutputWorld')
    nt.links.new(bg.outputs['Background'], out.inputs['Surface'])
    return bg.inputs['Strength']


def night_sky(scene):
    """La nuit de l'étape 1, reprise par la couverture (raccord au fondu) : lune froide haute,
    derrière à droite, assez haute pour passer au-dessus de la page du fond (contre-jour sur
    toits, arêtes et talus) ; grand ciel froid et doux côté caméra ; fond bleu très faible.
    Retourne la lune, le ciel et le socket Strength du fond."""
    moon = sun_light("MoonRim", (0.60, 0.74, 1.0), 5.0, 1.5, (-0.30, -0.33, -0.89))
    strength = world(scene, "Night", (0.006, 0.010, 0.032))
    fill = area_light("SkyFill", (0.36, 0.50, 0.95), 0.55, 0.5, (-0.30, -0.22, 0.30), (0.0, -0.05, 0.05))
    return moon, fill, strength


# Cadrage de l'étape 1, page dépliée
NIGHT_CAMERA = dict(location=(0.016, -0.40, 0.115), target=(0.004, -0.02, 0.070))
# Raccord couverture → étape 1 : le livre ouvert vu en plongée, page du fond encore couchée.
# La couverture y finit ; l'étape 1 en part et descend vers NIGHT_CAMERA pendant que sa
# page se relève (au ras d'une page couchée, on ne comprenait pas ce qu'on regardait).
BRIDGE_CAMERA = dict(location=(0.012, -0.60, 0.64), target=(0.0, -0.07, 0.0))


def camera_keys(cam, frames):
    """Clés de caméra : [(image, dict(location=…, target=…))]."""
    for f, c in frames:
        cam.location = c['location']
        look_at(cam, c['target'])
        cam.keyframe_insert('location', frame=f)
        cam.keyframe_insert('rotation_euler', frame=f)


def macro_camera(scene, focus, lens, fstop, location=None, target=None):
    """Caméra macro (capteur vertical 36 mm), mise au point sur focus. Sans location,
    c'est l'animation qui la place."""
    cd = bpy.data.cameras.new("Macro")
    cd.lens = lens
    cd.sensor_fit = 'VERTICAL'
    cd.sensor_height = 36
    cd.clip_start = 0.005
    cd.dof.use_dof = True
    cd.dof.focus_object = focus
    cd.dof.aperture_fstop = fstop
    cd.dof.aperture_blades = 7
    cam = link(bpy.data.objects.new("Macro", cd))
    if location is not None:
        cam.location = location
        look_at(cam, target)
    scene.camera = cam
    return cam


# ------------------------------------------------------------------------- render

def use_metal_gpu(scene):
    """Cycles sur le GPU (Metal) ; repli CPU si indisponible."""
    try:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        prefs.compute_device_type = 'METAL'
        prefs.get_devices()
        for dev in prefs.devices:
            dev.use = dev.type == 'METAL'
        scene.cycles.device = 'GPU'
    except Exception as e:  # pragma: no cover
        print("[warn] GPU unavailable, CPU render:", e)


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
    use_metal_gpu(scene)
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


def film_finish(path, amount=0.022, seed=0):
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


def finish(scene, args):
    """Pose demandée, réglages de rendu, sauvegarde du .blend, puis rendu + finition."""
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
        film_finish(out, seed=args.seed)
        print("[ok] rendered", out)

