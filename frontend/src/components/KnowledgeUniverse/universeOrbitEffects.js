import * as THREE from 'three';
import { colors, sceneConfig } from './universeConfig.js';

const inclinations = [
  [1.3, 0.06, -0.14],
  [0.58, -0.48, 0.32],
  [1.12, 0.62, 0.48],
  [1.44, -0.16, 0.1]
];

const widths = [4.2, 2.6, 1.9, 1.45];
const brightness = [0.56, 0.32, 0.21, 0.15];
const rates = [0.2, 0.26, 0.16, 0.11];

function orbitRing(radius, index, clock, reveal, focus) {
  const width = widths[index];
  const material = new THREE.ShaderMaterial({
    uniforms: {
      tint: { value: new THREE.Color(colors.orbit[index]) },
      radius: { value: radius },
      width: { value: width },
      phase: { value: index * 2.1 },
      brightness: { value: brightness[index] },
      rate: { value: rates[index] },
      elapsed: clock,
      reveal,
      focus
    },
    vertexShader: `
      varying vec2 local;
      void main() {
        local = position.xy;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.);
      }`,
    fragmentShader: `
      uniform vec3 tint;
      uniform float radius, width, phase, brightness, rate, elapsed, reveal, focus;
      varying vec2 local;
      void main() {
        float angle = atan(local.y, local.x);
        float spread = (length(local) - radius) / width;
        float core = exp(-spread * spread * 22.);
        float glow = exp(-spread * spread * 4.2);
        float gradient = .24 + .76 * pow(.5 + .5 * cos(angle + phase), 1.8);
        vec3 color = mix(tint, mix(tint, vec3(.84, .94, 1.), .32), gradient);
        float behind = mod(3.14159265 + phase + elapsed * rate - angle, 6.2831853) - 3.14159265;
        float headDistance = behind * radius / 3.2;
        float head = exp(-headDistance * headDistance);
        float tail = smoothstep(-.005, .01, behind) * exp(-max(0., behind) * 42.);
        float base = brightness * gradient * (.76 * core + .26 * glow);
        float pulse = (.62 * head + .3 * tail) * (.72 * core + .28 * glow);
        float lift = 1. + focus * .6;
        gl_FragColor = vec4(mix(color, vec3(.9, .96, 1.), head * .7 + tail * .12),
          (base + pulse) * lift * reveal);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
    side: THREE.DoubleSide,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending
  });
  const ring = new THREE.Mesh(new THREE.RingGeometry(radius - width, radius + width, 256), material);
  ring.rotation.set(...inclinations[index]);
  return ring;
}

// A soft glowing veil under the particles so the belts read as light, not dots.
function dustHaze(options, clock, reveal) {
  const material = new THREE.ShaderMaterial({
    uniforms: {
      tint: { value: new THREE.Color(options.tint) },
      radius: { value: options.radius },
      width: { value: options.width },
      opacity: { value: options.opacity },
      phase: { value: options.phase },
      speed: { value: options.speed },
      elapsed: clock,
      reveal
    },
    vertexShader: `
      varying vec2 local;
      void main() {
        local = position.xy;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.);
      }`,
    fragmentShader: `
      uniform vec3 tint;
      uniform float radius, width, opacity, phase, speed, elapsed, reveal;
      varying vec2 local;
      void main() {
        float distanceFromCore = length(local);
        float spread = (distanceFromCore - radius) / width;
        float band = exp(-spread * spread * 2.4);
        float angle = atan(local.y, local.x);
        float grain = .82 + .18 * sin(angle * 17. + spread * 4. + elapsed * .02);
        float stream = .78 + .22 * sin(angle * 3. + phase + elapsed * speed);
        float edge = smoothstep(.02, .2, abs(spread)) * (1. - smoothstep(.68, 1., abs(spread)));
        gl_FragColor = vec4(tint, band * grain * stream * edge * opacity * reveal);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
    side: THREE.DoubleSide,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending
  });
  const mesh = new THREE.Mesh(new THREE.RingGeometry(options.radius - options.width, options.radius + options.width, 192), material);
  mesh.rotation.set(options.tilt, 0, options.roll);
  mesh.renderOrder = -1;
  mesh.raycast = () => {};
  return mesh;
}

function seededRandom(seed) {
  let state = seed >>> 0;
  return () => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    return state / 4294967296;
  };
}

function gaussian(random) {
  return (random() + random() + random() + random() - 2) * 0.62;
}

