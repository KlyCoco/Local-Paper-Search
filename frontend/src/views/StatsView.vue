<template>
  <div class="library-page stats-page">
    <header class="stats-head">
      <div class="stats-head__intro">
        <h1>统计分析</h1>
        <p>基于本地文献库的真实馆藏数据 · 点击图表与排行条目可下钻查看文献</p>
      </div>
      <div class="stats-head__actions">
        <div class="stats-mode" role="group" aria-label="分析模式">
          <button type="button" class="stats-mode__item is-active" aria-pressed="true">
            <svg viewBox="0 0 24 24" width="13" height="13" aria-hidden="true" fill="none"
              stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
              <rect x="3" y="3" width="7" height="7" rx="1.5" />
              <rect x="14" y="3" width="7" height="7" rx="1.5" />
              <rect x="3" y="14" width="7" height="7" rx="1.5" />
              <rect x="14" y="14" width="7" height="7" rx="1.5" />
            </svg>
            标准分析
          </button>
          <RouterLink :to="{ name: 'universe' }" class="stats-mode__item"
            title="切换到三维文献知识宇宙">
            <svg viewBox="0 0 24 24" width="13" height="13" aria-hidden="true" fill="none"
              stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
              <circle cx="12" cy="12" r="3" />
              <ellipse cx="12" cy="12" rx="9" ry="4.5" transform="rotate(-28 12 12)" />
            </svg>
            知识宇宙
          </RouterLink>
        </div>
        <button class="ps-btn ps-btn--primary stats-export" type="button" :disabled="exporting"
          aria-label="下载统计 CSV" @click="exportStats">
          <svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true" fill="none"
            stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
            <path d="M12 3v12m0 0 4-4m-4 4-4-4M5 19h14" />
          </svg>
          {{ exporting ? '正在导出…' : '导出 CSV' }}
        </button>
      </div>
    </header>

    <p v-if="downloadError" class="ps-alert ps-alert--danger" role="alert">{{ downloadError }}</p>

    <div v-if="loading" class="stats-loading" role="status">
      <span class="stats-spinner" aria-hidden="true"></span>
      正在读取统计数据…
    </div>
    <div v-else-if="error" class="ps-alert ps-alert--danger" role="alert">
      <span>{{ error }}</span>
      <button class="ps-btn" @click="reload++">重试</button>
    </div>

    <template v-else>
      <section class="stats-overview" aria-label="馆藏统计概览">
        <div v-for="item in overview" :key="item.label" class="stats-kpi">
          <span class="stats-kpi__icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor"
              stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
              <path :d="item.icon" />
            </svg>
          </span>
          <div class="stats-kpi__body">
            <span class="stats-kpi__label">{{ item.label }}</span>
            <strong class="stats-kpi__value ps-tabular">{{ item.value }}<small v-if="item.unit">{{ item.unit }}</small></strong>
            <span class="stats-kpi__hint">{{ item.hint }}</span>
          </div>
        </div>
      </section>

      <CollectionInsights :stats="stats" />

      <div class="stats-grid stats-grid--middle">
        <section class="stats-card stats-card--cloud">
          <header class="stats-card__head">
            <div>
              <h2>研究热点词云</h2>
              <p>字号越大出现频次越高 · 点击关键词查看文献</p>
            </div>
            <span class="stats-chip">{{ cloudCountLabel }}</span>
          </header>
          <KeywordCloud :keywords="cloudKeywords" @select="openDrilldown('keyword', $event.keyword)"
            @layout="onCloudLayout" />
        </section>

        <section class="stats-card stats-card--trend">
          <header class="stats-card__head">
            <div>
              <h2>年度趋势</h2>
              <p>按发表年份统计的有效文献数量</p>
            </div>
            <span class="stats-chip">{{ stats.yearly.length }} 个年份</span>
          </header>
          <ResearchChart v-if="stats.yearly.length" :option="yearlyOption(stats.yearly)" label="年度文献趋势"
            :height="288" :palette="STATS_COLORS" @select="onYearClick" />
          <p v-else class="stats-empty">暂无年份数据</p>
        </section>

        <section class="stats-card stats-card--types">
          <header class="stats-card__head">
            <div>
              <h2>文件类型构成</h2>
              <p>按文件扩展名统计馆藏占比</p>
            </div>
          </header>
          <div v-if="stats.file_types.length" class="stats-donut">
            <ResearchChart :option="fileTypeOption(stats.file_types)" label="文件类型构成" :height="180"
              :palette="STATS_COLORS" @select="openDrilldown('file_type', $event.name)" />
            <div class="stats-donut__center" aria-hidden="true">
              <strong class="ps-tabular">{{ totalFiles }}</strong>
              <span>文件总数</span>
            </div>
          </div>
          <ul v-if="stats.file_types.length" class="stats-legend">
            <li v-for="(row, index) in stats.file_types" :key="row.type">
              <button type="button" :title="`查看 ${row.type} 文件的相关文献`"
                @click="openDrilldown('file_type', row.type)">
                <span class="stats-legend__dot" :style="{ background: STATS_COLORS[index % STATS_COLORS.length] }"></span>
                <span class="stats-legend__name">{{ row.type }}</span>
                <span class="stats-legend__count ps-tabular">{{ row.count }}</span>
              </button>
            </li>
          </ul>
          <p v-else class="stats-empty">暂无文件类型数据</p>
        </section>
      </div>

      <div class="stats-grid stats-grid--bottom">
        <section class="stats-card">
          <header class="stats-card__head">
            <div>
              <h2>作者发文排行</h2>
              <p>共 {{ stats.authors.length }} 位作者 · 点击查看相关文献</p>
            </div>
          </header>
          <ol v-if="stats.authors.length" class="rank-list" aria-label="作者发文排行">
            <li v-for="(row, index) in stats.authors" :key="row.author">
              <button class="rank-row" type="button" :title="`查看 ${row.author} 的相关文献`"
                @click="openDrilldown('author', row.author)">
                <span class="rank-row__index" :class="{ 'is-top': index < 3 }">{{ index + 1 }}</span>
                <span class="rank-row__body">
                  <span class="rank-row__name">{{ row.author }}</span>
                  <span class="rank-row__track" aria-hidden="true">
                    <span class="rank-row__fill"
                      :style="{ width: barWidth(row.count, maxAuthor), background: index < 3 ? '#4f46e5' : '#a5b4fc' }"></span>
                  </span>
                </span>
                <span class="rank-row__count ps-tabular">{{ row.count }}</span>
              </button>
            </li>
          </ol>
          <p v-else class="stats-empty">暂无作者数据</p>
        </section>

        <section class="stats-card">
          <header class="stats-card__head">
            <div>
              <h2>关键词频次排行</h2>
              <p>共 {{ stats.hot_keywords.length }} 个关键词 · 点击查看相关文献</p>
            </div>
          </header>
          <ol v-if="stats.hot_keywords.length" class="rank-list" aria-label="关键词频次排行">
            <li v-for="(row, index) in stats.hot_keywords" :key="row.keyword">
              <button class="rank-row" type="button" :title="`查看 ${row.keyword} 的相关文献`"
                @click="openDrilldown('keyword', row.keyword)">
                <span class="rank-row__index" :class="{ 'is-top': index < 3 }">{{ index + 1 }}</span>
                <span class="rank-row__body">
                  <span class="rank-row__name">{{ row.keyword }}</span>
                  <span class="rank-row__track" aria-hidden="true">
                    <span class="rank-row__fill"
                      :style="{ width: barWidth(row.count, maxKeyword), background: index < 3 ? '#4f46e5' : '#a5b4fc' }"></span>
                  </span>
                </span>
                <span class="rank-row__count ps-tabular">{{ row.count }}</span>
              </button>
            </li>
          </ol>
          <p v-else class="stats-empty">暂无关键词数据</p>
        </section>

        <section class="stats-card stats-card--network">
          <header class="stats-card__head">
            <div>
              <h2>关键词共现网络</h2>
              <p>节点大小表示关键词覆盖文献数。点击节点高亮关联，点击连线查看共同文献。</p>
            </div>
            <span class="stats-chip">{{ stats.keyword_network?.nodes?.length ?? 0 }} 个节点</span>
          </header>
          <KeywordNetwork :nodes="stats.keyword_network?.nodes ?? []" :links="stats.keyword_network?.links ?? []"
            @select="openDrilldown('keyword', $event)" @select-link="openLink" />
        </section>
      </div>
    </template>

    <details class="ps-card library-panel">
      <summary>检索性能分析</summary>
      <p class="library-muted">实验使用独立的万条模拟检索数据集。两种方法在同一组查询和筛选条件下运行，比较结果一致性、查询耗时和加速比，并单列索引构建耗时。</p>
      <SearchBenchmarkTable />
    </details>

    <Transition name="stats-toast">
      <p v-if="notice" class="stats-toast" role="status">{{ notice }}</p>
    </Transition>

    <StatsDrilldown v-if="selection" :key="JSON.stringify(selection)"
      :selection="selection" @close="selection = null" />
  </div>
