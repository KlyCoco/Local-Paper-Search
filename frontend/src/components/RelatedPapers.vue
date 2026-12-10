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

      <!-- 3D Luminous Star Constellation SVG (nexus_3d.html style) + structured neighbor adjacency list -->
      <div v-else class="ps-related__layout">
        <div class="ps-related__graph-wrap" :class="{ 'has-active': hasActiveNeighbor }">
          <div
            ref="stageRef"
            class="ps-related__graph-stage"
            :class="{ 'is-dragging': isDragging }"
            @pointerdown="handleStagePointerDown"
            @wheel.prevent="handleStageWheel"
            @dblclick="resetCameraView"
          >
            <!-- Top HUD overlay (brand/stats + compact label/reset controls) -->
            <div class="ps-nexus-topbar">
              <div class="ps-nexus-glass ps-nexus-brand" aria-hidden="true">
                <span class="ps-nexus-brand__dot" />
                <span class="ps-nexus-mono ps-nexus-brand__title">NEXUS // 边权关联图谱</span>
                <span class="ps-nexus-mono ps-nexus-brand__stats ps-tabular">
                  {{ neighborRows.length + 1 }} 节点 · {{ neighborRows.length }} 条边
                </span>
              </div>

              <div class="ps-nexus-controls" @pointerdown.stop>
                <button
                  type="button"
                  class="ps-nexus-btn"
                  :class="{ active: labelMode === 'all' }"
                  title="切换显示全部或仅悬停标签"
                  @click="toggleLabelMode"
                >
                  {{ labelMode === 'all' ? '标签：全部' : '标签：悬停' }}
                </button>
                <button
                  type="button"
                  class="ps-nexus-btn"
                  title="重置 3D 视角"
                  @click="resetCameraView"
                >
                  重置视角
                </button>
              </div>
            </div>

            <svg
              class="ps-related__svg"
              :viewBox="`0 0 ${GRAPH_WIDTH} ${GRAPH_HEIGHT}`"
              role="img"
              :aria-label="`${centerNode.title} 的共享关键词关联图，共 ${neighborRows.length} 个关联文献`"
              data-test="related-svg"
            >
              <defs>
                <!-- Ambient bokeh soft stardust gradient (createGlowTexture(false)) -->
                <radialGradient :id="`${svgUid}-bokeh`" cx="50%" cy="50%" r="50%">
                  <stop offset="0%" stop-color="#ffffff" stop-opacity="0.24" />
                  <stop offset="40%" stop-color="#d2e1f5" stop-opacity="0.1" />
                  <stop offset="75%" stop-color="#b4c8e6" stop-opacity="0.02" />
                  <stop offset="100%" stop-color="#000000" stop-opacity="0" />
                </radialGradient>

                <!-- Pure white root outer glow & crisp inner core (createGlowTexture(true)) -->
                <radialGradient :id="`${svgUid}-root-glow`" cx="50%" cy="50%" r="50%">
                  <stop offset="0%" stop-color="#ffffff" stop-opacity="1" />
                  <stop offset="16%" stop-color="#ffffff" stop-opacity="0.95" />
                  <stop offset="32%" stop-color="#ffffff" stop-opacity="0.58" />
                  <stop offset="62%" stop-color="#ffffff" stop-opacity="0.14" />
                  <stop offset="100%" stop-color="#ffffff" stop-opacity="0" />
                </radialGradient>

                <radialGradient :id="`${svgUid}-root-core`" cx="50%" cy="50%" r="50%">
                  <stop offset="0%" stop-color="#ffffff" stop-opacity="1" />
                  <stop offset="35%" stop-color="#ffffff" stop-opacity="0.96" />
                  <stop offset="70%" stop-color="#ffffff" stop-opacity="0.35" />
                  <stop offset="100%" stop-color="#ffffff" stop-opacity="0" />
                </radialGradient>

                <!-- Per-neighbor luminous star sprite & weighted radial edge beam gradients -->
                <template v-for="item in projectedScene.neighbors" :key="`defs-${item.node.paper_id}`">
                  <radialGradient :id="`${svgUid}-star-${item.node.paper_id}`" cx="50%" cy="50%" r="50%">
                    <stop offset="0%" stop-color="#ffffff" stop-opacity="0.98" />
                    <stop offset="16%" :stop-color="item.color.coreHighlight" stop-opacity="0.94" />
                    <stop offset="34%" :stop-color="item.color.hex" stop-opacity="0.58" />
                    <stop offset="64%" :stop-color="item.color.hex" stop-opacity="0.14" />
                    <stop offset="100%" :stop-color="item.color.hex" stop-opacity="0" />
                  </radialGradient>

                  <linearGradient
                    :id="`${svgUid}-edge-${item.node.paper_id}`"
                    gradientUnits="userSpaceOnUse"
                    :x1="projectedScene.center.sx"
                    :y1="projectedScene.center.sy"
                    :x2="item.sx"
                    :y2="item.sy"
                  >
                    <stop offset="0%" :stop-color="item.color.rootTint" stop-opacity="0.92" />
                    <stop offset="100%" :stop-color="item.color.hex" stop-opacity="1" />
                  </linearGradient>
                </template>
              </defs>

              <!-- Background soft out-of-focus ambient bokeh stardust -->
              <g class="ps-graph-bokeh" aria-hidden="true">
                <circle
                  v-for="(dot, dIdx) in projectedScene.bokeh"
                  :key="`bokeh-${dIdx}`"
                  :cx="dot.x"
                  :cy="dot.y"
                  :r="dot.r"
                  :fill="`url(#${svgUid}-bokeh)`"
                  :opacity="dot.opacity"
                />
              </g>

              <!-- Additive-style luminous radial edges + flowing signal pulses -->
              <g class="ps-graph-edges ps-graph-additive">
                <g
                  v-for="item in projectedScene.neighbors"
                  :key="`edge-${item.node.paper_id}`"
                  class="ps-graph-edge"
                  :class="{
                    'is-active': activeNeighborId === item.node.paper_id,
                    'is-dimmed': hasActiveNeighbor && activeNeighborId !== item.node.paper_id
                  }"
                  data-test="graph-edge"
                  @mouseenter="setActiveNeighbor(item.node.paper_id)"
                  @mouseleave="clearActiveNeighbor(item.node.paper_id)"
                  @click="handleNodeActivate(item.node)"
                >
                  <!-- Wider transparent hit line for smooth edge hover -->
                  <line
                    class="ps-graph-edge__hit"
                    :x1="projectedScene.center.sx"
                    :y1="projectedScene.center.sy"
                    :x2="item.sx"
                    :y2="item.sy"
                  />

                  <!-- Clean thin luminous weighted beam -->
                  <line
                    class="ps-graph-edge__line"
                    :x1="projectedScene.center.sx"
                    :y1="projectedScene.center.sy"
                    :x2="item.sx"
                    :y2="item.sy"
                    :stroke="`url(#${svgUid}-edge-${item.node.paper_id})`"
                    :stroke-width="item.edgeStrokeWidth"
                    :opacity="item.edgeOpacity"
                  />

                  <!-- Flowing glowing light pulse dot traveling along the edge -->
                  <circle
                    class="ps-graph-edge__pulse-dot"
                    :cx="item.pulseX"
                    :cy="item.pulseY"
                    :r="item.pulseRadius"
                    :fill="`url(#${svgUid}-star-${item.node.paper_id})`"
                    :opacity="item.pulseOpacity"
                  />

                  <!-- Edge weight readout (pure & hidden at rest like nexus_3d, illuminates on active focus) -->
                  <g
                    class="ps-graph-edge__weight-wrap"
                    :transform="`translate(${item.midX}, ${item.midY})`"
                  >
                    <circle
                      r="9.5"
                      class="ps-graph-weight-bg"
                      :style="{ '--node-color': item.color.hex }"
                    />
                    <text
                      text-anchor="middle"
                      dominant-baseline="central"
                      class="ps-graph-weight-text ps-tabular"
                      :style="{ '--node-color': item.color.hex }"
                      data-test="graph-edge-weight"
                    >
                      {{ item.edge.weight }}
                    </text>
                  </g>
                </g>
              </g>

              <!-- Pure glowing luminous star sprites (single pure white root + weight-colored children) -->
              <g class="ps-graph-nodes ps-graph-additive">
                <!-- Single unique pure-white center root star -->
                <g
                  class="ps-graph-node ps-graph-node--center"
                  :transform="`translate(${projectedScene.center.sx}, ${projectedScene.center.sy})`"
                  data-test="graph-center-node"
                >
                  <circle
                    :r="projectedScene.center.outerRadius"
                    :fill="`url(#${svgUid}-root-glow)`"
                    :opacity="projectedScene.center.opacity"
                  />
                  <circle
                    :r="projectedScene.center.coreRadius"
                    :fill="`url(#${svgUid}-root-core)`"
                    opacity="1"
                  />
                </g>

                <!-- Weight-spectrum glowing neighbor stars (keyboard accessible) -->
                <g
                  v-for="item in projectedScene.neighbors"
                  :key="`node-${item.node.paper_id}`"
                  class="ps-graph-node ps-graph-node--neighbor"
                  :class="{
                    'is-active': activeNeighborId === item.node.paper_id,
                    'is-dimmed': hasActiveNeighbor && activeNeighborId !== item.node.paper_id
                  }"
                  :transform="`translate(${item.sx}, ${item.sy})`"
                  tabindex="0"
                  role="button"
                  :aria-label="`查看关联文献 ${item.node.title}，共享 ${item.edge.weight} 个关键词`"
                  :data-test="`graph-node-${item.node.paper_id}`"
                  @pointerdown.stop="handleNodePointerDown"
                  @mouseenter="setActiveNeighbor(item.node.paper_id)"
                  @mouseleave="clearActiveNeighbor(item.node.paper_id)"
                  @focus="setActiveNeighbor(item.node.paper_id)"
                  @blur="clearActiveNeighbor(item.node.paper_id)"
                  @click="handleNodeActivate(item.node)"
                  @keydown.enter.prevent="selectPaper(item.node)"
                  @keydown.space.prevent="selectPaper(item.node)"
                >
                  <!-- Pure radial star glow sprite (no hard borders, no text stamped on orb) -->
                  <circle
                    :r="item.glowRadius"
                    class="ps-graph-star-sprite"
                    :fill="`url(#${svgUid}-star-${item.node.paper_id})`"
                    :opacity="item.starOpacity"
                  />
                  <!-- Accessible keyboard focus halo (only shown on :focus-visible) -->
                  <circle
                    :r="Math.max(11, item.glowRadius * 0.58)"
                    class="ps-graph-star-focus"
                    :stroke="item.color.coreHighlight"
                  />
                  <!-- Forgiving invisible pointer hit target -->
                  <circle
                    :r="Math.max(15, item.glowRadius * 0.65)"
                    class="ps-graph-star-hit"
                  />
                </g>
              </g>
            </svg>

            <!-- Projected 2D Floating HUD Labels Layer (mirrors nexus_3d.html #label-layer) -->
            <div class="ps-nexus-label-layer" aria-hidden="true">
              <!-- Center white root label -->
              <div
                class="ps-nexus-label is-root"
                :style="{
                  left: `${projectedScene.center.pctX}%`,
                  top: `${projectedScene.center.pctY}%`
                }"
              >
                {{ truncateTitle(centerNode.title, 18) }}
              </div>

              <!-- Neighbor projected labels (shown on hover/focus by default, or all when toggled) -->
              <template v-for="item in projectedScene.neighbors" :key="`lbl-${item.node.paper_id}`">
                <div
                  v-if="labelMode === 'all' || activeNeighborId === item.node.paper_id"
                  class="ps-nexus-label"
                  :class="{ selected: activeNeighborId === item.node.paper_id }"
                  :style="{
                    left: `${item.pctX}%`,
                    top: `${item.pctY}%`,
                    opacity: activeNeighborId === item.node.paper_id ? 1 : hasActiveNeighbor ? 0.25 : 0.88,
                    borderColor: activeNeighborId === item.node.paper_id ? 'rgba(255, 255, 255, 0.82)' : item.color.labelBorder,
                    textShadow: `0 0 8px ${item.color.labelGlow}`
                  }"
                >
                  {{ truncateTitle(item.node.title, 14) }} · {{ item.edge.weight }}
                </div>
              </template>
            </div>

            <!-- Floating HUD Glass Hover Tooltip (mirrors nexus_3d.html #hover-tooltip; syncs with both graph and list) -->
            <div
              v-if="activeGraphItem"
              class="ps-nexus-glass ps-graph-tooltip"
              :style="activeTooltipStyle"
              role="status"
              aria-live="polite"
              data-test="graph-hover-tooltip"
            >
              <div class="ps-graph-tooltip__head">
                <span
                  class="ps-graph-tooltip__dot"
                  :style="{
                    backgroundColor: activeGraphItem.color.hex,
                    boxShadow: `0 0 8px ${activeGraphItem.color.hex}`
                  }"
                />
                <strong class="ps-graph-tooltip__title">{{ activeGraphItem.node.title }}</strong>
              </div>
              <div class="ps-graph-tooltip__meta ps-nexus-mono ps-tabular">
                <span :style="{ color: activeGraphItem.color.hex }">
                  边权: {{ activeGraphItem.edge.weight }}
                </span>
                <span class="ps-graph-tooltip__sep">·</span>
                <span>#{{ activeGraphItem.node.paper_id }}</span>
                <span class="ps-graph-tooltip__sep">·</span>
                <span>连向主文献</span>
              </div>
              <div
                v-if="activeGraphItem.edge.shared_keywords.length > 0"
                class="ps-graph-tooltip__kws"
              >
                <span
                  v-for="kw in activeGraphItem.edge.shared_keywords.slice(0, 6)"
                  :key="kw"
                  class="ps-graph-tooltip__kw"
                >
                  {{ kw }}
                </span>
                <span
                  v-if="activeGraphItem.edge.shared_keywords.length > 6"
                  class="ps-graph-tooltip__kw ps-graph-tooltip__kw--more"
                >
                  +{{ activeGraphItem.edge.shared_keywords.length - 6 }}
                </span>
              </div>
            </div>
          </div>

          <!-- Bottom Legend & Synchronized Hover Bar (mirrors nexus_3d.html footer HUD) -->
          <div class="ps-related__hover-bar" data-test="related-hover-bar">
            <template v-if="activeGraphItem">
              <span
                class="ps-hover-dot"
                :style="{
                  backgroundColor: activeGraphItem.color.hex,
                  boxShadow: `0 0 8px ${activeGraphItem.color.hex}`
                }"
              />
              <strong class="ps-hover-title">{{ activeGraphItem.node.title }}</strong>
              <span
                class="ps-hover-weight ps-nexus-mono ps-tabular"
                :style="{
                  color: activeGraphItem.color.hex,
                  borderColor: activeGraphItem.color.border,
                  backgroundColor: activeGraphItem.color.softBg
                }"
              >
                边权 {{ activeGraphItem.edge.weight }}
              </span>
              <span
                v-if="activeGraphItem.edge.shared_keywords.length > 0"
                class="ps-related__hover-kw"
              >
                共同词：{{ activeGraphItem.edge.shared_keywords.join('、') }}
              </span>
            </template>
            <template v-else>
              <div class="ps-graph-legend">
                <span class="ps-graph-legend__root">
                  <span class="ps-graph-legend__root-dot" />
                  主节点（唯一）
                </span>
                <span class="ps-graph-legend__divider" aria-hidden="true" />
                <span class="ps-graph-legend__spectrum">
                  <span class="ps-graph-legend__label">边权色谱</span>
                  <span class="ps-graph-legend__bound ps-graph-legend__bound--low ps-nexus-mono ps-tabular">
                    低 {{ baseStarModel.minWeight }}
                  </span>
                  <span class="ps-graph-legend__bar" aria-hidden="true" />
                  <span class="ps-graph-legend__bound ps-graph-legend__bound--high ps-nexus-mono ps-tabular">
                    {{ baseStarModel.maxWeight }} 高
                  </span>
                </span>
              </div>
              <span class="ps-graph-legend__hint ps-nexus-mono">
                拖拽旋转 · 滚轮缩放 · 悬停同步列表
              </span>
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
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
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

