import * as THREE from 'three';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { colors, sceneConfig } from './universeConfig.js';
import { seedFor } from './universeLayout.js';
import { PLANET_SURFACES, createPlanetTextures, disposePlanetTextures } from './universePlanetTextures.js';
import { createUniverseBackdrop } from './universeBackdrop.js';
import { createOrbitEffects } from './universeOrbitEffects.js';
import nebulaUrl from './textures/nebula.webp';
import galaxyUrl from './textures/galaxy.webp';

const SURFACES = Object.fromEntries(PLANET_SURFACES.map(surface => [surface.key, surface]));

const PLANET_VERTEX = `
  varying vec2 vUv;
  varying vec3 vWorldNormal;
  varying vec3 vWorldPosition;
  void main() {
    vUv = uv;
    vec4 world = modelMatrix * vec4(position, 1.);
    vWorldPosition = world.xyz;
    vWorldNormal = normalize(mat3(modelMatrix) * normal);
    gl_Position = projectionMatrix * viewMatrix * world;
  }`;

const PLANET_FRAGMENT = `
  uniform sampler2D map;
  uniform vec3 tint, rimColor, sunPosition;
  uniform float atmosphere, emphasis, dim, bumpStrength;
  varying vec2 vUv;
  varying vec3 vWorldNormal;
  varying vec3 vWorldPosition;

  float luma(vec3 color) {
    return dot(color, vec3(.299, .587, .114));
  }

  void main() {
    vec3 base = texture2D(map, vUv).rgb;
    vec3 albedo = base * tint;
    vec3 normal = normalize(vWorldNormal);
    vec3 helper = abs(normal.y) < .985 ? vec3(0., 1., 0.) : vec3(1., 0., 0.);
    vec3 tangent = normalize(cross(helper, normal));
    vec3 bitangent = cross(normal, tangent);
    float center = luma(base);
    float deltaX = luma(texture2D(map, vUv + vec2(.0026, 0.)).rgb);
    float deltaY = luma(texture2D(map, vUv + vec2(0., .0052)).rgb);
    normal = normalize(normal + (tangent * (center - deltaX) + bitangent * (center - deltaY)) * bumpStrength * 10.);

    vec3 sunDir = normalize(sunPosition - vWorldPosition);
    vec3 viewDir = normalize(cameraPosition - vWorldPosition);
    float ndl = dot(normal, sunDir);
    float day = smoothstep(-.16, .52, ndl);

    vec3 color = albedo * (.2 + day * 1.22);
    color += albedo * vec3(.3, .4, .62) * max(dot(normal, viewDir), 0.) * .2;
    color += albedo * vec3(1., .5, .2) * pow(1. - clamp(ndl, 0., 1.), 4.) * .3 * day;
    float specular = pow(max(dot(reflect(-sunDir, normal), viewDir), 0.), 34.) * .22;
    color += vec3(1., .93, .8) * specular;

    float rim = pow(1. - max(dot(normal, viewDir), 0.), 3.);
    float lit = smoothstep(-.42, .62, ndl);
    color += rimColor * rim * atmosphere * (.22 + .78 * lit);
    color += rimColor * rim * atmosphere * .2;
    color += albedo * rimColor * emphasis * .55;
    color += rimColor * rim * emphasis * 1.1;

    gl_FragColor = vec4(color * dim, 1.);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
  }`;

const SUN_VERTEX = PLANET_VERTEX;

const SUN_FRAGMENT = `
  uniform sampler2D plasma;
  uniform float time, dim, emphasis;
  varying vec2 vUv;
  varying vec3 vWorldNormal;
  varying vec3 vWorldPosition;
  void main() {
    vec2 uv1 = vUv + vec2(time * .0018, time * .0007);
    vec2 uv2 = vUv * 1.9 + vec2(time * -.0014, time * .0024);
    float a = texture2D(plasma, uv1).r;
    float b = texture2D(plasma, uv2).r;
    float heat = clamp(pow(a * .66 + b * .34, 2.1), 0., 1.);
    vec3 color = mix(vec3(.72, .12, .01), vec3(1., .38, .04), smoothstep(.02, .42, heat));
    color = mix(color, vec3(1., .68, .22), smoothstep(.42, .82, heat));
    color = mix(color, vec3(1., .89, .6), smoothstep(.84, 1., heat));
    color *= (.34 + .5 * heat) * vec3(1., .88, .7);
    vec3 normal = normalize(vWorldNormal);
    vec3 viewDir = normalize(cameraPosition - vWorldPosition);
    float limb = pow(1. - max(dot(normal, viewDir), 0.), 2.2);
    color += vec3(1., .48, .1) * limb * .6;
    color += vec3(1., .85, .55) * emphasis * .3;
    gl_FragColor = vec4(color * dim, 1.);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
  }`;

