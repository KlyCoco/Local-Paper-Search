<script setup>
import { onBeforeUnmount, onMounted, shallowRef, useTemplateRef, watch } from 'vue';
import ForceGraph3D from '3d-force-graph';
import { Vector3 } from 'three';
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
let lastLabel = 0;
let softwareRendering = false;
let pixelRatio = 0;
let width = 1;
let height = 1;
let pendingFocus = '';
let cameraBusyUntil = 0;
let selectedLinks = new Set();
let litNodes = new Set();
let previousSizes = new Map();
const axis = new Vector3(0, 1, 0);
const coordinate = new Vector3();
const direction = new Vector3();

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
  weakLinks?.setEdges(data, matching.filter(link => link.count === 1 && !selectedLinks.has(link)), Boolean(props.selected));
  graph.linkVisibility(link => link.count >= props.threshold && (link.count > 1 || selectedLinks.has(link)))
    .linkColor(link => {
      const active = selectedLinks.has(link);
      const color = active ? colors.activeEdge : colors.strongEdge;
      const base = 0.26 + confidence(link) * 0.35;
      const alpha = props.selected ? active ? 0.61 + confidence(link) * 0.23 : base * 0.26 : base;
      return 'rgba(' + color.join(',') + ',' + alpha + ')';
    })
    .linkWidth(link => selectedLinks.has(link) ? 0.46 + 0.78 * confidence(link) : 0.38 + confidence(link) * 0.62)
    .linkDirectionalParticles(link => props.reducedMotion ? 0 : flow.has(link) ? 1 : 0);
  emit('link-count', matching.length);
  paintStars();
}

function paintStars(time) {
  for (const node of data.nodes) {
    if (!node.visual) continue;
    const { group, material, halo, flecks } = node.visual;
    const selected = node.id === props.selected;
    const emphasized = selected || node.id === hovered;
    const opacity = !props.selected || litNodes.has(node.id) || emphasized ? 1 : 0.22;
    if (time === undefined) {
      material.color.set(emphasized ? colors.selected : colors[node.layer]);
      material.opacity = opacity;
      material.depthWrite = opacity >= 0.6;
      if (halo) {
        const core = node.layer === 'core';
        halo.material.opacity = (core ? emphasized ? 0.51 : 0.42 : emphasized ? 0.35 : 0.19) * opacity;
      }
    }
    if (time !== undefined) {
      const transition = props.reducedMotion ? 1 : Math.min(1, Math.max(0, (time - node.startedAt) / 560));
      const from = previousSizes.get(node.id) ?? node.size;
      if (transition < 1 || group.scale.x !== node.size) {
        group.scale.setScalar(from + (node.size - from) * (1 - (1 - transition) ** 3));
      }
      flecks.forEach((fleck, index) => {
        const angle = index * 2 * Math.PI / 3 + (props.reducedMotion ? 0 : time * 0.00048);
        fleck.position.set(Math.cos(angle) * 1.43, Math.sin(angle * 0.7) * 0.87, Math.sin(angle) * 1.43);
        fleck.material.opacity = 0.56 * opacity;
      });
    }
  }
}

function syncGraph() {
  if (!graph || !props.snapshot) return;
  const previous = data.nodes;
  previousSizes = new Map(previous.map(node => [node.id, node.visual?.group.scale.x ?? node.size]));
  data = buildLayout(props.snapshot, previous);
  const now = performance.now();
  for (const node of data.nodes) {
    if (!previousSizes.has(node.id) && previous.length) previousSizes.set(node.id, node.size * 0.24);
    node.startedAt = now;
  }
  if (hovered && !data.nodes.some(node => node.id === hovered)) hovered = null;
  graph.graphData(data);
  refreshHighlight();
  if (pendingFocus) focus(pendingFocus);
}

function overviewDistance() {
  const fill = Math.min(sceneConfig.overviewHeight, sceneConfig.overviewWidth * width / height);
  const projection = Math.tan(graph.camera().fov * Math.PI / 360);
  return sceneConfig.radius * Math.hypot(1, 1 / (projection * fill));
}

function home(view = 'front', immediate = false) {
  if (!graph) return;
  pendingFocus = '';
  direction.fromArray(cameraViews[view] || cameraViews.front).setLength(overviewDistance());
  moveCamera(direction, { x: 0, y: 0, z: 0 }, immediate);
}

