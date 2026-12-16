# Décisions prises pendant la construction

Écarts et précisions par rapport à `spec.md`, dans l'ordre où ils sont apparus.

## Axe du tour : l'arête des pages, pas la charnière des GLB

La spec faisait tourner la feuille autour de la charnière `BackPagePivot` (centre de la
pliure arrondie). Autour de ce point, la page du fond et la page du bas restent à deux
rayons de pliure d'écart (14 mm) : le verso de l'étape entrante flottait devant le recto.
Le tour se fait donc autour de l'arête où se coupent les plans des deux pages, qui tombe
exactement à l'origine (calcul de `back_frame`, `popup_common.py`). La charnière de chaque
étape est déplacée en conséquence pendant le tour, et remise en place ensuite.

## Plans de coupe pour garder chaque étape de son côté de la feuille

Au début de leur dépliage, plusieurs pièces sont couchées en partie *sous* la page du bas
(jusqu'à 17 mm pour la télé de Révéler). Seule, l'étape les cache dans son bloc de pages ;
pendant le tour, ce bloc est masqué et le dessous de la page du bas devient le côté
lecteur : les pièces traversaient la feuille. Chaque matériau des GLB porte un plan de
coupe (sauf la table) : la sortante ne garde que ce qui est devant la feuille, l'entrante
ce qui est derrière. Hors du tour, le plan est garé hors champ ; il existe toujours, donc
le nombre de plans ne change jamais et aucun shader n'est recompilé au début d'un tour.
`clipShadows` : une partie coupée ne projette pas d'ombre.

## Découpes de la page du fond (lune et étoiles d'Enquêter)

Masqué dès l'entrée dans la zone, le bloc d'Enquêter laissait voir la page suivante à
travers la lune et les étoiles découpées. Deux mesures :
- tant que la feuille est debout (φ = 0, premier quart de la zone), le bloc de la
  sortante reste affiché et l'entrante n'est pas dessinée du tout (elle est cachée
  derrière, et cela économise un rendu) ;
- une fois la feuille en mouvement, le verso de l'entrante est reculé derrière le calque
  collé au dos du recto : `TURN_GAP` = 1,2 mm (feuille du recto 0,4 mm, calque à 0,6 mm,
  puis le verso et sa feuille). La lune garde sa lueur pendant toute la chute (capture
  `?turn=enqueter:0.4`). Un premier réglage à 0,8 mm mettait le verso devant le calque :
  la lune virait au kraft orange dès que la feuille bougeait (relevé par la revue).

## Marges de coupe

- Sortante : garde jusqu'à `TURN_GAP` derrière le recto (sa feuille et le calque).
- Entrante : garde à partir de `TURN_GAP − SHEET_T − 0,1 mm` derrière le recto, juste
  devant le dessous de son verso.
- En fin de zone, l'entrante est soulevée de `TURN_GAP` (1,2 mm) au moment où elle reprend
  seule : saut invisible à l'écran.

## Lissage aux bords de la zone

La progression lissée s'arrêtait net quand le scroll sortait de la zone plus vite que le
lissage : la feuille disparaissait d'un coup. Le tour en cours finit maintenant sa course
vers 0 ou 1 tant que la section au milieu de l'écran est l'une de ses deux étapes ; à
l'entrée dans la zone, il part du côté de l'étape affichée jusque-là (relevé par la revue,
vérifié par un saut de scroll à travers la zone, dans les deux sens).

## Mesure de fluidité (spec : couper le tour en `lowPower` sous ~30 i/s)

Le panneau navigateur n'était affiché dans aucune fenêtre : le navigateur y bride les
images (~2 i/s), une mesure en images/s ne valait rien. Une première mesure (relire un
pixel du canevas affiché après chaque image) donnait 35 ms en desktop et 9 ms en mobile :
elle était faussée, la relecture du canevas force le navigateur à synchroniser son
affichage et coûte à elle seule ~25 ms. Les requêtes de temps GPU
(`EXT_disjoint_timer_query_webgl2`) sont incohérentes sur ce Mac (ANGLE sur Metal).

Méthode retenue : le débit. 30 images complètes enchaînées sans attendre l'affichage,
une seule synchronisation à la fin, temps moyen par image ; retirer une passe à la fois
donne son coût. Mac du poste de dev, 16 décembre 2026, après passage du GTAO à
demi-définition (voir plus bas) :

| Cas | Une scène | Tour (deux scènes, GTAO coupé) |
|---|---|---|
| Préréglage mobile 375×812, pixel ratio 1,5 (`lowPower`, sans GTAO) | 1,1 ms | 1,8 ms |
| Desktop 1030×1048, pixel ratio 2 (GTAO) | 6,4 à 7,9 ms selon l'étape | 6,9 ms |

`TURN_ON_LOW_POWER` reste à `true`. Limite : ce n'est pas un téléphone ; à revérifier sur
un mobile réel.

## GTAO à demi-définition

Avant : 12,4 ms par image sur Révéler en desktop (2060 × 2096 px), dont GTAO 7,6 ms
(61 %), bloom 1,6, tilt-shift 1,1, mise à jour des ombres 0,3, scène 2. Le GTAO est
maintenant calculé à demi-définition et agrandi au mélange (`post.js`) : 12,6 → 7,3 ms
sur la même image. Écart avec la pleine définition, relu sur la sortie de la chaîne avant
le grain : moyenne 0,03 à 0,1/255 selon l'étape ; quelques pixels (0,2 à 1,2 % au-delà de
2/255) le long des pièces très fines, jusqu'à 51/255 sur les hampes des pancartes de
Mobiliser, soit environ 1 px CSS. Autres pistes écartées : pixel ratio 1,5 (7 ms, mais
toute l'image perd en netteté), bloom et tilt-shift (gains de 1 à 1,6 ms seulement).

## Coupe couverture → Enquêter

La coupe franche est en place (plus de noir) et, depuis, c'est un vrai raccord : la user
story 6 est tenue. Constat d'abord : la couverture finissait sur une page blanche posée
sur la toile bleue, Enquêter commençait sur le kraft avec le hangar replié. Causes mesurées
sur rendus Cycles sans profondeur de champ (image 120 de la couverture, image 1
d'Enquêter) : la couverture rabattue derrière la pliure (bande claire), elle et le dos
toilé qui privaient l'entrebâillement de la lune, et les pièces d'Enquêter absentes du
livre fermé. Corrigé dans les scènes Blender :
- le livre fermé contient la double page d'Enquêter, construite par la même fonction
  (`build_enqueter.build_spread`) et figée dans sa pose de l'image 1 (`folded`) ;
- Enquêter garde la reliure (couverture ouverte, dos) dans la pose finale de la
  couverture, puis la relâche entre ses images 1 et 40 (dos aplati, couverture retombée
  sur la table), sinon le dos restait en bande sombre au pied de la page du fond ;
- même papier de garde au dos du feuillet, mêmes tailles de textures des deux côtés
  (`tex_scale` par objet), et cuisson des pièces figées repliées en pose dépliée (sinon
  la normal map du toit était cuite écrasée, deux fois plus marquée).
Résultat : écart moyen d'environ 1/255 entre les deux images Cycles, indiscernable dans la
page. Coût : le GLB de la couverture passe de 0,3 à 3,1 Mo (la double page qu'il contient
est cuite à pleine taille). Le flou de bascule reste différent (2,5 et 4) : invisible à
la coupe.

## Divers

- Le temps d'animation des sections est maintenant tenu en secondes (`time`), posé
  directement à la première image d'une section (plus de rejeu depuis l'image 0 après un
  saut), lissé ensuite comme avant.
- `window.__popup.redraw()` force un nouveau rendu après un réglage à la main dans la
  console (utile aux captures avec `?turn=`).
- L'entrée `RenderPass.js` de l'importmap est retirée : le module n'est plus chargé.
