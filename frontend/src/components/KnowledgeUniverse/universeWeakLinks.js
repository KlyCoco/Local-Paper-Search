import { AdditiveBlending, BufferAttribute, BufferGeometry, Color, DynamicDrawUsage, LineSegments,
  ShaderMaterial, Vector3 } from 'three';
import { colors } from './universeConfig.js';

const segments = 18;
const up = new Vector3(0, 1, 0);

// The faint edges share a draw call. The graph still lays out every real edge.
export function createWeakLinks(scene) {
  const geometry = new BufferGeometry();
  const material = new ShaderMaterial({
    uniforms: { tint: { value: new Color('rgb(' + colors.edge.join(',') + ')') } },
    vertexShader: [
      'attribute float intensity;',
      'varying float alpha;',
      'void main() {',
      '  alpha = intensity;',
      '  gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);',
      '}'
    ].join('\n'),
    fragmentShader: [
      'uniform vec3 tint;',
      'varying float alpha;',
      'void main() {',
      '  gl_FragColor = vec4(tint, alpha);',
      '  #include <tonemapping_fragment>',
      '  #include <colorspace_fragment>',
      '}'
    ].join('\n'),
    transparent: true, depthWrite: false, blending: AdditiveBlending
  });
  const object = new LineSegments(geometry, material);
  object.frustumCulled = false;
  object.raycast = () => {};
  scene.add(object);
  const start = new Vector3();
  const end = new Vector3();
  const middle = new Vector3();
  const axis = new Vector3();
  const radial = new Vector3();
  const point = new Vector3();
  const control = new Vector3();
  let edges = [];
  let positions;
  let intensity;

  function setEdges(data, visible, dimmed) {
    const nodes = new Map(data.nodes.map(node => [node.id, node]));
    const resolve = value => typeof value === 'object' ? nodes.get(value.id) : nodes.get(value);
    edges = visible.map(link => ({
      link, start: resolve(link.source), end: resolve(link.target),
      alpha: (0.014 + Math.sqrt(link.strength) * 0.038) * (dimmed ? 0.2 : 1)
    })).filter(edge => edge.start && edge.end);
    const size = edges.length * segments * 2;

    if (!positions || positions.count < size) {
      if (positions) geometry.dispose();
      positions = new BufferAttribute(new Float32Array(size * 3), 3).setUsage(DynamicDrawUsage);
      intensity = new BufferAttribute(new Float32Array(size), 1).setUsage(DynamicDrawUsage);
      geometry.setAttribute('position', positions);
      geometry.setAttribute('intensity', intensity);
    }
    let cursor = 0;
    for (const edge of edges) {
      for (let i = 0; i < segments; i++) {
        intensity.setX(cursor++, edge.alpha * (0.55 + 0.45 * Math.sin(Math.PI * i / segments)));
        intensity.setX(cursor++, edge.alpha * (0.55 + 0.45 * Math.sin(Math.PI * (i + 1) / segments)));
      }
    }
    intensity.needsUpdate = true;
    geometry.setDrawRange(0, size);
    update();
  }

  function update() {
    if (!edges.length) return;
    let cursor = 0;
    for (const edge of edges) {
      start.set(edge.start.x, edge.start.y, edge.start.z);
      end.set(edge.end.x, edge.end.y, edge.end.z);
      middle.addVectors(start, end).multiplyScalar(0.5);
      axis.subVectors(end, start);
      const distance = axis.length();
      axis.normalize();
      radial.copy(middle).addScaledVector(axis, -middle.dot(axis)).normalize();
      if (radial.lengthSq() < 0.1) {
        radial.crossVectors(axis, up).normalize();
        if (radial.lengthSq() < 0.1) radial.set(1, 0, 0);
      }
      radial.applyAxisAngle(axis, (edge.link.rotation - Math.PI) * 0.52);
      control.copy(middle).addScaledVector(radial, distance * Math.abs(edge.link.curvature));
      for (let i = 0; i <= segments; i++) {
        const t = i / segments;
        const u = 1 - t;
        point.copy(start).multiplyScalar(u * u).addScaledVector(control, 2 * u * t).addScaledVector(end, t * t);
        if (i !== 0) positions.setXYZ(cursor++, point.x, point.y, point.z);
        if (i !== segments) positions.setXYZ(cursor++, point.x, point.y, point.z);
      }
    }
    positions.needsUpdate = true;
  }

  function dispose() {
    object.removeFromParent();
    geometry.dispose();
    material.dispose();
  }

  return { setEdges, update, dispose };
}