const HALO_VERTEX = `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.);
  }`;

const HALO_FRAGMENT = `
  uniform vec3 color;
  uniform float opacity;
  varying vec2 vUv;
  void main() {
    vec2 p = vUv - .5;
    float radius = length(p) * 2.;
    float glow = exp(-radius * radius * 3.2) * .7 + exp(-radius * radius * 15.) * .45;
    glow *= smoothstep(1., .66, radius);
    gl_FragColor = vec4(color, glow * opacity);
    #include <colorspace_fragment>
  }`;

const CORONA_FRAGMENT = `
  uniform vec3 tint;
  uniform float opacity, spin, rayCount, sharpen;
  varying vec2 vUv;
  void main() {
    vec2 p = vUv - .5;
    float radius = length(p) * 2.;
    float angle = atan(p.y, p.x) + spin;
    float rays = pow(.5 + .5 * cos(angle * rayCount), sharpen)
      + .55 * pow(.5 + .5 * cos(angle * (rayCount * .5) + 1.7), sharpen * .7);
    float halo = exp(-radius * radius * 3.4);
    float ring = exp(-pow((radius - .56) * 4.2, 2.));
    float mask = smoothstep(.16, .38, radius) * smoothstep(1., .52, radius);
    float light = (halo * .62 + ring * (.16 + rays * .8)) * mask;
    gl_FragColor = vec4(tint * (light * opacity * 1.55), light * opacity);
    #include <colorspace_fragment>
  }`;

const RING_VERTEX = `
  varying vec2 vLocal;
  varying float vAngle;
  void main() {
    vLocal = position.xy;
    vAngle = atan(position.y, position.x);
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.);
  }`;

const RING_FRAGMENT = `
  uniform sampler2D noise;
  uniform vec3 colorA, colorB;
  uniform float innerRadius, outerRadius, opacity, bandFrequency;
  varying vec2 vLocal;
  varying float vAngle;
  void main() {
    float radius = length(vLocal);
    float t = (radius - innerRadius) / (outerRadius - innerRadius);
    if (t < 0. || t > 1.) discard;
    float detail = texture2D(noise, vec2(vAngle / 6.2831853, (radius - innerRadius) / (outerRadius - innerRadius) * .6)).r;
    float bands = sin(t * bandFrequency + detail * 7.) * .5 + .5;
    float lane = smoothstep(0., .06, t) * (1. - smoothstep(.84, 1., t));
    float gap = .55 + .45 * smoothstep(.03, .09, abs(fract(t * 7.) - .5));
    vec3 color = mix(colorA, colorB, detail);
    gl_FragColor = vec4(color, bands * lane * gap * opacity * (0.4 + 0.6 * detail));
    #include <colorspace_fragment>
  }`;

export async function loadUniverseTextures() {
  const loader = new THREE.TextureLoader();
  const entries = Object.entries({
    nebula: nebulaUrl,
    galaxy: galaxyUrl
  });
  const loaded = await Promise.allSettled(entries.map(async ([name, url]) => {
    const texture = await loader.loadAsync(url);
    texture.colorSpace = THREE.SRGBColorSpace;
    texture.wrapS = THREE.RepeatWrapping;
    return [name, texture];
  }));
  const textures = Object.fromEntries(loaded.filter(item => item.status === 'fulfilled').map(item => item.value));
  const failure = loaded.find(item => item.status === 'rejected');
  if (failure) {
    disposeUniverseTextures(textures);
    throw failure.reason;
  }
  textures.nebula.wrapS = THREE.RepeatWrapping;
  textures.galaxy.wrapS = THREE.RepeatWrapping;
  textures.planets = createPlanetTextures();
  return textures;
}