</template>

<script setup>
import { computed, defineAsyncComponent, onBeforeUnmount, ref, watch } from 'vue';
import KeywordCloud from '../components/KeywordCloud.vue';
import CollectionInsights from '../components/CollectionInsights.vue';
import SearchBenchmarkTable from '../components/SearchBenchmarkTable.vue';
import StatsDrilldown from '../components/StatsDrilldown.vue';
import { downloadStats, getStats } from '../api/library.js';

const ResearchChart = defineAsyncComponent(() => import('../components/ResearchChart.vue'));
const KeywordNetwork = defineAsyncComponent(() => import('../components/KeywordNetwork.vue'));

const STATS_COLORS = ['#4f46e5', '#6366f1', '#818cf8', '#0ea5e9', '#14b8a6', '#f59e0b', '#f472b6', '#94a3b8'];
const TOOLTIP_STYLE = { backgroundColor: '#1f2937', borderWidth: 0, padding: [8, 10],
  textStyle: { color: '#f8fafc', fontSize: 12 } };
const ICONS = {
  book: 'M4 19.5V5a2 2 0 0 1 2-2h13v18H6.5A2.5 2.5 0 0 1 4 19.5zM19 17H6.5a2.5 2.5 0 0 0 0 5H19',
  tag: 'M20.59 13.41 13.42 20.58a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82zM7 7h.01',
  users: 'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75',
  calendar: 'M8 2v4M16 2v4M3 10h18M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z'
};

