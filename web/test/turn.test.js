// Calcul du tourne-page : node --test web/test/
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { backCurve, timeAtAngle } from '../src/turn.js';

const deg = (d) => (d * Math.PI) / 180;
const close = (a, b, eps = 1e-6) => assert.ok(Math.abs(a - b) < eps, `${a} ≠ ${b}`);

// Page du fond linéaire : 85° à t = 0, 0° à t = 2,5 s, puis immobile
function linearCurve() {
  const times = [], angles = [];
  for (let i = 0; i <= 50; i++) {
    const t = i * 0.1;
    times.push(t);
    angles.push(t < 2.5 ? deg(85) * (1 - t / 2.5) : 0);
  }
  return backCurve(times, angles);
}

test('la courbe de page du fond garde son début, son ouverture et son angle fermé', () => {
  const c = linearCurve();
  close(c.tStart, 0);
  close(c.tOpen, 2.5);
  close(c.max, deg(85));
});

test("le temps d'un angle de page du fond s'interpole sur la courbe", () => {
  const c = linearCurve();
  close(timeAtAngle(c, deg(42.5)), 1.25);
  close(timeAtAngle(c, deg(85)), 0);
  close(timeAtAngle(c, 0), 2.5);
});

test("au-delà de l'angle fermé, le temps reste au début ; sous 0, à l'ouverture", () => {
  const c = linearCurve();
  close(timeAtAngle(c, deg(100)), 0);
  close(timeAtAngle(c, deg(-5)), 2.5);
});

// ------------------------------------------------------------ état du tour
import { turnState, TURN } from '../src/turn.js';

const T_END = 5;
const at = (s) => turnState(s, linearCurve(), linearCurve(), T_END);
const leafMid = TURN.fold + (1 - TURN.fold) / 2;   // milieu de la chute : φ = 50°

test('la feuille tourne de 0° à 100° (posée à plat)', () => {
  close(TURN.flat, deg(100));
  close(at(0).phi, 0);
  close(at(1).phi, deg(100));
  close(at(leafMid).phi, deg(50));
});

test('pendant le repli, la page du fond reste debout', () => {
  close(at(TURN.fold / 2).phi, 0);
  close(at(TURN.fold).phi, 0);
});

test('φ ne redescend jamais quand on avance dans la zone', () => {
  let prev = -1;
  for (let i = 0; i <= 200; i++) {
    const { phi } = at(i / 200);
    assert.ok(phi >= prev, `φ recule à s = ${i / 200}`);
    prev = phi;
  }
});

test("l'étape sortante rejoue ses images 120 → 60 pendant le repli", () => {
  close(at(0).tOut, T_END);
  close(at(TURN.fold / 2).tOut, (T_END + 2.5) / 2);
  close(at(TURN.fold).tOut, 2.5);
});

test("pendant la chute, l'étape sortante suit sa page du fond, puis reste à l'image 1", () => {
  close(at(leafMid).tOut, 2.5 * (1 - 50 / 85));
  close(at(1).tOut, 0);
});

test("l'étape entrante garde le reste de l'angle : θ = 100° − φ", () => {
  close(at(leafMid).theta, deg(50));
  close(at(0).theta, deg(100));
  close(at(1).theta, 0);
});

test("l'étape entrante reste à l'image 1 tant que θ ≥ 85°, puis suit sa page du fond", () => {
  close(at(0).tIn, 0);
  close(at(TURN.fold + 0.02).tIn, 0);
  close(at(leafMid).tIn, 2.5 * (1 - 50 / 85));
  close(at(1).tIn, 2.5);
});

test('caméra, fond et post passent de la sortante à la entrante avec la feuille', () => {
  close(at(TURN.fold).mix, 0);
  close(at(leafMid).mix, 0.5);
  close(at(1).mix, 1);
});

test("le GTAO s'efface pendant le repli et revient en fin de chute", () => {
  close(at(0).ao, 1);
  close(at(TURN.fold / 2).ao, 0.5);
  close(at(leafMid).ao, 0);
  close(at(TURN.aoBack).ao, 0);
  close(at(1).ao, 1);
});

test('hors de la zone, la progression est bornée', () => {
  assert.deepEqual(at(-0.3), at(0));
  assert.deepEqual(at(1.7), at(1));
});

test("chaque étape suit sa propre courbe : la sortante et l'entrante ne s'échangent pas", () => {
  // entrante plus rapide : 85° → 0 en 2 s
  const times = [], angles = [];
  for (let i = 0; i <= 50; i++) {
    const t = i * 0.1;
    times.push(t);
    angles.push(t < 2 ? deg(85) * (1 - t / 2) : 0);
  }
  const st = turnState(leafMid, linearCurve(), backCurve(times, angles), T_END);
  close(st.tOut, 2.5 * (1 - 50 / 85));
  close(st.tIn, 2 * (1 - 50 / 85));
  close(turnState(1, linearCurve(), backCurve(times, angles), T_END).tIn, 2);
});
