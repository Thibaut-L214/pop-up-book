// Livre pop-up : une scène three.js par étape, un seul renderer sur une scène fixe.
// Chaque section .scrolly[data-step] pilote le dépliage de son GLB par le scroll ;
// la section qui couvre le milieu de l'écran est l'étape active.

import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { makePost } from './post.js';
import { STEPS, T_END, smoothstep, num } from './steps.js';

const params = new URLSearchParams(location.search);
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
const forced = params.has('t') ? Number(params.get('t')) : null;   // ?t=0..1 pour les captures

// Réglages d'une étape absents de steps.js : pose sans animation (still), part de la
// section où l'animation finit (endAt), force du halo (bloom)
const DEFAULTS = { still: 1, endAt: 0.75, bloom: 0.25 };

const stage = document.querySelector('.stage');
const canvas = stage.querySelector('canvas.gl');
const poster = stage.querySelector('.poster');
// Taille de la scène fixe, jamais innerWidth/innerHeight (barre d'adresse mobile)
const small = Math.min(stage.clientWidth, stage.clientHeight) < 700;
const lowPower = small || (navigator.hardwareConcurrency || 4) <= 4;

const sections = [...document.querySelectorAll('.scrolly[data-step]')].map((el) => {
  const name = el.dataset.step;
  const step = { ...DEFAULTS, ...STEPS[name] };
  return {
    el, name, step,
    view: null,          // scène chargée
    loading: null,
    gen: 0,              // incrémenté au déchargement : un chargement en cours devient caduc
    failedAt: -Infinity, // dernier échec de chargement
    current: reducedMotion ? step.still : 0,
  };
});
const lastSection = sections.at(-1);   // la dernière ne s'efface pas : la scène reste sous le bouton de don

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
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.AgXToneMapping;
  renderer.toneMappingExposure = num(params, 'exposure', 1.0);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  // Ombres recalculées seulement quand l'image change (voir frame) : sinon GTAO, qui
  // redessine la scène, les recalculait une seconde fois à chaque image
  renderer.shadowMap.autoUpdate = false;
  document.documentElement.classList.add('has-gl');

  const loader = new GLTFLoader();
  const maxAniso = renderer.capabilities.getMaxAnisotropy();
  const post = makePost(renderer, { lowPower, frozenGrain: reducedMotion });

  // Chargement différé : une étape se charge quand elle approche de l'écran
  const io = new IntersectionObserver((entries) => {
    for (const e of entries) if (e.isIntersecting) load(sections.find((s) => s.el === e.target));
  }, { rootMargin: '100% 0px' });
  sections.forEach((s) => io.observe(s.el));

  // Échec (réseau coupé, GLB absent) : image de repli, nouvel essai au plus toutes les 10 s
  const RETRY_MS = 10000;
  function load(sec) {
    if (!sec.loading && performance.now() - sec.failedAt < RETRY_MS) return null;
    const gen = sec.gen;
    sec.loading ??= (async () => {
      const gltf = await loader.loadAsync(`assets/${sec.name}.glb`);
      const scene = new THREE.Scene();
      scene.background = new THREE.Color(sec.step.background);
      scene.add(gltf.scene);
      const focus = gltf.scene.getObjectByName(sec.step.focus);
      if (!focus) { disposeScene(scene); throw new Error(`objet « ${sec.step.focus} » absent du GLB`); }

      const textures = new Set();
      gltf.scene.traverse((o) => {
        if (!o.isMesh) return;
        o.castShadow = true;
        o.receiveShadow = true;
        if (o.material.map) o.material.map.anisotropy = maxAniso;
        // sans tangentes, GLTFLoader inverse normalScale.y : on garde ce signe
        if (o.material.normalMap) o.material.normalScale.multiplyScalar(1.2);
        materialTextures(o.material).forEach((tex) => textures.add(tex));
      });
      // Petits écrans : textures à demi-taille (mémoire GPU divisée par 4, ~45 Mo par étape)
      // (par image source : plusieurs textures peuvent partager la même)
      if (lowPower) await Promise.all([...new Set([...textures].map((tex) => tex.source))].map(halveImage));

      // Table sombre sous le livre (non exportée) : dessus de la table de build_book
      // (popup_common.py), -(SHEET_T + BLOCK_T + COVER_T + 0,0001) = -0,0140 m, posé
      // 0,2 mm plus bas pour éviter le z-fighting avec le plat de couverture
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

      const update = sec.step.setup({ scene, root: gltf.scene, params, camera }) ?? (() => {});
      // Shaders compilés hors de l'image (l'image de repli reste affichée) : sinon la
      // première image de l'étape gèle le défilement
      await renderer.compileAsync(scene, camera);
      if (gen !== sec.gen) { disposeScene(scene); return; }   // déchargée entre-temps
      sec.view = {
        scene, camera, seek, update,
        tilt: num(params, 'tilt', sec.step.tilt),
        bloom: sec.step.bloom,
        baseFov: camera.fov,
        focus,
      };
      resizeView(sec.view);
    })().catch((e) => {
      console.error(`Étape ${sec.name} :`, e);
      if (gen === sec.gen) { sec.loading = null; sec.failedAt = performance.now(); }
    });
    return sec.loading;
  }

  // Mémoire GPU : on ne garde que l'étape active et ses deux voisines (~170 Mo de
  // textures par étape en pleine taille ; les sept ensemble font tomber un mobile).
  function unloadFar(active) {
    const i = sections.indexOf(active);
    sections.forEach((s, j) => {
      if (Math.abs(i - j) <= 1 || !s.loading) return;
      s.gen++;
      s.loading = null;
      if (s.view) { disposeScene(s.view.scene); s.view = null; }
    });
  }

  function materialTextures(m) {
    return Object.values(m).filter((v) => v?.isTexture);
  }

  function disposeScene(scene) {
    scene.traverse((o) => {
      o.geometry?.dispose();
      if (o.material) for (const m of [o.material].flat()) {
        materialTextures(m).forEach((tex) => { tex.dispose(); tex.source.data?.close?.(); });
        m.dispose();
      }
      if (o.isLight) o.shadow?.dispose();
    });
  }

  async function halveImage(source) {
    const img = source.data;
    if (!img || img.width <= 512) return;
    try {
      const half = await createImageBitmap(img, {
        resizeWidth: img.width >> 1, resizeHeight: img.height >> 1,
        resizeQuality: 'high', premultiplyAlpha: 'none', colorSpaceConversion: 'none',
      });
      if (half.width >= img.width) { half.close(); return; }   // options de taille ignorées
      source.data = half;
      source.needsUpdate = true;
      img.close?.();
    } catch { /* navigateur sans createImageBitmap : pleine taille */ }
  }

  // Perte du contexte WebGL (mémoire saturée, onglet en arrière-plan) : l'image de repli
  // reprend la main ; à la restauration, three.js recharge les ressources, on redessine.
  let lost = false;
  canvas.addEventListener('webglcontextlost', (e) => {
    e.preventDefault();
    lost = true;
    stage.classList.remove('is-ready');
  });
  canvas.addEventListener('webglcontextrestored', () => {
    lost = false;
    sizeKey = '';
    posed = '';
  });

  // ---------------------------------------------------------------- taille
  // Lue une fois par image (frame) ; renderer et post ne sont redimensionnés que si elle change.
  // Hauteur d'écran : celle de la scène fixe (inset: 0). innerHeight varie avec la barre
  // d'adresse mobile et ne correspond pas toujours aux unités svh de la mise en page.
  let W = 1, H = 1, sizeKey = '';
  const baseAspect = 9 / 16;
  function resizeView(v) {
    v.camera.aspect = W / H;
    // Écran plus étroit que 9:16 : on garde le cadrage horizontal du rendu de référence
    v.camera.fov = v.camera.aspect < baseAspect
      ? THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(THREE.MathUtils.degToRad(v.baseFov) / 2) * baseAspect / v.camera.aspect))
      : v.baseFov;
    v.camera.updateProjectionMatrix();
  }
  function readSize() {
    W = stage.clientWidth;
    H = stage.clientHeight;
    // devicePixelRatio change quand la fenêtre passe d'un écran à l'autre
    const key = `${W}x${H}@${devicePixelRatio}`;
    if (key === sizeKey) return;
    sizeKey = key;
    renderer.setPixelRatio(pixelRatio());
    renderer.setSize(W, H, false);
    post.setSize(W, H, renderer.getPixelRatio());
    sections.forEach((s) => s.view && resizeView(s.view));
  }

  // ---------------------------------------------------------------- scroll
  const focusPos = new THREE.Vector3();
  const clock = new THREE.Clock();
  let shown = null;
  let posed = '';        // étape, temps et taille de la pose courante
  let drawn = false;     // pose courante déjà dessinée

  function frame() {
    requestAnimationFrame(frame);
    const dt = Math.min(clock.getDelta(), 0.1);
    readSize();

    // étape active : la section qui couvre le milieu de l'écran
    let sec = null, r = null;
    for (const s of sections) {
      const b = s.el.getBoundingClientRect();
      if (b.top <= H / 2 && b.bottom > H / 2) { sec = s; r = b; break; }
    }

    // scène affichée ; image de repli tant que le GLB charge
    if (sec !== shown) {
      shown = sec;
      if (sec) { poster.src = `assets/${sec.name}_poster.webp`; unloadFar(sec); }
    }
    if (!sec) { stage.style.opacity = 0; return; }
    if (lost) return;

    // p : 0 quand la section touche le haut de l'écran, 1 quand sa fin y arrive
    const p = Math.min(1, Math.max(0, -r.top / (r.height - H)));
    // fondu d'entrée (le haut de la section monte du milieu de l'écran jusqu'en haut ;
    // la couverture, déjà en haut au chargement, est pleine) et fondu de sortie
    const fadeIn = smoothstep(H / 2, 0, r.top);
    const fadeOut = sec === lastSection ? 0 : smoothstep(0.93, 1, p);
    const opacity = Math.min(fadeIn, 1 - fadeOut);
    stage.style.opacity = opacity;

    const v = sec.view;
    stage.classList.toggle('is-ready', !!v);
    if (!v) { load(sec); return; }

    const target01 = forced ?? (reducedMotion ? sec.step.still : Math.min(1, p / sec.step.endAt));
    const k = forced !== null || reducedMotion ? 1 : Math.min(1, dt * 6);
    sec.current += (target01 - sec.current) * k;
    if (Math.abs(target01 - sec.current) < 1e-4) sec.current = target01;   // arrivée : la pose ne bouge plus
    const t = sec.current * T_END;

    // Nouvelle pose : animation, matrices (caméra animée), effets et titre HTML
    const pose = `${sec.name}|${t}|${sizeKey}`;
    if (pose !== posed) {
      posed = pose;
      drawn = false;
      v.seek(t);
      v.scene.updateMatrixWorld();
      v.update(t, W, H);
    }

    if (opacity === 0) return;                  // scène invisible : rien à dessiner
    if (drawn) { post.grain(dt); return; }      // image fixe : seul le grain bouge
    drawn = true;
    v.focus.getWorldPosition(focusPos).project(v.camera);
    renderer.shadowMap.needsUpdate = true;
    post.render(dt, (focusPos.y + 1) / 2, v);
  }
  frame();
  window.__popup = { renderer, sections, post };
}
