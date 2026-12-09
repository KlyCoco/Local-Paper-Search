<template>
  <section class="ps-scope ps-card ps-related" aria-label="相关文献关联网络">
    <header class="ps-related__header">
      <div>
        <h2 class="ps-related__title">相关文献（共享关键词关联）</h2>
        <p class="ps-related__subtitle">
          依据共享关键词数量排序，边权越大表示主题越接近；点击邻居可查看详情
        </p>
      </div>

      <label class="ps-related__limit">
        <span>展示上限</span>
        <select
          class="ps-related__select ps-tabular"
          :value="currentLimit"
          :disabled="status === 'loading'"
          data-test="related-limit-select"
          @change="handleLimitChange(Number($event.target.value))"
        >
          <option v-for="opt in limitOptions" :key="opt" :value="opt">{{ opt }} 篇</option>
        </select>
      </label>
    </header>

    <div v-if="status === 'loading'" class="ps-related__state" data-test="related-loading">
      正在加载关联文献网络...
    </div>

    <div
      v-else-if="status === 'error' && errorState"
      class="ps-alert ps-alert--danger"
      role="alert"
      data-test="related-error"
    >
      <div>
        <strong>{{ errorState.status === 404 ? '无法展示关联文献' : '加载关联文献失败' }}</strong>
        <p class="ps-related__error-msg">{{ errorState.message }}</p>
      </div>
      <button
        v-if="errorState.status !== 404"
        type="button"
        class="ps-btn ps-btn--sm"
        data-test="related-retry"
        @click="loadRelated"
      >
        重试
      </button>
    </div>

    <div v-else-if="centerNode" class="ps-related__content" data-test="related-loaded">
      <!-- Isolated paper state (center node exists, no edges) -->
      <div v-if="neighborRows.length === 0" class="ps-related__isolated" data-test="related-isolated">
        <div class="ps-related__center-pill">
          <span class="ps-badge ps-badge--primary">中心文献 #{{ centerNode.paper_id }}</span>
          <strong>{{ centerNode.title }}</strong>
        </div>
        <p
          v-if="effectiveCenterKeywords !== null && effectiveCenterKeywords.length === 0"
          class="ps-related__isolated-text"
          data-test="related-empty-no-keywords"
        >
          这篇文献还没有关键词，暂时无法按共同关键词建立关联。点击上方“编辑元数据”补充关键词后，关联文献会自动更新。
        </p>
        <p
          v-else-if="effectiveCenterKeywords !== null && effectiveCenterKeywords.length > 0"
          class="ps-related__isolated-text"
          data-test="related-empty-no-shared"
        >
          这篇文献已有关键词（{{ effectiveCenterKeywords.join('、') }}），但其他文献暂时没有相同关键词。
        </p>
        <p v-else class="ps-related__isolated-text">
          暂无与其他有效文献共享关键词的关联边。
        </p>
      </div>

      <!-- Coordinated radial SVG graph + structured neighbor adjacency list -->
      <div v-else class="ps-related__layout">
        <div class="ps-related__graph-wrap">
          <svg
            class="ps-related__svg"
            viewBox="0 0 640 360"
            role="img"
            :aria-label="`${centerNode.title} 的共享关键词关联图，共 ${neighborRows.length} 个关联文献`"
            data-test="related-svg"
          >
            <!-- Edges with midpoint weight badges -->
            <g class="ps-graph-edges">
              <g
                v-for="item in graphLayout.neighbors"
                :key="`edge-${item.node.paper_id}`"
                class="ps-graph-edge"
                :class="{ 'is-active': activeNeighborId === item.node.paper_id }"
                data-test="graph-edge"
              >
                <line
                  :x1="graphLayout.center.x"
                  :y1="graphLayout.center.y"
                  :x2="item.x"
                  :y2="item.y"
                  :stroke-width="Math.min(5, 1.5 + item.edge.weight * 0.9)"
                />
                <g :transform="`translate(${item.midX}, ${item.midY})`">
                  <circle r="11" class="ps-graph-weight-bg" />
                  <text
                    text-anchor="middle"
                    dominant-baseline="central"
                    class="ps-graph-weight-text ps-tabular"
                    data-test="graph-edge-weight"
                  >
                    {{ item.edge.weight }}
                  </text>
                </g>
              </g>
            </g>

            <!-- Neighbor nodes (keyboard accessible) -->
            <g class="ps-graph-nodes">
              <g
                v-for="item in graphLayout.neighbors"
                :key="`node-${item.node.paper_id}`"
                class="ps-graph-node ps-graph-node--neighbor"
                :class="{ 'is-active': activeNeighborId === item.node.paper_id }"
                :transform="`translate(${item.x}, ${item.y})`"
                tabindex="0"
                role="button"
                :aria-label="`查看关联文献 ${item.node.title}，共享 ${item.edge.weight} 个关键词`"
                :data-test="`graph-node-${item.node.paper_id}`"
                @mouseenter="activeNeighborId = item.node.paper_id"
                @mouseleave="activeNeighborId = null"
                @focus="activeNeighborId = item.node.paper_id"
                @blur="activeNeighborId = null"
                @click="selectPaper(item.node)"
                @keydown.enter.prevent="selectPaper(item.node)"
                @keydown.space.prevent="selectPaper(item.node)"
              >
                <circle r="18" class="ps-graph-node__circle" />
                <text text-anchor="middle" dominant-baseline="central" class="ps-graph-node__id ps-tabular">
                  #{{ item.node.paper_id }}
                </text>
                <text
                  :y="item.labelOffsetY"
                  text-anchor="middle"
                  class="ps-graph-node__label"
                >
                  {{ truncateTitle(item.node.title, 12) }}
                </text>
              </g>

              <!-- Center node -->
              <g
                class="ps-graph-node ps-graph-node--center"
                :transform="`translate(${graphLayout.center.x}, ${graphLayout.center.y})`"
                data-test="graph-center-node"
              >
                <circle r="26" class="ps-graph-node__circle" />
                <text text-anchor="middle" dominant-baseline="central" class="ps-graph-node__id ps-tabular">
                  #{{ centerNode.paper_id }}
                </text>
                <text y="40" text-anchor="middle" class="ps-graph-node__label ps-graph-node__label--center">
                  {{ truncateTitle(centerNode.title, 14) }}
                </text>
              </g>
            </g>
          </svg>

          <div class="ps-related__hover-bar">
            <template v-if="activeNeighbor">
              <strong>{{ activeNeighbor.node.title }}</strong>
              <span class="ps-badge ps-badge--primary ps-tabular">
                边权 {{ activeNeighbor.edge.weight }}
              </span>
              <span class="ps-related__hover-kw">
                共同词：{{ activeNeighbor.edge.shared_keywords.join('、') }}
              </span>
            </template>
            <template v-else>
              悬停或聚焦任意节点可高亮边与共同关键词，点击即可跳转文献详情。
            </template>
          </div>
        </div>

        <ul class="ps-related__list" data-test="related-list">
          <li
            v-for="row in neighborRows"
            :key="row.node.paper_id"
            class="ps-related__row"
            :class="{ 'is-active': activeNeighborId === row.node.paper_id }"
            :data-paper-id="row.node.paper_id"
            @mouseenter="activeNeighborId = row.node.paper_id"
            @mouseleave="activeNeighborId = null"
          >
            <div class="ps-related__row-main">
              <button
                type="button"
                class="ps-related__row-title"
                :data-test="`related-item-${row.node.paper_id}`"
                @click="selectPaper(row.node)"
              >
                {{ row.node.title }}
              </button>
              <div class="ps-related__row-meta">
                <span class="ps-tabular">ID #{{ row.node.paper_id }}</span>
                <span class="ps-badge ps-badge--primary ps-tabular" data-test="related-row-weight">
                  共享 {{ row.edge.weight }} 词
                </span>
              </div>
              <div class="ps-related__keywords" data-test="related-row-keywords">
                <span
                  v-for="kw in row.edge.shared_keywords"
                  :key="kw"
                  class="ps-badge"
                >
                  {{ kw }}
                </span>
              </div>
            </div>

            <button
              type="button"
              class="ps-btn ps-btn--sm"
              @click="selectPaper(row.node)"
            >
              查看详情
            </button>
          </li>
        </ul>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import '../styles/search-tokens.css';
