"""Bake des matières procédurales + export GLB pour three.js.

Usage (depuis la racine du dépôt, après build_<etape>.py --no-render) :
    /Applications/Blender.app/Contents/MacOS/Blender -b blender/<etape>.blend \
        -P blender/scripts/bake_export.py -- [--out web/assets/<etape>.glb] [--tex-scale 1.0]

--tex-scale vaut par défaut la propriété tex_scale de la scène (posée par le script
d'étape, 1.0 sinon) : la commande sans option reproduit le GLB livré.

Ce qui est cuit, par objet : couleur (pass Diffuse/Color) et normal map tangente
(fibres du papier en bump). Roughness constante par matière (sa variation est
négligeable). La lumière n'est PAS cuite : les pièces bougent pendant le dépliage,
three.js éclaire en temps réel (ombres, GTAO, tilt-shift, bloom, grain).

Le .blend source n'est jamais réécrit : le script travaille en mémoire.
"""

import argparse
import math
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from popup_common import abspath, use_metal_gpu  # noqa: E402

# Tout mesh rendu est cuit. Propriétés personnalisées lues sur l'objet (posées par
# les scripts build_*) : bake_size (px), rough (roughness), role ("glow" = émissif),
# tex_scale (échelle propre à l'objet, prioritaire sur celle de la scène ; --tex-scale
# l'emporte sur les deux). Sans bake_size, la taille vient de la plus grande dimension.
SIZE_BY_DIM = ((0.15, 2048), (0.06, 1024), (0.02, 512), (0.0, 256))
DROP = ("Table", "Spine")


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--out", help="défaut : web/assets/<nom du .blend>.glb")
    p.add_argument("--tex-scale", type=float, help="défaut : propriété tex_scale de la scène, sinon 1.0")
    p.add_argument("--cache", default="build/bake", help="PNG cuits (ignoré par git) ; un sous-dossier par .blend")
    return p.parse_args(argv)


def select_only(ob):
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob


def apply_modifiers_and_unwrap(ob):
    select_only(ob)
    bpy.ops.object.convert(target='MESH')      # Solidify, Bevel, Boolean appliqués
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.004,
                             area_weight=0.0, scale_to_bounds=True)
    bpy.ops.object.mode_set(mode='OBJECT')
    # Le Boolean ajoute un slot vide pour les parois des découpes : même matière que la pièce
    first = next((s.material for s in ob.material_slots if s.material), None)
    for s in ob.material_slots:
        if s.material is None:
            s.material = first


def new_image(name, size, data):
    img = bpy.data.images.new(name, size, size, alpha=False, float_buffer=False)
    if data:
        img.colorspace_settings.name = 'Non-Color'
    return img


def target_node(mat, img):
    nt = mat.node_tree
    node = nt.nodes.get("__bake__") or nt.nodes.new('ShaderNodeTexImage')
    node.name = "__bake__"
    node.image = img
    for n in nt.nodes:
        n.select = False
    node.select = True
    nt.nodes.active = node


def bake(ob, size, cache_dir):
    """Deux passes : couleur puis normal map. Les matières partagées entre objets
    voient leur nœud cible réaffecté avant chaque bake."""
    imgs = {}
    for kind, data, opts in (("color", False, dict(type='DIFFUSE', pass_filter={'COLOR'})),
                             ("normal", True, dict(type='NORMAL', normal_space='TANGENT'))):
        img = new_image(f"{ob.name}_{kind}", size, data)
        for slot in ob.material_slots:
            target_node(slot.material, img)
        select_only(ob)
        bpy.ops.object.bake(**opts, margin=6, use_clear=True)
        path = os.path.join(cache_dir, f"{ob.name}_{kind}.png")
        img.filepath_raw = path
        img.file_format = 'PNG'
        img.save()
        imgs[kind] = img
    return imgs


