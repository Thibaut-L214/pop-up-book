// Une entrée par étape du livre : sujet de la mise au point, réglages de l'image,
// lumières (recréées en JS) et effets pilotés par le temps de l'animation.
// GLB et image de repli suivent le nom de l'étape : assets/<etape>.glb, assets/<etape>_poster.webp.
// Les timelines reprennent les scripts build_<etape>.py (24 fps, 120 images) : une clé de
// lumière ou d'émission changée côté Blender se recopie ici (elles ne sont pas dans le GLB).

import * as THREE from 'three';

const FPS = 24;
export const T_END = 120 / FPS;
const f = (frame) => frame / FPS;

// Repère Blender (Z haut) → three.js (Y haut)
const b2t = (x, y, z) => new THREE.Vector3(x, z, -y);

export const smoothstep = (a, b, x) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};

// Réglage par paramètre d'URL (?moon=5), sinon valeur par défaut
export const num = (params, name, fallback) => Number(params.get(name) ?? fallback);

export const STEPS = {
  // ---------------------------------------------------------------- 0. Couverture : le livre fermé
  couverture: {
    focus: 'FocusCover',
    tilt: 2.5,
    still: 0,                      // prefers-reduced-motion : on garde le livre fermé
    endAt: 0.97,                   // la descente de caméra s'achève juste avant la coupe vers l'étape 1
    background: 0x020306,
    setup({ scene, root, params, camera }) {
      // Lampe de bureau rasante depuis l'avant-gauche ; s'éteint à la fin
      const lamp = deskLamp(scene, { angle: 16, penumbra: 0.8, pos: [-0.56, -0.34, 0.24], target: b2t(0.0, -0.12, 0.02) });
      const lampMax = num(params, 'lamp', 6);

      // Même lune et même ciel que l'étape 1, qui montent quand la lampe s'éteint
      const night = nightLights(scene, params, 0.3);
      const nightMax = night.map((l) => l.intensity);
      const nightFloor = [0.15, 0.25, 0.25];     // lune, ciel, hémisphère : part allumée au début

      // Titre et menu HTML posés sur la couverture et sous les marque-pages
      const overlay = document.querySelector('.cover-overlay');
      const title = overlay.querySelector('.cover-title');
      const hint = overlay.querySelector('.cover-hint');
      const items = [...overlay.querySelectorAll('.cover-nav li')];
      const center = root.getObjectByName('CoverCenter');
      const tabs = items.map((_, i) => root.getObjectByName(`TabAnchor${i}`));
      const nav = overlay.querySelector('.cover-nav');
      const v = new THREE.Vector3();
      const place = (el, obj, w, h) => {
        obj.getWorldPosition(v).project(camera);
        el.style.setProperty('--x', `${((v.x + 1) / 2) * w}px`);
        el.style.setProperty('--y', `${((1 - v.y) / 2) * h}px`);
      };
      // interactive : liens masqués aussi pour le clavier (hors de l'ordre de tabulation) ;
      // le titre ne fait que s'effacer, le <h1> reste lisible par les lecteurs d'écran
      const fade = (el, o, interactive = false) => {
        el.style.opacity = o;
        if (interactive) el.style.visibility = o < 0.02 ? 'hidden' : 'visible';
      };

      // w, h : taille de la scène, lue par main.js avant toute écriture de style
      return (t, w, h) => {
        lamp.intensity = lampMax * (1 - smoothstep(f(85), f(115), t));
        const dark = smoothstep(f(60), f(115), t);
        night.forEach((l, i) => { l.intensity = nightMax[i] * (nightFloor[i] + (1 - nightFloor[i]) * dark); });

        place(title, center, w, h);
        items.forEach((li, i) => place(li, tabs[i], w, h));
        fade(title, 1 - smoothstep(f(22), f(42), t));
        fade(nav, 1 - smoothstep(f(18), f(34), t), true);
        fade(hint, 1 - smoothstep(f(4), f(16), t));
      };
    },
  },

  // ---------------------------------------------------------------- 1. Enquêter : la nuit
  enqueter: {
    focus: 'FocusDoor',
    tilt: 4,
    background: 0x04060c,
    setup({ scene, root, params }) {
      nightLights(scene, params, 0.22);

      // Lumière chaude dans le hangar, accrochée au pivot animé
      const warm = new THREE.PointLight(0xff7324, 0, 0.5, 2);
      warm.castShadow = true;
      warm.shadow.mapSize.set(512, 512);
      warm.shadow.camera.near = 0.002;
      warm.shadow.camera.far = 0.5;
      warm.shadow.bias = -0.0004;
      warm.shadow.radius = 4;
      root.getObjectByName('InteriorWarmAnchor').add(warm);
      const warmMax = num(params, 'warm', 0.25);

      root.getObjectByName('Vellum').castShadow = false;
      const vellum = glow(root, 'Vellum', 0xbfd4ff);

      const door = root.getObjectByName('Door');
      door.material = door.material.clone();
      door.material.emissive.set(0xff7a2a);

      return (t) => {
        vellum.emissiveIntensity = 0.7 * smoothstep(f(1), f(60), t);
        const on = smoothstep(f(86), f(104), t);
        warm.intensity = warmMax * on;
        door.material.emissiveIntensity = 0.3 * on;
      };
    },
  },

  // ---------------------------------------------------------------- 2. Révéler : l'aube
  reveler: {
    focus: 'FocusNews',
    tilt: 2.2,
    background: 0x0b0a10,
    setup({ scene, root, params }) {
      const target = b2t(0, -0.05, 0.07);

      // Soleil levant : spot rasant depuis la gauche, un peu de face
      const key = new THREE.SpotLight(0xffb27a, 0, 0, THREE.MathUtils.degToRad(18), 0.9, 2);
      fromDir(key, [0.86, 0.26, -0.44], target);
      castShadow(key, { near: 0.2, far: 1.2 });
      scene.add(key, key.target);
      const keyMax = num(params, 'key', 3);

      const fill = new THREE.DirectionalLight(0x9db0ff, num(params, 'fill', 0.55));
      aim(fill, [0.10, -0.30, 0.35], target);
      const bounce = new THREE.DirectionalLight(0xffc08c, num(params, 'bounce', 0.35));
      aim(bounce, [0.30, -0.10, 0.06], target);
      scene.add(fill, fill.target, bounce, bounce.target,
        new THREE.HemisphereLight(0x8090c0, 0x2a1a0c, num(params, 'hemi', 0.3)));

      const tv = glow(root, 'TvScreen', 0xc8d4ee);
      const phone = glow(root, 'PhoneScreen1', 0x8b9bff);

      return (t) => {
        // l'aube monte avec le soleil de papier
        const dawn = 0.25 + 0.10 * smoothstep(f(1), f(55), t) + 0.65 * smoothstep(f(55), f(100), t);
        key.intensity = keyMax * dawn;
        tv.emissiveIntensity = 0.35 * smoothstep(f(75), f(95), t);
        phone.emissiveIntensity = 0.6 * smoothstep(f(90), f(105), t);
      };
    },
  },

  // ---------------------------------------------------------------- 3. Mobiliser : plein jour
  mobiliser: {
    focus: 'FocusCrowd',
    endAt: 0.4,                    // quatre cartes : dépliée, comme ailleurs, à la deuxième
    tilt: 2.5,
    background: 0x2a2f38,
    setup({ scene, params }) {
      // Soleil franc depuis l'avant-gauche : les ombres tombent sur la page du fond
      daylight(scene, params, {
        sun: { color: 0xfff0d8, dir: [0.45, 0.50, -0.74] },
        fill: { color: 0xd2e0ff, pos: [0.05, -0.32, 0.38], max: 1.2 },
        hemi: { sky: 0xdfe8ff, ground: 0x6a5030 },
      });
    },
  },

  // ---------------------------------------------------------------- 4. Négocier : lumière de bureau
  negocier: {
    focus: 'FocusTable',
    tilt: 2.2,
    background: 0x2c2e33,
    setup({ scene, params }) {
      // Soleil neutre depuis la droite : relief des tours, ombres sur la page du fond
      daylight(scene, params, {
        sun: { color: 0xfff6ea, dir: [-0.74, 0.36, -0.57] },
        fill: { color: 0xeaf0ff, pos: [-0.18, -0.30, 0.34], max: 1.1 },
        hemi: { sky: 0xe6ecf5, ground: 0x5a4a38 },
      });
    },
  },

  // ---------------------------------------------------------------- 5. Changer la loi : plein midi
  legiferer: {
    focus: 'FocusHemicycle',
    tilt: 2.2,
    background: 0x2d2c2b,
    setup({ scene, params }) {
      // Soleil chaud depuis l'avant-gauche, haut : ombres des gradins sur la page
      daylight(scene, params, {
        sun: { color: 0xffeccc, dir: [0.50, 0.45, -0.74] },
        fill: { color: 0xdce6ff, pos: [0.12, -0.30, 0.36], max: 1.1 },
        hemi: { sky: 0xe8ecf5, ground: 0x6a5030 },
      });
    },
  },

  // ---------------------------------------------------------------- Don : la page encore blanche
  don: {
    focus: 'FocusPage',
    tilt: 2,
    endAt: 0.6,                    // le tracé est fini avant la carte du don
    bloom: 0.06,                   // la feuille blanche sous la lampe ne doit pas baver sur le tracé
    background: 0x020306,
    setup({ scene, params }) {
      // La lampe de bureau de la couverture, rallumée ; nuit froide autour
      const lamp = deskLamp(scene, { angle: 19, penumbra: 1.0, pos: [-0.42, -0.40, 0.36], target: b2t(0.0, 0.0, 0.11) });
      lamp.intensity = num(params, 'lamp', 4.5);
      const fill = new THREE.DirectionalLight(0x5c80f2, num(params, 'fill', 0.4));
      aim(fill, [0.30, -0.22, 0.30], b2t(0, -0.05, 0.05));
      scene.add(fill, fill.target,
        new THREE.HemisphereLight(0x3550a0, 0x140c06, num(params, 'hemi', 0.25)));
    },
  },
};