import { isAbortError } from '../api/client.js';
import { DEFAULT_RELATED_LIMIT, getRelatedPapers } from '../api/related.js';

const props = defineProps({
  /** Center paper ID */
  paperId: {
    type: [Number, String],
    required: true
  },
  /** Max number of neighbors (1..50, default 10) */
  limit: {
    type: Number,
    default: DEFAULT_RELATED_LIMIT
  },
  /** Optional center paper keywords passed by host (falls back to response.center_keywords) */
  keywords: {
    type: Array,
    default: null
  },
  /** Injectable API fetcher; defaults to real GET /api/v1/papers/{paper_id}/related */
  fetchRelated: {
    type: Function,
    default: getRelatedPapers
  }
});

const emit = defineEmits(['select-paper']);

const limitOptions = [5, 10, 20, 50];
const currentLimit = ref(clampLimit(props.limit));
const status = ref('idle'); // 'idle' | 'loading' | 'loaded' | 'error'
const graphData = ref({ nodes: [], edges: [], center_keywords: null });
const errorState = ref(null);
const activeNeighborId = ref(null);

let activeController = null;
let latestRequestSeq = 0;

function clampLimit(val) {
  const num = Number(val);
  if (!Number.isFinite(num)) return DEFAULT_RELATED_LIMIT;
  return Math.max(1, Math.min(50, Math.round(num)));
}

