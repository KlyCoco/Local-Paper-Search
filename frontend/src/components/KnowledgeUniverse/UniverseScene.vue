<script setup>
import { onBeforeUnmount, onMounted, shallowRef, useTemplateRef, watch } from 'vue';
import ForceGraph3D from '3d-force-graph';
import { PerspectiveCamera, Vector3 } from 'three';
import { cameraViews, colors, sceneConfig } from './universeConfig.js';
import { buildLayout, configureForces } from './universeLayout.js';
import { createWeakLinks } from './universeWeakLinks.js';
import { createUniverseVisuals, disposeUniverseTextures, isSoftwareRenderer, loadUniverseTextures } from './universeVisuals.js';

const props = defineProps({
  snapshot: Object,
  orbit: Boolean,
  selected: String,
  threshold: Number,
  showLabels: Boolean,
  reducedMotion: Boolean
});
const emit = defineEmits(['select', 'interact', 'error', 'ready', 'link-count']);
const element = useTemplateRef('canvasHost');
const labels = shallowRef([]);
const ready = shallowRef(false);
let unmounted = false;
let graph, visuals, weakLinks, host, observer, intersection, frame, previousFrame, visible = true;
let data = { nodes: [], links: [] };
let hovered = null
let pointerInside = false;
let pointerX = 0;
let pointerY = 0;
const look = { x: 0, y: 0 };
let lastLabel = 0;
let softwareRendering = false;
let pixelRatio = 0;
let width = 1;
let height = 1;
let pendingFocus = '';
let cameraBusyUntil = 0;
let cameraTween = null;
let reveal = 1;
let sceneRadius = sceneConfig.radius;
let selectedLinks = new Set();
let litNodes = new Set();
let previousSizes = new Map();
let coreNode = null;
const axis = new Vector3(0, 1, 0);
const coordinate = new Vector3();
const direction = new Vector3();
const sceneCenter = new Vector3();
const viewCenter = new Vector3();
const arcVector = new Vector3();
const pathPoint = new Vector3();
// Scratch camera used only to project the real node cloud while fitting the
// overview distance. It never renders, so it stays cheap and allocation-free.
const fitCamera = new PerspectiveCamera(50, 1, 0.5, 24000);
const fitDirection = new Vector3();
const fitPoint = new Vector3();

function endpoint(link, key) {
  return typeof link[key] === 'object' ? link[key].id : link[key];
}

function refreshHighlight() {
  if (!graph) return;
  const matching = data.links.filter(link => link.count >= props.threshold);
  litNodes = new Set(props.selected ? [props.selected] : []);
  selectedLinks = new Set();
  for (const link of matching) {
    const ends = [endpoint(link, 'source'), endpoint(link, 'target')];
    if (props.selected && ends.includes(props.selected)) {
      selectedLinks.add(link);
      ends.forEach(id => litNodes.add(id));
    }
  }
  const peak = Math.max(1, ...data.links.map(link => link.count));
  const flow = new Set([...selectedLinks]
    .sort((a, b) => b.count - a.count || b.strength - a.strength)
    .slice(0, sceneConfig.flowingEdgeLimit));
  const confidence = link => Math.sqrt((link.count - 1) / Math.max(1, peak - 1));
  visuals?.highlight(Boolean(props.selected));
  weakLinks?.setEdges(data, matching.filter(link => link.count === 1 && !selectedLinks.has(link)), Boolean(props.selected));
  graph.linkVisibility(link => link.count >= props.threshold && (link.count > 1 || selectedLinks.has(link)))
    .linkColor(link => {
      const active = selectedLinks.has(link);
      const coreLink = [endpoint(link, 'source'), endpoint(link, 'target')].includes(coreNode?.id);
      const color = active || coreLink ? colors.activeEdge : colors.strongEdge;
      const base = (coreLink ? 0.42 : 0.24) + confidence(link) * 0.36;
      const alpha = props.selected ? active ? 0.78 + confidence(link) * 0.2 : base * 0.22 : base;
      return 'rgba(' + color.join(',') + ',' + alpha + ')';
    })
    .linkWidth(link => selectedLinks.has(link) ? 0.65 + 0.9 * confidence(link) : 0.4 + confidence(link) * 0.68)
    .linkDirectionalParticles(link => props.reducedMotion ? 0 : flow.has(link) ? 1 : 0);
  emit('link-count', matching.length);
  paintStars();
}