export function disposeUniverseTextures(textures) {
  Object.values(textures).forEach(texture => {
    if (texture && texture.isTexture) texture.dispose();
  });
  if (textures.planets) disposePlanetTextures(textures.planets);
}

export function isSoftwareRenderer(renderer) {
  const gl = renderer.getContext();
  const extension = gl.getExtension('WEBGL_debug_renderer_info');
  const name = extension ? gl.getParameter(extension.UNMASKED_RENDERER_WEBGL) : '';
  return /swiftshader|llvmpipe|softpipe|software rasterizer|basic render driver/i.test(name);
}

function installBloom(graph) {
  if (isSoftwareRenderer(graph.renderer())) return () => {};
  const composer = graph.postProcessingComposer();
  const { threshold, strength, radius, resolution } = sceneConfig.bloom;
  const bloom = new UnrealBloomPass(new THREE.Vector2(32, 32), strength, radius, threshold);
  const setSize = bloom.setSize.bind(bloom);
  bloom.setSize = (width, height) => setSize(Math.max(32, width * resolution), Math.max(32, height * resolution));
  const output = new OutputPass();
  composer.addPass(bloom);
  composer.addPass(output);
  return () => {
    composer.removePass(output);
    composer.removePass(bloom);
    output.dispose();
    bloom.dispose();
  };
}

function halo(color, opacity) {
  const mesh = new THREE.Mesh(
    new THREE.PlaneGeometry(1, 1),
    new THREE.ShaderMaterial({
      uniforms: { color: { value: new THREE.Color(color) }, opacity: { value: opacity } },
      vertexShader: HALO_VERTEX,
      fragmentShader: HALO_FRAGMENT,
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      toneMapped: false
    })
  );
  mesh.raycast = () => {};
  mesh.renderOrder = 2;
  return mesh;
}

function corona(tint, opacity, rayCount = 6, sharpen = 14) {
  const mesh = new THREE.Mesh(
    new THREE.PlaneGeometry(1, 1),
    new THREE.ShaderMaterial({
      uniforms: {
        tint: { value: new THREE.Color(tint) },
        opacity: { value: opacity },
        spin: { value: 0 },
        rayCount: { value: rayCount },
        sharpen: { value: sharpen }
      },
      vertexShader: HALO_VERTEX,
      fragmentShader: CORONA_FRAGMENT,
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      toneMapped: false
    })
  );
  mesh.raycast = () => {};
  mesh.renderOrder = 3;
  return mesh;
}

function planetTint(node, surface) {
  const cool = seedFor('tone/' + node.id) > 0.5;
  const tint = new THREE.Color(cool ? '#e6efff' : '#fff0dd');
  const rim = new THREE.Color(surface.rim);
  return tint.lerp(rim, node.layer === 'outer' ? 0.1 : 0.14);
}

function surfaceFor(node) {
  const hash = seedFor('surface/' + node.id);
  if (node.layer === 'inner') {
    if (hash < 0.26) return 'terran';
    if (hash < 0.44) return 'ocean';
    if (hash < 0.68) return 'gasAmber';
    if (hash < 0.85) return 'gasViolet';
    return 'ice';
  }
  if (hash < 0.34) return 'rockyWarm';
  if (hash < 0.58) return 'rockyCool';
  if (hash < 0.74) return 'ice';
  if (hash < 0.86) return 'gasTeal';
  if (hash < 0.94) return 'gasAmber';
  return 'ocean';
}

function planetMaterial(node, textures, sunPosition) {
  const key = surfaceFor(node);
  const surface = SURFACES[key];
  return new THREE.ShaderMaterial({
    uniforms: {
      map: { value: textures.planets[key] },
      tint: { value: planetTint(node, surface) },
      rimColor: { value: new THREE.Color(surface.rim) },
      sunPosition: { value: sunPosition },
      atmosphere: { value: node.layer === 'inner' ? 0.92 : 0.46 },
      emphasis: { value: 0 },
      dim: { value: 0 },
      bumpStrength: { value: surface.bump }
    },
    vertexShader: PLANET_VERTEX,
    fragmentShader: PLANET_FRAGMENT
  });
}