// ---------------------------------------------------------------- lumières

// Lumière posée en pos (repère Blender), visant target
function aim(light, pos, target) {
  light.position.copy(b2t(...pos));
  light.target.position.copy(target);
}

// Lumière venant de la direction dir (sens de propagation, repère Blender), visant target
function fromDir(light, dir, target, dist = 0.6) {
  light.position.copy(target).addScaledVector(b2t(...dir).normalize(), -dist);
  light.target.position.copy(target);
}

// half : demi-côté du cadre d'ombre d'une lumière directionnelle (m)
function castShadow(light, { half, near = 0.05, far = 1.5, radius = 3 }) {
  light.castShadow = true;
  light.shadow.mapSize.set(2048, 2048);
  Object.assign(light.shadow.camera, { near, far });
  if (half) Object.assign(light.shadow.camera, { left: -half, right: half, top: half, bottom: -half });
  light.shadow.bias = -0.0002;
  light.shadow.normalBias = 0.0004;
  light.shadow.radius = radius;
}

// La nuit de l'étape 1 (lune, ciel, hémisphère), reprise par la couverture
function nightLights(scene, params, shadowHalf) {
  const target = b2t(0, -0.06, 0.03);
  // Lune : haute, derrière à droite (même direction que le Sun de Blender)
  const moon = new THREE.DirectionalLight(0xa9c4ff, num(params, 'moon', 7));
  fromDir(moon, [-0.30, -0.33, -0.89], target);
  castShadow(moon, { half: shadowHalf });
  const fill = new THREE.DirectionalLight(0x9fb0d8, num(params, 'fill', 1.9));
  aim(fill, [-0.30, -0.22, 0.30], target);
  const hemi = new THREE.HemisphereLight(0x7186b8, 0x2a1a0c, num(params, 'hemi', 0.5));
  scene.add(moon, moon.target, fill, fill.target, hemi);
  return [moon, fill, hemi];
}