const GRAPH_WIDTH = 640;
const GRAPH_HEIGHT = 400;
const CAMERA_FOV_DEG = 48;
const CAMERA_FOCAL = (GRAPH_HEIGHT / 2) / Math.tan((CAMERA_FOV_DEG * Math.PI) / 360);
const DEFAULT_SPHERICAL = { theta: 0.25, phi: 1.38, radius: 58 };

const WEIGHT_STOPS = [
  { t: 0.0, rgb: [59, 130, 246] }, // #3b82f6 Deep Electric Blue (lowest)
  { t: 0.28, rgb: [0, 229, 255] }, // #00e5ff Luminous Cyan
  { t: 0.52, rgb: [16, 185, 129] }, // #10b981 Emerald Green
  { t: 0.76, rgb: [245, 158, 11] }, // #f59e0b Warm Amber Gold
  { t: 1.0, rgb: [255, 23, 68] } // #ff1744 Vivid Crimson Red (highest)
];

// Deterministic out-of-focus ambient bokeh stardust (mirrors buildAmbientBokeh in nexus_3d.html)
const AMBIENT_BOKEH_SEEDS = Array.from({ length: 26 }, (_, i) => {
  const s1 = Math.sin(i * 12.9898 + 1.23) * 43758.5453;
  const s2 = Math.sin(i * 78.233 + 4.56) * 24634.6345;
  const s3 = Math.sin(i * 39.425 + 7.89) * 18374.1234;
  const f1 = s1 - Math.floor(s1);
  const f2 = s2 - Math.floor(s2);
  const f3 = s3 - Math.floor(s3);
  return {
    x: Number((24 + f1 * (GRAPH_WIDTH - 48)).toFixed(1)),
    baseY: Number((20 + f2 * (GRAPH_HEIGHT - 40)).toFixed(1)),
    r: Number((10 + f3 * 22).toFixed(1)),
    opacity: Number((0.18 + f1 * 0.26).toFixed(2)),
    phase: Number((f2 * Math.PI * 2).toFixed(2)),
    speed: Number((0.16 + f3 * 0.22).toFixed(2))
  };
});

