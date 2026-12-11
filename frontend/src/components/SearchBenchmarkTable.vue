<template>
  <section class="ps-scope ps-card ps-benchmark" aria-label="万条检索性能对比实验">
    <header class="ps-benchmark__header">
      <div>
        <h2 class="ps-benchmark__title">顺序扫描 vs 倒排索引 性能对比实验</h2>
        <p class="ps-benchmark__subtitle">
          模拟实验使用独立的万条数据集，运行相同精确查询与筛选，逐条校验完整命中编号集合。
        </p>
      </div>

      <button
        type="button"
        class="ps-btn ps-btn--primary"
        :disabled="running"
        data-test="benchmark-run-btn"
        @click="handleRun"
      >
        {{ running ? '实验运行中...' : report ? '重新运行实验' : '运行万条性能对比' }}
      </button>
    </header>
    <details class="ps-benchmark__method">
      <summary>实验范围与算法</summary>
      <p>顺序扫描逐篇检查已分词文献。倒排索引用词项映射到按文献编号排序的单链表，精确多词检索合并求交，再应用筛选。普通检索用字段加权 TF-IDF 排序，推荐页用 TF-IDF 余弦相似度。</p>
      <p>实验先预热，再交替测量两种方法。每次用纳秒时钟计时，表格展示各查询的中位数。实际节省的查询时间见本次结果。</p>
    </details>

    <div
      v-if="errorState"
      class="ps-alert ps-alert--danger"
      role="alert"
      data-test="benchmark-error"
    >
      <div>
        <strong>性能实验执行失败</strong>
        <p class="ps-benchmark__error-msg">{{ errorState.message }}</p>
      </div>

      <button
        type="button"
        class="ps-btn ps-btn--sm"
        :disabled="running"
        data-test="benchmark-retry"
        @click="handleRun"
      >
        重试
      </button>
    </div>

    <div v-if="running && !report" class="ps-benchmark__state" data-test="benchmark-running">
      正在生成万条独立样本并测量顺序扫描与倒排索引耗时，请勿重复提交...
    </div>

    <div v-else-if="!report" class="ps-benchmark__state" data-test="benchmark-idle">
      点击右上角“运行万条性能对比”按钮，调用 <code>POST /api/v1/benchmarks/search</code> 查看实测耗时与加速比。
    </div>

    <div v-else class="ps-benchmark__body" :class="{ 'is-updating': running }" data-test="benchmark-result">
      <!-- Metrics shown OUTSIDE the table per design.md -->
      <div class="ps-benchmark__summary" data-test="benchmark-summary">
        <div class="ps-metric-card">
          <span class="ps-metric-card__label">实验文献规模</span>
          <strong class="ps-metric-card__value ps-tabular" data-test="benchmark-doc-count">
            {{ formatInt(report.document_count) }} 条
          </strong>
        </div>

        <div class="ps-metric-card">
          <span class="ps-metric-card__label">倒排索引构建耗时</span>
          <strong class="ps-metric-card__value ps-tabular" data-test="benchmark-build-ms">
            {{ formatMs(report.index_build_ms) }} ms
          </strong>
        </div>

        <div class="ps-metric-card">
          <span class="ps-metric-card__label">完整编号集合一致性</span>
          <strong class="ps-metric-card__value" data-test="benchmark-consistency-summary">
            <span
              class="ps-badge"
              :class="allConsistent ? 'ps-badge--success' : 'ps-badge--danger'"
            >
              {{ consistencySummaryText }}
            </span>
          </strong>
        </div>
      </div>

      <p v-if="report.repetitions" class="ps-benchmark__footnote">每种方法、每条查询测量 {{ report.repetitions }} 次。</p>
      <div v-if="items.length" class="benchmark-charts">
        <ResearchChart :option="timingChart" :height="268" label="顺序扫描与倒排检索的中位耗时" />
        <ResearchChart :option="speedChart" :height="268" label="逐条查询加速比" />
      </div>
      <div class="ps-benchmark__table-wrap">
        <table class="ps-benchmark__table" data-test="benchmark-table">
          <thead>
            <tr>
              <th scope="col">查询条件</th>
              <th scope="col" class="is-num">命中数</th>
              <th scope="col">集合一致性</th>
              <th scope="col" class="is-num">顺序扫描耗时 (ms)</th>
              <th scope="col" class="is-num">倒排检索耗时 (ms)</th>
              <th scope="col" class="is-num">加速比</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(row, idx) in items" :key="`${row.query}-${idx}`" data-test="benchmark-row">
              <td class="ps-benchmark__query">{{ row.query }}</td>
              <td class="is-num ps-tabular">{{ formatInt(row.matches) }}</td>
              <td>
                <span
                  class="ps-badge"
                  :class="row.same_ids ? 'ps-badge--success' : 'ps-badge--danger'"
                  data-test="benchmark-same-ids"
                >
                  {{ row.same_ids ? '一致' : '不一致' }}
                </span>
              </td>
              <td class="is-num ps-tabular">{{ formatMs(row.scan_ms) }}</td>
              <td class="is-num ps-tabular">{{ formatMs(row.index_ms) }}</td>
              <td class="is-num ps-tabular" data-test="benchmark-speedup">
                <template v-if="row.speedup !== null && row.speedup !== undefined">
                  <strong>{{ formatSpeedup(row.speedup) }}</strong>
                </template>
                <template v-else>
                  <span class="ps-benchmark__null-speedup">
                    —
                    <small>({{ nullSpeedupReason(row) }})</small>
                  </span>
                </template>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <p class="ps-benchmark__footnote">
        说明：两种检索共享同一批已分词文献与筛选定义，计时终点统一为“得到完整命中编号集合”；网络、排序、定位和导出不计入查询耗时，倒排索引构建耗时已单列于表外。
      </p>
    </div>
  </section>
