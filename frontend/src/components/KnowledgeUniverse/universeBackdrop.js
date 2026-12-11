import * as THREE from 'three';

const additive = {
  transparent: true,
  depthWrite: false,
  blending: THREE.AdditiveBlending,
  toneMapped: false
};

// Far stars barely move; near dust drifts more, which is what sells the depth.
const starLayers = [
  { name: 'Distant stars', count: 9000, range: [1500, 2260], drift: 0.35, parallax: 0.018, accentChance: 0.006 },
  { name: 'Mid-distance stars', count: 2800, range: [820, 1450], drift: 0.8, parallax: 0.05, accentChance: 0.02 },
  { name: 'Nearby starlight', count: 220, range: [420, 780], drift: 1.4, parallax: 0.09, accentChance: 0.03 }
];

function starField(layer, clock, pixelRatio, seed) {
  function random() {
    seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
    return seed / 4294967296;
  }
  const positions = [];
  const variations = [];
  const [inner, outer] = layer.range;
  for (let i = 0; i < layer.count; i++) {
    const distance = THREE.MathUtils.lerp(inner, outer, random() ** 0.75);
    const latitude = 2 * random() - 1;
    const angle = random() * 2 * Math.PI;
    const radius = distance * Math.sqrt(1 - latitude * latitude);
    positions.push(radius * Math.cos(angle), distance * latitude, radius * Math.sin(angle));
    variations.push(
      random(),
      random(),
      random(),
      random() < layer.accentChance ? 0.55 + random() * 0.45 : 0
    );
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geometry.setAttribute('variation', new THREE.Float32BufferAttribute(variations, 4));
  const material = new THREE.ShaderMaterial({
    ...additive,
    uniforms: { elapsed: clock, pixelRatio, drift: { value: layer.drift } },
    vertexShader: `
      uniform float elapsed, drift, pixelRatio;
      attribute vec4 variation;
      varying float light, tone, flare;
      void main() {
        float phase = variation.x * 6.2831853;
        float flow = elapsed * (.05 + variation.y * .06);
        vec3 offset = vec3(
          sin(phase + flow) - sin(phase),
          cos(phase + flow * .63) - cos(phase),
          sin(phase + flow * .81) - sin(phase)
        );
        vec4 view = modelViewMatrix * vec4(position + drift * offset * vec3(9., 7., 9.), 1.);
        gl_Position = projectionMatrix * view;
        float depthScale = 760. / max(1., -view.z);
        float ordinary = clamp((1.7 + 3.2 * pow(variation.y, 3.)) * depthScale, 1.1, 4.2);
        float bright = clamp((11. + 15. * variation.w) * depthScale, 7., 24.);
        float accent = step(.1, variation.w);
        gl_PointSize = mix(ordinary, bright, accent) * pixelRatio;
        float flicker = sin(phase + elapsed * (.5 + variation.z * 1.6));
        light = mix(.12 + .5 * pow(variation.y, 4.), .78 + .22 * variation.w, accent);
        light *= 1. + flicker * (0.08 + variation.w * 0.12);
        tone = variation.z;
        flare = variation.w;
      }`,
    fragmentShader: `
      varying float light, tone, flare;
      void main() {
        vec2 p = gl_PointCoord - .5;
        float radius = dot(p, p);
        float core = exp(-240. * radius);
        float halo = exp(-24. * radius);
        float alpha = core * .9 + halo * .32;
        vec3 tint = mix(vec3(.62, .74, 1.), vec3(1., .90, .76), tone);
        if (flare > 0.) {
          float rays = exp(-abs(p.x) * 120.) * exp(-abs(p.y) * 9.)
            + exp(-abs(p.y) * 120.) * exp(-abs(p.x) * 9.);
          alpha += rays * .55 * flare;
          tint = mix(tint, vec3(.86, .93, 1.), core);
        }
        gl_FragColor = vec4(tint, alpha * light);
        #include <colorspace_fragment>
      }`
  });
  const points = new THREE.Points(geometry, material);
  points.name = layer.name;
  points.renderOrder = -6;
  points.raycast = () => {};
  points.userData.parallax = layer.parallax;
  return points;
}

function distantSky(nebula) {
  const material = new THREE.ShaderMaterial({
    side: THREE.BackSide,
    depthWrite: false,
    toneMapped: false,
    uniforms: { nebula: { value: nebula } },
    vertexShader: `
      varying vec3 skyDirection;
      void main() {
        skyDirection = position;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.);
      }`,
    fragmentShader: `
      uniform sampler2D nebula;
      varying vec3 skyDirection;
      void main() {
        vec3 direction = normalize(skyDirection);
        vec2 uv = vec2(atan(direction.z, direction.x) / 6.2831853 + .5, direction.y * .5 + .5);
        float cloud = texture2D(nebula, uv * vec2(1.7, 1.)).r;
        float veil = texture2D(nebula, uv * vec2(3.1, 2.2) + vec2(.31, .17)).r;
        float band = exp(-pow((direction.y + .08) / .34, 2.));
        vec3 base = vec3(.0028, .0046, .0115);
        vec3 cool = vec3(.026, .045, .105);
        vec3 warm = vec3(.085, .058, .062);
        vec3 color = base
          + cool * pow(cloud, 2.4) * .9
          + warm * pow(veil, 3.2) * .5
          + vec3(.020, .028, .056) * band * (0.22 + .78 * cloud);
        gl_FragColor = vec4(color, 1.);
        #include <colorspace_fragment>
      }`
  });
  const sky = new THREE.Mesh(new THREE.SphereGeometry(2600, 48, 24), material);
  sky.renderOrder = -9;
  sky.raycast = () => {};
  return sky;
}

function billboard(texture, tint, position, size, opacity, rotation = 0) {
  const material = new THREE.SpriteMaterial({
    map: texture,
    color: new THREE.Color(tint),
    opacity,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    toneMapped: true
  });
  material.rotation = rotation;
  const sprite = new THREE.Sprite(material);
  sprite.position.set(...position);
  sprite.scale.set(size, size, 1);
  sprite.renderOrder = -7;
  sprite.raycast = () => {};
  return sprite;
}

function nebulaVeil(textures) {
  const group = new THREE.Group();
  group.name = 'Distant nebulae';
  const clouds = [
    { position: [-1420, 260, -1580], size: 2380, tint: '#2b4fa8', opacity: 0.13, rotation: 0.4 },
    { position: [1560, -180, -980], size: 1960, tint: '#83428f', opacity: 0.075, rotation: -1.2 },
    { position: [260, 780, 1700], size: 2460, tint: '#1f5f96', opacity: 0.09, rotation: 2.1 },
    { position: [-1520, -520, 980], size: 1760, tint: '#3a3f9a', opacity: 0.07, rotation: -0.6 },
    { position: [980, 420, 1480], size: 1520, tint: '#7b4fa0', opacity: 0.055, rotation: 1.4 },
    { position: [-820, 120, 560], size: 1240, tint: '#6b46a8', opacity: 0.045, rotation: 0.9 },
    { position: [760, 330, -620], size: 1080, tint: '#c69a63', opacity: 0.03, rotation: -0.35 }
  ];
  const sprites = [];
  for (const [index, cloud] of clouds.entries()) {
    const sprite = billboard(textures.nebula, cloud.tint, cloud.position, cloud.size,
      cloud.opacity, cloud.rotation);
    sprite.userData.baseSize = cloud.size;
    sprite.userData.phase = index * 1.37;
    sprite.userData.drift = index % 2 ? 0.0022 : -0.0017;
    sprites.push(sprite);
    group.add(sprite);
  }
  const galaxies = [
    billboard(textures.galaxy, '#d8e8ff', [1240, 620, -1580], 820, 0.34, 0.35),
    billboard(textures.galaxy, '#b9d4ff', [-1640, -500, -760], 430, 0.18, -0.8)
  ];
  galaxies.forEach((sprite, index) => {
    sprite.userData.baseSize = sprite.scale.x;
    sprite.userData.phase = 4 + index;
    sprite.userData.drift = index ? -0.0008 : 0.0006;
    sprites.push(sprite);
    group.add(sprite);
  });
  let elapsed = 0;
  return {
    group,
    update(dt) {
      elapsed += dt;
      for (const sprite of sprites) {
        sprite.material.rotation += dt * sprite.userData.drift;
        const pulse = 1 + 0.012 * Math.sin(elapsed * 0.06 + sprite.userData.phase);
        const size = sprite.userData.baseSize * pulse;
        sprite.scale.set(size, size, 1);
      }
    }
  };
}

export function createUniverseBackdrop(textures) {
  const group = new THREE.Group();
  group.name = 'Universe animated backdrop';
  group.add(distantSky(textures.nebula));
  const veil = nebulaVeil(textures);
  group.add(veil.group);

  const clock = { value: 0 };
  const pixelRatio = { value: 1 };
  const layers = starLayers.map((layer, index) =>
    starField(layer, clock, pixelRatio, 1979 + index * 4931));
  layers.forEach(points => group.add(points));

  return {
    group,
    update(dt, camera) {
      clock.value += dt;
      veil.update(dt);
      if (!camera) return;
      for (const points of layers) {
        points.position.copy(camera.position).multiplyScalar(points.userData.parallax);
      }
    },
    resize(ratio) { pixelRatio.value = ratio; }
  };
}
