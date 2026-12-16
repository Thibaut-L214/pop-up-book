// Livre pop-up : une scène three.js par étape, un seul renderer sur une scène fixe.
// Chaque section .scrolly[data-step] pilote le dépliage de son GLB par le scroll ;
// la section qui couvre le milieu de l'écran est l'étape active.
// Entre deux étapes (sauf à la sortie de la couverture), la page se tourne : la page du
// fond de l'étape sortante bascule vers le lecteur et devient, au verso, la page du bas de
// l'étape entrante (voir turn.js). Les deux scènes sont alors dessinées ensemble.

import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { makePost } from './post.js';
import { STEPS, T_END, num } from './steps.js';
import { backCurve, turnState, TURN } from './turn.js';

const params = new URLSearchParams(location.search);
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
const forced = params.has('t') ? Number(params.get('t')) : null;   // ?t=0..1 pour les captures
// ?turn=<etape-sortante>:<s> fige le tour qui part de cette étape à la progression s
const forcedTurn = params.get('turn')?.match(/^(\w+):([\d.]+)$/);

// Réglages d'une étape absents de steps.js : pose sans animation (still), part de la
// section où l'animation finit (endAt), force du halo (bloom). endAt 0.5 : sur une étape à
// trois cartes, la scène est dépliée à la deuxième carte et le reste jusqu'au tourne-page.
const DEFAULTS = { still: 1, endAt: 0.5, bloom: 0.25 };

// Tourne-page sur petit écran ou machine modeste : à couper si la fluidité y tombe
// sous ~30 images/s (mesure dans tasks/2026-12-16-tourne-page/decisions.md)
const TURN_ON_LOW_POWER = true;
// Le verso (page du bas de l'étape entrante) est décalé derrière le recto de TURN_GAP :
// la feuille de surface du recto (SHEET_T = 0,4 mm, popup_common.py), le calque collé à son
// dos (lune d'Enquêter, à 0,6 mm) puis le verso et sa propre feuille
const SHEET_T = 0.0004;
const TURN_GAP = 0.0012;
// Normale du recto au repos (vers le lecteur) : la page du fond dépasse la verticale de
// TURN.flat − 90° = 10° (BACK_TILT, popup_common.py)
const BACK_TILT = TURN.flat - Math.PI / 2;
const PARKED = 1e3;       // constante d'un plan de coupe qui ne coupe rien

const stage = document.querySelector('.stage');
const canvas = stage.querySelector('canvas.gl');
const poster = stage.querySelector('.poster');
// Taille de la scène fixe, jamais innerWidth/innerHeight (barre d'adresse mobile)
const small = Math.min(stage.clientWidth, stage.clientHeight) < 700;
const lowPower = small || (navigator.hardwareConcurrency || 4) <= 4;
const turnsOn = !reducedMotion && (TURN_ON_LOW_POWER || !lowPower);