function paintStars(time) {
  for (const node of data.nodes) {
    const visual = node.visual;
    if (!visual) continue;
    const selected = node.id === props.selected;
    const emphasized = selected || node.id === hovered;
    const opacity = !props.selected || litNodes.has(node.id) || emphasized ? 1 : 0.24;
    visual.dimTarget = opacity;
    visual.emphasisTarget = emphasized ? 1 : 0;
    const glows = visual.glows || visual.halos || [];
    visual.glowTargets ??= glows.map(item => item.base);
    glows.forEach((item, index) => {
      visual.glowTargets[index] = item.base * (emphasized ? 2.1 : 1) * opacity;
    });
    if (time !== undefined) {
      const transition = props.reducedMotion ? 1 : Math.min(1, Math.max(0, (time - node.startedAt) / 560));
      const from = previousSizes.get(node.id) ?? node.size;
      if (transition < 1 || visual.group.scale.x !== node.size) {
        visual.group.scale.setScalar(from + (node.size - from) * (1 - (1 - transition) ** 3));
      }
    }
  }
}

// Selection lighting eases in instead of snapping, so related stars "wake up"
// while unrelated ones sink into the dark.
function settleVisuals(dt) {
  if (!data.nodes.length) return;
  const blend = 1 - Math.exp(-Math.min(0.12, Math.max(0, dt)) * 7);
  for (const node of data.nodes) {
    const visual = node.visual;
    if (!visual) continue;
    const uniforms = visual.material.uniforms;
    if (uniforms.dim && visual.dimTarget !== undefined) {
      const target = visual.dimTarget * reveal;
      uniforms.dim.value += (target - uniforms.dim.value) * blend;
    }
    if (uniforms.emphasis && visual.emphasisTarget !== undefined) {
      uniforms.emphasis.value += (visual.emphasisTarget - uniforms.emphasis.value) * blend;
    }
    const glows = visual.glows || visual.halos || [];
    glows.forEach((item, index) => {
      const target = (visual.glowTargets?.[index] ?? item.base) * reveal;
      const opacity = item.mesh.material.uniforms.opacity;
      opacity.value += (target - opacity.value) * blend;
    });
  }
}

function syncGraph() {
  if (!graph || !props.snapshot) return;
  const previous = data.nodes;
  previousSizes = new Map(previous.map(node => [node.id, node.visual?.group.scale.x ?? node.size]));
  data = buildLayout(props.snapshot, previous);
  // The restored solar-system layout is centred on the gold core and reports no
  // bounding volume; fall back to the real node cloud so the entrance camera
  // still has a truthful centre and radius to work with.
  const center = data.center ?? { x: 0, y: 0, z: 0 };
  const extent = data.radius ?? data.nodes.reduce((max, node) =>
    Math.max(max, Math.hypot(node.x, node.y, node.z)), sceneConfig.radius);
  sceneCenter.set(center.x, center.y, center.z);
  sceneRadius = Math.max(1, extent);
  // Aim slightly above the bounding centre so the outer ring keeps a little
  // headroom under the top HUD on wide screens.
  viewCenter.set(sceneCenter.x, sceneCenter.y + sceneRadius * sceneConfig.overviewLift, sceneCenter.z);
  const now = performance.now();
  for (const node of data.nodes) {
    if (!previousSizes.has(node.id) && previous.length) previousSizes.set(node.id, node.size * 0.24);
    node.startedAt = now;
  }
  coreNode = data.nodes.find(node => node.layer === 'core') ?? null;
  if (hovered && !data.nodes.some(node => node.id === hovered)) hovered = null;
  visuals?.plan(data.nodes);
  graph.graphData(data);
  refreshHighlight();
  if (pendingFocus) focus(pendingFocus);
}