let svgInstanceCounter = 0;

function rgbToHex(r, g, b) {
  return (
    '#' +
    [r, g, b]
      .map((ch) => Math.max(0, Math.min(255, Math.round(ch))).toString(16).padStart(2, '0'))
      .join('')
  );
}

function blendRgb(rgbA, rgbB, ratio) {
  return [
    rgbA[0] + (rgbB[0] - rgbA[0]) * ratio,
    rgbA[1] + (rgbB[1] - rgbA[1]) * ratio,
    rgbA[2] + (rgbB[2] - rgbA[2]) * ratio
  ];
}

function getWeightColor(normWeight) {
  const t = Math.max(0, Math.min(1, Number(normWeight) || 0));
  let rgb = WEIGHT_STOPS[WEIGHT_STOPS.length - 1].rgb;

  for (let i = 0; i < WEIGHT_STOPS.length - 1; i++) {
    const a = WEIGHT_STOPS[i];
    const b = WEIGHT_STOPS[i + 1];
    if (t >= a.t && t <= b.t) {
      const localT = (t - a.t) / Math.max(0.0001, b.t - a.t);
      rgb = blendRgb(a.rgb, b.rgb, localT);
      break;
    }
  }

  const [r, g, b] = rgb.map((v) => Math.round(v));
  const hex = rgbToHex(r, g, b);
  const highlightRgb = blendRgb([r, g, b], [255, 255, 255], 0.45);
  const rootTintRgb = blendRgb([r, g, b], [255, 255, 255], 0.22);

  return {
    hex,
    coreHighlight: rgbToHex(...highlightRgb),
    rootTint: rgbToHex(...rootTintRgb),
    border: `rgba(${r}, ${g}, ${b}, 0.56)`,
    labelBorder: `rgba(${r}, ${g}, ${b}, 0.53)`,
    labelGlow: `rgba(${r}, ${g}, ${b}, 0.42)`,
    softBg: `rgba(${r}, ${g}, ${b}, 0.16)`
  };
}