function planetRing(node, textures) {
  const warm = seedFor('ringtone/' + node.id) > 0.4;
  const mesh = new THREE.Mesh(
    new THREE.RingGeometry(1.42, 2.26, 96, 1),
    new THREE.ShaderMaterial({
      uniforms: {
        noise: { value: textures.nebula },
        colorA: { value: new THREE.Color(warm ? '#e8c48f' : '#a9dcff') },
        colorB: { value: new THREE.Color(warm ? '#fff0cc' : '#e8f7ff') },
        innerRadius: { value: 1.42 },
        outerRadius: { value: 2.26 },
        opacity: { value: 0.62 },
        bandFrequency: { value: 96 }
      },
      vertexShader: RING_VERTEX,
      fragmentShader: RING_FRAGMENT,
      transparent: true,
      depthWrite: false,
      side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending,
      toneMapped: false
    })
  );
  mesh.rotation.x = -Math.PI / 2 + (seedFor('ringtilt/' + node.id) - 0.5) * 0.55;
  mesh.rotation.z = (seedFor('ringroll/' + node.id) - 0.5) * 0.6;
  mesh.raycast = () => {};
  mesh.renderOrder = 1;
  return mesh;
}

function backgroundGiant(giant, textures, sunPosition) {
  const group = new THREE.Group();
  group.position.set(...giant.position);
  const surface = SURFACES[giant.surface];
  const material = new THREE.ShaderMaterial({
    uniforms: {
      map: { value: textures.planets[giant.surface] },
      tint: { value: new THREE.Color('#eef4ff') },
      rimColor: { value: new THREE.Color(surface.rim) },
      sunPosition: { value: sunPosition },
      atmosphere: { value: 0.85 },
      emphasis: { value: 0 },
      dim: { value: 0.55 },
      bumpStrength: { value: surface.bump }
    },
    vertexShader: PLANET_VERTEX,
    fragmentShader: PLANET_FRAGMENT
  });
  const body = new THREE.Mesh(new THREE.SphereGeometry(1, 48, 32), material);
  body.scale.setScalar(giant.size);
  body.rotation.set(...giant.tilt);
  group.add(body);
  if (giant.ring) {
    const ring = planetRing({ id: 'background/ring', layer: 'inner' }, textures);
    ring.geometry.dispose();
    ring.geometry = new THREE.RingGeometry(1.35, 2.75, 128, 1);
    ring.material.uniforms.innerRadius.value = 1.35;
    ring.material.uniforms.outerRadius.value = 2.75;
    ring.material.uniforms.bandFrequency.value = 34;
    ring.material.uniforms.opacity.value = 0.46;
    ring.scale.setScalar(giant.size * 1.15);
    ring.rotation.set(-Math.PI / 2 + 0.35, 0, 0.2);
    group.add(ring);
  }
  const glow = halo(surface.rim, 0.24);
  glow.scale.setScalar(giant.size * 4.4);
  group.add(glow);
  group.userData.body = body;
  group.userData.glow = glow;
  return group;
}

