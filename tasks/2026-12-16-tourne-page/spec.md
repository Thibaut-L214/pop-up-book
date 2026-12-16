# Tourne-page 3D entre les étapes

## Problem statement

Entre deux étapes, la page passe par le noir : la scène sortante s'efface en ~170 px de
scroll, l'écran reste noir pendant une demi-hauteur d'écran, puis l'étape suivante
apparaît en fondu, livre presque fermé. Le lecteur ne voit jamais la page tourner, alors
que tout le livre repose sur « on tourne la page, la scène se déplie ». Le raccord conçu
entre la couverture et l'étape 1 (page du fond à 85° des deux côtés) se perd dans ce noir.

## Solution

À la frontière entre deux étapes, la page du fond de l'étape sortante bascule vers le
lecteur et se pose à plat sur la page du bas, comme une feuille qu'on tourne. Les pièces
de l'étape sortante se replient dessous. Derrière la feuille, la page du fond de l'étape
entrante est déjà debout, et ses pièces se déplient depuis le dos de la feuille qui tombe :
la feuille a deux faces, le recto de l'étape sortante et le verso de l'étape entrante. Le
scroll pilote le geste dans les deux sens. Plus aucun noir entre les étapes.

Vocabulaire :
- **feuille** : la pièce qui tourne ; **recto** = page du fond de l'étape sortante,
  **verso** = page du bas de l'étape entrante.
- **étape sortante** (N) / **étape entrante** (N+1).
- **zone de tour** : la plage de scroll où les deux étapes sont dessinées ensemble.
- **angle de feuille φ** : 0° = page du fond au repos (10° au-delà de la verticale),
  100° = feuille posée à plat sur la page du bas.

## User stories

1. Comme lecteur, je veux voir la page de l'étape que je quitte se tourner vers moi, pour sentir que je feuillette un livre.
2. Comme lecteur, je veux voir les pièces de l'étape quittée se replier sous la feuille qui tombe, pour que le papier se comporte comme un vrai pop-up.
3. Comme lecteur, je veux voir l'étape suivante se déplier derrière la feuille pendant qu'elle tombe, sans écran noir.
4. Comme lecteur, je veux que remonter la page rejoue le tour à l'envers, à la même vitesse que mon scroll.
5. Comme lecteur, je veux que la lumière, le fond et le cadrage passent d'une étape à l'autre sans saut.
6. Comme lecteur, je veux que la couverture s'enchaîne sur l'étape 1 sans noir, la page du fond à 85° des deux côtés.
7. Comme lecteur, je veux que la page don arrive par le même tourne-page que les autres étapes.
8. Comme lecteur sensible au mouvement (`prefers-reduced-motion`), je veux passer d'une scène dépliée à la suivante en coupe franche, sans animation de tour.
9. Comme lecteur qui clique un marque-page ou défile très vite, je veux voir l'image de repli de la bonne étape (jamais celle d'une autre étape) jusqu'à ce que la scène 3D soit prête.
10. Comme lecteur sur mobile, je veux un tour fluide ; s'il ne peut pas l'être, une coupe franche plutôt qu'un tour saccadé.
11. Comme développeur, je veux figer le tour à une étape et une progression données par paramètre d'URL, pour faire des captures.
12. Comme développeur, je veux que le contrôle rapide (`smoke.sh`) échoue si un GLB perd un des objets dont le tour a besoin.

## Interface

Pas de nouvel élément HTML. Les cartes de texte défilent comme aujourd'hui par-dessus la
scène. Ce qui change à l'écran :

- **Zone de tour** : une hauteur d'écran de scroll, de l'instant où le bas de la section
  sortante touche le bas de l'écran jusqu'à l'instant où le haut de la section entrante
  touche le haut de l'écran. Elle est donc centrée sur la frontière (haut de la section
  entrante au milieu de l'écran). Opacité de la scène : 1 sur toute la zone.
- **Sous-phases de la zone** (progression s de 0 à 1) :
  - s 0 → 0,25 : la page du fond reste debout ; l'étape sortante rejoue à l'envers ses
    images 120 → 60 (les dernières pièces dépliées se replient en premier).
  - s 0,25 → 1 : φ va de 0° à 100° avec une accélération et un ralenti en douceur ;
    l'étape sortante suit ses images 60 → 1, l'étape entrante ses images 1 → 60.
- **Après la zone** : l'étape entrante est seule, à son image 60, et son scroll propre
  la mène de l'image 60 à 120 (jusqu'à `endAt` comme aujourd'hui).
