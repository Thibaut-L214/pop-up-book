"""Contrôle du contrat entre les GLB et la page : chaque étape de web/index.html a son
entrée dans steps.js, son GLB (caméra, animations, objets nommés que steps.js lit) et
son image de repli. Lit le JSON des GLB, sans Blender ni navigateur.

    python3 tools/check_assets.py        # code de sortie 1 au premier écart
"""
import json
import os
import re
import struct
import sys

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(path):
    with open(os.path.join(WEB, path), encoding="utf-8") as f:
        return f.read()


def glb_json(path):
    with open(path, "rb") as f:
        head = f.read(20)
        magic, _, _, length, kind = struct.unpack("<4sIIII", head)
        if magic != b"glTF" or kind != 0x4E4F534A:
            raise ValueError("pas un GLB")
        return json.loads(f.read(length))


def step_blocks(src):
    """{étape: texte de son entrée} dans STEPS de steps.js."""
    body = src[src.index("export const STEPS = {"):]
    body = body[:body.index("\n};")]
    parts = re.split(r"^  (\w+): \{$", body, flags=re.M)
    return dict(zip(parts[1::2], parts[2::2]))


def expected_names(block, tabs):
    names = set(re.findall(r"focus: '(\w+)'", block))
    names |= set(re.findall(r"getObjectByName\('(\w+)'\)", block))
    names |= set(re.findall(r"glow\(root, '(\w+)'", block))
    if "TabAnchor${i}" in block:
        names |= {f"TabAnchor{i}" for i in range(tabs)}
    return names


# Objets du livre que le tourne-page (main.js) fait tourner, masque ou réaffiche
TURN_NAMES = {"BackPagePivot", "SheetBack", "BlockBack", "CoverBack",
              "SheetBottom", "BlockBottom", "CoverBottom"}


def rotates(gltf, node_name):
    """Une animation du GLB fait-elle tourner le nœud node_name ?"""
    index = next((i for i, n in enumerate(gltf.get("nodes", [])) if n.get("name") == node_name), None)
    return any(ch["target"].get("node") == index and ch["target"]["path"] == "rotation"
               for a in gltf.get("animations", []) for ch in a["channels"])


def main():
    html = read("index.html")
    sections = re.findall(r'data-step="(\w+)"', html)
    tabs = len(re.findall(r'<li style="--i:\d', html))
    blocks = step_blocks(read("src/steps.js"))
    errors = []

    for name in sorted(set(sections) ^ set(blocks)):
        errors.append(f"{name} : présent dans index.html ou steps.js, pas dans les deux")

    for name in sections:
        if name not in blocks:
            continue
        poster = os.path.join(WEB, "assets", f"{name}_poster.webp")
        if not os.path.exists(poster):
            errors.append(f"{name} : image de repli absente ({poster})")
        glb = os.path.join(WEB, "assets", f"{name}.glb")
        try:
            gltf = glb_json(glb)
        except (OSError, ValueError) as e:
            errors.append(f"{name} : GLB illisible ({e})")
            continue
        if not gltf.get("cameras"):
            errors.append(f"{name} : GLB sans caméra")
        if not gltf.get("animations"):
            errors.append(f"{name} : GLB sans animation")
        nodes = {n.get("name") for n in gltf.get("nodes", [])}
        expected = expected_names(blocks[name], tabs)
        if name != sections[0]:          # toutes les étapes tournent la page, sauf la couverture
            expected |= TURN_NAMES
            if not rotates(gltf, "BackPagePivot"):
                errors.append(f"{name} : BackPagePivot sans piste de rotation (tourne-page)")
        for missing in sorted(expected - nodes):
            errors.append(f"{name} : objet « {missing} » absent du GLB")

    # Fichiers locaux que la page charge ou lie (feuille de style, favicons, sources.html…)
    for ref in sorted(set(re.findall(r'(?:href|src)="([^"#:]+)"', html))):
        if not os.path.exists(os.path.join(WEB, ref)):
            errors.append(f"index.html : fichier « {ref} » absent")

    for e in errors:
        print("[écart]", e)
    print(f"[{'ko' if errors else 'ok'}] {len(sections)} étapes contrôlées")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