function normalizeWeightValue(weight, minWeight, maxWeight) {
  const w = Math.max(0, Number(weight) || 0);
  if (maxWeight > minWeight) {
    return 0.06 + ((w - minWeight) / (maxWeight - minWeight)) * 0.92;
  }
  return Math.min(0.92, Math.max(0.28, 0.28 + (Math.max(1, w) - 1) * 0.22));
}

// Balanced 3D constellation coordinates around single white root at (0,0,0) (mirrors computeStarPosition in nexus_3d.html)
function computeStarPosition3D(index, total, normWeight) {
  const phi = Math.acos(1 - (2 * (index + 0.5)) / Math.max(1, total));
  const theta = Math.PI * (1 + Math.sqrt(5)) * index;
  const baseRadius = 31 - normWeight * 17 + Math.sin(index * 2.7) * 2.4;
  return {
    x: Math.sin(phi) * Math.cos(theta) * baseRadius * 1.28,
    y: Math.cos(phi) * baseRadius * 0.78,
    z: Math.sin(phi) * Math.sin(theta) * baseRadius * 0.92
  };
}

function buildCameraBasis(spherical) {
  const sinPhi = Math.sin(spherical.phi);
  const camX = spherical.radius * sinPhi * Math.sin(spherical.theta);
  const camY = spherical.radius * Math.cos(spherical.phi);
  const camZ = spherical.radius * sinPhi * Math.cos(spherical.theta);

  // forward = normalize(-camPos)
  const fLen = Math.hypot(camX, camY, camZ) || 1;
  const fx = -camX / fLen;
  const fy = -camY / fLen;
  const fz = -camZ / fLen;

  // right = normalize(cross(forward, worldUp(0,1,0))) = normalize(-fz, 0, fx)
  const rLen = Math.hypot(-fz, fx) || 1;
  const rx = -fz / rLen;
  const ry = 0;
  const rz = fx / rLen;

  // up = cross(right, forward)
  const ux = ry * fz - rz * fy;
  const uy = rz * fx - rx * fz;
  const uz = rx * fy - ry * fx;

  return { camX, camY, camZ, fx, fy, fz, rx, ry, rz, ux, uy, uz };
}

