// Étape 1 « Enquêter » : le GLB cuit dans Blender, déplié par le scroll.
// Le temps de l'animation (0 → T_END s) suit la progression dans la section .scrolly.

import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { GTAOPass } from 'three/addons/postprocessing/GTAOPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { HorizontalTiltShiftShader } from 'three/addons/shaders/HorizontalTiltShiftShader.js';
import { VerticalTiltShiftShader } from 'three/addons/shaders/VerticalTiltShiftShader.js';

// Timeline de build_enqueter.py (24 fps)
const FPS = 24;
const T_END = 120 / FPS;
const MOON_ON = [1 / FPS, 60 / FPS];       // calque de la lune qui s'éclaire
const DOOR_LIGHT = [86 / FPS, 104 / FPS];  // lumière intérieure

// Repère Blender (Z haut) → three.js (Y haut)
const b2t = (x, y, z) => new THREE.Vector3(x, z, -y);

const params = new URLSearchParams(location.search);
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
const small = Math.min(innerWidth, innerHeight) < 700;
const lowPower = small || (navigator.hardwareConcurrency || 4) <= 4;

const section = document.querySelector('.scrolly');
const stage = section.querySelector('.stage');
const canvas = section.querySelector('canvas.gl');

const smoothstep = (a, b, x) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};

// ------------------------------------------------------------------ renderer

let renderer;
try {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: false, powerPreference: 'high-performance' });
} catch (e) {
  console.warn('WebGL indisponible, image fixe conservée.', e);
}

if (renderer) start();

