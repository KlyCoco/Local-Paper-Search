import * as THREE from 'three';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { colors, sceneConfig } from './universeConfig.js';
import surfaceUrl from './textures/star-surface.png';
import grainUrl from './textures/photosphere-grain.png';
import glowUrl from './textures/soft-glow.png';
import sparkleUrl from './textures/sparkle.png';
import nebulaUrl from './textures/nebula-mist.png';
import spaceUrl from './textures/deep-space.png';

export async function loadUniverseTextures() {
  const loader = new THREE.TextureLoader();
  const entries = Object.entries({
    surface: surfaceUrl, grain: grainUrl, glow: glowUrl,
    sparkle: sparkleUrl, mist: nebulaUrl, sky: spaceUrl
  });
  const loaded = await Promise.allSettled(entries.map(async ([name, url]) => {
    const texture = await loader.loadAsync(url);
    texture.colorSpace = name === 'surface' ? THREE.NoColorSpace : THREE.SRGBColorSpace;
    return [name, texture];
  }));
  const textures = Object.fromEntries(loaded.filter(item => item.status === 'fulfilled').map(item => item.value));
  const failure = loaded.find(item => item.status === 'rejected');
  if (failure) {
    disposeUniverseTextures(textures);
    throw failure.reason;
  }
  textures.surface.wrapS = textures.grain.wrapS = THREE.RepeatWrapping;
  textures.grain.anisotropy = 4;
  return textures;
}

export function disposeUniverseTextures(textures) {
  Object.values(textures).forEach(texture => texture.dispose());
}

function featherSprite(shader) {
  shader.fragmentShader = shader.fragmentShader.replace('#include <map_fragment>', [
    '#include <map_fragment>',
    '#ifdef USE_MAP',
    '  vec2 edge = min(vMapUv, 1.0 - vMapUv);',
    '  diffuseColor.a *= smoothstep(0.0, 0.22, min(edge.x, edge.y));',
    '#endif'
  ].join('\n'));
}

function sprite(texture, tint, width, height, opacity) {
  const object = new THREE.Sprite(new THREE.SpriteMaterial({
    map: texture, color: tint, opacity, transparent: true, depthWrite: false,
    blending: THREE.AdditiveBlending, toneMapped: false
  }));
  object.material.onBeforeCompile = featherSprite;
  object.scale.set(width, height, 1);
  object.raycast = () => {};
  return object;
}

function createDeepStars(texture) {
  THREE.MathUtils.seededRandom(1979);
  const random = () => THREE.MathUtils.seededRandom();
  const starColors = colors.dust.map(color => new THREE.Color(color));
  const far = { positions: [], shades: [] };
  const near = { positions: [], shades: [] };
  for (let i = 0; i < sceneConfig.dustCount; i++) {
    const field = i % 13 === 0 ? near : far;
    const rad = field === near ? 255 + random() * 540 : 475 + random() * 1380;
    const height = 2 * random() - 1;
    const angle = random() * 2 * Math.PI;
    const plane = rad * Math.sqrt(1 - height * height);
    field.positions.push(plane * Math.cos(angle), rad * height, plane * Math.sin(angle));
    const shade = 0.25 + Math.pow(random(), 3) * 0.75;
    const tint = starColors[Math.floor(random() * starColors.length)];
    field.shades.push(tint.r * shade, tint.g * shade, tint.b * shade);
  }
  return [far, near].map((field, index) => {
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.Float32BufferAttribute(field.positions, 3));
    geometry.setAttribute('color', new THREE.Float32BufferAttribute(field.shades, 3));
    return new THREE.Points(geometry, new THREE.PointsMaterial({
      map: texture, size: index ? 7.4 : 4.9, opacity: index ? 0.55 : 0.75,
      vertexColors: true, transparent: true, alphaTest: 0.025, depthWrite: false,
      blending: THREE.AdditiveBlending, toneMapped: false
    }));
  });
}

function atmosphere() {
  return new THREE.Mesh(
    new THREE.SphereGeometry(sceneConfig.radius, 72, 48),
    new THREE.ShaderMaterial({
      uniforms: {
        tint: { value: new THREE.Color(colors.atmosphere) },
        lightDirection: { value: new THREE.Vector3(0.79, 0.44, -0.41).normalize() }
      },
      vertexShader: [
        'varying vec3 point;',
        'varying vec3 surfaceNormal;',
        'void main() {',
        '  point = (modelMatrix * vec4(position, 1.0)).xyz;',
        '  surfaceNormal = normalize(mat3(modelMatrix) * normal);',
        '  gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);',
        '}'
      ].join('\n'),
      fragmentShader: [
        'uniform vec3 tint;',
        'uniform vec3 lightDirection;',
        'varying vec3 point;',
        'varying vec3 surfaceNormal;',
        'void main() {',
        '  vec3 normal = normalize(surfaceNormal);',
        '  vec3 sight = normalize(cameraPosition - point);',
        '  float rim = 1.0 - max(0.0, dot(normal, sight));',
        '  float illumination = 0.29 + 0.71 * pow(max(0.0, dot(normal, lightDirection)), 1.4);',
        '  float opacity = (0.072 * pow(rim, 4.3) + 0.23 * pow(rim, 14.0)) * illumination;',
        '  gl_FragColor = vec4(tint, opacity);',
        '  #include <colorspace_fragment>',
        '}'
      ].join('\n'),
      side: THREE.FrontSide, transparent: true, depthWrite: false,
      blending: THREE.AdditiveBlending, toneMapped: false
    })
  );
}