const sections = [...document.querySelectorAll('.scrolly[data-step]')].map((el, i) => {
  const name = el.dataset.step;
  const step = { ...DEFAULTS, ...STEPS[name] };
  return {
    el, name, step,
    // étape entrée par un tourne-page : la couverture et l'étape 1 n'en ont pas
    turnedIn: i >= 2,
    view: null,          // scène chargée
    loading: null,
    gen: 0,              // incrémenté au déchargement : un chargement en cours devient caduc
    failedAt: -Infinity, // dernier échec de chargement
    time: null,          // temps d'animation lissé (s) ; null = pas encore affichée
  };
});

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
  // Ombres recalculées seulement quand l'image change (ScenesPass, post.js) : sinon GTAO,
  // qui redessine la scène, les recalculait une seconde fois à chaque image
  renderer.shadowMap.autoUpdate = false;
  renderer.localClippingEnabled = true;     // plans de coupe du tourne-page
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

      // Plan de coupe du tourne-page, porté en permanence par tous les matériaux du GLB
      // (pas par la table) : garé hors champ, il ne coupe rien ; son nombre ne change
      // jamais, donc aucun shader n'est recompilé au début d'un tour
      const clip = new THREE.Plane(new THREE.Vector3(0, 1, 0), PARKED);
      const textures = new Set();
      gltf.scene.traverse((o) => {
        if (!o.isMesh) return;
        o.castShadow = true;
        o.receiveShadow = true;
        o.material.clippingPlanes = [clip];
        o.material.clipShadows = true;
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

      // setup rend update(t), ou { update, live } : live(dt, t, paused) anime en continu
      // une fois l'étape dépliée (la gambade du don)
      const out = sec.step.setup({ scene, root: gltf.scene, params, camera }) ?? (() => {});
      const update = typeof out === 'function' ? out : out.update;
      const live = typeof out === 'function' ? null : out.live ?? null;
      const view = {
        scene, camera, seek, update, live,
        root: gltf.scene,
        table,
        clip,
        tilt: num(params, 'tilt', sec.step.tilt),
        bloom: sec.step.bloom,
        baseFov: camera.fov,
        focus,
        ...turnParts(gltf.scene, seek, camera, focus),
      };
      // Shaders compilés hors de l'image (l'image de repli reste affichée) : sinon la
      // première image de l'étape gèle le défilement
      await renderer.compileAsync(scene, camera);
      if (gen !== sec.gen) { disposeScene(scene); return; }   // déchargée entre-temps
      sec.view = view;
      resizeView(view);
    })().catch((e) => {
      console.error(`Étape ${sec.name} :`, e);
      if (gen === sec.gen) { sec.loading = null; sec.failedAt = performance.now(); }
    });
    return sec.loading;
  }

  // Ce que le tourne-page lit d'une étape : la charnière de la page du fond et sa courbe
  // d'ouverture, les blocs qu'il masque, les poses de repos de la caméra et du sujet
  // (lues avant toute rotation de la racine, qui emporte la caméra du GLB)
  function turnParts(root, seek, camera, focus) {
    const back = root.getObjectByName('BackPagePivot');
    if (!back) return { back: null };
    const times = [], angles = [];
    let sign = 0;
    const q = back.quaternion;
    for (let i = 0; i <= 480; i++) {
      const t = (i / 480) * T_END;
      seek(t);
      const a = 2 * Math.atan2(q.w < 0 ? -q.x : q.x, Math.abs(q.w));   // rotation autour de X
      if (!sign && Math.abs(a) > 1e-3) sign = Math.sign(a);
      times.push(t);
      angles.push(Math.abs(a));
    }
    // Poses de repos de la caméra et du sujet : à l'ouverture de la page du fond pour
    // l'étape qui arrive par un tour, à la fin pour celle qui part (la caméra du don bouge)
    const curve = backCurve(times, angles);
    seek(curve.tOpen);
    root.updateMatrixWorld(true);
    const camIn = { pos: camera.getWorldPosition(new THREE.Vector3()), quat: camera.getWorldQuaternion(new THREE.Quaternion()) };
    const focusIn = focus.getWorldPosition(new THREE.Vector3());
    seek(T_END);
    root.updateMatrixWorld(true);
    const byName = (n) => root.getObjectByName(n);
    return {
      back,
      sign: sign || 1,
      curve,
      hinge: back.position.clone(),          // centre de la pliure, repère de la racine
      hideOut: ['BlockBack', 'CoverBack'].map(byName).filter(Boolean),
      hideIn: ['BlockBottom', 'CoverBottom'].map(byName).filter(Boolean),
      camIn,
      camOut: { pos: camera.getWorldPosition(new THREE.Vector3()), quat: camera.getWorldQuaternion(new THREE.Quaternion()) },
      focusIn,
      focusOut: focus.getWorldPosition(new THREE.Vector3()),
    };
  }

  // Mémoire GPU : on ne garde que l'étape active et ses deux voisines (~170 Mo de
  // textures par étape en pleine taille ; les sept ensemble font tomber un mobile).
  function unloadFar(active) {
    const i = sections.indexOf(active);
    sections.forEach((s, j) => {
      if (Math.abs(i - j) <= 1 || !s.loading) return;
      if (turned && (turned.a === s || turned.b === s)) resetTurn();
      s.gen++;
      s.loading = null;
      s.time = null;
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

  // Image de repli de l'étape affichée : la nouvelle n'apparaît qu'une fois décodée,
  // pour ne jamais montrer celle d'une autre étape
  let posterWanted = '';
  function showPoster(name) {
    // fond de l'étape autour de l'image (cadrée en contain, comme la 3D)
    stage.style.backgroundColor = `#${(STEPS[name].background ?? 0x070a12).toString(16).padStart(6, '0')}`;
    const src = new URL(`assets/${name}_poster.webp`, location.href).href;
    if (src === posterWanted) return;
    posterWanted = src;
    if (poster.src === src) { poster.style.visibility = ''; return; }
    poster.style.visibility = 'hidden';
    const img = new Image();
    img.src = src;
    const swap = () => {
      if (posterWanted !== src) return;
      poster.src = src;
      poster.style.visibility = '';
    };
    img.decode().then(swap, swap);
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

  // ---------------------------------------------------------------- tourne-page
  const X = new THREE.Vector3(1, 0, 0);
  const turnCam = new THREE.PerspectiveCamera(40, 1, 0.005, 5);
  const turnQuat = new THREE.Quaternion();
  const leafNormal = new THREE.Vector3();
  const turnBackground = new THREE.Color();
  let turned = null;          // { a, b } : étapes posées en tour, à remettre au repos ensuite

  // Zone de tour de la page : du bas de la section sortante au bas de l'écran (s = 0)
  // jusqu'à ce bas en haut de l'écran (s = 1), soit le haut de l'entrante en haut
  function findTurn() {
    if (forcedTurn) {
      const i = sections.findIndex((s) => s.name === forcedTurn[1]);
      return i >= 1 && i < sections.length - 1
        ? { a: sections[i], b: sections[i + 1], s: Number(forcedTurn[2]) } : null;
    }
    if (!turnsOn) return null;
    for (let i = 1; i < sections.length - 1; i++) {     // pas de tour depuis la couverture
      const bottom = sections[i].el.getBoundingClientRect().bottom;
      if (bottom > 0 && bottom < H) return { a: sections[i], b: sections[i + 1], s: 1 - bottom / H };
    }
    return null;
  }

  // Pose les deux étapes : la sortante replie ses pièces et sa page du fond bascule de φ ;
  // l'entrante tourne de −θ (sa page du bas suit la feuille) pendant que sa page du fond
  // tourne de +θ (elle reste debout).
  // Axe du tour : l'arête où se coupent les plans des deux pages, à l'origine (calcul de
  // back_frame, popup_common.py). Autour du centre de la pliure arrondie (la charnière
  // des GLB), une page ne se pose pas sur l'autre : elles restent à deux rayons d'écart.
  function poseTurn(a, b, st) {
    a.seek(st.tOut);
    aroundEdge(a.back, a.hinge, a.sign * st.phi);
    b.seek(st.tIn);
    aroundEdge(b.back, b.hinge, b.sign * st.theta);
    turnQuat.setFromAxisAngle(X, -b.sign * st.theta);
    b.root.quaternion.copy(turnQuat);
    // décalage du verso derrière le recto
    b.root.position.set(0, TURN_GAP, 0).applyQuaternion(turnQuat);
    // Chaque étape reste de son côté de la feuille : au début de leur dépliage, des pièces
    // sont couchées en partie sous la page du bas (cachées d'ordinaire par le bloc de
    // pages, masqué ici) et traverseraient la feuille. La sortante garde le recto et ce
    // qui est devant ; l'entrante, son verso et ce qui est derrière.
    leafNormal.set(0, Math.sin(BACK_TILT), Math.cos(BACK_TILT)).applyAxisAngle(X, a.sign * st.phi);
    a.clip.set(leafNormal, TURN_GAP);
    // l'entrante garde son verso (dessous à TURN_GAP − SHEET_T derrière le recto), 0,1 mm de marge
    b.clip.set(leafNormal.negate(), -(TURN_GAP - SHEET_T - 0.0001));
    // bloc de la sortante masqué dès que la feuille bouge (celui de l'entrante est à sa
    // place) : avant, il bouche les découpes de la page du fond (lune d'Enquêter)
    a.hideOut.forEach((o) => { o.visible = st.phi === 0; });
    b.hideIn.forEach((o) => { o.visible = false; });
    b.table.visible = false;
    a.scene.updateMatrixWorld();
    b.scene.updateMatrixWorld();
  }

  // Charnière tournée de angle autour de l'arête des pages (origine) au lieu de son centre
  function aroundEdge(pivot, hinge, angle) {
    pivot.quaternion.setFromAxisAngle(X, angle);
    pivot.position.copy(hinge).applyQuaternion(pivot.quaternion);
  }

  function resetTurn() {
    const { a, b } = turned;
    turned = null;
    for (const v of [a.view, b.view]) {
      if (!v) continue;
      v.root.quaternion.identity();
      v.root.position.set(0, 0, 0);
      v.back.position.copy(v.hinge);      // l'animation ne pose que la rotation
      v.clip.constant = PARKED;
      v.table.visible = true;
      [...v.hideOut, ...v.hideIn].forEach((o) => { o.visible = true; });
    }
  }

  // Caméra du tour : de la pose de repos de la sortante à celle de l'entrante
  function poseTurnCamera(a, b, mix) {
    turnCam.position.lerpVectors(a.camOut.pos, b.camIn.pos, mix);
    turnCam.quaternion.slerpQuaternions(a.camOut.quat, b.camIn.quat, mix);
    turnCam.fov = THREE.MathUtils.lerp(a.camera.fov, b.camera.fov, mix);
    turnCam.aspect = W / H;
    turnCam.updateProjectionMatrix();
    turnCam.updateMatrixWorld();
  }

  // ---------------------------------------------------------------- animation continue
  // Bouton pause (RGAA 13.8 : un mouvement automatique de plus de 5 s doit pouvoir être
  // arrêté). Visible seulement pendant que l'animation continue peut tourner.
  const motionToggle = document.querySelector('.motion-toggle');
  let livePaused = false;
  let liveShown = false;
  function setLive(on) {
    if (!motionToggle || on === liveShown) return;
    liveShown = on;
    motionToggle.hidden = !on;
  }
  motionToggle?.addEventListener('click', () => {
    livePaused = !livePaused;
    const label = livePaused ? "Relancer l'animation" : "Mettre l'animation en pause";
    motionToggle.querySelector('.sr-only').textContent = label;
    motionToggle.title = label;
    motionToggle.classList.toggle('is-paused', livePaused);
  });

  // ---------------------------------------------------------------- scroll
  const focusPos = new THREE.Vector3();
  const clock = new THREE.Clock();
  let shown = null;
  let posed = '';        // étape(s), temps et taille de la pose courante
  let drawn = false;     // pose courante déjà dessinée

  // L'étape dont l'image de repli et la mémoire GPU comptent
  function show(sec) {
    if (sec === shown) return;
    shown = sec;
    if (sec) { showPoster(sec.name); unloadFar(sec); }
    showProgress(sec);
  }

  // Repère permanent des étapes : caché sur la couverture (ses marque-pages font menu),
  // l'étape en cours marquée (aria-current) ; le don n'est pas une étape
  const progress = document.querySelector('.progress');
  const progressLinks = progress ? [...progress.querySelectorAll('a')] : [];
  function showProgress(sec) {
    if (!progress) return;
    progress.hidden = !sec || sec === sections[0];
    const id = sec?.el.id;
    progressLinks.forEach((a) => {
      if (a.hash === `#${id}`) a.setAttribute('aria-current', 'step');
      else a.removeAttribute('aria-current');
    });
  }

  // Temps lissé vers target ; posé directement si figé, mouvement réduit ou première image
  function ease(current, target, k) {
    if (current === null || k === 1) return target;
    const next = current + (target - current) * k;
    return Math.abs(target - next) < 1e-4 ? target : next;   // arrivée : la pose ne bouge plus
  }

  // Section qui couvre le milieu de l'écran (et sa boîte)
  function middleSection() {
    for (const s of sections) {
      const box = s.el.getBoundingClientRect();
      if (box.top <= H / 2 && box.bottom > H / 2) return [s, box];
    }
    // sous la dernière étape (pied de page, opaque) : elle reste affichée derrière
    const last = sections[sections.length - 1];
    const box = last.el.getBoundingClientRect();
    if (box.bottom <= H / 2) return [last, box];
    return [null, null];
  }

  // Tour à dessiner cette image : celui de la zone où se trouve le scroll, ou, juste
  // après en être sorti, le tour en cours qui finit sa course lissée vers 0 ou 1 (sinon la
  // feuille disparaîtrait d'un coup quand le scroll quitte la zone plus vite que le lissage)
  function currentTurn(mid, k) {
    let turn = findTurn();
    if (!turn && turned && (mid === turned.a || mid === turned.b)) {
      const end = mid === turned.b ? 1 : 0;
      if (turned.s !== end) turn = { a: turned.a, b: turned.b, s: end };
    }
    if (!turn) return null;
    if (turned && (turned.a !== turn.a || turned.b !== turn.b)) resetTurn();
    // entrée dans la zone : on part du côté de l'étape affichée jusque-là
    const from = turned ? turned.s : shown === turn.b ? 1 : 0;
    turn.s = ease(from, turn.s, k);
    return turn;
  }

  // Les deux étapes du tour posées et dessinées dans la même image
  function drawTurn(turn, dt) {
    const out = turn.a.view, inc = turn.b.view;
    turned = turn;
    setLive(false);
    out.live?.reset();
    inc.live?.reset();
    const st = turnState(turn.s, out.curve, inc.curve, T_END);
    // la sortie du tour reprend chaque étape à son temps
    turn.a.time = st.tOut;
    turn.b.time = st.tIn;
    stage.style.opacity = 1;
    stage.classList.add('is-ready');

    const pose = `turn|${turn.a.name}|${turn.s}|${sizeKey}`;
    if (pose !== posed) {
      posed = pose;
      drawn = false;
      poseTurn(out, inc, st);
      out.update(st.tOut, W, H);
      inc.update(st.tIn, W, H);
      poseTurnCamera(out, inc, st.mix);
    }
    if (drawn) { post.grain(dt); return; }
    drawn = true;
    const lerp = THREE.MathUtils.lerp;
    const yOut = focusPos.copy(out.focusOut).project(turnCam).y;
    const yIn = focusPos.copy(inc.focusIn).project(turnCam).y;
    post.render(dt, (lerp(yOut, yIn, st.mix) + 1) / 2, {
      // feuille encore debout : l'entrante, cachée derrière, n'est pas dessinée (son verso
      // boucherait les découpes de la page du fond, comme la lune d'Enquêter)
      scenes: st.phi === 0 ? [out.scene] : [out.scene, inc.scene],
      camera: turnCam,
      tilt: lerp(out.tilt, inc.tilt, st.mix),
      bloom: lerp(out.bloom, inc.bloom, st.mix),
      background: turnBackground.copy(out.scene.background).lerp(inc.scene.background, st.mix),
      ao: st.ao,
      aoScene: turn.s < 0.5 ? out.scene : inc.scene,
    });
  }

  function frame() {
    requestAnimationFrame(frame);
    const dt = Math.min(clock.getDelta(), 0.1);
    readSize();
    const k = forced !== null || forcedTurn || reducedMotion ? 1 : Math.min(1, dt * 6);
    const [sec, r] = middleSection();

    // ---- tourne-page : les deux étapes chargées, sinon coupe franche au milieu de l'écran
    const turn = currentTurn(sec, k);
    if (turn) {
      load(turn.a);
      load(turn.b);
      show(turn.s < 0.5 ? turn.a : turn.b);
      if (turn.a.view?.back && turn.b.view?.back && !lost) { drawTurn(turn, dt); return; }
    }
    if (turned) { resetTurn(); posed = ''; }

    // ---- une seule étape : la section qui couvre le milieu de l'écran
    if (!turn) show(sec);
    if (!sec) { stage.style.opacity = 0; setLive(false); return; }
    stage.style.opacity = 1;
    if (lost) { setLive(false); return; }

    const v = sec.view;
    stage.classList.toggle('is-ready', !!v);
    if (!v) { setLive(false); load(sec); return; }

    // p : 0 quand la section touche le haut de l'écran, 1 quand sa fin y arrive.
    // Une étape entrée par un tourne-page reprend à l'ouverture de sa page du fond (image 60).
    const p = Math.min(1, Math.max(0, -r.top / (r.height - H)));
    const t0 = sec.turnedIn && turnsOn && v.back ? v.curve.tOpen : 0;
    const target = forced !== null ? forced * T_END
      : reducedMotion ? sec.step.still * T_END
        : t0 + (T_END - t0) * Math.min(1, p / sec.step.endAt);
    sec.time = ease(sec.time, target, k);
    const t = sec.time;

    // Nouvelle pose : animation, matrices (caméra animée), effets et titre HTML
    const pose = `${sec.name}|${t}|${sizeKey}`;
    if (pose !== posed) {
      posed = pose;
      drawn = false;
      v.seek(t);
      v.scene.updateMatrixWorld();
      v.update(t, W, H);
    }

    // Animation continue de l'étape dépliée (gambade du don) : ni figée (?t=), ni en
    // mouvement réduit ; le bouton pause n'existe que pendant qu'elle peut tourner
    if (v.live && forced === null && !reducedMotion) {
      const { moved, running } = v.live(dt, t, livePaused);
      setLive(running);
      if (moved) drawn = false;
    } else setLive(false);

    if (drawn) { post.grain(dt); return; }      // image fixe : seul le grain bouge
    drawn = true;
    v.focus.getWorldPosition(focusPos).project(v.camera);
    post.render(dt, (focusPos.y + 1) / 2, {
      scenes: [v.scene], camera: v.camera, tilt: v.tilt, bloom: v.bloom,
      background: v.scene.background,
    });
  }
  frame();
  // console : état du tour, redessin forcé (après un réglage à la main)
  window.__popup = { renderer, sections, post, turn: () => turned, redraw: () => { posed = ''; } };
}