</template>

<script setup>
import { computed, defineAsyncComponent, onBeforeUnmount, ref } from 'vue';
import '../styles/search-tokens.css';
import { isAbortError } from '../api/client.js';
import { runSearchBenchmark } from '../api/benchmarks.js';

const ResearchChart = defineAsyncComponent(() => import('./ResearchChart.vue'));

const props = defineProps({
  /** Injectable API runner; defaults to real POST /api/v1/benchmarks/search */
  runBenchmarkApi: {
    type: Function,
    default: runSearchBenchmark
  }
});

const emit = defineEmits(['completed', 'error']);

const running = ref(false);
const report = ref(null);
const errorState = ref(null);

let activeController = null;

const CHART_COLORS = {
  scan: '#64748B',
  index: '#0F766E',
  speedup: '#4F46E5'
};

function createYAxis(name) {
  return {
    type: 'value',
    name,
    nameLocation: 'end',
    nameGap: 18,
    nameTextStyle: {
      color: '#475569',
      fontSize: 12,
      fontWeight: 500,
      align: 'left',
      padding: [0, 0, 0, -6]
    },
    axisLine: { show: false },
    axisTick: { show: false },
    axisLabel: { color: '#475569', fontSize: 12 },
    splitLine: { lineStyle: { color: '#E2E8F0', type: 'dashed' } }
  };
}

const items = computed(() => (Array.isArray(report.value?.items) ? report.value.items : []));
const axes = computed(() => ({
  tooltip: {
    trigger: 'axis',
    axisPointer: {
      type: 'shadow',
      shadowStyle: { color: 'rgba(148, 163, 184, 0.12)' }
    },
    backgroundColor: '#FFFFFF',
    borderColor: '#E2E8F0',
    borderWidth: 1,
    textStyle: { color: '#0F172A', fontSize: 12 }
  },
  grid: { left: 14, right: 14, top: 56, bottom: 14, containLabel: true },
  legend: {
    top: 6,
    right: 8,
    itemWidth: 12,
    itemHeight: 8,
    itemGap: 14,
    icon: 'roundRect',
    inactiveColor: '#CBD5E1',
    textStyle: { color: '#334155', fontSize: 12 }
  },
  xAxis: {
    type: 'category',
    data: items.value.map((_, i) => `查询 ${i + 1}`),
    axisLine: { lineStyle: { color: '#CBD5E1' } },
    axisTick: { show: false },
    axisLabel: { color: '#334155', fontSize: 12, margin: 12 }
  }
}));
const timingChart = computed(() => ({
  ...axes.value,
  color: [CHART_COLORS.scan, CHART_COLORS.index],
  yAxis: createYAxis('毫秒'),
  series: [
    {
      type: 'bar',
      name: '顺序扫描',
      color: CHART_COLORS.scan,
      itemStyle: { color: CHART_COLORS.scan, borderRadius: [4, 4, 0, 0] },
      barMaxWidth: 30,
      barGap: '20%',
      data: items.value.map((row) => row.scan_ms)
    },
    {
      type: 'bar',
      name: '倒排检索',
      color: CHART_COLORS.index,
      itemStyle: { color: CHART_COLORS.index, borderRadius: [4, 4, 0, 0] },
      barMaxWidth: 30,
      barGap: '20%',
      data: items.value.map((row) => row.index_ms)
    }
  ]
}));
const speedChart = computed(() => ({
  ...axes.value,
  color: [CHART_COLORS.speedup],
  yAxis: createYAxis('倍数'),
  series: [
    {
      type: 'bar',
      name: '加速比',
      color: CHART_COLORS.speedup,
      itemStyle: { color: CHART_COLORS.speedup, borderRadius: [4, 4, 0, 0] },
      barMaxWidth: 36,
      data: items.value.map((row) => row.speedup)
    }
  ]
}));