async function start() {
  renderer.setPixelRatio(Math.min(devicePixelRatio, lowPower ? 1.5 : 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.AgXToneMapping;
  renderer.toneMappingExposure = Number(params.get('exposure') ?? 1.0);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x04060c);

  const gltf = await new GLTFLoader().loadAsync('assets/enqueter.glb');
  scene.add(gltf.scene);

  const camera = gltf.cameras[0];
  camera.near = 0.005;
  camera.far = 5;
  const baseFov = camera.fov;
  const baseAspect = 9 / 16;

  // Matières : ombres, normal maps un peu renforcées (le bump du papier est très fin)
  const maxAniso = renderer.capabilities.getMaxAnisotropy();
  gltf.scene.traverse((o) => {
    if (!o.isMesh) return;
    o.castShadow = true;
    o.receiveShadow = true;
    const m = o.material;
    if (m.map) m.map.anisotropy = maxAniso;
    if (m.normalMap) m.normalScale.set(1.2, 1.2);
  });

  const vellum = gltf.scene.getObjectByName('Vellum');
  vellum.castShadow = false;
  vellum.material.emissive.set(0xbfd4ff);
  vellum.material.emissiveMap = vellum.material.map;

  const door = gltf.scene.getObjectByName('Door');
  door.material = door.material.clone();
  door.material.emissive.set(0xff7a2a);

  // Table sombre sous le livre
  const table = new THREE.Mesh(
    new THREE.PlaneGeometry(4, 4),
    new THREE.MeshStandardMaterial({ color: 0x040302, roughness: 0.85 }),
  );
  table.rotation.x = -Math.PI / 2;
  table.position.y = -0.0142;
  table.receiveShadow = true;
  scene.add(table);

  // ---------------------------------------------------------------- lumières
  // Lune : haute, derrière à droite (même direction que le Sun de Blender)
  const moonDir = b2t(-0.30, -0.33, -0.89).normalize();
  const target = b2t(0, -0.06, 0.03);
  const moon = new THREE.DirectionalLight(0xa9c4ff, Number(params.get('moon') ?? 7));
  moon.position.copy(target).addScaledVector(moonDir, -0.6);
  moon.target.position.copy(target);
  moon.castShadow = true;
  moon.shadow.mapSize.set(2048, 2048);
  Object.assign(moon.shadow.camera, { left: -0.22, right: 0.22, top: 0.22, bottom: -0.22, near: 0.05, far: 1.5 });
  moon.shadow.bias = -0.0002;
  moon.shadow.normalBias = 0.0004;
  moon.shadow.radius = 3;
  scene.add(moon, moon.target);

  // Ciel de nuit : fill froid côté caméra + ambiance hémisphérique
  const fill = new THREE.DirectionalLight(0x9fb0d8, Number(params.get('fill') ?? 1.9));
  fill.position.copy(b2t(-0.30, -0.22, 0.30));
  fill.target.position.copy(target);
  const hemi = new THREE.HemisphereLight(0x7186b8, 0x2a1a0c, Number(params.get('hemi') ?? 0.5));
  scene.add(fill, fill.target, hemi);

  // Lumière chaude dans le hangar, accrochée au pivot animé
  const warm = new THREE.PointLight(0xff7324, 0, 0.5, 2);
  warm.castShadow = true;
  warm.shadow.mapSize.set(512, 512);
  warm.shadow.camera.near = 0.002;
  warm.shadow.camera.far = 0.5;
  warm.shadow.bias = -0.0004;
  warm.shadow.radius = 4;
  gltf.scene.getObjectByName('InteriorWarmAnchor').add(warm);
  const WARM_MAX = Number(params.get('warm') ?? 0.25);

  // ---------------------------------------------------------------- animation
  // Le scroll pose directement le temps de chaque action (pas de lecture continue) :
  // mixer.setTime() remet à 0 les actions LoopOnce terminées, d'où ce pilotage manuel.
  const mixer = new THREE.AnimationMixer(gltf.scene);
  const actions = gltf.animations.map((clip) => {
    const action = mixer.clipAction(clip);
    action.play();
    return action;
  });
  const seek = (t) => {
    for (const a of actions) a.time = Math.min(t, a.getClip().duration);
    mixer.update(0);
  };

  // ---------------------------------------------------------------- post-traitement
  const composer = new EffectComposer(renderer);
  composer.addPass(new RenderPass(scene, camera));

  let gtao = null;
  if (!lowPower) {
    gtao = new GTAOPass(scene, camera, 1, 1);
    gtao.updateGtaoMaterial({ radius: 0.012, distanceExponent: 1.5, thickness: 0.004, scale: 1.0, samples: 16 });
    gtao.updatePdMaterial({ lumaPhi: 10, depthPhi: 2, normalPhi: 3, radius: 6, rings: 2, samples: 16 });
    gtao.blendIntensity = 1.0;
    composer.addPass(gtao);
  }

  // Profondeur de champ « maquette » : tilt-shift centré sur la porte (BokehPass assombrissait
  // tout et coûte cher sur mobile). Flou proportionnel à l'écart vertical à la ligne de netteté.
  const focusObj = gltf.scene.getObjectByName('FocusDoor');
  const hTilt = new ShaderPass(HorizontalTiltShiftShader);
  const vTilt = new ShaderPass(VerticalTiltShiftShader);
  const TILT = Number(params.get('tilt') ?? 4);
  composer.addPass(hTilt);
  composer.addPass(vTilt);

  const bloom = new UnrealBloomPass(new THREE.Vector2(1, 1), 0.25, 0.4, 0.9);
  composer.addPass(bloom);
  composer.addPass(new OutputPass());

  // Finition film (espace d'affichage) : split-tone, vignettage, grain
  const finish = new ShaderPass({
    uniforms: { tDiffuse: { value: null }, uTime: { value: 0 }, uRes: { value: new THREE.Vector2(1, 1) } },
    vertexShader: /* glsl */`
      varying vec2 vUv;
      void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
    fragmentShader: /* glsl */`
      uniform sampler2D tDiffuse; uniform float uTime; uniform vec2 uRes; varying vec2 vUv;
      float hash(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
      void main() {
        vec4 c = texture2D(tDiffuse, vUv);
        float l = dot(c.rgb, vec3(0.2126, 0.7152, 0.0722));
        c.rgb += (1.0 - l) * (1.0 - l) * vec3(-0.006, 0.002, 0.026) + l * l * vec3(0.02, 0.006, -0.018);
        float r = length((vUv - 0.5) * 2.0) / 1.41421;
        c.rgb *= 1.0 - 0.32 * pow(r, 2.2);
        float g = hash(floor(vUv * uRes / 1.5) + fract(uTime * 7.31) * 97.0) - 0.5;
        c.rgb += g * 0.055 * (0.35 + 2.6 * l * (1.0 - l));
        gl_FragColor = vec4(clamp(c.rgb, 0.0, 1.0), 1.0);
      }`,
  });
  composer.addPass(finish);

  // ---------------------------------------------------------------- taille
  function resize() {
    const w = stage.clientWidth;
    const h = stage.clientHeight;
    renderer.setSize(w, h, false);
    composer.setSize(w, h);
    camera.aspect = w / h;
    // Écran plus étroit que 9:16 : on garde le cadrage horizontal du rendu de référence
    camera.fov = camera.aspect < baseAspect
      ? THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(THREE.MathUtils.degToRad(baseFov) / 2) * baseAspect / camera.aspect))
      : baseFov;
    camera.updateProjectionMatrix();
    const pr = renderer.getPixelRatio();
    finish.uniforms.uRes.value.set(w * pr, h * pr);
    hTilt.uniforms.h.value = TILT / (w * pr);
    vTilt.uniforms.v.value = TILT / (h * pr);
  }
  addEventListener('resize', resize);
  resize();

  // ---------------------------------------------------------------- scroll
  const forced = params.has('t') ? Number(params.get('t')) : null;   // ?t=0..1 pour les captures
  let target01 = reducedMotion ? 1 : 0;
  let current01 = target01;

  function readScroll() {
    if (forced !== null) { target01 = forced; return; }
    if (reducedMotion) { target01 = 1; return; }
    const r = section.getBoundingClientRect();
    const span = r.height - innerHeight;
    target01 = Math.min(1, Math.max(0, -r.top / (span * 0.75)));   // fini aux 3/4 de la section
  }
  addEventListener('scroll', readScroll, { passive: true });
  readScroll();
  current01 = forced ?? target01;

  let visible = true;
  new IntersectionObserver(([e]) => { visible = e.isIntersecting; }, { rootMargin: '200px' }).observe(section);

  const focusPos = new THREE.Vector3();
  const clock = new THREE.Clock();

  function frame() {
    requestAnimationFrame(frame);
    const dt = Math.min(clock.getDelta(), 0.1);
    if (!visible) return;

    current01 += (target01 - current01) * Math.min(1, dt * 6);
    const t = current01 * T_END;
    seek(t);

    const moonGlow = smoothstep(MOON_ON[0], MOON_ON[1], t);
    vellum.material.emissiveIntensity = 0.7 * moonGlow;
    const warmOn = smoothstep(DOOR_LIGHT[0], DOOR_LIGHT[1], t);
    warm.intensity = WARM_MAX * warmOn;
    door.material.emissiveIntensity = 0.3 * warmOn;

    focusObj.getWorldPosition(focusPos).project(camera);
    const r = (focusPos.y + 1) / 2;
    hTilt.uniforms.r.value = r;
    vTilt.uniforms.r.value = r;
    finish.uniforms.uTime.value += dt;

    composer.render(dt);
  }
  frame();
  document.documentElement.classList.add('is-ready');
  window.__popup = { scene, camera, renderer, composer, mixer, warm, moon, fill, hemi, hTilt, vTilt, bloom, gtao, finish };
}