def export_material(ob, imgs, rough, role):
    """Matière glTF simple : Principled + baseColor + normal map. Rôles :
    glow → emissive (calque rétroéclairé, écran), réglé ensuite dans three.js."""
    mat = bpy.data.materials.new(f"M_{ob.name}")
    nt = mat.node_tree
    N, L = nt.nodes, nt.links
    N.clear()
    out = N.new('ShaderNodeOutputMaterial')
    bsdf = N.new('ShaderNodeBsdfPrincipled')
    col = N.new('ShaderNodeTexImage')
    col.image = imgs["color"]
    nrm_tex = N.new('ShaderNodeTexImage')
    nrm_tex.image = imgs["normal"]
    nrm = N.new('ShaderNodeNormalMap')
    L.new(col.outputs['Color'], bsdf.inputs['Base Color'])
    L.new(nrm_tex.outputs['Color'], nrm.inputs['Color'])
    L.new(nrm.outputs['Normal'], bsdf.inputs['Normal'])
    bsdf.inputs['Roughness'].default_value = rough
    bsdf.inputs['Specular IOR Level'].default_value = 0.35
    if role == "glow":
        L.new(col.outputs['Color'], bsdf.inputs['Emission Color'])
        bsdf.inputs['Emission Strength'].default_value = 1.0
    L.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    ob.data.materials.clear()
    ob.data.materials.append(mat)


def main():
    args = parse_args()
    scene = bpy.context.scene
    step = os.path.splitext(os.path.basename(bpy.data.filepath))[0]
    cache = os.path.join(abspath(args.cache), step)
    os.makedirs(cache, exist_ok=True)

    # Pose de référence (dépliée) pour appliquer les Boolean au bon endroit. Les pièces
    # figées repliées (« folded », couverture) sont dépliées pour la cuisson : aplaties à
    # 6 %, leurs textures procédurales seraient cuites écrasées ; repliées avant l'export.
    scene.frame_set(scene.frame_end)
    folded = {o: o.scale.copy() for o in scene.objects if o.get("folded")}
    for o in folded:
        o.scale = (1.0, 1.0, 1.0)
    bpy.context.view_layer.update()

    scene.render.engine = 'CYCLES'
    use_metal_gpu(scene)
    scene.cycles.samples = 16
    scene.cycles.use_denoising = False
    scene.render.bake.margin_type = 'EXTEND'

    # Modificateurs d'abord (les Boolean ont besoin de leurs cutters), puis on jette
    # le décor et tout ce qui n'est pas rendu (cutters)
    todo = [o for o in scene.objects
            if o.type == 'MESH' and not o.hide_render and o.name not in DROP]
    for ob in todo:
        apply_modifiers_and_unwrap(ob)
    for ob in [o for o in scene.objects if o.type == 'MESH' and o not in todo]:
        bpy.data.objects.remove(ob, do_unlink=True)

    # Lumières → empties nommés (three.js crée ses propres lumières, ancrées ici)
    for ob in [o for o in scene.objects if o.type == 'LIGHT']:
        anchor = bpy.data.objects.new(ob.name + "Anchor", None)
        scene.collection.objects.link(anchor)
        anchor.parent = ob.parent
        anchor.matrix_world = ob.matrix_world.copy()
        bpy.data.objects.remove(ob, do_unlink=True)

    scene_scale = scene.get("tex_scale", 1.0)
    for ob in todo:
        size = ob.get("bake_size") or next(px for d, px in SIZE_BY_DIM if max(ob.dimensions) >= d)
        sz = max(128, int(size * (args.tex_scale or ob.get("tex_scale", scene_scale))))
        print(f"[bake] {ob.name} {sz}px", flush=True)
        imgs = bake(ob, sz, cache)
        export_material(ob, imgs, ob.get("rough", 0.9), ob.get("role"))
    for o, scale in folded.items():
        o.scale = scale

    out = abspath(args.out or f"web/assets/{step}.glb")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=out,
        export_format='GLB',
        export_apply=True,
        export_yup=True,
        export_cameras=True,
        export_lights=False,
        export_animations=True,
        export_animation_mode='ACTIONS',
        export_force_sampling=True,
        export_frame_range=True,
        export_image_format='WEBP',
        export_image_quality=85,
        export_tangents=False,
        export_extras=False,
    )
    print("[ok] exported", out, f"{os.path.getsize(out) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