const allConsistent = computed(
  () => items.value.length > 0 && items.value.every((row) => row.same_ids === true)
);

const consistencySummaryText = computed(() => {
  const total = items.value.length;
  if (total === 0) return '无查询项';
  const okCount = items.value.filter((row) => row.same_ids === true).length;
  return okCount === total ? `全部一致 (${okCount}/${total})` : `存在差异 (${okCount}/${total})`;
});

function formatInt(value) {
  const num = Number(value);
  return Number.isFinite(num) ? num.toLocaleString('en-US') : '—';
}

function formatMs(value) {
  const num = Number(value);
  if (!Number.isFinite(num)) return '—';
  return String(Number(num.toFixed(num >= 1 ? 3 : 6)));
}

function formatSpeedup(value) {
  const num = Number(value);
  if (!Number.isFinite(num)) return '—';
  return `${num.toFixed(2)}x`;
}

function nullSpeedupReason(row) {
  if (!row.same_ids) return '集合不一致';
  if (Number(row.index_ms) === 0) return '索引耗时为 0';
  return '不可计算';
}

async function handleRun() {
  if (running.value) {
    return;
  }

  running.value = true;
  errorState.value = null;
  activeController = typeof AbortController !== 'undefined' ? new AbortController() : null;

  try {
    const data = await props.runBenchmarkApi({ signal: activeController?.signal });
    report.value = data;
    emit('completed', data);
  } catch (err) {
    if (isAbortError(err)) {
      return;
    }
    const normalized = {
      status: err?.status ?? 0,
      code: err?.code ?? 'unknown_error',
      message: err?.message ?? '性能对比实验运行失败，请稍后重试'
    };
    errorState.value = normalized;
    emit('error', normalized);
  } finally {
    running.value = false;
    activeController = null;
  }
}

onBeforeUnmount(() => {
  if (activeController) {
    activeController.abort();
  }
});

defineExpose({ handleRun });
</script>

<style scoped>
.ps-benchmark {
  padding: 18px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-width: 0;
  max-width: 100%;
}

.ps-benchmark__header {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.ps-benchmark__title {
  margin: 0;
  font-size: 17px;
  font-weight: 700;
}

.ps-benchmark__subtitle {
  margin: 4px 0 0;
  font-size: 13px;
  color: var(--ps-text-secondary);
}
.ps-benchmark__method { color: var(--ps-text-secondary); font-size: 14px; }
.ps-benchmark__method summary { cursor: pointer; }
.benchmark-charts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; min-width: 0; }

.ps-benchmark__error-msg {
  margin: 4px 0 0;
}

.ps-benchmark__state {
  padding: 28px 16px;
  text-align: center;
  font-size: 14px;
  color: var(--ps-text-secondary);
  background: var(--ps-surface-subtle);
  border-radius: var(--ps-radius-sm);
}

.ps-benchmark__body {
  display: flex;
  flex-direction: column;
  gap: 14px;
  min-width: 0;
}

.ps-benchmark__body.is-updating {
  opacity: 0.65;
}

.ps-benchmark__summary {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}

.ps-metric-card {
  padding: 12px 14px;
  border-radius: var(--ps-radius-sm);
  border: 1px solid var(--ps-border);
  background: var(--ps-surface-subtle);
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.ps-metric-card__label {
  font-size: 12px;
  color: var(--ps-text-secondary);
}

.ps-metric-card__value {
  font-size: 18px;
  color: var(--ps-text);
}

.ps-benchmark__table-wrap {
  overflow-x: auto;
  border: 1px solid var(--ps-border);
  border-radius: var(--ps-radius-sm);
}

.ps-benchmark__table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}

.ps-benchmark__table th,
.ps-benchmark__table td {
  padding: 10px 12px;
  text-align: left;
  border-bottom: 1px solid var(--ps-border);
}

.ps-benchmark__table thead th {
  background: var(--ps-surface-subtle);
  font-weight: 600;
  color: var(--ps-text-secondary);
  white-space: nowrap;
}

.ps-benchmark__table tbody tr:last-child td {
  border-bottom: none;
}

.ps-benchmark__table .is-num {
  text-align: right;
  white-space: nowrap;
}

.ps-benchmark__query {
  font-weight: 500;
  color: var(--ps-text);
}

.ps-benchmark__null-speedup {
  color: var(--ps-text-muted);
}

.ps-benchmark__null-speedup small {
  margin-left: 4px;
  font-size: 11px;
}

.ps-benchmark__footnote {
  margin: 0;
  font-size: 12px;
  color: var(--ps-text-muted);
}

@media (max-width: 820px) {
  .benchmark-charts { grid-template-columns: 1fr; }
}

@media (max-width: 720px) {
  .ps-benchmark__summary {
    grid-template-columns: 1fr;
  }
}
</style>