export function createUniverseVisuals(graph, textures) {
  const background = new THREE.Group();
  const backdrop = createUniverseBackdrop(textures);
  const orbits = createOrbitEffects();
  background.add(backdrop.group, orbits.group);
  const sunPosition = new THREE.Vector3();
  const giants = sceneConfig.backgroundGiants.map(giant => backgroundGiant(giant, textures, sunPosition));
  giants.forEach(giant => background.add(giant));
  const removeBloom = installBloom(graph);
  const renderer = graph.renderer();
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.06;
  graph.scene().add(background);

  const planets = [];
  let ringed = new Set();
  let clock = 0;

  function star(node) {
    const group = new THREE.Group();
    const core = node.layer === 'core';
    const outer = node.layer === 'outer';

    if (core) {
      const material = new THREE.ShaderMaterial({
        uniforms: {
          plasma: { value: textures.planets.sun },
          time: { value: 0 },
          dim: { value: 0 },
          emphasis: { value: 0 }
        },
        vertexShader: SUN_VERTEX,
        fragmentShader: SUN_FRAGMENT
      });
      const body = new THREE.Mesh(new THREE.SphereGeometry(1, 64, 48), material);
      const flare = corona('#ffd9a0', 0.34, 6, 16);
      flare.material.uniforms.opacity.value = 0;
      flare.scale.setScalar(6.4);
      const blueFlare = corona('#cfe4ff', 0.2, 9, 22);
      blueFlare.material.uniforms.opacity.value = 0;
      blueFlare.scale.setScalar(4.4);
      const glow = halo('#ffbd6e', 0.26);
      glow.material.uniforms.opacity.value = 0;
      glow.scale.setScalar(6.6);
      const hit = new THREE.Mesh(
        new THREE.SphereGeometry(1.4, 10, 8),
        new THREE.MeshBasicMaterial({ visible: false })
      );
      group.add(body, glow, flare, blueFlare, hit);
      const visual = {
        group, body, material, kind: 'sun',
        halos: [{ mesh: glow, base: 0.26 }],
        coronas: [{ mesh: flare, base: 0.34 }, { mesh: blueFlare, base: 0.2 }],
        glows: [
          { mesh: glow, base: 0.26 },
          { mesh: flare, base: 0.34 },
          { mesh: blueFlare, base: 0.2 }
        ],
        spin: 0.014
      };
      planets.push(visual);
      node.visual = visual;
      group.scale.setScalar(node.size);
      return group;
    }

    const key = surfaceFor(node);
    const surface = SURFACES[key];
    const material = planetMaterial(node, textures, sunPosition);
    const body = new THREE.Mesh(
      new THREE.SphereGeometry(1, outer ? 20 : 48, outer ? 14 : 32),
      material
    );
    body.rotation.y = seedFor('spin/' + node.id) * Math.PI * 2;
    const prominence = Math.min(1, Math.max(0, node.coverage ?? 0));
    const glowBase = outer ? 0.2 + prominence * 0.22 : 0.3 + prominence * 0.16;
    const glow = halo(surface.rim, glowBase);
    glow.material.uniforms.opacity.value = 0;
    glow.scale.setScalar(outer ? 3.4 + prominence * 0.55 : 3);
    const hit = new THREE.Mesh(
      new THREE.SphereGeometry(outer ? 1.7 : 1.22, 8, 6),
      new THREE.MeshBasicMaterial({ visible: false })
    );
    group.add(body, glow, hit);
    let ring = null;
    if (ringed.has(node.id)) {
      ring = planetRing(node, textures);
      ring.scale.setScalar(1);
      group.add(ring);
    }
    const visual = {
      group, body, material, kind: 'planet', ring,
      halos: [{ mesh: glow, base: glowBase }],
      glows: [{ mesh: glow, base: glowBase }],
      spin: (seedFor('rot/' + node.id) * 0.5 + 0.12) * (outer ? 1.4 : 1)
    };
    planets.push(visual);
    node.visual = visual;
    group.scale.setScalar(node.size);
    return group;
  }

  function plan(nodes) {
    planets.length = 0;
    ringed = new Set();
    const inner = nodes.filter(node => node.layer === 'inner')
      .sort((a, b) => seedFor('ring/' + a.id) - seedFor('ring/' + b.id));
    inner.slice(0, Math.min(inner.length, 2)).forEach(node => ringed.add(node.id));
  }

  function dispose() {
    removeBloom();
    background.removeFromParent();
    background.traverse(item => {
      item.geometry?.dispose();
      item.material?.dispose();
    });
    disposeUniverseTextures(textures);
  }

  return {
    star,
    plan,
    dispose,
    reveal: value => orbits.reveal(value),
    highlight: value => orbits.highlight(value),
    resize: ratio => {
      orbits.resize(ratio);
      backdrop.resize(ratio);
    },
    update(dt, camera, coreNode) {
      clock += dt;
      orbits.update(dt);
      backdrop.update(dt, camera);
      if (coreNode && Number.isFinite(coreNode.x)) sunPosition.set(coreNode.x, coreNode.y, coreNode.z);
      for (const giant of giants) {
        giant.userData.body.rotation.y += dt * 0.02;
        giant.userData.glow.quaternion.copy(camera.quaternion);
      }
      for (const visual of planets) {
        visual.body.rotation.y += visual.spin * dt;
        for (const item of visual.halos) item.mesh.quaternion.copy(camera.quaternion);
        for (const item of visual.coronas || []) {
          item.mesh.quaternion.copy(camera.quaternion);
          item.mesh.material.uniforms.spin.value += dt * 0.025;
        }
        if (visual.kind === 'sun') visual.material.uniforms.time.value = clock;
      }
      if (!camera) return;
    }
  };
}
