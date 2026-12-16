// Calcul du tourne-page entre deux étapes, sans three.js (testé par node --test web/test/).
// La feuille qui tourne : recto = page du fond de l'étape sortante, verso = page du bas
// de l'étape entrante. Angles en radians ; temps en secondes d'animation.

// Courbe de la page du fond d'une étape, échantillonnée au chargement : angles (valeur
// absolue) décroissants de l'angle fermé (85° à l'image 1) à 0 (ouverte, image 60).
// On garde la partie qui descend, jusqu'au premier angle nul.
export function backCurve(times, angles) {
  const open = angles.findIndex((a) => a <= 1e-3);   // ~0,06° : tolère un léger reste d'échantillonnage
  const end = open < 0 ? angles.length : open + 1;
  return {
    times: times.slice(0, end),
    angles: angles.slice(0, end),
    tStart: times[0],
    tOpen: times[end - 1],
    max: angles[0],
  };
}

// Temps où la page du fond atteint l'angle a : début au-delà de l'angle fermé,
// ouverture en dessous de 0
export function timeAtAngle(curve, a) {
  const { times, angles } = curve;
  if (a >= angles[0]) return times[0];
  if (a <= angles.at(-1)) return times.at(-1);
  let lo = 0, hi = angles.length - 1;          // angles[lo] > a ≥ angles[hi]
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (angles[mid] > a) lo = mid; else hi = mid;
  }
  const k = (angles[lo] - a) / (angles[lo] - angles[hi]);
  return times[lo] + k * (times[hi] - times[lo]);
}

// Réglages de la zone de tour (progression s de 0 à 1 sur une hauteur d'écran) :
// fold = fin du repli (page du fond debout, l'étape sortante rejoue ses images 120 → 60),
// aoBack = début du retour du GTAO, flat = angle de la feuille posée à plat
// (90° + les 10° dont la page du fond dépasse la verticale).
export const TURN = { fold: 0.25, aoBack: 0.9, flat: (100 * Math.PI) / 180 };

const clamp01 = (x) => Math.min(1, Math.max(0, x));
const smooth = (x) => x * x * (3 - 2 * x);

// État du tour à la progression s, entre l'étape sortante (courbe out) et l'entrante
// (courbe inc) ; tEnd = dernière image de la timeline (120 / 24 s).
//   phi  : angle de la feuille (page du fond de la sortante), 0 debout → flat à plat
//   theta: angle de la page du fond de l'entrante par rapport à sa page du bas
//   tOut, tIn : temps d'animation de chaque étape
//   mix  : poids de l'entrante pour la caméra, le fond et le post-traitement
//   ao   : intensité du GTAO
export function turnState(s, out, inc, tEnd) {
  s = clamp01(s);
  const fall = s <= TURN.fold ? 0 : smooth((s - TURN.fold) / (1 - TURN.fold));
  const phi = fall * TURN.flat;
  const theta = TURN.flat - phi;
  const tOut = s <= TURN.fold
    ? tEnd + (out.tOpen - tEnd) * (s / TURN.fold)
    : timeAtAngle(out, phi);
  const tIn = timeAtAngle(inc, theta);
  const ao = s <= TURN.fold ? 1 - s / TURN.fold
    : s >= TURN.aoBack ? (s - TURN.aoBack) / (1 - TURN.aoBack) : 0;
  return { phi, theta, tOut, tIn, mix: fall, ao };
}