function overviewDistance(view = 'front') {
  // A sphere of the galaxy's radius would put the camera almost inside the near
  // rim of the tilted disc, magnifying the closest islands and pushing their
  // labels off-screen. Project the actual node cloud instead and back off until
  // every one of them fits inside the lens. This also adapts to portrait/narrow
  // viewports without a separate fudge factor.
  if (!data.nodes.length) return sceneRadius * 1.5;
  const aspect = width / Math.max(1, height);
  fitCamera.aspect = aspect;
  fitCamera.updateProjectionMatrix();
  fitDirection.fromArray(cameraViews[view] || cameraViews.front).normalize();
  const margin = sceneConfig.overviewMargin;
  let distance = Math.max(240, sceneRadius * 0.6);
  for (let pass = 0; pass < 28; pass++) {
    fitCamera.position.copy(viewCenter).addScaledVector(fitDirection, distance);
    fitCamera.lookAt(viewCenter);
    fitCamera.updateMatrixWorld();
    let extent = 0;
    for (const node of data.nodes) {
      fitPoint.set(node.x, node.y, node.z).applyMatrix4(fitCamera.matrixWorldInverse);
      // A node at or behind the lens is the strongest possible signal to pull back.
      if (fitPoint.z > -1) {
        extent = 2;
        break;
      }
      fitPoint.set(node.x, node.y, node.z).project(fitCamera);
      const projected = Math.max(Math.abs(fitPoint.x), Math.abs(fitPoint.y));
      if (projected > extent) extent = projected;
    }
    if (extent < 0.0001) break;
    const ratio = extent / margin;
    if (Math.abs(ratio - 1) < 0.006) break;
    distance = Math.min(9000, Math.max(60, distance * ratio ** 0.9));
  }
  return distance * sceneConfig.overviewScale;
}

function setReveal(value) {
  reveal = Math.min(1, Math.max(0, value));
  visuals?.reveal(reveal);
}

function cubicPoint(a, b, c, d, t, out) {
  const u = 1 - t;
  const uu = u * u;
  const tt = t * t;
  return out.set(
    uu * u * a.x + 3 * uu * t * b.x + 3 * u * tt * c.x + tt * t * d.x,
    uu * u * a.y + 3 * uu * t * b.y + 3 * u * tt * c.y + tt * t * d.y,
    uu * u * a.z + 3 * uu * t * b.z + 3 * u * tt * c.z + tt * t * d.z
  );
}

function completeEntrance() {
  if (!cameraTween?.entrance) return;
  const camera = graph.camera();
  const controls = graph.controls();
  camera.position.copy(cameraTween.toPosition);
  controls.target.copy(cameraTween.toTarget);
  camera.lookAt(controls.target);
  controls.update();
  cameraTween = null;
  cameraBusyUntil = 0;
  setReveal(1);
}

function home(view = 'front', immediate = false) {
  if (!graph) return;
  completeEntrance();
  pendingFocus = '';
  direction.fromArray(cameraViews[view] || cameraViews.front)
    .setLength(overviewDistance(view)).add(viewCenter);
  moveCamera(direction, viewCenter, immediate);
}

function moveCamera(position, target, immediate = false, duration = sceneConfig.cameraDuration, arc = null) {
  if (!graph) return;
  const camera = graph.camera();
  const controls = graph.controls();
  const toPosition = new Vector3(position.x, position.y, position.z);
  const toTarget = new Vector3(target.x, target.y, target.z);
  const travelTime = immediate || props.reducedMotion ? 0 : Math.max(1, duration);
  cameraBusyUntil = performance.now() + travelTime;
  setReveal(1);
  if (!travelTime) {
    cameraTween = null;
    camera.position.copy(toPosition);
    controls.target.copy(toTarget);
    camera.lookAt(toTarget);
    controls.update();
    return;
  }
  cameraTween = {
    fromPosition: camera.position.clone(),
    toPosition,
    fromTarget: controls.target.clone(),
    toTarget,
    start: performance.now(),
    duration: travelTime,
    arc: arc ? new Vector3(arc.x, arc.y, arc.z) : null
  };
}

