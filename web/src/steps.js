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
};

function castShadow(light, half) {
  light.castShadow = true;
  light.shadow.mapSize.set(2048, 2048);
  Object.assign(light.shadow.camera, { left: -half, right: half, top: half, bottom: -half, near: 0.05, far: 1.5 });
  light.shadow.bias = -0.0002;
  light.shadow.normalBias = 0.0004;
  light.shadow.radius = 3;
}
