// Une entrée par étape du livre : GLB, image de repli, sujet de la mise au point,
// lumières (recréées en JS) et effets pilotés par le temps de l'animation.
// Les timelines reprennent les scripts build_<etape>.py (24 fps, 120 images).

import * as THREE from 'three';

const FPS = 24;
export const T_END = 120 / FPS;
const f = (frame) => frame / FPS;

// Repère Blender (Z haut) → three.js (Y haut)
export const b2t = (x, y, z) => new THREE.Vector3(x, z, -y);

export const smoothstep = (a, b, x) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};

const num = (params, name, fallback) => Number(params.get(name) ?? fallback);

export const STEPS = {
  // ---------------------------------------------------------------- 0. Couverture : le livre fermé
  couverture: {
    glb: 'assets/couverture.glb',
    poster: 'assets/couverture_poster.webp',
    focus: 'FocusCover',
    tilt: 2.5,
    still: 0,                      // prefers-reduced-motion : on garde le livre fermé
    endAt: 0.97,                   // la descente de caméra s'achève pendant le fondu de sortie
    background: 0x020306,
    setup({ scene, root, params, camera, stage }) {
      // Lampe de bureau : spot chaud et rasant depuis l'avant-gauche ; s'éteint à la fin
      const lamp = new THREE.SpotLight(0xffc48a, 0, 0, THREE.MathUtils.degToRad(16), 0.8, 2);
      lamp.position.copy(b2t(-0.56, -0.34, 0.24));
      lamp.target.position.copy(b2t(0.0, -0.12, 0.02));
      lamp.castShadow = true;
      lamp.shadow.mapSize.set(2048, 2048);
      lamp.shadow.camera.near = 0.2;
      lamp.shadow.camera.far = 1.5;
      lamp.shadow.bias = -0.0002;
      lamp.shadow.normalBias = 0.0004;
      lamp.shadow.radius = 4;
      scene.add(lamp, lamp.target);
      const lampMax = num(params, 'lamp', 6);

      // Même lune et même ciel que l'étape 1, qui montent quand la lampe s'éteint
      const target = b2t(0, -0.06, 0.03);
      const moon = new THREE.DirectionalLight(0xa9c4ff, 0);
      moon.position.copy(target).addScaledVector(b2t(-0.30, -0.33, -0.89).normalize(), -0.6);
      moon.target.position.copy(target);
      castShadow(moon, 0.3);
      const fill = new THREE.DirectionalLight(0x9fb0d8, 0);
      fill.position.copy(b2t(-0.30, -0.22, 0.30));
      fill.target.position.copy(target);
      const hemi = new THREE.HemisphereLight(0x7186b8, 0x2a1a0c, 0);
      scene.add(moon, moon.target, fill, fill.target, hemi);

      // Titre et menu HTML posés sur la couverture et sous les marque-pages
      const overlay = document.querySelector('.cover-overlay');
      const title = overlay.querySelector('.cover-title');
      const hint = overlay.querySelector('.cover-hint');
      const items = [...overlay.querySelectorAll('.cover-nav li')];
      const center = root.getObjectByName('CoverCenter');
      const tabs = items.map((_, i) => root.getObjectByName(`TabAnchor${i}`));
      const nav = overlay.querySelector('.cover-nav');
      const v = new THREE.Vector3();
      let w = 1, h = 1;                // taille de la scène, lue une fois par image (avant les écritures)
      const place = (el, obj) => {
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

      return (t) => {
        const lampOn = 1 - smoothstep(f(85), f(115), t);
        const night = smoothstep(f(60), f(115), t);
        lamp.intensity = lampMax * lampOn;
        moon.intensity = num(params, 'moon', 7) * (0.15 + 0.85 * night);
        fill.intensity = num(params, 'fill', 1.9) * (0.25 + 0.75 * night);
        hemi.intensity = num(params, 'hemi', 0.5) * (0.25 + 0.75 * night);

        w = stage.clientWidth;
        h = stage.clientHeight;
        place(title, center);
        items.forEach((li, i) => place(li, tabs[i]));
        fade(title, 1 - smoothstep(f(22), f(42), t));
        fade(nav, 1 - smoothstep(f(18), f(34), t), true);
        fade(hint, 1 - smoothstep(f(4), f(16), t));
      };
    },
  },

  // ---------------------------------------------------------------- 1. Enquêter : la nuit
  enqueter: {
    glb: 'assets/enqueter.glb',
    poster: 'assets/enqueter_poster.webp',
    focus: 'FocusDoor',
    tilt: 4,
    background: 0x04060c,
    setup({ scene, root, params }) {
      const target = b2t(0, -0.06, 0.03);

      // Lune : haute, derrière à droite (même direction que le Sun de Blender)
      const moon = new THREE.DirectionalLight(0xa9c4ff, num(params, 'moon', 7));
      moon.position.copy(target).addScaledVector(b2t(-0.30, -0.33, -0.89).normalize(), -0.6);
      moon.target.position.copy(target);
      castShadow(moon, 0.22);
      scene.add(moon, moon.target);

      const fill = new THREE.DirectionalLight(0x9fb0d8, num(params, 'fill', 1.9));
      fill.position.copy(b2t(-0.30, -0.22, 0.30));
      fill.target.position.copy(target);
      scene.add(fill, fill.target, new THREE.HemisphereLight(0x7186b8, 0x2a1a0c, num(params, 'hemi', 0.5)));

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

      const vellum = root.getObjectByName('Vellum');
      vellum.castShadow = false;
      vellum.material.emissive.set(0xbfd4ff);
      vellum.material.emissiveMap = vellum.material.map;

      const door = root.getObjectByName('Door');
      door.material = door.material.clone();
      door.material.emissive.set(0xff7a2a);

      return (t) => {
        vellum.material.emissiveIntensity = 0.7 * smoothstep(f(1), f(60), t);
        const on = smoothstep(f(86), f(104), t);
        warm.intensity = warmMax * on;
        door.material.emissiveIntensity = 0.3 * on;
      };
    },
  },

  // ---------------------------------------------------------------- 2. Révéler : l'aube
  reveler: {
    glb: 'assets/reveler.glb',
    poster: 'assets/reveler_poster.webp',
    focus: 'FocusNews',
    tilt: 2.2,
    background: 0x0b0a10,
    setup({ scene, root, params }) {
      const target = b2t(0, -0.05, 0.07);

      // Soleil levant : spot rasant depuis la gauche, un peu de face
      const key = new THREE.SpotLight(0xffb27a, 0, 0, THREE.MathUtils.degToRad(18), 0.9, 2);
      key.position.copy(target).addScaledVector(b2t(0.86, 0.26, -0.44).normalize(), -0.6);
      key.target.position.copy(target);
      key.castShadow = true;
      key.shadow.mapSize.set(2048, 2048);
      key.shadow.camera.near = 0.2;
      key.shadow.camera.far = 1.2;
      key.shadow.bias = -0.0002;
      key.shadow.normalBias = 0.0004;
      key.shadow.radius = 3;
      scene.add(key, key.target);
      const keyMax = num(params, 'key', 3);

      const fill = new THREE.DirectionalLight(0x9db0ff, num(params, 'fill', 0.55));
      fill.position.copy(b2t(0.10, -0.30, 0.35));
      fill.target.position.copy(target);
      const bounce = new THREE.DirectionalLight(0xffc08c, num(params, 'bounce', 0.35));
      bounce.position.copy(b2t(0.30, -0.10, 0.06));
      bounce.target.position.copy(target);
      scene.add(fill, fill.target, bounce, bounce.target,
        new THREE.HemisphereLight(0x8090c0, 0x2a1a0c, num(params, 'hemi', 0.3)));

      const glow = (name, color) => {
        const m = root.getObjectByName(name).material;
        m.emissive.set(color);
        m.emissiveMap = m.map;
        return m;
      };
      const tv = glow('TvScreen', 0xc8d4ee);
      const phone = glow('PhoneScreen1', 0x8b9bff);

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
    glb: 'assets/mobiliser.glb',
    poster: 'assets/mobiliser_poster.webp',
    focus: 'FocusCrowd',
    tilt: 2.5,
    background: 0x2a2f38,
    setup({ scene, params }) {
      const target = b2t(0, -0.05, 0.05);
      // Soleil franc depuis l'avant-gauche : les ombres tombent sur la page du fond
      const sun = new THREE.DirectionalLight(0xfff0d8, num(params, 'sun', 4));
      sun.position.copy(target).addScaledVector(b2t(0.45, 0.50, -0.74).normalize(), -0.6);
      sun.target.position.copy(target);
      castShadow(sun, 0.25);
      sun.shadow.radius = 5;
      const fill = new THREE.DirectionalLight(0xd2e0ff, num(params, 'fill', 1.2));
      fill.position.copy(b2t(0.05, -0.32, 0.38));
      fill.target.position.copy(target);
      scene.add(sun, sun.target, fill, fill.target,
        new THREE.HemisphereLight(0xdfe8ff, 0x6a5030, num(params, 'hemi', 0.7)));
      return () => {};
    },
  },

  // ---------------------------------------------------------------- 4. Négocier : lumière de bureau
  negocier: {
    glb: 'assets/negocier.glb',
    poster: 'assets/negocier_poster.webp',
    focus: 'FocusTable',
    tilt: 2.2,
    background: 0x2c2e33,
    setup({ scene, params }) {
      const target = b2t(0, -0.05, 0.05);
      // Soleil neutre depuis la droite : relief des tours, ombres sur la page du fond
      const sun = new THREE.DirectionalLight(0xfff6ea, num(params, 'sun', 4));
      sun.position.copy(target).addScaledVector(b2t(-0.74, 0.36, -0.57).normalize(), -0.6);
      sun.target.position.copy(target);
      castShadow(sun, 0.25);
      sun.shadow.radius = 5;
      const fill = new THREE.DirectionalLight(0xeaf0ff, num(params, 'fill', 1.1));
      fill.position.copy(b2t(-0.18, -0.30, 0.34));
      fill.target.position.copy(target);
      scene.add(sun, sun.target, fill, fill.target,
        new THREE.HemisphereLight(0xe6ecf5, 0x5a4a38, num(params, 'hemi', 0.7)));
      return () => {};
    },
  },

  // ---------------------------------------------------------------- 5. Changer la loi : plein midi
  legiferer: {
    glb: 'assets/legiferer.glb',
    poster: 'assets/legiferer_poster.webp',
    focus: 'FocusHemicycle',
    tilt: 2.2,
    background: 0x2d2c2b,
    setup({ scene, params }) {
      const target = b2t(0, -0.05, 0.05);
      // Soleil chaud depuis l'avant-gauche, haut : ombres des gradins sur la page
      const sun = new THREE.DirectionalLight(0xffeccc, num(params, 'sun', 4));
      sun.position.copy(target).addScaledVector(b2t(0.50, 0.45, -0.74).normalize(), -0.6);
      sun.target.position.copy(target);
      castShadow(sun, 0.25);
      sun.shadow.radius = 5;
      const fill = new THREE.DirectionalLight(0xdce6ff, num(params, 'fill', 1.1));
      fill.position.copy(b2t(0.12, -0.30, 0.36));
      fill.target.position.copy(target);
      scene.add(sun, sun.target, fill, fill.target,
        new THREE.HemisphereLight(0xe8ecf5, 0x6a5030, num(params, 'hemi', 0.7)));
      return () => {};
    },
  },

  // ---------------------------------------------------------------- Don : la page encore blanche
  don: {
    glb: 'assets/don.glb',
    poster: 'assets/don_poster.webp',
    focus: 'FocusPage',
    tilt: 2,
    endAt: 0.6,                    // le tracé est fini avant la carte du don
    fadeOut: false,                // dernière section : la scène reste sous le bouton
    bloom: 0.06,                   // la feuille blanche sous la lampe ne doit pas baver sur le tracé
    background: 0x020306,
    setup({ scene, params }) {
      // La lampe de bureau de la couverture, rallumée ; nuit froide autour
      const lamp = new THREE.SpotLight(0xffc48a, num(params, 'lamp', 4.5), 0, THREE.MathUtils.degToRad(19), 1.0, 2);
      lamp.position.copy(b2t(-0.42, -0.40, 0.36));
      lamp.target.position.copy(b2t(0.0, 0.0, 0.11));
      lamp.castShadow = true;
      lamp.shadow.mapSize.set(2048, 2048);
      lamp.shadow.camera.near = 0.2;
      lamp.shadow.camera.far = 1.5;
      lamp.shadow.bias = -0.0002;
      lamp.shadow.normalBias = 0.0004;
      lamp.shadow.radius = 4;
      const fill = new THREE.DirectionalLight(0x5c80f2, num(params, 'fill', 0.4));
      fill.position.copy(b2t(0.30, -0.22, 0.30));
      fill.target.position.copy(b2t(0, -0.05, 0.05));
      scene.add(lamp, lamp.target, fill, fill.target,
        new THREE.HemisphereLight(0x3550a0, 0x140c06, num(params, 'hemi', 0.25)));
      return () => {};
    },
  },
};

function castShadow(light, half) {
  light.castShadow = true;
  light.shadow.mapSize.set(2048, 2048);
  Object.assign(light.shadow.camera, { left: -half, right: half, top: half, bottom: -half, near: 0.05, far: 1.5 });
  light.shadow.bias = -0.0002;
  light.shadow.normalBias = 0.0004;
  light.shadow.radius = 3;
}