function advanceCamera(time) {
  if (!cameraTween || !graph) return;
  const percentage = Math.min(1, Math.max(0, (time - cameraTween.start) / cameraTween.duration));
  const eased = percentage < 0.5 ? 4 * percentage ** 3 : 1 - (-2 * percentage + 2) ** 3 / 2;
  const camera = graph.camera();
  const controls = graph.controls();
  if (cameraTween.entrance) {
    cubicPoint(cameraTween.fromPosition, cameraTween.control1, cameraTween.control2,
      cameraTween.toPosition, eased, pathPoint);
    camera.position.copy(pathPoint);
    const targetEase = Math.min(1, Math.max(0, (percentage - 0.16) / 0.8));
    controls.target.lerpVectors(cameraTween.fromTarget, cameraTween.toTarget,
      targetEase * targetEase * (3 - 2 * targetEase));
    setReveal(0.01 + 0.99 * Math.min(1, Math.max(0, (percentage - 0.06) / 0.5)) ** 1.2);
  } else {
    camera.position.lerpVectors(cameraTween.fromPosition, cameraTween.toPosition, eased);
    if (cameraTween.arc) camera.position.addScaledVector(cameraTween.arc, Math.sin(Math.PI * percentage));
    controls.target.lerpVectors(cameraTween.fromTarget, cameraTween.toTarget, eased);
  }
  camera.lookAt(controls.target);
  if (percentage >= 1) {
    cameraTween = null;
    setReveal(1);
    controls.update();
  }
}

// Enter through deep space first, but close enough that the knowledge galaxy is
// already a presence. The camera swings onto a short curved flight path while
// the islands surface within the first half of the opening.
function entrance() {
  const distance = overviewDistance();
  const end = direction.fromArray(cameraViews.front).setLength(distance).add(viewCenter).clone();
  direction.copy(end).sub(viewCenter).normalize();
  arcVector.crossVectors(direction, axis);
  if (arcVector.lengthSq() < 0.0001) arcVector.set(1, 0, 0);
  else arcVector.normalize();
  const start = viewCenter.clone()
    .addScaledVector(direction, distance * 1.55)
    .addScaledVector(arcVector, distance * 0.22);
  start.y += sceneRadius * 0.4;
  // Keep the galaxy in the lens from the first frame. The old start aimed far
  // to the side, leaving the opening half-empty and the galaxy pressed against
  // the right edge.
  const startTarget = viewCenter.clone()
    .addScaledVector(arcVector, distance * 0.18)
    .addScaledVector(direction, distance * 0.08);
  startTarget.y += sceneRadius * 0.08;
  const camera = graph.camera();
  const controls = graph.controls();
  camera.position.copy(start);
  controls.target.copy(startTarget);
  camera.lookAt(startTarget);
  controls.update();
  setReveal(props.reducedMotion ? 1 : 0.01);
  if (props.reducedMotion) {
    cameraTween = null;
    camera.position.copy(end);
    controls.target.copy(viewCenter);
    camera.lookAt(controls.target);
    controls.update();
    return;
  }
  const control1 = start.clone().lerp(end, 0.36).addScaledVector(arcVector, distance * 0.14);
  const control2 = start.clone().lerp(end, 0.8).addScaledVector(arcVector, -distance * 0.04);
  cameraTween = {
    entrance: true,
    fromPosition: start.clone(),
    toPosition: end.clone(),
    fromTarget: startTarget.clone(),
    // Arrive on exactly the same target that home() uses, or the settled frame
    // would sit a little higher than the fitted composition.
    toTarget: viewCenter.clone(),
    control1,
    control2,
    start: performance.now(),
    duration: sceneConfig.entranceDuration
  };
  cameraBusyUntil = performance.now() + sceneConfig.entranceDuration;
}

function focus(id) {
  if (!graph) return;
  const node = data.nodes.find(item => item.id === id);
  if (!node) {
    pendingFocus = id;
    return;
  }
  completeEntrance();
  pendingFocus = '';
  const camera = graph.camera();
  const target = coordinate.set(node.x, node.y, node.z).clone();
  // Leave breathing room for the floating research drawer on wide screens so
  // the selected star sits left of centre instead of underneath the panel.
  if (width > 900) {
    direction.set(1, 0, 0).applyQuaternion(camera.quaternion);
    direction.y = 0;
    if (direction.lengthSq() > 0.0001) {
      target.addScaledVector(direction.normalize(), sceneConfig.focusPanelOffset * sceneConfig.focusDistance);
    }
  }
  direction.copy(camera.position).sub(graph.controls().target).normalize()
    .multiplyScalar(sceneConfig.focusDistance);
  direction.add(target);
  arcVector.crossVectors(direction.clone().sub(camera.position), axis);
  if (arcVector.lengthSq() < 0.0001) arcVector.set(0, 0, 0);
  else arcVector.normalize().multiplyScalar(Math.min(sceneConfig.focusDistance * 0.55, 95));
  moveCamera(direction, target, false, sceneConfig.cameraDuration, arcVector);
}