function dustBelt(options, clock, reveal, focus) {
  const { count, inner, outer, thickness, sizeMin, sizeMax, seed } = options;
  const random = seededRandom(seed);
  const positions = new Float32Array(count * 3);
  const orbit = new Float32Array(count * 4);
  const variation = new Float32Array(count * 3);
  for (let index = 0; index < count; index++) {
    const radius = THREE.MathUtils.lerp(inner, outer, Math.sqrt(random()));
    orbit[index * 4] = radius;
    orbit[index * 4 + 1] = random() * Math.PI * 2;
    orbit[index * 4 + 2] = gaussian(random) * thickness;
    orbit[index * 4 + 3] = THREE.MathUtils.lerp(sizeMin, sizeMax, random() ** 1.6);
    variation[index * 3] = random();
    variation[index * 3 + 1] = random();
    variation[index * 3 + 2] = random();
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
  geometry.setAttribute('aOrbit', new THREE.BufferAttribute(orbit, 4));
  geometry.setAttribute('aRand', new THREE.BufferAttribute(variation, 3));
  const material = new THREE.ShaderMaterial({
    uniforms: {
      elapsed: clock,
      pixelRatio: { value: 1 },
      opacity: { value: options.opacity },
      colorA: { value: new THREE.Color(options.colors[0]) },
      colorB: { value: new THREE.Color(options.colors[1]) },
      colorC: { value: new THREE.Color(options.colors[2]) },
      reveal,
      focus
    },
    vertexShader: `
      uniform float elapsed, pixelRatio;
      uniform vec3 uColorA, uColorB, uColorC;
      attribute vec4 aOrbit;
      attribute vec3 aRand;
      varying vec3 vTint;
      varying float vGlow, vSpark;
      void main() {
        float speed = .011 + aRand.y * .02;
        float angle = aOrbit.y + elapsed * speed;
        vec3 point = vec3(cos(angle) * aOrbit.x, aOrbit.z, sin(angle) * aOrbit.x);
        point.y += sin(angle * 3.1 + aRand.x * 6.2831853) * .9;
        vec4 view = modelViewMatrix * vec4(point, 1.);
        gl_Position = projectionMatrix * view;
        float depthScale = 880. / max(1., -view.z);
        gl_PointSize = aOrbit.w * pixelRatio * clamp(depthScale, .55, 2.4);
        float twinkle = .55 + .45 * sin(elapsed * (.6 + aRand.x * 2.4) + aRand.x * 12.);
        vGlow = twinkle;
        vSpark = smoothstep(.93, .99, aRand.z);
        vTint = mix(mix(uColorA, uColorB, smoothstep(0., .62, aRand.z)), uColorC, smoothstep(.78, 1., aRand.z) * .75);
      }`,
    fragmentShader: `
      uniform float opacity, reveal, focus;
      uniform vec3 uColorA, uColorB, uColorC;
      varying vec3 vTint;
      varying float vGlow, vSpark;
      void main() {
        vec2 p = abs(gl_PointCoord - .5);
        float radius = dot(p, p);
        float dotGlow = exp(-26. * radius);
        float rays = exp(-abs(p.x) * 110.) * exp(-abs(p.y) * 14.)
          + exp(-abs(p.y) * 110.) * exp(-abs(p.x) * 14.);
        float alpha = dotGlow + rays * vSpark * .8;
        gl_FragColor = vec4(vTint, alpha * opacity * vGlow * reveal * (1. + focus * .14));
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending
  });
  const points = new THREE.Points(geometry, material);
  points.frustumCulled = false;
  points.raycast = () => {};
  points.userData.material = material;
  return points;
}

export function createOrbitEffects() {
  const group = new THREE.Group();
  group.name = 'Universe energy orbits';
  const clock = { value: 0 };
  const reveal = { value: 1 };
  const focus = { value: 0 };
  let focusTarget = 0;
  sceneConfig.orbitRadii.forEach((radius, index) => group.add(orbitRing(radius, index, clock, reveal, focus)));

  const belts = [
    dustBelt({
      count: 7200, inner: 78, outer: 144, thickness: 2.4, sizeMin: 0.7, sizeMax: 2.9,
      colors: ['#ffd18a', '#ff9f5e', '#bcd8ff'], opacity: 1.1, seed: 211
    }, clock, reveal, focus),
    dustBelt({
      count: 6000, inner: 146, outer: 210, thickness: 3.6, sizeMin: 0.7, sizeMax: 3.1,
      colors: ['#8fd4ff', '#ffd8a2', '#e8f4ff'], opacity: 0.85, seed: 977
    }, clock, reveal, focus),
    dustBelt({
      count: 16000, inner: 230, outer: 375, thickness: 9, sizeMin: 0.5, sizeMax: 2.05,
      colors: ['#7fb4ff', '#c9dcff', '#ffcf96'], opacity: 0.78, seed: 1487
    }, clock, reveal, focus),
    dustBelt({
      count: 9000, inner: 55, outer: 205, thickness: 12, sizeMin: 0.32, sizeMax: 1.05,
      colors: ['#ffd9a6', '#9cc8ff', '#ffe9c9'], opacity: 0.42, seed: 3719
    }, clock, reveal, focus)
  ];
  belts.forEach(belt => group.add(belt));

  group.add(dustHaze({
    radius: 116, width: 74, tint: '#ffc27a', opacity: 0.028,
    phase: 0.6, speed: 0.03, tilt: Math.PI / 2 + 0.02, roll: 0.08
  }, clock, reveal));
  group.add(dustHaze({
    radius: 198, width: 84, tint: '#7fb8ff', opacity: 0.02,
    phase: 2.4, speed: -0.024, tilt: Math.PI / 2 - 0.05, roll: -0.12
  }, clock, reveal));

  const galactic = dustBelt({
    count: 4800, inner: 620, outer: 1580, thickness: 105, sizeMin: 0.7, sizeMax: 2.6,
    colors: ['#5c86d8', '#a8c4ff', '#ffd9b0'], opacity: 0.32, seed: 3307
  }, clock, reveal, focus);
  galactic.rotation.set(0.46, 0.35, 0.22);
  group.add(galactic);

  const resize = ratio => {
    for (const belt of belts) belt.userData.material.uniforms.pixelRatio.value = ratio;
    galactic.userData.material.uniforms.pixelRatio.value = ratio;
  };

  return {
    group,
    update(dt) {
      clock.value += dt;
      focus.value += (focusTarget - focus.value) * Math.min(1, dt * 5);
    },
    reveal(value) { reveal.value = value; },
    highlight(value) { focusTarget = value ? 1 : 0; },
    resize
  };
}
