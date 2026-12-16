// Post-traitement d'une étape : GTAO (desktop), tilt-shift centré sur le sujet,
// bloom, tone mapping, puis finition film (split-tone, vignettage, grain).
// Pendant un tourne-page, deux scènes sont dessinées dans la même image (ScenesPass).

import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { Pass } from 'three/addons/postprocessing/Pass.js';
import { GTAOPass } from 'three/addons/postprocessing/GTAOPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { HorizontalTiltShiftShader } from 'three/addons/shaders/HorizontalTiltShiftShader.js';
import { VerticalTiltShiftShader } from 'three/addons/shaders/VerticalTiltShiftShader.js';

const FinishShader = {
  uniforms: {
    tDiffuse: { value: null }, uTime: { value: 0 }, uRes: { value: new THREE.Vector2(1, 1) },
  },
  vertexShader: /* glsl */`
    varying vec2 vUv;
    void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
  fragmentShader: /* glsl */`
    uniform sampler2D tDiffuse; uniform float uTime; uniform vec2 uRes; varying vec2 vUv;
    const float CONTRAST = 1.12; const float SATURATION = 1.18;
    float hash(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
    void main() {
      vec4 c = texture2D(tDiffuse, vUv);
      // équivalent du look AgX « Medium High Contrast » de Blender (absent de three.js)
      c.rgb = clamp((c.rgb - 0.5) * CONTRAST + 0.5, 0.0, 1.0);
      float l = dot(c.rgb, vec3(0.2126, 0.7152, 0.0722));
      c.rgb = clamp(mix(vec3(l), c.rgb, SATURATION), 0.0, 1.0);
      l = dot(c.rgb, vec3(0.2126, 0.7152, 0.0722));
      c.rgb += (1.0 - l) * (1.0 - l) * vec3(-0.006, 0.002, 0.026) + l * l * vec3(0.02, 0.006, -0.018);
      float r = length((vUv - 0.5) * 2.0) / 1.41421;
      c.rgb *= 1.0 - 0.32 * pow(r, 2.2);
      float g = hash(floor(vUv * uRes / 1.5) + fract(uTime * 7.31) * 97.0) - 0.5;
      c.rgb += g * 0.055 * (0.35 + 2.6 * l * (1.0 - l));
      gl_FragColor = vec4(clamp(c.rgb, 0.0, 1.0), 1.0);
    }`,
};

// Dessine une ou plusieurs scènes avec la même caméra et un seul tampon de profondeur :
// la première efface avec la couleur de fond donnée, les suivantes sont dessinées par-dessus,
// sans fond ni effacement. Chaque scène garde ses lumières ; les ombres de chacune sont
// recalculées (le renderer ne les recalcule qu'une fois par needsUpdate).
class ScenesPass extends Pass {
  constructor() {
    super();
    this.needsSwap = false;
    this.scenes = [];
    this.camera = null;
    this.background = new THREE.Color();
  }

  render(renderer, writeBuffer, readBuffer) {
    const autoClear = renderer.autoClear;
    renderer.autoClear = false;
    renderer.setRenderTarget(this.renderToScreen ? null : readBuffer);
    this.scenes.forEach((scene, i) => {
      const background = scene.background;
      scene.background = i === 0 ? this.background : null;   // une couleur force l'effacement
      renderer.shadowMap.needsUpdate = true;
      renderer.render(scene, this.camera);
      scene.background = background;
    });
    renderer.autoClear = autoClear;
  }
}

// Une seule chaîne partagée par toutes les étapes : chaque étape y branche sa scène et sa
// caméra (ScenesPass et GTAOPass les relisent à chaque rendu). Une chaîne par étape gardait
// en mémoire GPU sept jeux de cibles plein écran.
// La finition (grain) est dessinée à part, depuis la sortie de la chaîne : quand l'image ne
// change pas, elle seule est redessinée.
export function makePost(renderer, { lowPower, frozenGrain = false }) {
  const composer = new EffectComposer(renderer);
  composer.renderToScreen = false;      // sortie dans composer.readBuffer
  const scenesPass = new ScenesPass();
  composer.addPass(scenesPass);

  let gtao = null;
  if (!lowPower) {
    gtao = new GTAOPass(null, new THREE.PerspectiveCamera(), 1, 1);
    gtao.updateGtaoMaterial({ radius: 0.012, distanceExponent: 1.5, thickness: 0.004, scale: 1.0, samples: 16 });
    gtao.updatePdMaterial({ lumaPhi: 10, depthPhi: 2, normalPhi: 3, radius: 6, rings: 2, samples: 16 });
    // Calculé à demi-définition, agrandi au mélange : il faisait ~60 % du coût d'une image
    // (débit mesuré en 2060 × 2096 px : 12,6 → 7,3 ms). L'occlusion est douce : écart moyen
    // < 0,1/255, quelques pixels seulement le long des pièces très fines (hampes).
    const setSize = gtao.setSize.bind(gtao);
    gtao.setSize = (width, height) => setSize(Math.ceil(width / 2), Math.ceil(height / 2));
    composer.addPass(gtao);
  }

  // BokehPass écarté : il assombrissait toute l'image. Tilt-shift : flou proportionnel
  // à l'écart vertical avec la ligne de netteté (le sujet projeté à l'écran).
  const hTilt = new ShaderPass(HorizontalTiltShiftShader);
  const vTilt = new ShaderPass(VerticalTiltShiftShader);
  composer.addPass(hTilt);
  composer.addPass(vTilt);

  const bloom = new UnrealBloomPass(new THREE.Vector2(1, 1), 0.25, 0.4, 0.9);
  composer.addPass(bloom);
  composer.addPass(new OutputPass());
  const finish = new ShaderPass(FinishShader);
  finish.renderToScreen = true;
  const drawFinish = (dt) => {
    if (!frozenGrain) finish.uniforms.uTime.value += dt;   // grain figé si mouvement réduit
    finish.render(renderer, null, composer.readBuffer);
  };

  let w = 1, h = 1, pr = 1;
  return {
    composer, gtao, bloom,
    setSize(width, height, pixelRatio) {
      w = width; h = height; pr = pixelRatio;
      composer.setPixelRatio(pr);
      composer.setSize(w, h);
      finish.uniforms.uRes.value.set(w * pr, h * pr);
    },
    // scènes et réglages à dessiner : scenes (une, deux pendant un tour), background
    // (couleur de fond), ao (intensité du GTAO, 0 = coupé) et aoScene (la seule scène
    // qu'il voit)
    render(dt, focusY01, { scenes, camera, tilt, bloom: strength, background, ao = 1, aoScene = scenes[0] }) {
      scenesPass.scenes = scenes;
      scenesPass.camera = camera;
      scenesPass.background.copy(background);
      if (gtao) {
        gtao.enabled = ao > 0;
        gtao.blendIntensity = ao;
        gtao.scene = aoScene;
        gtao.camera = camera;
      }
      bloom.strength = strength;
      hTilt.uniforms.h.value = tilt / (w * pr);
      vTilt.uniforms.v.value = tilt / (h * pr);
      hTilt.uniforms.r.value = focusY01;
      vTilt.uniforms.r.value = focusY01;
      composer.render(dt);
      drawFinish(dt);
    },
    // image inchangée : seul le grain est redessiné (rien s'il est figé)
    grain(dt) {
      if (!frozenGrain) drawFinish(dt);
    },
  };
}
