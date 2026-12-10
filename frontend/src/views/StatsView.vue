<template>
  <div class="library-page">
    <header class="library-title">
      <h1>统计分析</h1>
      <button class="ps-btn ps-btn--primary" :disabled="exporting" @click="exportStats">
        {{ exporting ? '正在导出…' : '下载统计 CSV' }}
      </button>
    </header>
    <p v-if="downloadNotice" role="status">{{ downloadNotice }}</p>
    <p v-if="downloadError" class="ps-alert ps-alert--danger" role="alert">{{ downloadError }}</p>
    <p v-if="loading" role="status">正在读取统计数据…</p>
    <div v-else-if="error" class="ps-alert ps-alert--danger" role="alert">
      <span>{{ error }}</span>
      <button class="ps-btn" @click="reload++">重试</button>
    </div>
    <template v-else>
    <section class="ps-card library-panel library-stat-summary" aria-label="本地真实文献库">
      <div><h2>本地文献总量</h2><strong class="ps-tabular">{{ stats.total ?? 0 }} 篇</strong></div>
      <p class="library-muted">统计当前有效文献，每篇计一次。</p>
    </section>
    <div class="library-stats-grid dashboard-grid">
      <section class="ps-card library-panel library-stat">
        <h2>文件类型</h2>
        <ResearchChart v-if="stats.file_types?.length" :option="chartOptions(stats.file_types, 'type', false)" label="文件类型分布" />
        <p v-else class="library-muted">暂无数据</p>
        <p v-if="stats.file_types?.length" class="library-muted">{{ stats.file_types.map(row => `${row.type} ${row.count}`).join(' · ') }}</p>
      </section>
      <section v-for="group in groups" :key="group.key" class="ps-card library-panel library-stat">
        <h2>{{ group.title }}</h2>
        <p v-if="!stats[group.key].length" class="library-muted">暂无数据</p>
        <ResearchChart v-if="stats[group.key].length" :option="chartOptions(stats[group.key], group.field, group.key === 'yearly')" :label="group.title" />
        <details v-if="stats[group.key].length" open>
        <summary>查看数据表</summary>
        <table>
          <thead><tr><th scope="col">{{ group.column }}</th><th scope="col">文献数</th></tr></thead>
          <tbody>
            <tr v-for="row in stats[group.key]" :key="row[group.field]">
              <th scope="row">
                {{ row[group.field] }}
                <span class="library-meter" aria-hidden="true"><span :style="{ width: barWidth(row.count, maxima[group.key]) }"></span></span>
              </th>
              <td class="ps-tabular">{{ row.count }}</td>
            </tr>
          </tbody>
        </table>
        </details>
      </section>
    </div>
    </template>
    <SearchBenchmarkTable />
  </div>
</template>

<script setup>
import { computed, defineAsyncComponent, ref, watch } from 'vue';
import SearchBenchmarkTable from '../components/SearchBenchmarkTable.vue';
import { downloadStats, getStats } from '../api/library.js';

const ResearchChart = defineAsyncComponent(() => import('../components/ResearchChart.vue'));

const groups = [
  { key: 'hot_keywords', field: 'keyword', title: '关键词热度', column: '关键词' },
  { key: 'authors', field: 'author', title: '作者发文量', column: '作者' },
  { key: 'yearly', field: 'year', title: '年度文献数', column: '年份' }
];
const stats = ref({ hot_keywords: [], authors: [], yearly: [] });
const maxima = computed(() => Object.fromEntries(groups.map(({ key }) => [
  key, stats.value[key].reduce((max, { count }) => Math.max(max, count), 1)
])));
const loading = ref(false);
const error = ref('');
const reload = ref(0);
const exporting = ref(false);
const downloadNotice = ref('');
const downloadError = ref('');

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

function barWidth(count, maximum) {
  return `${100 * count / maximum}%`;
}

function chartOptions(rows, field, isYear) {
  const slice = isYear ? rows : rows.slice(0, 8);
  const labels = slice.map((row) => String(row[field]));
  if (isYear) {
    return { tooltip: { trigger: 'axis' }, grid: { left: 38, right: 12, bottom: 28, top: 20 },
      xAxis: { type: 'category', data: labels }, yAxis: { type: 'value', minInterval: 1 },
      series: [{ type: 'line', areaStyle: { opacity: 0.1 }, data: slice.map((row) => row.count) }] };
  }
  return { tooltip: { trigger: 'axis' }, grid: { left: 115, right: 14, bottom: 24, top: 10 },
    xAxis: { type: 'value', minInterval: 1 }, yAxis: { type: 'category', inverse: true, data: labels,
      axisLabel: { width: 100, overflow: 'truncate' } },
    series: [{ type: 'bar', data: slice.map((row) => row.count) }] };
}

async function exportStats() {
  exporting.value = true;
  downloadNotice.value = '';
  downloadError.value = '';
  try {
    const filename = await downloadStats();
    downloadNotice.value = `已下载 ${filename}`;
  } catch (failure) {
    downloadError.value = failure.message || '无法下载统计 CSV。';
  } finally {
    exporting.value = false;
  }
}
</script>

<style scoped>
.dashboard-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.library-stat-summary { display: flex; align-items: end; justify-content: space-between; flex-wrap: wrap; gap: 8px; }
.library-stat-summary h2 { margin-bottom: 5px; }
.library-stat-summary strong { font-size: 26px; }
.library-stat details summary { cursor: pointer; margin-block: 8px; }
@media (max-width: 760px) { .dashboard-grid { grid-template-columns: 1fr; } }
</style>
