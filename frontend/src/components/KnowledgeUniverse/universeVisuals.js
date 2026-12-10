import * as THREE from 'three';
import { colors, sceneConfig } from './universeConfig.js';

function glowTexture() {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 128;
  const ctx = canvas.getContext('2d');
  const gradient = ctx.createRadialGradient(64, 64, 0, 64, 64, 64);
  gradient.addColorStop(0, 'rgba(255,255,255,1)');
  gradient.addColorStop(0.18, 'rgba(255,255,255,0.57)');
  gradient.addColorStop(0.45, 'rgba(255,255,255,0.13)');
  gradient.addColorStop(0.78, 'rgba(255,255,255,0.025)');
  gradient.addColorStop(1, 'rgba(255,255,255,0)');
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, 128, 128);
  return new THREE.CanvasTexture(canvas);
}

function glow(texture, color, size, opacity) {
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({
    map: texture, color, opacity, transparent: true, depthWrite: false,
    blending: THREE.AdditiveBlending, toneMapped: false
  }));
  sprite.scale.set(size, size, 1);
  sprite.raycast = () => {};
  return sprite;
}

function createDust(texture) {
  THREE.MathUtils.seededRandom(1979);
  const generator = () => THREE.MathUtils.seededRandom();
  const locations = [];
  const shades = [];
  const tint = new THREE.Color(colors.star);
  for (let i = 0; i < sceneConfig.dustCount; i++) {
    const rad = 295 + generator() * 860;
    const height = 2 * generator() - 1;
    const angle = generator() * 2 * Math.PI;
    const plane = rad * Math.sqrt(1 - height * height);
    locations.push(plane * Math.cos(angle), rad * height, plane * Math.sin(angle));
    const shade = 0.22 + Math.pow(generator(), 3) * 0.78;
    shades.push(tint.r * shade, tint.g * shade, tint.b * shade);
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(locations, 3));
  geometry.setAttribute('color', new THREE.Float32BufferAttribute(shades, 3));
  return new THREE.Points(geometry, new THREE.PointsMaterial({
    map: texture, size: 4, opacity: 0.67, vertexColors: true, transparent: true, depthWrite: false,
    blending: THREE.AdditiveBlending, toneMapped: false
  }));
}

export function createUniverseVisuals(graph) {
  const texture = glowTexture();
  const backdrop = new THREE.Group();
  const dust = createDust(texture);
  backdrop.add(dust, glow(texture, colors.ambient, 1070, 0.29));

  const inclinations = [[1.02, 0.31], [0.37, -0.62], [1.95, -0.29]];
  sceneConfig.orbitRadii.forEach((radius, i) => {
    const points = Array.from({ length: 201 }, (_, index) => {
      const angle = index / 200 * Math.PI * 2;
      return new THREE.Vector3(radius * Math.cos(angle), 0, radius * Math.sin(angle));
    });
    const ring = new THREE.Line(
      new THREE.BufferGeometry().setFromPoints(points),
      new THREE.LineDashedMaterial({
        color: colors.orbit, opacity: 0.22, transparent: true, depthWrite: false, dashSize: 2, gapSize: 5
      })
    );
    ring.computeLineDistances();
    [ring.rotation.x, ring.rotation.z] = inclinations[i];
    backdrop.add(ring);
  });

  graph.scene().add(backdrop);
  const keyLight = new THREE.DirectionalLight('#f4f9ff', 1);
  keyLight.position.set(-90, 210, 160);
  graph.lights([
    new THREE.AmbientLight('#b5d1f2', 0.92),
    new THREE.HemisphereLight('#ffffff', '#1d3a62', 0.54),
    keyLight
  ]);

  function star(node) {
    const group = new THREE.Group();
    const tint = colors[node.layer];
    const core = node.layer === 'core';
    const material = new THREE.MeshPhongMaterial({
      color: tint, emissive: tint, emissiveIntensity: core ? 0.31 : 0.24,
      shininess: 24, transparent: true
    });
    const body = new THREE.Mesh(new THREE.SphereGeometry(1, core ? 18 : 12, core ? 12 : 8), material);
    const starTexture = texture.clone();
    const halo = glow(starTexture, tint, core ? 9 : 5.8, core ? 0.74 : 0.44);
    const hit = new THREE.Mesh(
      new THREE.SphereGeometry(core ? 1.3 : 1.9, 8, 6),
      new THREE.MeshBasicMaterial({ visible: false })
    );
    group.add(body, halo, hit);
    const flecks = [];
    if (core) {
      for (let i = 0; i < 3; i++) {
        const particle = glow(starTexture, tint, 0.46, 0.72);
        flecks.push(particle);
        group.add(particle);
      }
    }
    node.visual = { group, material, halo, flecks };
    group.scale.setScalar(node.size);
    return group;
  }

  function dispose() {
    backdrop.removeFromParent();
    backdrop.traverse(item => {
      item.geometry?.dispose();
      item.material?.dispose();
    });
    texture.dispose();
  }

  return { star, dispose };
}