const stats = ref({
  total: 0, file_types: [], hot_keywords: [], authors: [], yearly: [],
  keyword_network: { nodes: [], links: [] }
});
const loading = ref(false);
const error = ref('');
const reload = ref(0);
const exporting = ref(false);
const downloadError = ref('');
const selection = ref(null);
const notice = ref('');
const cloudPlaced = ref(null);
let noticeTimer;
const filterLabels = { keyword: '关键词', author: '作者', year: '年份', file_type: '文件类型' };

const totalFiles = computed(() => stats.value.file_types.reduce((sum, row) => sum + row.count, 0));
const maxAuthor = computed(() => Math.max(1, ...stats.value.authors.map((row) => row.count)));
const cloudKeywords = computed(() => stats.value.hot_keywords.map(row => ({
  ...row, sources: stats.value.keyword_sources?.[row.keyword],
})));
const cloudCountLabel = computed(() => {
  const total = stats.value.hot_keywords.length;
  if (cloudPlaced.value !== null && cloudPlaced.value > 0 && cloudPlaced.value < total) {
    return `已展示 ${cloudPlaced.value} / ${total} 个关键词`;
  }
  return `${total} 个关键词`;
});
const maxKeyword = computed(() => Math.max(1, ...stats.value.hot_keywords.map((row) => row.count)));
const yearSpan = computed(() => {
  const years = stats.value.yearly.map((row) => Number(row.year)).filter(Number.isFinite);
  if (!years.length) return { value: '—', unit: '', hint: '暂无年份数据' };
  const first = Math.min(...years);
  const last = Math.max(...years);
  return { value: last - first + 1, unit: '年', hint: first === last ? `${first} 年` : `${first} – ${last}` };
});
const overview = computed(() => [
  { icon: ICONS.book, label: '馆藏文献', value: stats.value.total ?? 0, unit: '篇', hint: '当前有效文献' },
  { icon: ICONS.tag, label: '研究关键词', value: stats.value.hot_keywords.length, unit: '个', hint: '去重后关键词' },
  { icon: ICONS.users, label: '关联作者', value: stats.value.authors.length, unit: '位', hint: '文献署名作者' },
  { icon: ICONS.calendar, label: '年份跨度', value: yearSpan.value.value, unit: yearSpan.value.unit, hint: yearSpan.value.hint }
]);

function onCloudLayout({ placedCount }) {
  cloudPlaced.value = placedCount;
}