const centerNode = computed(() => {
  const nodes = graphData.value?.nodes || [];
  if (nodes.length === 0) return null;
  const targetId = Number(props.paperId);
  return nodes.find((n) => Number(n.paper_id) === targetId) || nodes[0];
});

const effectiveCenterKeywords = computed(() => {
  const source = Array.isArray(props.keywords)
    ? props.keywords
    : Array.isArray(graphData.value?.center_keywords)
      ? graphData.value.center_keywords
      : null;
  if (source === null) return null;
  return source
    .map((kw) => (typeof kw === 'string' ? kw.trim() : ''))
    .filter(Boolean);
});

const neighborRows = computed(() => {
  const center = centerNode.value;
  if (!center) return [];
  const nodeMap = new Map((graphData.value?.nodes || []).map((n) => [Number(n.paper_id), n]));
  const rows = [];

  for (const edge of graphData.value?.edges || []) {
    const neighborId =
      Number(edge.source) === Number(center.paper_id) ? Number(edge.target) : Number(edge.source);
    if (neighborId === Number(center.paper_id)) {
      continue; // defend against accidental self-loops
    }
    const node = nodeMap.get(neighborId);
    if (!node) continue;
    rows.push({
      node,
      edge: {
        ...edge,
        shared_keywords: Array.isArray(edge.shared_keywords) ? edge.shared_keywords : []
      }
    });
  }
  return rows;
});

const activeNeighbor = computed(() => {
  if (activeNeighborId.value == null) return null;
  return neighborRows.value.find((r) => r.node.paper_id === activeNeighborId.value) || null;
});

const graphLayout = computed(() => {
  const cx = 320;
  const cy = 175;
  const rows = neighborRows.value;
  const count = rows.length;

  const neighbors = rows.map((row, idx) => {
    const angle = (2 * Math.PI * idx) / Math.max(1, count) - Math.PI / 2;
    const isOuter = count > 8 && idx % 2 === 1;
    const rx = isOuter ? 235 : 185;
    const ry = isOuter ? 128 : 108;
    const x = Number((cx + Math.cos(angle) * rx).toFixed(1));
    const y = Number((cy + Math.sin(angle) * ry).toFixed(1));
    const midX = Number(((cx + x) / 2).toFixed(1));
    const midY = Number(((cy + y) / 2).toFixed(1));
    const labelOffsetY = y < cy ? -26 : 32;

    return {
      ...row,
      x,
      y,
      midX,
      midY,
      labelOffsetY
    };
  });

  return {
    center: { x: cx, y: cy },
    neighbors
  };
});

function truncateTitle(title, maxLen) {
  const str = String(title || '');
  return str.length > maxLen ? `${str.slice(0, maxLen)}…` : str;
}

function selectPaper(node) {
  emit('select-paper', {
    paper_id: node.paper_id,
    title: node.title
  });
}

async function loadRelated() {
  if (props.paperId === null || props.paperId === undefined || props.paperId === '') {
    return;
  }

  if (activeController) {
    activeController.abort();
  }
  activeController = typeof AbortController !== 'undefined' ? new AbortController() : null;
  const requestSeq = ++latestRequestSeq;

  status.value = 'loading';
  errorState.value = null;
  activeNeighborId.value = null;

  try {
    const data = await props.fetchRelated(props.paperId, {
      limit: currentLimit.value,
      signal: activeController?.signal
    });
    if (requestSeq !== latestRequestSeq) {
      return;
    }
    graphData.value = {
      nodes: Array.isArray(data?.nodes) ? data.nodes : [],
      edges: Array.isArray(data?.edges) ? data.edges : [],
      center_keywords: Array.isArray(data?.center_keywords) ? data.center_keywords : null
    };
    status.value = 'loaded';
  } catch (err) {
    if (isAbortError(err) || requestSeq !== latestRequestSeq) {
      return;
    }
    errorState.value = {
      status: err?.status ?? 0,
      code: err?.code ?? 'unknown_error',
      message: err?.message ?? '加载相关文献失败，请重试'
    };
    status.value = 'error';
  }
}

function handleLimitChange(nextLimit) {
  currentLimit.value = clampLimit(nextLimit);
  loadRelated();
}

watch(
  () => props.limit,
  (val) => {
    const clamped = clampLimit(val);
    if (clamped !== currentLimit.value) {
      currentLimit.value = clamped;
      loadRelated();
    }
  }
);