function moveCamera(position, target, immediate = false) {
  const duration = immediate || props.reducedMotion ? 0 : sceneConfig.cameraDuration;
  cameraBusyUntil = performance.now() + duration;
  graph.cameraPosition({ x: position.x, y: position.y, z: position.z }, target, duration);
}

function focus(id) {
  if (!graph) return;
  const node = data.nodes.find(item => item.id === id);
  if (!node) {
    pendingFocus = id;
    return;
  }
  pendingFocus = '';
  const camera = graph.camera();
  direction.copy(camera.position).sub(graph.controls().target).normalize()
    .multiplyScalar(sceneConfig.focusDistance);
  coordinate.set(node.x, node.y, node.z);
  moveCamera(direction.add(coordinate), coordinate);
}

function updateLabels() {
  const camera = graph.camera();
  const close = camera.position.distanceTo(graph.controls().target) < sceneConfig.closeLabelDistance;
  const count = close ? sceneConfig.nearMaxLabels : sceneConfig.maxLabels;
  const candidates = data.nodes
    .map(node => {
      const rank = node.id === props.selected ? 5 : node.id === hovered ? 4 : props.selected
        ? litNodes.has(node.id) ? 3 : 0 : node.layer === 'core' ? 3 : node.layer === 'inner' ? 2 : close ? 1 : 0;
      return { node, rank };
    })
    .filter(item => item.rank >= (props.showLabels ? 1 : 4))
    .sort((a, b) => b.rank - a.rank || b.node.count - a.node.count);
  const placed = [];
  const scale = height / (2 * Math.tan(camera.fov * Math.PI / 360));
  for (const { node, rank } of candidates) {
    coordinate.set(node.x, node.y, node.z);
    const depth = coordinate.distanceTo(camera.position);
    coordinate.project(camera);
    if (coordinate.z <= -1 || coordinate.z >= 1) continue;
    const x = Math.round((coordinate.x + 1) * width / 2);
    const y = Math.round((1 - coordinate.y) * height / 2 - node.size * scale / depth - 8);
    const half = Math.min(101, Math.max(33, Array.from(node.label).length * 6 + 10));
    const showCount = rank >= 4 || node.layer === 'core';
    const box = { x, y, half, tall: showCount ? 35 : 21 };
    if (y < box.tall + 5 || y > height - 6 || x < half || x > width - half) continue;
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
  if (props.orbit && time >= cameraBusyUntil) {
    const target = graph.controls().target;
    graph.camera().position.sub(target).applyAxisAngle(axis, dt * sceneConfig.orbitSpeed).add(target);
    graph.camera().lookAt(target);
  }
  paintStars(time);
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
  const previousDistance = first ? null : overviewDistance();
  width = Math.max(1, host.clientWidth);
  height = Math.max(1, host.clientHeight);
  const cap = softwareRendering ? Math.sqrt(sceneConfig.softwarePixelBudget / (width * height)) : Infinity;
  const ratio = Math.min(sceneConfig.maxPixelRatio, devicePixelRatio, cap);
  if (pixelRatio !== ratio) {
    pixelRatio = ratio;
    graph.renderer().setPixelRatio(ratio);
    graph.postProcessingComposer().setPixelRatio(ratio);
  }
  graph.width(width).height(height);
  if (first) home('front', true);
  else if (!props.selected && performance.now() >= cameraBusyUntil) {
    const controls = graph.controls();
    graph.camera().position.sub(controls.target).multiplyScalar(overviewDistance() / previousDistance).add(controls.target);
    controls.update();
  }
}

function pointerEnter() {
  pointerInside = true;
}

function pointerLeave() {
  pointerInside = false;
  hovered = null;
  paintStars();
}

function manualInput() {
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
    direction.setLength(Math.min(1800, Math.max(49, direction.length() * (event.key === '-' ? 1.18 : 0.85))));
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
      controlType: 'trackball',
      rendererConfig: { antialias: true, alpha: false, powerPreference: 'default' }
    });
    softwareRendering = isSoftwareRenderer(graph.renderer());
    graph.renderer().domElement.setAttribute('aria-hidden', 'true');
    graph.controls().minDistance = 49;
    graph.controls().maxDistance = 1800;
    graph.controls().rotateSpeed = 2.15;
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
      .linkDirectionalParticleWidth(0.82)
      .linkDirectionalParticleSpeed(0.0021)
      .linkDirectionalParticleColor(() => colors.selected)
      .d3AlphaDecay(0.058)
      .d3VelocityDecay(0.43)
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
    resize();
    syncGraph();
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
