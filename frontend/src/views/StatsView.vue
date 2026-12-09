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
    <div v-else class="library-stats-grid">
      <section v-for="group in groups" :key="group.key" class="ps-card library-panel library-stat">
        <h2>{{ group.title }}</h2>
        <p v-if="!stats[group.key].length" class="library-muted">暂无数据</p>
        <table v-else>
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
      </section>
    </div>
    <SearchBenchmarkTable />
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import SearchBenchmarkTable from '../components/SearchBenchmarkTable.vue';
import { downloadStats, getStats } from '../api/library.js';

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
