<script setup>
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, useTemplateRef } from 'vue';
import UniverseDetailPanel from './UniverseDetailPanel.vue';
import UniverseLegend from './UniverseLegend.vue';
import UniverseSearch from './UniverseSearch.vue';
import UniverseToolbar from './UniverseToolbar.vue';
import { getUniverse, getUniverseKeyword } from './universeData.js';
import { sceneConfig } from './universeConfig.js';
import './universe.css';

const UniverseScene = defineAsyncComponent(() => import('./UniverseScene.vue'));
const root = useTemplateRef('root');
const scene = useTemplateRef('scene');
const snapshot = shallowRef(null);
const detail = shallowRef(null);
const selected = ref('');
const selectedNode = shallowRef(null);
const threshold = ref(2);
const activeLinks = ref(0);
const orbit = ref(false);
const showLabels = ref(true);
const fullscreen = ref(false);
const fullscreenAvailable = ref(false);
const loading = ref(true);
const detailLoading = ref(false);
const graphError = ref('');
const detailError = ref('');
const renderError = ref('');
const fullscreenError = ref('');
const reducedMotion = ref(false);
const idle = ref(false);
const thresholdOptions = computed(() => {
  const counts = snapshot.value?.links.map(link => link.count) ?? [];
  return [...new Set([1, ...counts])].sort((a, b) => a - b);
});
let graphRequest;
let detailRequest;
let media;
let timer;
let idleTimer;
let snapshotFocus = '';
const controlSelector = '.universe-header, .universe-left, .universe-tools, .universe-detail, .universe-status';

function clearIdle() {
  clearTimeout(idleTimer);
  idleTimer = undefined;
}

function scheduleIdle(delay = 2800) {
  clearIdle();
  if (reducedMotion.value) return;
  idleTimer = setTimeout(() => {
    idle.value = true;
    idleTimer = undefined;
  }, delay);
}

// Moving the pointer over empty space around the universe brings the HUD back;
// resting it on a control keeps that control visible while it is being used.
function activity(event) {
  idle.value = false;
  clearIdle();
  if (reducedMotion.value) return;
  const overControl = event?.target instanceof Element && event.target.closest(controlSelector);
  if (!overControl) scheduleIdle();
}

function pause() {
  orbit.value = false;
}

async function loadGraph(quiet = false) {
  graphRequest?.abort();
  const request = graphRequest = new AbortController();
  const focus = selected.value;
  try {
    const next = await getUniverse({ focus, signal: request.signal });
    if (request.signal.aborted) return;
    const revised = next.revision !== snapshot.value?.revision;
    if (revised || snapshotFocus !== focus) {
      snapshot.value = next;
      snapshotFocus = focus;
      threshold.value = thresholdOptions.value.filter(count => count <= threshold.value).at(-1) ?? 1;
    }
    graphError.value = '';
    if (quiet && revised && focus) {
      await loadDetail(detail.value?.page ?? 1);
    }
  } catch (error) {
    if (!request.signal.aborted && !quiet) graphError.value = error.message;
  } finally {
    if (graphRequest === request) {
      graphRequest = undefined;
      loading.value = false;
    }
  }
}

async function loadDetail(page = 1) {
  detailRequest?.abort();
  const request = detailRequest = new AbortController();
  const keyword = selected.value;
  detailLoading.value = true;
  detailError.value = '';
  try {
    const next = await getUniverseKeyword(keyword, page, request.signal);
    if (request.signal.aborted) return;
    if (!next.papers.length && page > 1) {
      await loadDetail(Math.ceil(next.node.count / next.page_size));
      return;
    }
    detail.value = next;
    selectedNode.value = next.node;
  } catch (error) {
    if (request.signal.aborted) return;
    detail.value = null;
    detailError.value = error.message;
  } finally {
    if (detailRequest === request) detailLoading.value = false;
  }
}

async function select(id) {
  pause();
  selected.value = id;
  selectedNode.value = snapshot.value?.nodes.find(node => node.id === id)
    || detail.value?.neighbors.find(node => node.id === id);
  detail.value = null;
  scene.value?.focus(id);
  await Promise.all([loadDetail(), loadGraph()]);
}

function close() {
  if (!selected.value) return;
  selected.value = '';
  selectedNode.value = null;
  detail.value = null;
  detailRequest?.abort();
  // Focus first: the canvas focus handler cancels any running camera tween, so
  // calling it after home() would freeze the camera at the focused star.
  scene.value?.focusCanvas();
  scene.value?.home();
  loadGraph(true);
}

function home(view) {
  pause();
  scene.value?.home(view);
}

async function toggleFullscreen() {
  fullscreenError.value = '';
  try {
    if (fullscreen.value) await document.exitFullscreen();
    else await root.value.requestFullscreen();
  } catch {
    fullscreenError.value = '当前窗口无法切换全屏';
  }
}

function syncFullscreen() {
  fullscreen.value = document.fullscreenElement === root.value;
}

function syncMotion() {
  reducedMotion.value = media.matches;
  if (reducedMotion.value) {
    pause();
    idle.value = false;
    clearIdle();
  }
}