function openDrilldown(field, value) {
  if (value === null || value === undefined || value === '') return;
  selection.value = { field, value, label: filterLabels[field] };
}

function openLink({ source, target, value }) {
  selection.value = { field: 'keyword', value: source, relatedKeyword: target, label: `共现 ${value} 篇` };
}

function barWidth(count, maximum) {
  return `${Math.max(4, 100 * count / maximum)}%`;
}

function onYearClick(item) {
  if (item?.name) openDrilldown('year', Number(item.name));
}

function yearlyOption(rows) {
  return {
    tooltip: { trigger: 'axis', confine: true, ...TOOLTIP_STYLE,
      formatter: (params) => `${params[0].axisValue} 年<br/><b>${params[0].value}</b> 篇文献` },
    grid: { left: 34, right: 14, top: 24, bottom: 26 },
    xAxis: { type: 'category', boundaryGap: false, data: rows.map((row) => String(row.year)),
      axisLine: { lineStyle: { color: '#e5e7ef' } }, axisTick: { show: false },
      axisLabel: { color: '#94a3b8', fontSize: 11, interval: 0 } },
    yAxis: { type: 'value', minInterval: 1, splitNumber: 3,
      splitLine: { lineStyle: { color: '#eef1f6' } }, axisLabel: { color: '#94a3b8', fontSize: 11 } },
    series: [{
      type: 'line', smooth: 0.35, symbol: 'circle', symbolSize: 7, data: rows.map((row) => row.count),
      lineStyle: { width: 2.5, color: '#4f46e5' },
      itemStyle: { color: '#4f46e5', borderColor: '#ffffff', borderWidth: 2 },
      areaStyle: { color: 'rgba(79, 70, 229, 0.08)' }
    }]
  };
}

function fileTypeOption(rows) {
  return {
    tooltip: { trigger: 'item', confine: true, ...TOOLTIP_STYLE,
      formatter: '{b}<br/>{c} 篇 · {d}%' },
    series: [{
      type: 'pie', radius: ['58%', '80%'], center: ['50%', '50%'], avoidLabelOverlap: true,
      label: { show: false }, labelLine: { show: false },
      itemStyle: { borderColor: '#ffffff', borderWidth: 2, borderRadius: 4 },
      emphasis: { scale: true, scaleSize: 5,
        itemStyle: { shadowBlur: 10, shadowColor: 'rgba(15, 23, 42, 0.16)' } },
      data: rows.map((row) => ({ name: row.type, value: row.count }))
    }]
  };
}

function showNotice(message) {
  notice.value = message;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => { notice.value = ''; }, 4000);
}

watch(reload, async (_, _previous, onCleanup) => {
  const controller = new AbortController();
  onCleanup(() => controller.abort());
  loading.value = true;
  error.value = '';
  try {
    const response = await getStats({ signal: controller.signal });
    if (!controller.signal.aborted) stats.value = response;
  } catch (failure) {
    if (!controller.signal.aborted) error.value = failure.message || '无法读取统计数据。';
  } finally {
    if (!controller.signal.aborted) loading.value = false;
  }
}, { immediate: true });

async function exportStats() {
  exporting.value = true;
  downloadError.value = '';
  try {
    const filename = await downloadStats();
    showNotice(`已导出 ${filename}`);
  } catch (failure) {
    downloadError.value = failure.message || '无法下载统计 CSV。';
  } finally {
    exporting.value = false;
  }
}

onBeforeUnmount(() => clearTimeout(noticeTimer));
</script>