function updateLabels() {
  // Labels belong to the discovery, not to the opening shot.
  if (reveal < 0.58) {
    labels.value = [];
    return;
  }
  const camera = graph.camera();
  const close = camera.position.distanceTo(graph.controls().target) < sceneConfig.closeLabelDistance;
  const count = close ? sceneConfig.nearMaxLabels : sceneConfig.maxLabels;
  const ranked = [...data.nodes].sort((a, b) => b.degree - a.degree || b.count - a.count
    || a.label.length - b.label.length);
  // One important keyword per real co-occurrence community, then the strongest
  // remaining keywords, so the sparse labels describe the whole system rather
  // than stacking on its busiest orbit.
  const featured = new Set();
  if (props.showLabels || props.selected) {
    const limit = close ? 9 : 7;
    const represented = new Set();
    for (const node of ranked) {
      const groupKey = node.island ?? node.anchor ?? node.id;
      if (represented.has(groupKey)) continue;
      represented.add(groupKey);
      featured.add(node.id);
      if (featured.size >= limit) break;
    }
    for (const node of ranked) {
      if (featured.size >= limit) break;
      featured.add(node.id);
    }
  }
  const nearby = new Set();
  if (close) {
    for (const node of data.nodes) {
      coordinate.set(node.x, node.y, node.z);
      if (coordinate.distanceTo(camera.position) < sceneConfig.nearLabelDistance) nearby.add(node.id);
    }
  }
  const minRank = props.selected ? 4 : props.showLabels ? (close ? 2 : 3) : 5;
  const candidates = data.nodes
    .map(node => {
      let rank = 0;
      if (node.id === props.selected) rank = 6;
      else if (node.id === hovered) rank = 5;
      else if (props.selected && litNodes.has(node.id)) rank = 4;
      else if (node.layer === 'core') rank = 4;
      else if (featured.has(node.id)) rank = 3;
      else if (nearby.has(node.id)) rank = 2;
      return { node, rank };
    })
    .filter(item => item.rank >= minRank)
    .sort((a, b) => b.rank - a.rank || b.node.degree - a.node.degree
      || b.node.count - a.node.count || a.node.label.length - b.node.label.length);
  const placed = [];
  const rightLimit = props.selected && width > 900 ? width - 364 : width;
  const scale = height / (2 * Math.tan(camera.fov * Math.PI / 360));
  for (const { node, rank } of candidates) {
    coordinate.set(node.x, node.y, node.z);
    const depth = coordinate.distanceTo(camera.position);
    coordinate.project(camera);
    if (coordinate.z <= -1 || coordinate.z >= 1) continue;
    const lift = node.layer === 'core' ? 28 : node.layer === 'inner' ? 12 : 8;
    const x = Math.round((coordinate.x + 1) * width / 2);
    const y = Math.round((1 - coordinate.y) * height / 2 - node.size * scale / depth - lift);
    const half = Math.min(101, Math.max(31, Array.from(node.label).length * 5.7 + 9));
    const showCount = rank >= 5 || node.layer === 'core';
    const box = { x, y, half, tall: showCount ? 35 : 21 };
    if (y < box.tall + 5 || y > height - 6 || x < half || x > rightLimit - half) continue;
    if (placed.some(old => Math.abs(x - old.x) < half + old.half + 7
        && y > old.y - old.tall - 4 && old.y > y - box.tall - 4)) continue;
    placed.push({ ...box, id: node.id, label: node.label, count: node.count, layer: node.layer, showCount });
    if (placed.length >= count) break;
  }
  labels.value = placed;
}

function animate(time) {
  const dt = Math.min(0.18, (time - (previousFrame ?? time)) / 1000);
  previousFrame = time;
  advanceCamera(time);
  // Ease the pointer into a tiny parallax offset so the layered sky breathes even
  // while the camera is still. Reduced motion pins it to centre.
  const sway = props.reducedMotion ? 1 : 1 - Math.exp(-dt * 1.6);
  look.x += ((props.reducedMotion ? 0 : pointerX) - look.x) * sway;
  look.y += ((props.reducedMotion ? 0 : pointerY) - look.y) * sway;
  visuals?.update(props.reducedMotion ? 0 : dt, graph.camera(), coreNode, look);
  if (props.orbit && time >= cameraBusyUntil && !props.reducedMotion) {
    const target = graph.controls().target;
    graph.camera().position.sub(target).applyAxisAngle(axis, dt * sceneConfig.orbitSpeed).add(target);
    graph.camera().lookAt(target);
  }
  paintStars(time);
  settleVisuals(props.reducedMotion ? 1 : dt);
  if (time - lastLabel >= sceneConfig.labelInterval) {
    updateLabels();
    lastLabel = time;
  }
  frame = requestAnimationFrame(animate);
}

