// Livre pop-up : une scène three.js par étape, un seul renderer sur une scène fixe.
// Chaque section .scrolly[data-step] pilote le dépliage de son GLB par le scroll ;
// la section qui couvre le milieu de l'écran est l'étape active.

import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { makePost } from './post.js';
import { STEPS, T_END, smoothstep } from './steps.js';

const params = new URLSearchParams(location.search);
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
const small = Math.min(innerWidth, innerHeight) < 700;
const lowPower = small || (navigator.hardwareConcurrency || 4) <= 4;
const forced = params.has('t') ? Number(params.get('t')) : null;   // ?t=0..1 pour les captures

const stage = document.querySelector('.stage');
const canvas = stage.querySelector('canvas.gl');
const poster = stage.querySelector('.poster');

const sections = [...document.querySelectorAll('.scrolly[data-step]')].map((el) => ({
  el,
  name: el.dataset.step,
  step: STEPS[el.dataset.step],
  view: null,          // scène chargée
  loading: null,
  current: reducedMotion ? (STEPS[el.dataset.step].still ?? 1) : 0,
}));

let renderer = null;
try {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: false, powerPreference: 'high-performance' });
} catch (e) {
  console.warn('WebGL indisponible : images fixes.', e);
}
if (renderer) start();
else document.documentElement.classList.add('no-gl');