- **Couverture → Enquêter** : pas de tour. La couverture reste pleine jusqu'à la
  frontière, puis coupe franche sur Enquêter à l'image 1. Plus de fondu au noir.
- **Mouvement réduit** : coupe franche à la frontière entre les poses fixes (`still`).
- **Étape non chargée, saut par marque-page** : pas de tour ; l'image de repli de la
  section active, décodée avant d'être affichée, puis la scène quand elle est prête.
- **Largeurs** : identique sur toutes les largeurs (la caméra garde le cadrage horizontal
  9:16 comme aujourd'hui).

## Implementation decisions

- **Aucun changement Blender ni nouveau bake.** La feuille est composée dans three.js à
  partir des deux GLB déjà chargés (l'étape active garde ses deux voisines en mémoire).
  Contrat déjà vrai dans les 7 GLB : `BackPagePivot` (charnière au centre de la pliure)
  porte `SheetBack`, `BlockBack`, `CoverBack` et les pièces collées au fond ;
  `SheetBottom`, `BlockBottom`, `CoverBottom` et les pièces du bas sont à la racine.
  La page du fond est animée de 85° (image 1) à 0° (image 60) dans toutes les étapes.
- **Rendu à deux scènes.** Pendant la zone de tour, les deux scènes sont dessinées dans
  la même cible, avec un seul tampon de profondeur : la première efface (couleur de fond
  interpolée entre les deux `background`), la seconde est dessinée sans effacer et sans
  fond. Chaque scène garde ses propres lumières (le recto est éclairé par l'étape
  sortante, le verso par l'étape entrante) : aucune recompilation de shader au début du
  tour. Les ombres ne passent pas d'une scène à l'autre (accepté).
- **Étape sortante pendant le tour.** Rotation de `BackPagePivot` imposée à φ. Temps de
  son animation : s 0 → 0,25 de 120 à 60 ; puis, tant que φ ≤ 85°, le temps où sa page
  du fond atteint φ (inverse de sa courbe de page du fond, échantillonnée au
  chargement) ; au-delà, image 1. `BlockBack` et `CoverBack` masqués pendant la zone
  (ceux de l'étape entrante sont à la même place).
- **Étape entrante pendant le tour.** Sa page du fond reste au repos : sa racine tourne
  autour de l'axe de la pliure de −θ et son `BackPagePivot` de +θ, avec θ = 100° − φ ;
  sa page du bas (le verso) suit donc la feuille. Temps de son animation : le temps où
  sa page du fond atteint θ (image 1 si θ ≥ 85°). `BlockBottom` et `CoverBottom` masqués
  pendant la zone. Décalage d'une épaisseur de feuille le long de la normale de la
  feuille pour éviter le z-fighting entre recto et verso. En fin de zone, rotation nulle,
  objets réaffichés : l'image enchaîne sans saut sur la scène entrante seule (écart
  < 1 mm d'épaisseur, invisible).
- **Caméra de tour.** Une caméra à part, interpolée entre la pose de repos de la caméra
  sortante et celle de la caméra entrante (position, orientation, fov), lues au
  chargement avant toute rotation de racine (la caméra du GLB est dans la racine qui
  tourne). Interpolation sur s 0,25 → 1, même courbe que φ.
- **Post-traitement pendant le tour.** Hauteur de la ligne de netteté, force du tilt et
  du bloom interpolées ; le GTAO (desktop) voit une seule scène : son intensité descend à
  0 sur s 0 → 0,25 et remonte sur s 0,9 → 1 (sa scène est alors l'étape entrante).
- **Effets pilotés par le temps** (`update` de chaque étape) : appelés pour chaque
  étape avec son propre temps ; les lumières du hangar, des écrans, etc. s'éteignent
  donc quand la scène se replie.
- **Module de calcul du tour, sans three.js.** Fonctions pures : (progression s,
  courbes de page du fond échantillonnées des deux étapes) → φ, θ, temps de chaque
  étape, poids d'interpolation (caméra, fond, post, GTAO). `main.js` les applique.
- **Section active.** La règle « section qui couvre le milieu de l'écran » reste pour
  tout ce qui n'est pas en zone de tour. En zone de tour, les deux sections sont
  actives ; la mémoire garde toujours l'étape active et ses deux voisines.
- **Progression des étapes entrantes.** Hors zone, le temps d'une étape précédée d'un
  tour (Révéler, Mobiliser, Négocier, Changer la loi, Don) va de l'image 60 (haut de la
  section en haut de l'écran) à l'image 120 à `endAt` ; il ne redescend sous 60 qu'à
  travers une zone de tour. La couverture et Enquêter (entrée par coupe franche)
  gardent leur progression actuelle, de l'image 1 à 120.
- **Lissage.** La progression s est lissée comme l'est aujourd'hui le temps des étapes
  (rattrapage exponentiel) ; figée et non lissée avec le paramètre d'URL.
- **Paramètre d'URL** `?turn=<etape-sortante>:<s>` : fige la zone de tour qui part de
  cette étape à la progression s, pour les captures (s'ajoute à `?t=`).
- **Mobile.** Le tour est actif aussi en `lowPower`. Mesure pendant la vérification
  (préréglage mobile du navigateur) ; si la fluidité y tombe sous ~30 images/s, le tour
  est remplacé en `lowPower` par la coupe franche (un drapeau, pas un second code).
- **Image de repli.** Changement de source seulement après `decode()` de la nouvelle
  image, pour ne jamais montrer l'image d'une autre étape.

## Testing decisions

- **Seams :**
  1. le module de calcul du tour, testé avec `node --test` (Node 24, sans dépendance) :
     bornes (s = 0 et 1), monotonie de φ, φ = 0 sur s ≤ 0,25, θ = 100° − φ, temps
     sortant = 120 → 60 puis inverse de la courbe, temps entrant bloqué à l'image 1
     tant que θ ≥ 85°, raccord en fin de zone (temps entrant = 60, poids = 1), symétrie
     au scroll inverse (mêmes valeurs pour le même s) ;
  2. le contrôle d'assets (`check_assets.py`, lancé par `smoke.sh`) : chaque étape qui
     tourne (toutes sauf la couverture) a `BackPagePivot`, `SheetBack`, `BlockBack`,
     `CoverBack`, `SheetBottom`, `BlockBottom`, `CoverBottom`, et une piste de
     rotation sur `BackPagePivot` ;
  3. captures dans le panneau navigateur avec `?turn=<etape>:<s>` pour s = 0 ; 0,25 ;
     0,5 ; 0,75 ; 1 sur les 5 tours, plus la frontière couverture → Enquêter, lues et
     comparées entre elles (raccord en fin de zone avec la scène entrante seule).
- Ce qui vaut d'être vérifié : l'image vue par le lecteur (pas de noir, pas de saut au
  début ni à la fin de la zone, pas de z-fighting sur la feuille), et les valeurs du
  calcul du tour. Pas de test sur les internes de three.js.
- Prior art : `check_assets.py` (contrat GLB ↔ page) ; aucun test JS aujourd'hui.
- Mesure de fluidité : images/s pendant un tour, préréglage mobile, consignée dans
  `decisions.md` de ce dossier.

## Global constraints

- three.js 0.170 par importmap avec `integrity` ; aucun nouveau module CDN sans
  recalculer l'empreinte (`tools/importmap-integrity.js`).
- Pas de build, pas de dépendance npm ; tests en `node --test` seul.
- Hauteur d'écran : `stage.clientHeight`, jamais `innerHeight`.
- Mémoire GPU : jamais plus que l'étape active et ses deux voisines chargées.
- Ne jamais animer ni imposer une échelle à 0 (piège d'export) ; le tour n'utilise que
  rotations, visibilité et décalage.
- `prefers-reduced-motion` : aucune animation de tour.
- Orange `#ff6028` réservé au don ; aucun nouveau texte.
- Timeline commune : 24 i/s, 120 images, page du fond 85° → 0° entre les images 1 et 60.

## Out of scope

- Feuille cuite dans Blender, verso blanc, nouveau bake ou nouveau rendu Cycles.
- Ombres d'une scène sur l'autre pendant le tour, GTAO sur les deux scènes.
- Courbure de la feuille (elle reste rigide).
- Son, retour haptique.
- Changement des textes, des cartes, de la navigation par marque-pages.
- Nouvelles images de repli.

## Further notes

- Un défaut connu à surveiller : Enquêter a un trou (la lune) à travers `SheetBack`,
  `BlockBack` et `CoverBack`. Masquer son bloc au début du tour peut se voir à travers
  le calque de la lune ; à juger sur capture.
- Les sous-phases (0,25 ; 0,9) et la longueur de la zone (1 écran) sont des constantes
  réglables du module de calcul.