function projectPoint3D(px, py, pz, cam) {
  const dx = px - cam.camX;
  const dy = py - cam.camY;
  const dz = pz - cam.camZ;

  const vx = dx * cam.rx + dy * cam.ry + dz * cam.rz;
  const vy = dx * cam.ux + dy * cam.uy + dz * cam.uz;
  const vz = Math.max(10, dx * cam.fx + dy * cam.fy + dz * cam.fz);

  const sx = GRAPH_WIDTH / 2 + (vx / vz) * CAMERA_FOCAL;
  const sy = GRAPH_HEIGHT / 2 - (vy / vz) * CAMERA_FOCAL;
  const depthScale = DEFAULT_SPHERICAL.radius / vz;

  return {
    sx: Number(sx.toFixed(1)),
    sy: Number(sy.toFixed(1)),
    vz,
    depthScale
  };
}

const svgUid = `psg-${++svgInstanceCounter}`;

const limitOptions = [5, 10, 20, 50];
const currentLimit = ref(clampLimit(props.limit));
const status = ref('idle'); // 'idle' | 'loading' | 'loaded' | 'error'
const graphData = ref({ nodes: [], edges: [], center_keywords: null });
const errorState = ref(null);
const activeNeighborId = ref(null);
const labelMode = ref('hover'); // 'hover' | 'all'
const stageRef = ref(null);
const isDragging = ref(false);

// Live 3D spherical orbit camera & animation clock state
const renderClock = ref(0);
const spherical = ref({ ...DEFAULT_SPHERICAL });
const desiredSpherical = { ...DEFAULT_SPHERICAL };

let dragMoved = 0;
let lastPointerX = 0;
let lastPointerY = 0;
let rafId = null;
let lastFrameTs = 0;
let prefersReducedMotion = false;

function setActiveNeighbor(paperId) {
  activeNeighborId.value = paperId;
}

function clearActiveNeighbor(paperId) {
  if (activeNeighborId.value === paperId) {
    activeNeighborId.value = null;
  }
}

function toggleLabelMode() {
  labelMode.value = labelMode.value === 'hover' ? 'all' : 'hover';
}

function resetCameraView() {
  desiredSpherical.theta = DEFAULT_SPHERICAL.theta;
  desiredSpherical.phi = DEFAULT_SPHERICAL.phi;
  desiredSpherical.radius = DEFAULT_SPHERICAL.radius;
  if (prefersReducedMotion) {
    spherical.value = { ...DEFAULT_SPHERICAL };
  }
}

function handleStagePointerDown(e) {
  if (e.button !== 0) return;
  isDragging.value = true;
  dragMoved = 0;
  lastPointerX = e.clientX;
  lastPointerY = e.clientY;
}

function handleNodePointerDown() {
  dragMoved = 0;
}

function handleWindowPointerMove(e) {
  if (!isDragging.value) return;
  const dx = e.clientX - lastPointerX;
  const dy = e.clientY - lastPointerY;
  dragMoved += Math.hypot(dx, dy);
  lastPointerX = e.clientX;
  lastPointerY = e.clientY;

  desiredSpherical.theta -= dx * 0.006;
  desiredSpherical.phi = Math.max(0.24, Math.min(Math.PI - 0.24, desiredSpherical.phi - dy * 0.006));
  if (prefersReducedMotion) {
    spherical.value = { ...desiredSpherical };
  }
}

function handleWindowPointerUp() {
  isDragging.value = false;
}

function handleStageWheel(e) {
  const zoomFactor = 1 + Math.sign(e.deltaY) * 0.1;
  desiredSpherical.radius = Math.max(26, Math.min(110, desiredSpherical.radius * zoomFactor));
  if (prefersReducedMotion) {
    spherical.value = { ...desiredSpherical };
  }
}

function handleNodeActivate(node) {
  if (dragMoved >= 6) return;
  selectPaper(node);
}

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

const hasActiveNeighbor = computed(() => activeNeighborId.value !== null);

