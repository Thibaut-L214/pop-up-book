# De l'enquête à la loi — livre pop-up

## But

Livre pop-up en papier découpé, en scrollytelling web : « De l'enquête à la loi ». Cinq étapes sur la même mécanique (on tourne la page, la scène se déplie) : **Enquêter, Révéler, Mobiliser, Négocier, Changer la loi**, puis une page don.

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
docs/              textes et sources à valider (textes-sources.md)
build/             fichiers intermédiaires (bake), ignoré par git
```

Images de repli de la page (`web/assets/<etape>_poster.webp`), tirées du meilleur rendu Cycles :
`magick renders/<etape>_vN.png -resize 720x1280 -quality 78 web/assets/<etape>_poster.webp`

## Étapes

| Étape | Script | Meilleur rendu | Ambiance |
|---|---|---|---|
| 0 Couverture | `build_couverture.py` | `renders/couverture_v2.png` (image 1) | livre fermé sous une lampe ; la couverture s'ouvre ; marque-pages = menu des étapes |
| 1 Enquêter | `build_enqueter.py` | `renders/enqueter_v3.png` | nuit, lune découpée, hangar, porte entrouverte |
| 2 Révéler | `build_reveler.py` | `renders/reveler_v3.png` | aube, soleil de papier, une, télé, téléphones |
| 3 Mobiliser | `build_mobiliser.py` | `renders/mobiliser_v2.png` | plein jour, foule en trois rangs, pancartes, pétitions qui s'envolent |
| 4 Négocier | `build_negocier.py` | `renders/negocier_v2.png` | lumière de bureau, trois tours, face à face, bulles, engagement scellé |
| 5 Changer la loi | `build_legiferer.py` | `renders/legiferer_v1.png` | plein midi, hémicycle de quatre gradins, tribune, texte voté qui se déroule et se scelle, rayons |
| Don | `build_don.py` | `renders/don_v4.png` | la lampe de la couverture rallumée, page blanche, prochaine pièce en pointillés (cochon), ciseaux #ff6028 (seule page autorisée), marque-pages |

`blender/scripts/popup_common.py` regroupe ce qui est commun à toutes les étapes : pièces en repère local (`group`, `child`, `rrect`, `grid_rect`), livre (pages kraft, blocs, couverture, pliure), papiers procéduraux, talus, charnières (`pivot`, `key`), réglages Cycles, finition film, `finish()`. Une nouvelle étape = un `build_<etape>.py` qui importe ce module, sur la même timeline (24 fps, 120 images, livre ouvert à l'image 60). Seule exception, la couverture : le livre fermé s'ouvre de l'image 25 à 95, et la page du fond se relève ensuite (raccord avec l'image 1 de l'étape 1).

## Commandes

Blender 5.2 LTS, absent du PATH :

```bash
BLENDER=/Applications/Blender.app/Contents/MacOS/Blender
```

Rendu d'une étape (construit la scène, sauve le `.blend`, rend le PNG) :

```bash
$BLENDER -b --python-exit-code 1 -P blender/scripts/build_reveler.py
```

Sans `--out`, le PNG va dans le prochain `renders/<etape>_vN.png` libre ; un `--out` existant est refusé sans `--force` (`renders/` est hors git : un meilleur rendu écrasé est perdu). Autres options : `--help` du script. `--frame` vaut par défaut la pose finale (120), sauf pour la couverture (1 : livre fermé).

Bake + export GLB (lit le `.blend`, ne le réécrit pas ; PNG cuits dans `build/bake/<etape>/`, ignoré) :

```bash
$BLENDER -b blender/reveler.blend --python-exit-code 1 -P blender/scripts/bake_export.py
```

Sans option, la sortie est `web/assets/<etape>.glb` et l'échelle des textures vient de la propriété `tex_scale` de la scène, posée par le script d'étape (la couverture cuit à 0,5) : la commande nue reproduit le GLB livré.

Piège d'export : ne jamais animer une échelle jusqu'à 0 (l'exporteur glTF inverse la matrice du parent à l'image 1, les enfants partent à l'infini) ; descendre à 0,02.

Cuit chaque mesh rendu : couleur + normal map (fibres). Propriétés personnalisées lues sur les objets : `bake_size` (sinon déduite de la taille), `rough`, `role` (`glow` = émissif réglé dans three.js). La lumière n'est pas cuite : les pièces bougent, three.js éclaire en temps réel. Après un changement de scène : `build_<etape>.py --no-render`, puis `bake_export.py`.

Contrôle rapide, sans rendu (une dizaine de secondes) : chaque script d'étape construit sa scène dans un dossier temporaire, puis `tools/check_assets.py` vérifie que chaque section de la page a son GLB, sa caméra, ses animations, les objets nommés que lit `steps.js` et son image de repli :

```bash
sh tools/smoke.sh
```

Serveur local sans cache (port 8214, aussi déclaré dans `.claude/launch.json`) :

```bash
python3 tools/serve.py
```

## Page three.js (`web/`)

- three.js 0.170 via importmap CDN, pas de build. L'importmap porte l'empreinte `integrity` de chaque module chargé : après un changement de version, la recalculer avec `tools/importmap-integrity.js` (à coller dans la console de la page), sinon le navigateur bloque les modules et la page retombe sur les images fixes.
- Une scène fixe partagée (`.stage`, un seul renderer) ; chaque `section.scrolly[data-step]` y dessine son étape quand elle couvre le milieu de l'écran, avec un fondu aux bords de la section. GLB chargés à l'approche (IntersectionObserver). Mémoire GPU : seules l'étape active et ses deux voisines restent chargées (~170 Mo de textures par étape), et sur petit écran ou machine modeste (`lowPower`) les textures sont réduites de moitié au chargement ; sans cela, un défilement complet sature un mobile.
- Étape 0 (header) : le `<h1>` et la `<nav>` des étapes sont en HTML ; avec WebGL, `steps.js` les pose sur la couverture (`CoverCenter`) et sous les marque-pages (`TabAnchor0..4`) par projection, puis les efface à l'ouverture. `still: 0` garde le livre fermé si les animations sont réduites ; `endAt` règle où l'animation finit dans la section. Options par étape dans `steps.js` (défauts dans `main.js`) : `tilt`, `bloom` (force du halo, à baisser sous une forte lumière blanche), `endAt`, `still`. La dernière section ne s'efface pas : la scène reste sous le bouton de don.
- Hauteur d'écran : `stage.clientHeight`, jamais `innerHeight`.
- `src/steps.js` : une entrée par étape (sujet de la mise au point, force du tilt-shift, lumières recréées en JS, effets pilotés par le temps) ; GLB et image de repli suivent le nom de l'étape (`assets/<etape>.glb`, `assets/<etape>_poster.webp`). Les timings reprennent ceux du script Blender de l'étape.
- `src/post.js` : GTAO (desktop seulement), tilt-shift centré sur le sujet, bloom, tone mapping AgX, puis contraste et saturation (équivalent du look AgX « Medium High Contrast » de Blender), split-tone, vignettage, grain. `BokehPass` écarté : il noircissait l'image.
- Scroll → `seek(t)` : chaque action reçoit son temps directement (`mixer.setTime` remet à zéro les actions `LoopOnce` terminées).
- Paramètres d'URL de réglage : `?t=0..1` (fige l'animation pour les captures), `tilt`, `exposure` ; ceux des lumières de chaque étape sont les `num(params, '…')` de `steps.js`.
- Captures dans le panneau navigateur : faire défiler jusqu'à la section, puis masquer `.stage .poster` (l'image de repli) et les `.step`.
- Sans WebGL ni JS, chaque section montre son image fixe (`.fallback`).
- `prefers-reduced-motion` : chaque scène est affichée dépliée, sans animation.

## Boucle de vérification

Chaque changement visuel = un rendu PNG dans `renders/`, **lu avec Read**, puis comparé aux images de `refs/` (ombres, bords, échelle, lumière, grain). On ne déclare pas un changement visuel fini sans avoir regardé le rendu. Pour itérer vite : `--res-scale 0.5 --samples 64`, puis rendu final plein format.

## Règles de contenu

- Aucun chiffre ni fait non sourcé : placeholder `[à compléter]`.
- Textes de la page : temporaires, à valider par L214. Chaque exemple cite sa source dans la page et dans `docs/textes-sources.md` (statut Vérifié / Déclaratif).
- Aucune imagerie choquante.
- RGAA ; contraste 4.5:1.
- Mobile first.
- Réalisme pour le papier et la lumière, jamais d'animaux ni de lieux d'enquête photoréalistes inventés, ni d'image inventée présentée comme réelle.

## Charte L214

- Orange `#ff6028` réservé au don.
- Texte orange seulement sur fond sombre ou à 24 px et plus ; sinon `#c94417` / `#ac3a16`.
- Titres : FatFrank. Texte : Source Sans 3.