function updateActivity() {
  if (!graph) return;
  if (!document.hidden && visible) {
    graph.resumeAnimation();
    if (frame === undefined) frame = requestAnimationFrame(animate);
  } else {
    graph.pauseAnimation();
    cancelAnimationFrame(frame);
    frame = previousFrame = undefined;
  }
}

function resize() {
  if (!graph) return;
  const first = width === 1;
  const previousDistance = first ? null : overviewDistance('front');
  width = Math.max(1, host.clientWidth);
  height = Math.max(1, host.clientHeight);
  const cap = softwareRendering ? Math.sqrt(sceneConfig.softwarePixelBudget / (width * height)) : Infinity;
  const ratio = Math.min(sceneConfig.maxPixelRatio, devicePixelRatio, cap);
  if (pixelRatio !== ratio) {
    pixelRatio = ratio;
    visuals.resize(ratio);
    graph.renderer().setPixelRatio(ratio);
    graph.postProcessingComposer().setPixelRatio(ratio);
  }
  graph.width(width).height(height);
  if (first) entrance();
  else if (!props.selected && performance.now() >= cameraBusyUntil) {
    const controls = graph.controls();
    graph.camera().position.sub(controls.target)
      .multiplyScalar(overviewDistance('front') / previousDistance).add(controls.target);
    controls.update();
  }
}

function pointerEnter(event) {
  pointerInside = true;
  if (!host || !event) return;
  const bounds = host.getBoundingClientRect();
  pointerX = ((event.clientX - bounds.left) / Math.max(1, bounds.width)) * 2 - 1;
  pointerY = ((event.clientY - bounds.top) / Math.max(1, bounds.height)) * 2 - 1;
}

function pointerLeave() {
  pointerInside = false;
  pointerX = 0;
  pointerY = 0;
  hovered = null;
  paintStars();
}

function manualInput() {
  // Walking out of the five-second fly-in must not strand the visitor in empty
  // space: any touch of the scene finishes the journey and reveals the galaxy.
  completeEntrance();
  cameraTween = null;
  setReveal(1);
  emit('interact');
}

function keyboard(event) {
  if (!graph || event.target !== host) return;
  const amount = { ArrowLeft: 0.13, ArrowRight: -0.13, ArrowUp: 0.13, ArrowDown: -0.13 }[event.key];
  if (!amount && !['+', '=', '-'].includes(event.key)) return;
  event.preventDefault();
  manualInput();
  const target = graph.controls().target;
  const camera = graph.camera();
  direction.copy(camera.position).sub(target);
  if (amount) {
    const horizontal = event.key === 'ArrowLeft' || event.key === 'ArrowRight';
    const rotationAxis = horizontal ? axis : coordinate.set(1, 0, 0).applyQuaternion(camera.quaternion);
    direction.applyAxisAngle(rotationAxis, amount);
  } else {
    direction.setLength(Math.min(7200, Math.max(49, direction.length() * (event.key === '-' ? 1.18 : 0.85))));
  }
  moveCamera(direction.add(target), target, true);
}

watch(() => props.snapshot, syncGraph);
watch([() => props.selected, () => props.threshold, () => props.reducedMotion], refreshHighlight);