const baseStarModel = computed(() => {
  const rows = neighborRows.value;
  const count = rows.length;
  const weights = rows.map((r) => Math.max(0, Number(r.edge?.weight) || 0));
  const minWeight = weights.length > 0 ? Math.min(...weights) : 0;
  const maxWeight = weights.length > 0 ? Math.max(...weights) : 0;

  const neighbors = rows.map((row, idx) => {
    const rawWeight = Math.max(0, Number(row.edge?.weight) || 0);
    const normWeight = normalizeWeightValue(rawWeight, minWeight, maxWeight);
    const color = getWeightColor(normWeight);
    const basePos = computeStarPosition3D(idx, count, normWeight);

    return {
      ...row,
      normWeight,
      color,
      basePos,
      baseGlowRadius: 17.5 + normWeight * 12.5,
      phase: idx * 0.77 + ((idx * 1.618) % 2.0),
      pulseOffset: (idx * 0.37) % 1,
      pulseSpeed: 0.14 + normWeight * 0.34
    };
  });

  return {
    neighbors,
    minWeight,
    maxWeight
  };
});

const projectedScene = computed(() => {
  const elapsed = renderClock.value;
  const cam = buildCameraBasis(spherical.value);
  const focusId = activeNeighborId.value;
  const hasFocus = focusId !== null;
  const driftAmp = 0.42;

  // Project unique white center root at (0, 0, 0)
  const centerProj = projectPoint3D(0, 0, 0, cam);
  const centerPulse = 1 + Math.sin(elapsed * 2.1) * 0.05;
  const centerMult = (hasFocus ? 1.08 : 1.0) * centerPulse;
  const center = {
    sx: centerProj.sx,
    sy: centerProj.sy,
    pctX: Number(((centerProj.sx / GRAPH_WIDTH) * 100).toFixed(2)),
    pctY: Number(((centerProj.sy / GRAPH_HEIGHT) * 100).toFixed(2)),
    outerRadius: Number((36 * centerProj.depthScale * centerMult).toFixed(1)),
    coreRadius: Number((15.5 * centerProj.depthScale * centerMult).toFixed(1)),
    opacity: hasFocus ? 0.96 : 0.98
  };

  // Project each weighted neighbor star + edge + signal pulse (preserving neighborRows order)
  const neighbors = baseStarModel.value.neighbors.map((item) => {
    const px = item.basePos.x + Math.sin(elapsed * 0.52 + item.phase) * driftAmp;
    const py = item.basePos.y + Math.cos(elapsed * 0.44 + item.phase * 1.3) * driftAmp * 0.8;
    const pz = item.basePos.z + Math.sin(elapsed * 0.38 + item.phase * 0.7) * driftAmp * 0.6;
    const proj = projectPoint3D(px, py, pz, cam);

    const isFocused = focusId === item.node.paper_id;
    const breath = 1 + Math.sin(elapsed * 2.1 + item.phase) * 0.05;

    let sizeMult = breath;
    let starOpacity = 0.96;
    if (hasFocus) {
      if (isFocused) {
        sizeMult *= 1.48;
        starOpacity = 1.0;
      } else {
        sizeMult *= 0.72;
        starOpacity = 0.25;
      }
    }

    // Subtle atmospheric fog softening for deeper Z stars
    const depthFade = Math.max(0.62, Math.min(1.08, proj.depthScale));
    const glowRadius = Number(
      Math.max(9, item.baseGlowRadius * proj.depthScale * sizeMult).toFixed(1)
    );

    // Weighted radial edge brightness (exact nexus_3d.html formula)
    let edgeBright = 0.42 + item.normWeight * 0.52;
    if (hasFocus) {
      edgeBright = isFocused ? 1.0 : 0.1;
    }
    const edgeStrokeWidth = Number(
      ((isFocused ? 1.9 : 1.15) + item.normWeight * (isFocused ? 1.1 : 0.75)).toFixed(2)
    );

    // Moving data pulse dot along edge
    const pulseT = (elapsed * item.pulseSpeed + item.pulseOffset) % 1;
    const pulseX = Number((center.sx + (proj.sx - center.sx) * pulseT).toFixed(1));
    const pulseY = Number((center.sy + (proj.sy - center.sy) * pulseT).toFixed(1));
    const pulseRadius = Number(((isFocused ? 6.5 : 4.8) * proj.depthScale).toFixed(1));
    const pulseOpacity = hasFocus ? (isFocused ? 0.98 : 0.1) : 0.9;

    const midX = Number(((center.sx + proj.sx) / 2).toFixed(1));
    const midY = Number(((center.sy + proj.sy) / 2).toFixed(1));

    return {
      ...item,
      sx: proj.sx,
      sy: proj.sy,
      pctX: Number(((proj.sx / GRAPH_WIDTH) * 100).toFixed(2)),
      pctY: Number(((proj.sy / GRAPH_HEIGHT) * 100).toFixed(2)),
      midX,
      midY,
      glowRadius,
      starOpacity: Number(Math.min(1, starOpacity * depthFade).toFixed(2)),
      edgeStrokeWidth,
      edgeOpacity: Number(edgeBright.toFixed(2)),
      pulseX,
      pulseY,
      pulseRadius,
      pulseOpacity
    };
  });

  // Gentle ambient bokeh float
  const bokeh = AMBIENT_BOKEH_SEEDS.map((dot) => ({
    x: dot.x,
    y: Number((dot.baseY + Math.sin(elapsed * dot.speed + dot.phase) * 5.5).toFixed(1)),
    r: dot.r,
    opacity: dot.opacity
  }));

  return { center, neighbors, bokeh };
});

const activeGraphItem = computed(() => {
  if (activeNeighborId.value == null) return null;
  return projectedScene.value.neighbors.find((item) => item.node.paper_id === activeNeighborId.value) || null;
});

