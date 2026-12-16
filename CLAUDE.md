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
tasks/             specs et décisions de chantier (tasks/<date>-<sujet>/)
build/             fichiers intermédiaires (bake), ignoré par git
```

Images de repli de la page (`web/assets/<etape>_poster.webp`), tirées du meilleur rendu Cycles :
`magick renders/<etape>_vN.png -resize 720x1280 -quality 78 web/assets/<etape>_poster.webp`

Favicon : `web/favicon.svg` (hangar d'Enquêter sous la lune, dessiné à la main, sans orange) est la source ; ICO et icône Apple en sont tirés :
`magick -background none -density 600 web/favicon.svg -define icon:auto-resize=48,32,16 web/favicon.ico`
`magick -background "#070a12" -density 600 web/favicon.svg -resize 180x180 -flatten -depth 8 web/apple-touch-icon.png`

## Étapes

| Étape | Script | Meilleur rendu | Ambiance |
|---|---|---|---|
| 0 Couverture | `build_couverture.py` | `renders/couverture_v3.png` (image 1) | livre fermé sous une lampe, cadré serré ; la couverture s'ouvre, la caméra passe en plongée ; marque-pages = menu des étapes, rentrés dans la tranche avant la coupe |
| 1 Enquêter | `build_enqueter.py` | `renders/enqueter_v4.png` | nuit, lune découpée, hangar d'élevage de trois quarts (long, bas, tôle ondulée, lanterneau, fentes de ventilation, silo) ; patron à plat qui se plie pièce par pièce autour de ses plis (`HINGES`), porte entrouverte |
| 2 Révéler | `build_reveler.py` | `renders/reveler_v3.png` | aube, soleil de papier, une, télé, téléphones |
| 3 Mobiliser | `build_mobiliser.py` | `renders/mobiliser_v2.png` | plein jour, foule en trois rangs, pancartes, pétitions qui s'envolent |
| 4 Négocier | `build_negocier.py` | `renders/negocier_v2.png` | lumière de bureau, trois tours, face à face, bulles, engagement scellé |
| 5 Changer la loi | `build_legiferer.py` | `renders/legiferer_v1.png` | plein midi, hémicycle de quatre gradins, tribune, texte voté qui se déroule et se scelle, rayons |
| Don | `build_don.py` | `renders/don_v5.png` | la lampe de la couverture rallumée, page blanche, cochon tracé en pointillés ; les ciseaux #ff6028 (seule page autorisée) le découpent, la pièce se pose dans une prairie de papier qui se lève sur la page du bas, la caméra la suit ; ensuite il gambade seul (three.js) |

`blender/scripts/popup_common.py` regroupe ce qui est commun à toutes les étapes : pièces en repère local (`group`, `child`, `rrect`, `grid_rect`), livre (pages kraft, blocs, pliure), reliure (couverture rigide et dos : `build_binding`), papiers procéduraux, talus, charnières (`pivot`, `key`, `pop_up`, `folded`), réglages Cycles, finition film, `finish()`. Une nouvelle étape = un `build_<etape>.py` qui importe ce module, sur la même timeline (24 fps, 120 images, livre ouvert à l'image 60). Seule exception, la couverture : le livre fermé s'ouvre de l'image 25 à 95, et la page du fond se relève ensuite. Raccord exact avec l'image 1 de l'étape 1, où la page coupe de l'une à l'autre : le livre fermé contient la double page d'Enquêter (`build_enqueter.build_spread`, figée repliée par `folded`), et Enquêter garde la reliure dans la pose finale de la couverture, qui se relâche (dos aplati, couverture retombée sur la table) pendant que sa page se relève. Les deux partagent la caméra du raccord (`BRIDGE_CAMERA`, plongée sur le livre ouvert) : la couverture y finit, Enquêter en part et descend vers `NIGHT_CAMERA` pendant que sa page se relève. Un changement de l'une de ces deux scènes se vérifie à la frontière (rendus image 120 de la couverture et image 1 d'Enquêter, puis la page).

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

Cuit chaque mesh rendu : couleur + normal map (fibres). Propriétés personnalisées lues sur les objets : `bake_size` (sinon déduite de la taille), `rough`, `role` (`glow` = émissif réglé dans three.js), `tex_scale` (prioritaire sur celle de la scène), `folded` (pièce figée repliée, dépliée le temps de la cuisson pour que ses textures ne soient pas écrasées). La lumière n'est pas cuite : les pièces bougent, three.js éclaire en temps réel. Après un changement de scène : `build_<etape>.py --no-render`, puis `bake_export.py`.

Contrôle rapide, sans rendu (une dizaine de secondes) : chaque script d'étape construit sa scène dans un dossier temporaire, puis `tools/check_assets.py` vérifie que chaque section de la page a son GLB, sa caméra, ses animations, les objets nommés que lit `steps.js` et le tourne-page, et son image de repli ; enfin les tests du calcul du tourne-page :

```bash
sh tools/smoke.sh
```

Tests JS seuls (Node 24, sans dépendance) :

```bash
node --test 'web/test/*.test.js'
```

Serveur local sans cache (port 8214, aussi déclaré dans `.claude/launch.json`) :

```bash
python3 tools/serve.py
```

## Page three.js (`web/`)

- three.js 0.170 via importmap CDN, pas de build. L'importmap porte l'empreinte `integrity` de chaque module chargé : après un changement de version, la recalculer avec `tools/importmap-integrity.js` (à coller dans la console de la page), sinon le navigateur bloque les modules et la page retombe sur les images fixes.
- Une scène fixe partagée (`.stage`, un seul renderer) ; chaque `section.scrolly[data-step]` y dessine son étape quand elle couvre le milieu de l'écran. GLB chargés à l'approche (IntersectionObserver). Mémoire GPU : seules l'étape active et ses deux voisines restent chargées (~170 Mo de textures par étape), et sur petit écran ou machine modeste (`lowPower`) les textures sont réduites de moitié au chargement ; sans cela, un défilement complet sature un mobile.
- Étape 0 (header) : sur la couverture, seulement le titre ; le contexte (surtitre, sous-titre) est dans le noir au-dessus du livre, le logo L214 en en-tête, le bouton « Ouvrir le livre » dessous. Le `<h1>` et la `<nav>` des étapes sont en HTML ; avec WebGL, `steps.js` pose le titre sur la couverture (`CoverCenter`) et une zone de clic sur chaque marque-page 3D (`TabAnchor0..4`) par projection, puis les efface à l'ouverture. Après la couverture, un repère permanent (`.progress`, marque-pages sur le bord droit, `aria-current` sur l'étape en cours, géré par `main.js`) prend le relais. Avant la 3D (et sans elle), ils sont au même endroit grâce aux `--u` / `--v` de `index.html`, positions de ces repères dans le rendu de référence, que `build_couverture.py` imprime (`[anchor]`) : à recopier si la caméra de départ change. Les images de repli de la scène fixe sont cadrées comme la 3D (`contain`), pour que rien ne saute à la bascule. Avant le premier geste, la couverture s'entrouvre deux fois (`live` de la couverture, 4,4 s en tout) et le chevron de l'invitation rebondit trois fois : sous les 5 s du RGAA 13.8. `still: 0` garde le livre fermé si les animations sont réduites ; `endAt` règle où l'animation finit dans la section. Options par étape dans `steps.js` (défauts dans `main.js`) : `tilt`, `bloom` (force du halo, à baisser sous une forte lumière blanche), `endAt`, `still`.
- Animation continue : `setup` peut rendre `{ update, live }` ; `live(dt, t, paused)` tourne une fois l'étape dépliée (gambade du cochon du don, sur le groupe vide `PigHop`, sans clé dans le GLB). Elle a un bouton pause (`.motion-toggle`, RGAA 13.8), ne tourne ni avec `?t=` ni en mouvement réduit, et ne redessine que quand la pose change.
- Temps de pause : chaque section (sauf le don) finit par 60svh sans carte (`.steps::after`) ; avec `endAt` 0,5 par défaut (0,4 pour Mobiliser, quatre cartes), la scène est dépliée à la deuxième carte et le reste jusqu'au tourne-page.
- Hauteur d'écran : `stage.clientHeight`, jamais `innerHeight`.
- `src/steps.js` : une entrée par étape (sujet de la mise au point, force du tilt-shift, lumières recréées en JS, effets pilotés par le temps) ; GLB et image de repli suivent le nom de l'étape (`assets/<etape>.glb`, `assets/<etape>_poster.webp`). Les timings reprennent ceux du script Blender de l'étape.
- `src/post.js` : GTAO (desktop seulement, calculé à demi-définition), tilt-shift centré sur le sujet, bloom, tone mapping AgX, puis contraste et saturation (équivalent du look AgX « Medium High Contrast » de Blender), split-tone, vignettage, grain. `BokehPass` écarté : il noircissait l'image.
- Tourne-page entre deux étapes (toutes sauf à la sortie de la couverture, qui coupe franc) : sur une hauteur d'écran centrée sur la frontière, la page du fond de l'étape sortante bascule vers le lecteur et devient, au verso, la page du bas de l'étape entrante ; les deux scènes sont dessinées dans la même image (`ScenesPass`, `post.js`). Calcul pur dans `src/turn.js` (testé), application dans `main.js` : rotation autour de l'arête des pages (l'origine, pas la charnière `BackPagePivot`), plan de coupe par étape pour que chacune reste de son côté de la feuille. Une étape entrée par un tour reprend à l'image 60, et le tour vise sa caméra de l'image 60 (celle de l'étape sortante : image 120), parce que la caméra du don bouge. Spec et décisions : `tasks/2026-12-16-tourne-page/`.
- Scroll → `seek(t)` : chaque action reçoit son temps directement (`mixer.setTime` remet à zéro les actions `LoopOnce` terminées).
- Paramètres d'URL de réglage : `?t=0..1` (fige l'animation pour les captures), `?turn=<etape-sortante>:<s>` (fige un tourne-page à la progression s ; `window.__popup.redraw()` redessine après un réglage en console), `tilt`, `exposure` ; ceux des lumières de chaque étape sont les `num(params, '…')` de `steps.js`.
- Mesure de performance : le débit (une trentaine d'appels à `window.__popup.post.render` enchaînés, une seule relecture de pixel à la fin, temps moyen par image), puis le même en retirant une passe pour son coût. Ne jamais relire le canevas après chaque image (synchronisation de l'affichage, ~25 ms de faux coût) ; les requêtes de temps GPU sont incohérentes sur Mac. Repère (Mac de dev, desktop dpr 2) : 6,4 à 7,9 ms par image. Détail : `tasks/2026-12-16-tourne-page/decisions.md`.
- Captures dans le panneau navigateur : faire défiler jusqu'à la section, puis masquer `.stage .poster` (l'image de repli) et les `.step`.
- Sans WebGL ni JS, chaque section montre son image fixe (`.fallback`).
- Chaque étape finit par un lien « En savoir plus » vers une page de L214 ; pied de page opaque (sources, retour au début, mentions légales et confidentialité de L214).
- `web/sources.html` est générée depuis les exemples et liens `.source` de `index.html` : après un changement d'exemple, `python3 tools/build_sources.py` (`smoke.sh` vérifie qu'elle est à jour).
- `prefers-reduced-motion` : chaque scène est affichée dépliée, sans animation ni tourne-page (coupe franche).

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
