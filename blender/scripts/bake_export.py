"""Bake des matières procédurales + export GLB pour three.js.

Usage (depuis la racine du dépôt, après build_enqueter.py) :
    /Applications/Blender.app/Contents/MacOS/Blender -b blender/enqueter.blend \
        -P blender/scripts/bake_export.py -- --out web/assets/enqueter.glb [--tex-scale 1.0]

Ce qui est cuit, par objet : couleur (pass Diffuse/Color) et normal map tangente
(fibres du papier en bump). Roughness constante par matière (sa variation est
négligeable). La lumière n'est PAS cuite : les pièces bougent pendant le dépliage,
three.js éclaire en temps réel (ombres, GTAO, bokeh, bloom, grain).

Le .blend source n'est jamais réécrit : le script travaille en mémoire.
"""

import argparse
import math
import os
import sys

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# objet → (taille de texture, roughness, rôle spécial)
BAKE = {
    "SheetBottom": (2048, 0.9, None),
    "SheetBack": (2048, 0.9, None),
    "BlockBottom": (512, 0.92, None),
    "BlockBack": (512, 0.92, None),
    "CoverBottom": (512, 0.95, None),
    "CoverBack": (512, 0.95, None),
    "Vellum": (512, 0.6, "moon"),
    "FrontWall": (1024, 0.92, None),
    "BackWall": (512, 0.92, None),
    "SideL": (512, 0.92, None),
    "SideR": (512, 0.92, None),
    "Roof": (1024, 0.9, None),
    "Door": (512, 0.9, "door"),
    "TabFrontL": (256, 0.85, None),
    "TabFrontR": (256, 0.85, None),
    "TabSideL": (256, 0.85, None),
    "TabSideR": (256, 0.85, None),
    "TalusBack": (1024, 0.8, None),
    "TalusBackFoot": (256, 0.8, None),
    "TalusFront": (1024, 0.75, None),
    "TalusFrontFoot": (256, 0.75, None),
}
DROP = ("Table", "Spine", "SkyCutter")


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--out", default="web/assets/enqueter.glb")
    p.add_argument("--tex-scale", type=float, default=1.0)
    p.add_argument("--cache", default="build/bake", help="PNG cuits (ignoré par git)")
    return p.parse_args(argv)


def abspath(p):
    return p if os.path.isabs(p) else os.path.join(ROOT, p)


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
    for kind, btype, data in (("color", 'DIFFUSE', False), ("normal", 'NORMAL', True)):
        img = new_image(f"{ob.name}_{kind}", size, data)
        for slot in ob.material_slots:
            target_node(slot.material, img)
        select_only(ob)
        if btype == 'DIFFUSE':
            bpy.ops.object.bake(type='DIFFUSE', pass_filter={'COLOR'}, margin=6, use_clear=True)
        else:
            bpy.ops.object.bake(type='NORMAL', normal_space='TANGENT', margin=6, use_clear=True)
        path = os.path.join(cache_dir, f"{ob.name}_{kind}.png")
        img.filepath_raw = path
        img.file_format = 'PNG'
        img.save()
        imgs[kind] = img
    return imgs


def export_material(ob, imgs, rough, role):
    """Matière glTF simple : Principled + baseColor + normal map. Rôles :
    moon → emissive (le calque rétroéclairé), door → nommée pour three.js."""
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
    if role == "moon":
        L.new(col.outputs['Color'], bsdf.inputs['Emission Color'])
        bsdf.inputs['Emission Strength'].default_value = 1.0
    L.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    ob.data.materials.clear()
    ob.data.materials.append(mat)


def main():
    args = parse_args()
    scene = bpy.context.scene
    cache = abspath(args.cache)
    os.makedirs(cache, exist_ok=True)

    # Pose de référence (dépliée) pour appliquer les Boolean au bon endroit
    scene.frame_set(scene.frame_end)

    scene.render.engine = 'CYCLES'
    try:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        prefs.compute_device_type = 'METAL'
        prefs.get_devices()
        for d in prefs.devices:
            d.use = d.type == 'METAL'
        scene.cycles.device = 'GPU'
    except Exception as e:
        print("[warn] GPU:", e)
    scene.cycles.samples = 16
    scene.cycles.use_denoising = False
    scene.render.bake.margin_type = 'EXTEND'

    # Modificateurs d'abord (le Boolean a besoin du cutter), puis on jette le décor
    for name in BAKE:
        apply_modifiers_and_unwrap(bpy.data.objects[name])
    for name in DROP:
        ob = bpy.data.objects.get(name)
        if ob:
            bpy.data.objects.remove(ob, do_unlink=True)

    # Lumières → empties nommés (three.js crée ses propres lumières, ancrées ici)
    for ob in [o for o in scene.objects if o.type == 'LIGHT']:
        anchor = bpy.data.objects.new(ob.name + "Anchor", None)
        scene.collection.objects.link(anchor)
        anchor.parent = ob.parent
        anchor.matrix_world = ob.matrix_world.copy()
        bpy.data.objects.remove(ob, do_unlink=True)

    for name, (size, rough, role) in BAKE.items():
        ob = bpy.data.objects[name]
        sz = max(128, int(size * args.tex_scale))
        print(f"[bake] {name} {sz}px", flush=True)
        imgs = bake(ob, sz, cache)
        export_material(ob, imgs, rough, role)

    out = abspath(args.out)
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