<style scoped>
.stats-page {
  --stats-line: #e6e8f0;
  --stats-ink: #1e1b4b;
  --stats-muted: #6b7280;
  --stats-brand: #4f46e5;
  --stats-brand-deep: #4338ca;
  --stats-brand-soft: #eef2ff;
  gap: 20px;
}
.stats-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px 24px; flex-wrap: wrap; }
.stats-head__intro h1 {
  margin: 0; font-size: clamp(25px, 3.4vw, 32px); line-height: 1.2;
  letter-spacing: -0.03em; color: var(--stats-ink);
}
.stats-head__intro p { margin: 7px 0 0; font-size: 13px; color: var(--stats-muted); }
.stats-head__actions { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.stats-mode {
  display: inline-flex; padding: 3px; gap: 2px;
  background: #eef1f7; border: 1px solid var(--stats-line); border-radius: 10px;
}
.stats-mode__item {
  display: inline-flex; align-items: center; gap: 5px;
  padding: 7px 12px; border: 0; border-radius: 7px; background: transparent;
  font: inherit; font-size: 12.5px; color: #64748b; cursor: pointer; text-decoration: none;
  transition: background-color 0.15s ease, color 0.15s ease;
}
.stats-mode__item:is(:hover, :focus-visible) { color: var(--stats-brand-deep); }
.stats-mode__item.is-active {
  background: #ffffff; color: var(--stats-brand-deep); font-weight: 600;
  box-shadow: 0 1px 3px rgb(15 23 42 / 10%);
}
.stats-export {
  background: var(--stats-brand); border-color: var(--stats-brand);
  min-height: 38px; padding-inline: 15px; white-space: nowrap;
}
.stats-export:hover:not(:disabled) { background: var(--stats-brand-deep); border-color: var(--stats-brand-deep); }
.stats-loading {
  display: flex; align-items: center; gap: 10px; padding: 28px 20px;
  background: #ffffff; border: 1px solid var(--stats-line); border-radius: 14px;
  font-size: 13px; color: var(--stats-muted);
}
.stats-spinner {
  width: 16px; height: 16px; border-radius: 50%;
  border: 2px solid #e0e7ff; border-top-color: var(--stats-brand);
  animation: stats-spin 0.8s linear infinite;
}
@keyframes stats-spin { to { transform: rotate(360deg); } }

.stats-overview {
  display: grid; grid-template-columns: repeat(4, minmax(0, 1fr));
  background: #ffffff; border: 1px solid var(--stats-line); border-radius: 14px;
  box-shadow: 0 1px 2px rgb(15 23 42 / 4%); overflow: hidden;
}
.stats-kpi { display: flex; align-items: center; gap: 12px; padding: 16px 18px; min-width: 0; }
.stats-kpi + .stats-kpi { border-left: 1px solid var(--stats-line); }
.stats-kpi__icon {
  display: grid; place-items: center; flex: 0 0 auto;
  width: 38px; height: 38px; border-radius: 10px;
  background: var(--stats-brand-soft); color: var(--stats-brand);
}
.stats-kpi__body { display: grid; min-width: 0; }
.stats-kpi__label { font-size: 11.5px; color: var(--stats-muted); }
.stats-kpi__value {
  font-size: 23px; line-height: 1.25; letter-spacing: -0.02em; color: var(--stats-ink);
}
.stats-kpi__value small { margin-left: 2px; font-size: 12px; font-weight: 500; color: #64748b; }
.stats-kpi__hint {
  font-size: 11px; color: #94a3b8;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}

.stats-grid { display: grid; gap: 16px; min-width: 0; }
.stats-grid--middle { grid-template-columns: minmax(0, 1.4fr) minmax(0, 1fr) minmax(0, 0.92fr); }
.stats-grid--bottom { grid-template-columns: minmax(0, 0.95fr) minmax(0, 1fr) minmax(0, 1.55fr); }
.stats-card {
  display: flex; flex-direction: column; min-width: 0;
  padding: 18px 20px; background: #ffffff;
  border: 1px solid var(--stats-line); border-radius: 14px;
  box-shadow: 0 1px 2px rgb(15 23 42 / 4%);
}
.stats-card__head {
  display: flex; align-items: flex-start; justify-content: space-between; gap: 10px;
  margin-bottom: 12px;
}
.stats-card__head h2 {
  margin: 0; font-size: 15px; font-weight: 650; letter-spacing: -0.01em; color: var(--stats-ink);
}
.stats-card__head p { margin: 4px 0 0; font-size: 11.5px; color: var(--stats-muted); }
.stats-chip {
  flex: 0 0 auto; padding: 3px 8px; border-radius: 999px;
  background: var(--stats-brand-soft); border: 1px solid #e0e7ff;
  font-size: 11px; font-weight: 500; color: var(--stats-brand-deep); white-space: nowrap;
}
.stats-empty { margin: 12px 0; font-size: 12.5px; color: #94a3b8; }

.stats-donut { position: relative; }
.stats-donut__center {
  position: absolute; inset: 0; display: flex; flex-direction: column;
  align-items: center; justify-content: center; pointer-events: none;
}
.stats-donut__center strong {
  font-size: 24px; line-height: 1.1; letter-spacing: -0.02em; color: var(--stats-ink);
}
.stats-donut__center span { margin-top: 2px; font-size: 10.5px; color: #94a3b8; }
.stats-legend {
  display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1px 6px;
  margin: 10px 0 0; padding: 0; list-style: none;
}
.stats-legend button {
  display: flex; align-items: center; gap: 6px; width: 100%; min-height: 27px;
  padding: 2px 6px; border: 0; border-radius: 6px; background: transparent;
  font: inherit; font-size: 12px; color: #475569; text-align: left; cursor: pointer;
}
.stats-legend button:is(:hover, :focus-visible) { background: #f8fafc; }
.stats-legend__dot { flex: 0 0 auto; width: 8px; height: 8px; border-radius: 50%; }
.stats-legend__name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.stats-legend__count { flex: 0 0 auto; font-size: 11px; color: #94a3b8; }

.rank-list {
  display: grid; gap: 1px; margin: 0; padding: 0; list-style: none;
  max-height: 332px; overflow-y: auto; overscroll-behavior: contain;
  scrollbar-width: thin;
}
.rank-row {
  display: grid; grid-template-columns: 22px minmax(0, 1fr) auto;
  align-items: center; gap: 10px; width: 100%;
  padding: 7px 8px; border: 0; border-radius: 8px; background: transparent;
  font: inherit; color: inherit; text-align: left; cursor: pointer;
  transition: background-color 0.15s ease;
}
.rank-row:is(:hover, :focus-visible) { background: #f8fafc; }
.rank-row:focus-visible { outline: 2px solid var(--stats-brand); outline-offset: -2px; }
.rank-row__index {
  display: grid; place-items: center; height: 20px; border-radius: 6px;
  font-size: 11px; font-variant-numeric: tabular-nums; color: #94a3b8;
}
.rank-row__index.is-top {
  background: var(--stats-brand-soft); color: var(--stats-brand-deep); font-weight: 700;
}
.rank-row__body { min-width: 0; }
.rank-row__name {
  display: block; font-size: 13px; color: #334155;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.rank-row__track {
  display: block; height: 4px; margin-top: 4px;
  border-radius: 999px; background: #f1f5f9; overflow: hidden;
}
.rank-row__fill { display: block; height: 100%; border-radius: inherit; }
.rank-row__count { font-size: 12px; font-weight: 600; color: var(--stats-brand-deep); }

.stats-toast {
  position: fixed; right: 24px; bottom: 24px; z-index: 70;
  margin: 0; padding: 11px 16px; border-radius: 10px;
  background: #ffffff; border: 1px solid var(--stats-line);
  box-shadow: 0 8px 24px rgb(15 23 42 / 12%);
  font-size: 13px; color: #334155;
}
.stats-toast-enter-active, .stats-toast-leave-active { transition: opacity 0.2s ease, transform 0.2s ease; }
.stats-toast-enter-from, .stats-toast-leave-to { opacity: 0; transform: translateY(6px); }

@media (max-width: 1120px) {
  .stats-grid--middle, .stats-grid--bottom { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .stats-card--cloud, .stats-card--network { grid-column: span 2; }
}
@media (max-width: 900px) {
  .stats-overview { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .stats-kpi:nth-child(2n + 1) { border-left: 0; }
  .stats-kpi:nth-child(n + 3) { border-top: 1px solid var(--stats-line); }
}
@media (max-width: 760px) {
  .stats-grid--middle, .stats-grid--bottom { grid-template-columns: minmax(0, 1fr); }
  .stats-card--cloud, .stats-card--network { grid-column: auto; }
  .stats-head { align-items: flex-start; }
}
@media (max-width: 560px) {
  .stats-kpi { padding: 13px 14px; gap: 10px; }
  .stats-kpi__icon { width: 34px; height: 34px; }
  .stats-kpi__value { font-size: 21px; }
  .stats-head__actions { width: 100%; }
  .stats-mode { flex: 1 1 auto; }
  .stats-mode__item { padding-inline: 9px; }
  .stats-export { flex: 0 0 auto; margin-left: auto; }
  .rank-list { max-height: 300px; }
}
@media (prefers-reduced-motion: reduce) {
  .stats-spinner { animation: none; }
  .stats-toast-enter-active, .stats-toast-leave-active { transition: none; }
}
</style>
