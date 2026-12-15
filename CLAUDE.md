# De l'enquête à la loi — livre pop-up

## But

Livre pop-up en papier découpé, en scrollytelling web : « De l'enquête à la loi ». Cinq étapes sur la même mécanique (on tourne la page, la scène se déplie) : **Enquêter, Révéler, Mobiliser, Négocier, Légiférer**, puis une page don.

Maquette SVG de référence : https://claude.ai/artifact/Xdwajobayo7dh6RGxXxCoF
Projet voisin, à ne pas modifier : `~/code/L214/une-vie-en-6-minutes` (scrollytelling three.js toon).

## Pipeline

Blender (scripts `bpy`, mode headless) → bake (animations de pliage, lumière) → export glTF/GLB → three.js. Le scroll pilote un `AnimationMixer` (temps de l'animation = progression du scroll).

- Scènes construites **uniquement par script** (`blender/scripts/`), jamais à la main dans la GUI : chaque rendu doit être reproductible.
- `.blend` de travail dans `blender/` (générés, pas édités à la main).
- Matières papier : Principled BSDF, roughness ~0.9, bump procédural (fibres), épaisseur réelle des pièces, subsurface/translucency léger. Pas de texture téléchargée sans source et licence notées.

## Arborescence

```
blender/scripts/   scripts bpy qui construisent les scènes
blender/           .blend de travail
textures/          textures papier (créées ou sourcées, licence notée)
refs/              images de référence (vrais livres pop-up, étalonnage)
renders/           sorties PNG (ignoré par git)
web/               page three.js (index.html, src/, assets/)
tools/             outils de dev (serveur sans cache)
build/             fichiers intermédiaires (bake), ignoré par git
```

Image de repli de la page (`web/assets/enqueter_poster.webp`), tirée du meilleur rendu Cycles :
`magick renders/enqueter_v3.png -resize 720x1280 -quality 78 web/assets/enqueter_poster.webp`

## Commandes

Blender 5.2 LTS, absent du PATH :

```bash
BLENDER=/Applications/Blender.app/Contents/MacOS/Blender
```

Rendu d'une étape (construit la scène, sauve le `.blend`, rend le PNG) :

```bash
$BLENDER -b -P blender/scripts/build_enqueter.py -- --out renders/enqueter_v1.png
```

Options du script : `--samples N`, `--res-scale 0.5` (aperçu rapide), `--no-render` (sauve seulement le `.blend`).

Options : `--frame N` rend une image du dépliage (1 = livre presque fermé, 120 = pose finale, défaut).

Bake + export GLB (lit le `.blend`, ne le réécrit pas ; PNG cuits dans `build/bake/`, ignoré) :

```bash
$BLENDER -b blender/enqueter.blend -P blender/scripts/bake_export.py -- --out web/assets/enqueter.glb
```

Cuit par objet : couleur + normal map (fibres). La lumière n'est pas cuite : les pièces bougent, three.js éclaire en temps réel. Après un changement de scène : `build_enqueter.py --no-render`, puis `bake_export.py`.

Serveur local sans cache (port 8214, aussi déclaré dans `.claude/launch.json`) :

```bash
python3 tools/serve.py
```

## Page three.js (`web/`)

- three.js 0.170 via importmap CDN, pas de build.
- Scroll → `seek(t)` : chaque action reçoit son temps directement (`mixer.setTime` remet à zéro les actions `LoopOnce` terminées). Timeline 24 fps, 120 images, reprise de `build_enqueter.py` (constantes `FPS`, `DOOR_LIGHT`, `MOON_ON` dans `main.js`).
- Lumières recréées en JS (lune directionnelle avec ombres, fill froid, hémisphère, point chaud dans le hangar accroché à `InteriorWarmAnchor`).
- Post : GTAO (desktop seulement), tilt-shift centré sur la porte, bloom, puis split-tone, vignettage et grain. `BokehPass` écarté : il noircissait l'image.
- Paramètres d'URL de réglage : `?t=0..1` (fige l'animation pour les captures), `moon`, `fill`, `hemi`, `warm`, `tilt`, `exposure`.
- Captures dans le panneau navigateur : forcer `opacity: 1` sur `canvas.gl`, car le fondu CSS reste figé quand le panneau est en arrière-plan. Masquer aussi `.poster`, l'image de repli tirée de `renders/`.
- `prefers-reduced-motion` : la scène est affichée dépliée, sans animation.

## Boucle de vérification

Chaque changement visuel = un rendu PNG dans `renders/`, **lu avec Read**, puis comparé aux images de `refs/` (ombres, bords, échelle, lumière, grain). On ne déclare pas un changement visuel fini sans avoir regardé le rendu. Pour itérer vite : `--res-scale 0.5 --samples 64`, puis rendu final plein format.

## Règles de contenu

- Aucun chiffre ni fait non sourcé : placeholder `[à compléter]`.
- Aucune imagerie choquante.
- RGAA ; contraste 4.5:1.
- Mobile first.
- Réalisme pour le papier et la lumière, jamais d'animaux ni de lieux d'enquête photoréalistes inventés, ni d'image inventée présentée comme réelle.

## Charte L214

- Orange `#ff6028` réservé au don.
- Texte orange seulement sur fond sombre ou à 24 px et plus ; sinon `#c94417` / `#ac3a16`.
- Titres : FatFrank. Texte : Source Sans 3.