function start() {
  const pixelRatio = () => Math.min(devicePixelRatio, lowPower ? 1.5 : 2);
  renderer.setPixelRatio(pixelRatio());
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.AgXToneMapping;
  renderer.toneMappingExposure = Number(params.get('exposure') ?? 1.0);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  document.documentElement.classList.add('has-gl');

  const loader = new GLTFLoader();
  const maxAniso = renderer.capabilities.getMaxAnisotropy();
  const post = makePost(renderer, { lowPower, frozenGrain: reducedMotion });

  // Chargement différé : une étape se charge quand elle approche de l'écran
  const io = new IntersectionObserver((entries) => {
    for (const e of entries) if (e.isIntersecting) load(sections.find((s) => s.el === e.target));
  }, { rootMargin: '100% 0px' });
  sections.forEach((s) => io.observe(s.el));

  function load(sec) {
    sec.loading ??= (async () => {
      const gltf = await loader.loadAsync(sec.step.glb);
      const scene = new THREE.Scene();
      scene.background = new THREE.Color(sec.step.background);
      scene.add(gltf.scene);

      gltf.scene.traverse((o) => {
        if (!o.isMesh) return;
        o.castShadow = true;
        o.receiveShadow = true;
        if (o.material.map) o.material.map.anisotropy = maxAniso;
        // sans tangentes, GLTFLoader inverse normalScale.y : on garde ce signe
        if (o.material.normalMap) o.material.normalScale.multiplyScalar(1.2);
      });

      // Table sombre sous le livre
      const table = new THREE.Mesh(new THREE.PlaneGeometry(4, 4),
        new THREE.MeshStandardMaterial({ color: 0x040302, roughness: 0.85 }));
      table.rotation.x = -Math.PI / 2;
      table.position.y = -0.0142;
      table.receiveShadow = true;
      scene.add(table);

      const camera = gltf.cameras[0];
      camera.near = 0.005;
      camera.far = 5;

      // Le scroll pose directement le temps de chaque action : mixer.setTime()
      // remettrait à zéro les actions LoopOnce terminées.
      const mixer = new THREE.AnimationMixer(gltf.scene);
      const actions = gltf.animations.map((clip) => { const a = mixer.clipAction(clip); a.play(); return a; });
      const seek = (t) => { for (const a of actions) a.time = Math.min(t, a.getClip().duration); mixer.update(0); };

      const update = sec.step.setup({ scene, root: gltf.scene, params, camera, stage });
      sec.view = {
        scene, camera, seek, update,
        look: { scene, camera, tilt: Number(params.get('tilt') ?? sec.step.tilt), bloom: sec.step.bloom },
        baseFov: camera.fov,
        focus: gltf.scene.getObjectByName(sec.step.focus),
      };
      resizeView(sec.view);
    })().catch((e) => console.error(`Étape ${sec.name} :`, e));
    return sec.loading;
  }

  // ---------------------------------------------------------------- taille
  const baseAspect = 9 / 16;
  function resizeView(v) {
    const w = stage.clientWidth;
    const h = stage.clientHeight;
    v.camera.aspect = w / h;
    // Écran plus étroit que 9:16 : on garde le cadrage horizontal du rendu de référence
    v.camera.fov = v.camera.aspect < baseAspect
      ? THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(THREE.MathUtils.degToRad(v.baseFov) / 2) * baseAspect / v.camera.aspect))
      : v.baseFov;
    v.camera.updateProjectionMatrix();
  }
  function resize() {
    // devicePixelRatio change quand la fenêtre passe d'un écran à l'autre
    renderer.setPixelRatio(pixelRatio());
    renderer.setSize(stage.clientWidth, stage.clientHeight, false);
    post.setSize(stage.clientWidth, stage.clientHeight, renderer.getPixelRatio());
    sections.forEach((s) => s.view && resizeView(s.view));
  }
  addEventListener('resize', resize);
  resize();

  // ---------------------------------------------------------------- scroll
  // Hauteur d'écran : celle de la scène fixe (inset: 0). innerHeight varie avec la barre
  // d'adresse mobile et ne correspond pas toujours aux unités svh de la mise en page.
  const vh = () => stage.clientHeight;
  // progress : 0 quand la section touche le haut de l'écran, 1 quand sa fin y arrive
  function progress(r) {
    return Math.min(1, Math.max(0, -r.top / (r.height - vh())));
  }
  function activeSection() {
    const mid = vh() / 2;
    return sections.find((s) => { const r = s.el.getBoundingClientRect(); return r.top <= mid && r.bottom > mid; });
  }

  const focusPos = new THREE.Vector3();
  const clock = new THREE.Clock();
  let shown = null;

  function frame() {
    requestAnimationFrame(frame);
    const dt = Math.min(clock.getDelta(), 0.1);
    const sec = activeSection();

    // scène affichée ; image de repli tant que le GLB charge
    if (sec !== shown) {
      shown = sec;
      if (sec) poster.src = sec.step.poster;
    }
    if (!sec) { stage.style.opacity = 0; return; }

    const r = sec.el.getBoundingClientRect();
    const p = progress(r);
    // fondu d'entrée (le haut de la section monte du milieu de l'écran jusqu'en haut ;
    // la couverture, déjà en haut au chargement, est pleine) et fondu de sortie
    const fadeIn = smoothstep(vh() / 2, 0, r.top);
    const fadeOut = sec.step.fadeOut === false ? 0 : smoothstep(0.93, 1, p);   // la page don reste
    stage.style.opacity = Math.min(fadeIn, 1 - fadeOut);

    const v = sec.view;
    stage.classList.toggle('is-ready', !!v);
    if (!v) { load(sec); return; }

    const still = sec.step.still ?? 1;                                       // pose sans animation
    const endAt = sec.step.endAt ?? 0.75;                                    // fin de l'animation
    const target01 = forced ?? (reducedMotion ? still : Math.min(1, p / endAt));
    const k = forced !== null || reducedMotion ? 1 : Math.min(1, dt * 6);
    sec.current += (target01 - sec.current) * k;
    const t = sec.current * T_END;
    v.seek(t);
    // caméra animée : matrices à jour avant les projections (sujet, titre HTML)
    v.scene.updateMatrixWorld();
    v.update(t);

    v.focus.getWorldPosition(focusPos).project(v.camera);
    post.render(dt, (focusPos.y + 1) / 2, v.look);
  }
  frame();
  window.__popup = { renderer, sections, post };
}