function graphReady() {
  if (selected.value) nextTick(() => scene.value?.focus(selected.value));
  // Start the idle clock only once the galaxy is actually on screen; the scene
  // can take several seconds to build its textures and layout, and timing the
  // fade from mount made the HUD disappear almost immediately after arrival.
  scheduleIdle(5200);
}

function refresh() {
  if (!document.hidden && !graphRequest) loadGraph(true);
}

onMounted(() => {
  fullscreenAvailable.value = Boolean(document.fullscreenEnabled && root.value?.requestFullscreen);
  media = matchMedia('(prefers-reduced-motion: reduce)');
  syncMotion();
  orbit.value = !reducedMotion.value;
  media.addEventListener('change', syncMotion);
  document.addEventListener('fullscreenchange', syncFullscreen);
  document.addEventListener('visibilitychange', refresh);
  window.addEventListener('focus', refresh);
  timer = setInterval(refresh, sceneConfig.graphRefresh);
  loadGraph();
});

onBeforeUnmount(() => {
  clearInterval(timer);
  clearIdle();
  graphRequest?.abort();
  detailRequest?.abort();
  media?.removeEventListener('change', syncMotion);
  document.removeEventListener('fullscreenchange', syncFullscreen);
  document.removeEventListener('visibilitychange', refresh);
  window.removeEventListener('focus', refresh);
});
</script>

<template>
  <section ref="root" class="knowledge-universe" :class="{ 'is-idle': idle, 'is-fullscreen': fullscreen }"
    @keydown.esc="close" @pointermove="activity" @pointerdown="activity" @focusin="activity"
    @wheel.passive="activity">
    <header class="universe-header">
      <div class="universe-brand">
        <span class="universe-brand-mark" aria-hidden="true">✦</span>
        <div>
          <h1>文献知识宇宙</h1>
          <p>IMMERSIVE KNOWLEDGE EXPLORATION</p>
        </div>
      </div>
      <nav class="universe-modes" aria-label="分析模式">
        <RouterLink :to="{ name: 'stats' }">标准分析</RouterLink>
        <span aria-current="page">知识宇宙</span>
      </nav>
      <div class="universe-actions">
        <button v-if="fullscreenAvailable" class="universe-fullscreen" type="button"
          :aria-pressed="fullscreen" @click="toggleFullscreen">
          <span class="universe-frame-icon" aria-hidden="true"></span>
          {{ fullscreen ? '退出全屏' : '全屏' }}
        </button>
        <RouterLink class="universe-exit" :to="{ name: 'stats' }"
          title="退出沉浸模式，返回标准分析">退出沉浸</RouterLink>
      </div>
    </header>

    <div class="universe-observatory" aria-label="三维知识宇宙场景">
      <UniverseScene v-if="snapshot && !renderError" ref="scene" :snapshot="snapshot" :orbit="orbit"
        :selected="selected" :threshold="threshold" :show-labels="showLabels" :reduced-motion="reducedMotion"
        @select="select" @interact="pause" @ready="graphReady" @link-count="activeLinks = $event"
        @error="renderError = '无法启动三维场景。你仍可搜索关键词并查看关联文献。'" />

      <div class="universe-left">
        <UniverseSearch @select="select" @interact="pause" />
        <UniverseLegend />
      </div>

      <UniverseToolbar v-if="snapshot && !renderError && !selected" :orbit="orbit"
        :threshold="threshold" :threshold-options="thresholdOptions" :show-labels="showLabels"
        :fullscreen="fullscreen" :fullscreen-available="fullscreenAvailable"
        @orbit="orbit = !orbit" @threshold="threshold = $event" @labels="showLabels = !showLabels"
        @home="home" @fullscreen="toggleFullscreen" />

      <div v-if="loading || graphError || renderError || (snapshot && !snapshot.keyword_count)"
        class="universe-status" role="status">
        <p v-if="loading">正在读取本地馆藏…</p>
        <template v-else-if="graphError"><p>{{ graphError }}</p><button @click="loadGraph()">重试</button></template>
        <p v-else-if="renderError">{{ renderError }}</p>
        <p v-else>馆藏暂无关键词。添加带关键词的文献后，星体将出现在这里。</p>
      </div>

      <Transition name="universe-drawer">
        <UniverseDetailPanel v-if="selected" :data="detail" :node="selectedNode" :loading="detailLoading"
          :error="detailError" :threshold="threshold" :threshold-options="thresholdOptions"
          @close="close" @select="select" @page="loadDetail" @threshold="threshold = $event" />
      </Transition>

      <footer v-if="snapshot" class="universe-footer">
        <dl class="universe-counts" aria-label="馆藏概览">
          <div><dt>文献总数</dt><dd>{{ snapshot.paper_count.toLocaleString() }}</dd></div>
          <div><dt>关键词</dt><dd>{{ snapshot.keyword_count.toLocaleString() }}</dd></div>
          <div><dt>当前节点</dt><dd>{{ snapshot.nodes.length.toLocaleString() }}</dd></div>
        </dl>
        <p v-if="!selected && !renderError" class="universe-interaction">
          {{ activeLinks }} 条共现弧线<span>拖动星体/空白旋转 · 右键平移 · 滚轮缩放</span>
        </p>
      </footer>
      <p v-if="fullscreenError" class="universe-fullscreen-error" role="alert">{{ fullscreenError }}</p>
    </div>
  </section>
</template>