const activeTooltipStyle = computed(() => {
  const item = activeGraphItem.value;
  if (!item) return {};
  const alignRight = item.pctX > 56;
  const alignTop = item.pctY > 60;

  return {
    left: alignRight ? 'auto' : `${Math.min(62, Math.max(4, item.pctX + 4))}%`,
    right: alignRight ? `${Math.min(62, Math.max(4, 100 - item.pctX + 4))}%` : 'auto',
    top: alignTop ? 'auto' : `${Math.min(64, Math.max(12, item.pctY + 4))}%`,
    bottom: alignTop ? `${Math.min(64, Math.max(8, 100 - item.pctY + 4))}%` : 'auto'
  };
});

function startAnimationLoop() {
  if (typeof window === 'undefined' || typeof window.requestAnimationFrame !== 'function') return;
  if (rafId !== null) return;

  lastFrameTs = 0;
  const tick = (ts) => {
    rafId = window.requestAnimationFrame(tick);
    if (!lastFrameTs) {
      lastFrameTs = ts;
      return;
    }
    const dt = Math.min((ts - lastFrameTs) / 1000, 0.05);
    lastFrameTs = ts;

    if (!isDragging.value) {
      // Slow gentle auto-rotation (slows further while inspecting a node for effortless clicking)
      const rotateSpeed = activeNeighborId.value !== null ? 0.015 : 0.065;
      desiredSpherical.theta += dt * rotateSpeed;
    }

    const curr = spherical.value;
    spherical.value = {
      theta: curr.theta + (desiredSpherical.theta - curr.theta) * 0.09,
      phi: curr.phi + (desiredSpherical.phi - curr.phi) * 0.09,
      radius: curr.radius + (desiredSpherical.radius - curr.radius) * 0.09
    };
    renderClock.value += dt;
  };

  rafId = window.requestAnimationFrame(tick);
}

function stopAnimationLoop() {
  if (rafId !== null && typeof window !== 'undefined' && typeof window.cancelAnimationFrame === 'function') {
    window.cancelAnimationFrame(rafId);
  }
  rafId = null;
}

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

onMounted(() => {
  if (typeof window !== 'undefined') {
    prefersReducedMotion =
      typeof window.matchMedia === 'function' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    window.addEventListener('pointermove', handleWindowPointerMove);
    window.addEventListener('pointerup', handleWindowPointerUp);
    if (!prefersReducedMotion) {
      startAnimationLoop();
    }
  }
});

onBeforeUnmount(() => {
  stopAnimationLoop();
  if (typeof window !== 'undefined') {
    window.removeEventListener('pointermove', handleWindowPointerMove);
    window.removeEventListener('pointerup', handleWindowPointerUp);
  }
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
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: var(--ps-radius-md);
  background: radial-gradient(circle at 50% 48%, #131822 0%, #070a0f 55%, #030407 100%);
  box-shadow: 0 12px 30px rgba(0, 0, 0, 0.42);
  overflow: hidden;
  color: #e5e7eb;
}

.ps-related__graph-stage {
  position: relative;
  overflow: hidden;
  cursor: grab;
  touch-action: none;
  user-select: none;
  -webkit-user-select: none;
}

.ps-related__graph-stage.is-dragging {
  cursor: grabbing;
}

.ps-nexus-mono {
  font-family: var(--ps-font-mono);
}

.ps-nexus-glass {
  background: rgba(8, 11, 16, 0.74);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  border: 1px solid rgba(255, 255, 255, 0.1);
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.55);
}

.ps-nexus-topbar {
  position: absolute;
  top: 10px;
  left: 10px;
  right: 10px;
  z-index: 6;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  pointer-events: none;
}

.ps-nexus-brand {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 5px 10px;
  border-radius: 8px;
  pointer-events: auto;
}

.ps-nexus-brand__dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #ffffff;
  box-shadow: 0 0 8px #ffffff;
  flex-shrink: 0;
}

.ps-nexus-brand__title {
  font-size: 11px;
  font-weight: 500;
  letter-spacing: 0.05em;
  color: #ffffff;
}

.ps-nexus-brand__stats {
  font-size: 10.5px;
  color: #9ca3af;
  border-left: 1px solid rgba(255, 255, 255, 0.15);
  padding-left: 8px;
}

.ps-nexus-controls {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  pointer-events: auto;
}

.ps-nexus-btn {
  background: rgba(14, 18, 25, 0.78);
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 7px;
  padding: 4px 9px;
  font-size: 11px;
  color: #d1d5db;
  cursor: pointer;
  transition: all 0.16s ease;
}

.ps-nexus-btn:hover {
  background: rgba(255, 255, 255, 0.1);
  border-color: rgba(255, 255, 255, 0.3);
  color: #ffffff;
}

.ps-nexus-btn.active {
  background: rgba(0, 229, 255, 0.14);
  border-color: rgba(0, 229, 255, 0.55);
  color: #8cf7ff;
}

.ps-related__svg {
  display: block;
  width: 100%;
  height: auto;
  user-select: none;
}

.ps-graph-additive {
  mix-blend-mode: screen;
}

.ps-graph-edge {
  cursor: pointer;
}

.ps-graph-edge__hit {
  stroke: transparent;
  stroke-width: 14;
}

.ps-graph-edge__line {
  stroke-linecap: round;
  transition: opacity 0.16s ease;
}