function createOrbit(radius, index) {
  const widths = [6.4, 2.5, 1.9];
  const inclinations = [[1.38, 0.04, -0.16], [0.74, -0.51, 0.29], [1.19, 0.67, 0.66]];
  const width = widths[index];
  const orbit = new THREE.Mesh(
    new THREE.RingGeometry(radius - width, radius + width, 180),
    new THREE.ShaderMaterial({
      uniforms: {
        tint: { value: new THREE.Color(colors.orbit[index]) },
        radius: { value: radius },
        width: { value: width },
        phase: { value: index * 2.1 },
        brightness: { value: [0.25, 0.24, 0.18][index] }
      },
      vertexShader: [
        'varying vec2 local;',
        'void main() {',
        '  local = position.xy;',
        '  gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);',
        '}'
      ].join('\n'),
      fragmentShader: [
        'uniform vec3 tint;',
        'uniform float radius;',
        'uniform float width;',
        'uniform float phase;',
        'uniform float brightness;',
        'varying vec2 local;',
        'void main() {',
        '  float angle = atan(local.y, local.x);',
        '  float spread = (length(local) - radius) / width;',
        '  float core = exp(-spread * spread * 35.0);',
        '  float edge = exp(-spread * spread * 6.0);',
        '  float light = 0.26 + 0.74 * pow(0.5 + 0.5 * cos(angle + phase), 2.0);',
        '  gl_FragColor = vec4(tint, brightness * (0.68 * core + 0.32 * edge) * light);',
        '  #include <colorspace_fragment>',
        '}'
      ].join('\n'),
      side: THREE.DoubleSide, transparent: true, depthWrite: false,
      blending: THREE.AdditiveBlending, toneMapped: false
    })
  );
  orbit.rotation.set(...inclinations[index]);
  return orbit;
}

function createSpace(textures) {
  const space = new THREE.Group();
  const sky = new THREE.Mesh(
    new THREE.SphereGeometry(2250, 36, 20),
    new THREE.MeshBasicMaterial({ map: textures.sky, color: '#c7a5ff', side: THREE.BackSide, toneMapped: false })
  );
  space.add(sky, ...createDeepStars(textures.sparkle));

  const anchor = sprite(textures.glow, '#715793', 1460, 1170, 0.22);
  anchor.position.set(20, -30, -170);
  space.add(anchor);
  const veils = [
    { position: [-132, 40, -235], tint: '#9b73d1', size: [840, 555], opacity: 0.146, angle: -0.24 },
    { position: [96, -66, -81], tint: '#a47ec4', size: [572, 385], opacity: 0.095, angle: 0.86 },
    { position: [18, 120, 176], tint: '#8172bd', size: [506, 322], opacity: 0.061, angle: 2.35 }
  ];
  for (const veil of veils) {
    const mist = sprite(textures.mist, veil.tint, ...veil.size, veil.opacity);
    mist.material.rotation = veil.angle;
    mist.position.fromArray(veil.position);
    space.add(mist);
  }
  const boundary = atmosphere();
  space.add(boundary);
  sceneConfig.orbitRadii.forEach((radius, index) => space.add(createOrbit(radius, index)));
  return space;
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

export function createUniverseVisuals(graph, textures) {
  const background = createSpace(textures);
  const removeBloom = installBloom(graph);
  const tone = graph.renderer();
  tone.toneMapping = THREE.ACESFilmicToneMapping;
  tone.toneMappingExposure = 1.03;
  graph.scene().add(background);

  const key = new THREE.DirectionalLight('#f2e8ff', 2.32);
  key.position.set(-110, 220, 135);
  const rim = new THREE.DirectionalLight('#b49af4', 1.5);
  rim.position.set(185, -40, -165);
  graph.lights([new THREE.HemisphereLight('#c4b4e6', '#2c2148', 0.67), key, rim]);

  function star(node) {
    const group = new THREE.Group();
    const tint = colors[node.layer];
    const core = node.layer === 'core';
    const outer = node.layer === 'outer';
    const segments = core ? [40, 27] : outer ? [9, 7] : [18, 13];
    // Graph object disposal releases its material maps, so each star owns its texture handles.
    const grain = outer ? null : textures.grain.clone();
    const material = new THREE.MeshStandardMaterial({
      color: tint, map: grain, bumpMap: grain, bumpScale: core ? 0.039 : 0.016,
      roughness: core ? 0.73 : 0.84, metalness: 0.03, transparent: true,
      emissive: core ? colors.coreEmission : tint,
      emissiveIntensity: core ? 1.28 : outer ? 0.26 : 0.35,
      emissiveMap: core ? textures.surface.clone() : null
    });
    const body = new THREE.Mesh(new THREE.SphereGeometry(1, ...segments), material);
    body.rotation.y = Math.PI * (node.x - node.z) / sceneConfig.radius;
    const hit = new THREE.Mesh(
      new THREE.SphereGeometry(outer ? 1.65 : 1.17, 8, 6),
      new THREE.MeshBasicMaterial({ visible: false })
    );
    group.add(body, hit);
    const halo = outer ? null : sprite(textures.glow.clone(), tint, core ? 6.2 : 3.85, core ? 6.2 : 3.85, core ? 0.43 : 0.19);
    if (halo) {
      halo.position.z = -0.12;
      group.add(halo);
    }

    const flecks = core ? Array.from({ length: 3 }, () => {
      const particle = sprite(textures.sparkle.clone(), tint, 0.39, 0.39, 0.6);
      group.add(particle);
      return particle;
    }) : [];
    material.addEventListener('dispose', () => material.emissiveMap?.dispose());
    node.visual = { group, body, material, halo, flecks };
    group.scale.setScalar(node.size);
    return group;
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

  return { star, dispose };
}
