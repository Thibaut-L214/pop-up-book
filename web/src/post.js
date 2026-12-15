// Post-traitement d'une étape : GTAO (desktop), tilt-shift centré sur le sujet,
// bloom, tone mapping, puis finition film (split-tone, vignettage, grain).

import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { GTAOPass } from 'three/addons/postprocessing/GTAOPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { HorizontalTiltShiftShader } from 'three/addons/shaders/HorizontalTiltShiftShader.js';
import { VerticalTiltShiftShader } from 'three/addons/shaders/VerticalTiltShiftShader.js';

const FinishShader = {
  uniforms: {
    tDiffuse: { value: null }, uTime: { value: 0 }, uRes: { value: new THREE.Vector2(1, 1) },
    uContrast: { value: 1.12 }, uSaturation: { value: 1.18 },
  },
  vertexShader: /* glsl */`
    varying vec2 vUv;
    void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
  fragmentShader: /* glsl */`
    uniform sampler2D tDiffuse; uniform float uTime; uniform vec2 uRes; varying vec2 vUv;
    uniform float uContrast; uniform float uSaturation;
    float hash(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
    void main() {
      vec4 c = texture2D(tDiffuse, vUv);
      // équivalent du look AgX « Medium High Contrast » de Blender (absent de three.js)
      c.rgb = clamp((c.rgb - 0.5) * uContrast + 0.5, 0.0, 1.0);
      float l = dot(c.rgb, vec3(0.2126, 0.7152, 0.0722));
      c.rgb = clamp(mix(vec3(l), c.rgb, uSaturation), 0.0, 1.0);
      l = dot(c.rgb, vec3(0.2126, 0.7152, 0.0722));
      c.rgb += (1.0 - l) * (1.0 - l) * vec3(-0.006, 0.002, 0.026) + l * l * vec3(0.02, 0.006, -0.018);
      float r = length((vUv - 0.5) * 2.0) / 1.41421;
      c.rgb *= 1.0 - 0.32 * pow(r, 2.2);
      float g = hash(floor(vUv * uRes / 1.5) + fract(uTime * 7.31) * 97.0) - 0.5;
      c.rgb += g * 0.055 * (0.35 + 2.6 * l * (1.0 - l));
      gl_FragColor = vec4(clamp(c.rgb, 0.0, 1.0), 1.0);
    }`,
};

// Une seule chaîne partagée par toutes les étapes : chaque étape y branche sa scène et sa
// caméra (RenderPass et GTAOPass les relisent à chaque rendu). Une chaîne par étape gardait
// en mémoire GPU sept jeux de cibles plein écran.
export function makePost(renderer, { lowPower, frozenGrain = false }) {
  const composer = new EffectComposer(renderer);
  const renderPass = new RenderPass(null, null);
  composer.addPass(renderPass);

  let gtao = null;
  if (!lowPower) {
    gtao = new GTAOPass(null, new THREE.PerspectiveCamera(), 1, 1);
    gtao.updateGtaoMaterial({ radius: 0.012, distanceExponent: 1.5, thickness: 0.004, scale: 1.0, samples: 16 });
    gtao.updatePdMaterial({ lumaPhi: 10, depthPhi: 2, normalPhi: 3, radius: 6, rings: 2, samples: 16 });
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
  composer.addPass(finish);

  let tilt = 4;
  let w = 1, h = 1, pr = 1;
  const applyTilt = () => {
    hTilt.uniforms.h.value = tilt / (w * pr);
    vTilt.uniforms.v.value = tilt / (h * pr);
  };

  return {
    composer, gtao, bloom,
    setSize(width, height, pixelRatio) {
      w = width; h = height; pr = pixelRatio;
      composer.setPixelRatio(pr);
      composer.setSize(w, h);
      finish.uniforms.uRes.value.set(w * pr, h * pr);
      applyTilt();
    },
    // scène et réglages de l'étape à dessiner
    render(dt, focusY01, { scene, camera, tilt: stepTilt = 4, bloom: bloomStrength = 0.25 }) {
      renderPass.scene = scene;
      renderPass.camera = camera;
      if (gtao) { gtao.scene = scene; gtao.camera = camera; }
      bloom.strength = bloomStrength;
      if (stepTilt !== tilt) { tilt = stepTilt; applyTilt(); }
      hTilt.uniforms.r.value = focusY01;
      vTilt.uniforms.r.value = focusY01;
      if (!frozenGrain) finish.uniforms.uTime.value += dt;   // grain figé si mouvement réduit
      composer.render(dt);
    },
  };
}