.ps-graph-edge__pulse-dot {
  pointer-events: none;
}

.ps-graph-edge__weight-wrap {
  opacity: 0;
  pointer-events: none;
  transition: opacity 0.16s ease;
}

.ps-graph-edge.is-active .ps-graph-edge__weight-wrap {
  opacity: 1;
}

.ps-graph-weight-bg {
  fill: rgba(6, 9, 14, 0.9);
  stroke: var(--node-color, #00e5ff);
  stroke-width: 1.25;
}

.ps-graph-weight-text {
  font-family: var(--ps-font-mono);
  font-size: 10px;
  font-weight: 700;
  fill: var(--node-color, #00e5ff);
}

.ps-graph-node--neighbor {
  cursor: pointer;
  outline: none;
}

.ps-graph-star-sprite {
  transition: opacity 0.16s ease;
}

.ps-graph-star-focus {
  fill: none;
  stroke-width: 1.3;
  stroke-dasharray: 3 3;
  opacity: 0;
  pointer-events: none;
}

.ps-graph-node--neighbor:focus-visible .ps-graph-star-focus {
  opacity: 0.92;
}

.ps-graph-star-hit {
  fill: transparent;
}

.ps-nexus-label-layer {
  position: absolute;
  inset: 0;
  pointer-events: none;
  overflow: hidden;
  z-index: 4;
}

.ps-nexus-label {
  position: absolute;
  transform: translate(-50%, -140%);
  padding: 2px 7px;
  border-radius: 3px;
  font-size: 11px;
  line-height: 1.3;
  white-space: nowrap;
  letter-spacing: 0.02em;
  background: rgba(6, 9, 14, 0.8);
  border: 1px solid rgba(255, 255, 255, 0.18);
  color: #f3f4f6;
  backdrop-filter: blur(4px);
  -webkit-backdrop-filter: blur(4px);
  transition: opacity 0.15s ease;
  pointer-events: none;
}

.ps-nexus-label.is-root {
  background: rgba(14, 18, 26, 0.92);
  border-color: rgba(255, 255, 255, 0.72);
  color: #ffffff;
  font-weight: 600;
  text-shadow: 0 0 10px rgba(255, 255, 255, 0.55);
  z-index: 6;
}

.ps-nexus-label.selected {
  background: rgba(10, 16, 24, 0.95);
  border-color: rgba(255, 255, 255, 0.8);
  font-weight: 500;
  z-index: 10;
}

.ps-graph-tooltip {
  position: absolute;
  z-index: 8;
  pointer-events: none;
  max-width: min(240px, 62%);
  padding: 8px 11px;
  border-radius: 7px;
  color: #f3f4f6;
}

.ps-graph-tooltip__head {
  display: flex;
  align-items: center;
  gap: 7px;
}

.ps-graph-tooltip__dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  flex-shrink: 0;
}

.ps-graph-tooltip__title {
  font-size: 12px;
  font-weight: 500;
  line-height: 1.35;
  color: #ffffff;
  overflow: hidden;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}

.ps-graph-tooltip__meta {
  margin-top: 4px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px;
  font-size: 11px;
  color: #d1d5db;
}

.ps-graph-tooltip__sep {
  color: rgba(255, 255, 255, 0.28);
}

.ps-graph-tooltip__kws {
  margin-top: 6px;
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.ps-graph-tooltip__kw {
  padding: 1px 6px;
  border-radius: 3px;
  background: rgba(255, 255, 255, 0.06);
  border: 1px solid rgba(255, 255, 255, 0.12);
  font-size: 10.5px;
  color: #d1d5db;
  line-height: 1.4;
}

.ps-graph-tooltip__kw--more {
  color: #9ca3af;
}

.ps-related__hover-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 10px;
  padding: 9px 12px;
  border-top: 1px solid rgba(255, 255, 255, 0.1);
  background: rgba(8, 11, 16, 0.86);
  font-size: 11.5px;
  color: #9ca3af;
  min-height: 40px;
}

.ps-hover-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}

.ps-hover-title {
  color: #ffffff;
  font-weight: 500;
}

.ps-hover-weight {
  display: inline-flex;
  align-items: center;
  padding: 1px 7px;
  border-radius: 4px;
  border: 1px solid transparent;
  font-size: 11px;
  font-weight: 500;
}

.ps-related__hover-kw {
  color: #d1d5db;
}

.ps-graph-legend {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.ps-graph-legend__root {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: #ffffff;
  font-size: 11px;
}

.ps-graph-legend__root-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #ffffff;
  box-shadow: 0 0 8px #ffffff;
}

.ps-graph-legend__divider {
  width: 1px;
  height: 12px;
  background: rgba(255, 255, 255, 0.15);
}

.ps-graph-legend__spectrum {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.ps-graph-legend__label {
  color: #9ca3af;
  font-size: 11px;
}

.ps-graph-legend__bound {
  font-size: 10px;
}

.ps-graph-legend__bound--low {
  color: #60a5fa;
}

.ps-graph-legend__bound--high {
  color: #ff4d6d;
}

.ps-graph-legend__bar {
  width: 96px;
  height: 7px;
  border-radius: 999px;
  background: linear-gradient(90deg, #3b82f6 0%, #00e5ff 28%, #10b981 52%, #f59e0b 76%, #ff1744 100%);
  box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.45);
}

.ps-graph-legend__hint {
  font-size: 10.5px;
  color: #9ca3af;
  margin-left: auto;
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