// Plein jour (étapes 3 à 5) : soleil franc qui porte les ombres, ciel diffus, hémisphère
function daylight(scene, params, { sun, fill, hemi }) {
  const target = b2t(0, -0.05, 0.05);
  const sunLight = new THREE.DirectionalLight(sun.color, num(params, 'sun', 4));
  fromDir(sunLight, sun.dir, target);
  castShadow(sunLight, { half: 0.25, radius: 5 });
  const fillLight = new THREE.DirectionalLight(fill.color, num(params, 'fill', fill.max));
  aim(fillLight, fill.pos, target);
  scene.add(sunLight, sunLight.target, fillLight, fillLight.target,
    new THREE.HemisphereLight(hemi.sky, hemi.ground, num(params, 'hemi', 0.7)));
}

// Lampe de bureau de la couverture et de la page don : spot chaud, ombre douce ;
// éteinte à la création (intensité posée par l'étape). angle en degrés.
function deskLamp(scene, { angle, penumbra, pos, target }) {
  const lamp = new THREE.SpotLight(0xffc48a, 0, 0, THREE.MathUtils.degToRad(angle), penumbra, 2);
  aim(lamp, pos, target);
  castShadow(lamp, { near: 0.2, radius: 4 });
  scene.add(lamp, lamp.target);
  return lamp;
}

// Pièce rétroéclairée (calque, écran) : bake_export la sort déjà avec emissiveMap = map
function glow(root, name, color) {
  const m = root.getObjectByName(name).material;
  m.emissive.set(color);
  return m;
}