watch(
  () => [props.paperId, props.fetchRelated],
  () => {
    loadRelated();
  },
  { immediate: true }
);

onBeforeUnmount(() => {
  if (activeController) {
    activeController.abort();
  }
});

defineExpose({ loadRelated });
</script>

<style scoped>
.ps-related {
  padding: 18px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.ps-related__header {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.ps-related__title {
  margin: 0;
  font-size: 17px;
  font-weight: 700;
}

.ps-related__subtitle {
  margin: 4px 0 0;
  font-size: 13px;
  color: var(--ps-text-secondary);
}

.ps-related__limit {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: var(--ps-text-secondary);
}

.ps-related__select {
  padding: 5px 8px;
  font-size: 13px;
  border: 1px solid var(--ps-border-strong);
  border-radius: var(--ps-radius-sm);
  background: var(--ps-surface);
  color: var(--ps-text);
}

.ps-related__state {
  padding: 28px 16px;
  text-align: center;
  font-size: 14px;
  color: var(--ps-text-secondary);
}

.ps-related__error-msg {
  margin: 4px 0 0;
}

.ps-related__isolated {
  padding: 24px 16px;
  border-radius: var(--ps-radius-sm);
  background: var(--ps-surface-subtle);
  text-align: center;
}

.ps-related__center-pill {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 15px;
}

.ps-related__isolated-text {
  margin: 8px 0 0;
  font-size: 13px;
  color: var(--ps-text-secondary);
}

.ps-related__layout {
  display: grid;
  grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}

.ps-related__graph-wrap {
  border: 1px solid var(--ps-border);
  border-radius: var(--ps-radius-sm);
  background: var(--ps-bg);
  overflow: hidden;
}

.ps-related__svg {
  display: block;
  width: 100%;
  height: auto;
}

.ps-graph-edge line {
  stroke: #94a3b8;
  transition: stroke 0.15s ease;
}

.ps-graph-edge.is-active line {
  stroke: var(--ps-primary);
}

.ps-graph-weight-bg {
  fill: #ffffff;
  stroke: var(--ps-primary-border);
  stroke-width: 1.5;
}

.ps-graph-edge.is-active .ps-graph-weight-bg {
  fill: var(--ps-primary);
  stroke: var(--ps-primary);
}

.ps-graph-weight-text {
  font-size: 11px;
  font-weight: 700;
  fill: var(--ps-primary);
}

.ps-graph-edge.is-active .ps-graph-weight-text {
  fill: #ffffff;
}

.ps-graph-node--center .ps-graph-node__circle {
  fill: var(--ps-primary);
  stroke: #ffffff;
  stroke-width: 3;
}

.ps-graph-node--center .ps-graph-node__id {
  fill: #ffffff;
  font-size: 12px;
  font-weight: 700;
}

.ps-graph-node--neighbor {
  cursor: pointer;
  outline: none;
}

.ps-graph-node--neighbor .ps-graph-node__circle {
  fill: #ffffff;
  stroke: var(--ps-primary);
  stroke-width: 2;
  transition: fill 0.15s ease;
}

.ps-graph-node--neighbor.is-active .ps-graph-node__circle,
.ps-graph-node--neighbor:focus-visible .ps-graph-node__circle {
  fill: var(--ps-primary-soft);
  stroke-width: 3;
}

.ps-graph-node--neighbor .ps-graph-node__id {
  fill: var(--ps-text);
  font-size: 11px;
  font-weight: 600;
}

.ps-graph-node__label {
  font-size: 11px;
  fill: var(--ps-text-secondary);
}

.ps-graph-node__label--center {
  font-weight: 600;
  fill: var(--ps-text);
}

.ps-related__hover-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  border-top: 1px solid var(--ps-border);
  background: var(--ps-surface);
  font-size: 12px;
  color: var(--ps-text-secondary);
}

.ps-related__hover-kw {
  color: var(--ps-text);
}

.ps-related__list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.ps-related__row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 12px;
  border-radius: var(--ps-radius-sm);
  border: 1px solid var(--ps-border);
  background: var(--ps-surface);
  transition: border-color 0.15s ease, background-color 0.15s ease;
}

.ps-related__row.is-active {
  border-color: var(--ps-primary-border);
  background: var(--ps-primary-soft);
}

.ps-related__row-main {
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 0;
}

.ps-related__row-title {
  border: none;
  background: transparent;
  padding: 0;
  text-align: left;
  font-size: 14px;
  font-weight: 600;
  color: var(--ps-primary);
  cursor: pointer;
}

.ps-related__row-title:hover {
  text-decoration: underline;
}

.ps-related__row-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--ps-text-secondary);
}

.ps-related__keywords {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

@media (max-width: 820px) {
  .ps-related__layout {
    grid-template-columns: 1fr;
  }
}
</style>