onMounted(async () => {
  host = element.value;
  let textures;
  try {
    textures = await loadUniverseTextures();
    if (unmounted) {
      disposeUniverseTextures(textures);
      return;
    }
    graph = new ForceGraph3D(host, {
      controlType: 'orbit',
      rendererConfig: { antialias: true, alpha: false, powerPreference: 'default' }
    });
    softwareRendering = isSoftwareRenderer(graph.renderer());
    graph.renderer().domElement.setAttribute('aria-hidden', 'true');
    graph.camera().far = 24000;
    graph.camera().near = 0.5;
    graph.camera().updateProjectionMatrix();
    const controls = graph.controls();
    controls.minDistance = 58;
    controls.maxDistance = 9000;
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.rotateSpeed = 0.72;
    controls.zoomSpeed = 0.8;
    controls.panSpeed = 0.8;
    controls.minPolarAngle = 0.001;
    controls.maxPolarAngle = Math.PI - 0.001;
    visuals = createUniverseVisuals(graph, textures);
    weakLinks = createWeakLinks(graph.scene());
    graph.backgroundColor(colors.space)
      .showNavInfo(false)
      .numDimensions(3)
      .enableNodeDrag(true)
      .nodeLabel('')
      .linkLabel('')
      .nodeThreeObject(visuals.star)
      .linkCurvature('curvature')
      .linkCurveRotation('rotation')
      .linkOpacity(1)
      .linkResolution(4)
      .linkDirectionalParticleWidth(1.1)
      .linkDirectionalParticleSpeed(0.0016)
      .linkDirectionalParticleColor(() => colors.selected)
      .d3AlphaDecay(0.055)
      .d3VelocityDecay(0.42)
      .cooldownTicks(96)
      .onEngineTick(() => weakLinks.update())
      .onEngineStop(() => {
        weakLinks.update();
        paintStars();
      })
      .onNodeHover(node => {
        hovered = pointerInside ? node?.id ?? null : null;
        paintStars();
      })
      .onNodeClick(node => emit('select', node.id));
    configureForces(graph);
    syncGraph();
    // Compile the restored planet, ring, orbit and backdrop shaders while the
    // loading overlay is still up. Without this warm-up the first visible frame
    // blocks the main thread long enough to skip most of the entrance flight.
    graph.renderer().compile(graph.scene(), graph.camera());
    graph.renderer().render(graph.scene(), graph.camera());
    resize();
    observer = new ResizeObserver(resize);
    observer.observe(host);
    intersection = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      updateActivity();
    });
    intersection.observe(host);
    host.addEventListener('pointerdown', manualInput, { passive: true });
    host.addEventListener('pointermove', pointerEnter, { passive: true });
    host.addEventListener('wheel', manualInput, { passive: true });
    document.addEventListener('visibilitychange', updateActivity);
    updateActivity();
    ready.value = true;
    emit('ready');
  } catch (error) {
    if (textures && !visuals) disposeUniverseTextures(textures);
    release();
    if (!unmounted) emit('error', error);
  }
});

function release() {
  cancelAnimationFrame(frame);
  observer?.disconnect();
  intersection?.disconnect();
  document.removeEventListener('visibilitychange', updateActivity);
  host?.removeEventListener('pointerdown', manualInput);
  host?.removeEventListener('pointermove', pointerEnter);
  host?.removeEventListener('wheel', manualInput);
  if (graph) {
    const renderer = graph.renderer();
    weakLinks?.dispose();
    visuals?.dispose();
    const scene = graph.scene();
    graph._destructor();
    if (window.scene === scene) delete window.scene;
    renderer.forceContextLoss();
    graph = undefined;
  }
  host?.replaceChildren();
}

onBeforeUnmount(() => {
  unmounted = true;
  release();
});
defineExpose({ home, focus, focusCanvas: () => host?.focus({ preventScroll: true }) });
</script>

<template>
  <div class="universe-scene" @pointerleave="pointerLeave">
    <div ref="canvasHost" class="universe-canvas" tabindex="0" role="region"
      aria-label="三维关键词图谱。拖动星体可调整位置，拖动空白处旋转，右键拖动平移，滚轮或加减键缩放。"
      @keydown="keyboard" @focus="manualInput" />
    <div v-if="!ready" class="universe-status" role="status">正在载入三维场景…</div>
    <div class="universe-labels" aria-label="可见关键词">
      <button v-for="label in labels" :key="label.id" type="button"
        class="universe-star-label" :class="'is-' + label.layer"
        :aria-pressed="selected === label.id"
        :style="{ left: label.x + 'px', top: label.y + 'px' }"
        @focus="manualInput" @pointerdown="manualInput" @click="emit('select', label.id)">
        <span>{{ label.label }}</span>
        <small v-if="label.showCount">{{ label.count }} 篇文献</small>
      </button>
    </div>
  </div>
</template>
