<template>
  <div class="ps-scope ps-playground">
    <header class="ps-playground__bar ps-card">
      <div class="ps-playground__brand">
        <strong>Local-Paper-Search · Neon 独立演示工作台</strong>
        <span class="ps-badge">独立入口 · 不占用正式 App.vue</span>
      </div>

      <nav class="ps-playground__tabs" aria-label="组件演示切换">
        <button
          type="button"
          class="ps-btn ps-btn--sm"
          :class="{ 'ps-btn--primary': activeTab === 'search' }"
          data-test="tab-search"
          @click="activeTab = 'search'"
        >
          全文检索页
        </button>
        <button
          type="button"
          class="ps-btn ps-btn--sm"
          :class="{ 'ps-btn--primary': activeTab === 'related' }"
          data-test="tab-related"
          @click="activeTab = 'related'"
        >
          关联网络组件
        </button>
        <button
          type="button"
          class="ps-btn ps-btn--sm"
          :class="{ 'ps-btn--primary': activeTab === 'benchmark' }"
          data-test="tab-benchmark"
          @click="activeTab = 'benchmark'"
        >
          万条性能对比表
        </button>
      </nav>
    </header>

    <!-- Search Playground -->
    <section v-if="activeTab === 'search'" class="ps-playground__panel">
      <div class="ps-playground__subbar ps-card">
        <label class="ps-playground__control">
          <span>检索数据源</span>
          <select v-model="searchSource" class="ps-playground__select" data-test="playground-source">
            <option value="live">真实后端接口 (/api/v1/search)</option>
            <option
              v-for="item in SEARCH_FIXTURE_SCENARIOS"
              :key="item.id"
              :value="item.id"
            >
              {{ item.label }}
            </option>
          </select>
        </label>
      </div>

      <SearchView
        :key="`search-${searchSource}`"
        :search-api="activeSearchApi"
        :export-api="activeExportApi"
        :auto-search="searchSource !== 'live'"
        :intercept-preview="searchSource !== 'live'"
        @open-detail="recordEvent('open-detail', $event)"
        @open-preview="recordEvent('open-preview', $event)"
      />
    </section>

    <!-- RelatedPapers Playground -->
    <section v-else-if="activeTab === 'related'" class="ps-playground__panel">
      <div class="ps-playground__subbar ps-card">
        <label class="ps-playground__control">
          <span>关联图数据源</span>
          <select v-model="relatedSource" class="ps-playground__select">
            <option value="live">真实后端接口 (/api/v1/papers/{id}/related)</option>
            <option
              v-for="item in RELATED_FIXTURE_SCENARIOS"
              :key="item.id"
              :value="item.id"
            >
              {{ item.label }}
            </option>
          </select>
        </label>

        <label v-if="relatedSource === 'live'" class="ps-playground__control">
          <span>中心文献 ID</span>
          <input
            v-model.number="liveRelatedPaperId"
            type="number"
            min="1"
            class="ps-playground__input ps-tabular"
          />
        </label>
      </div>

      <RelatedPapers
        :paper-id="activeRelatedPaperId"
        :fetch-related="activeRelatedApi"
        @select-paper="recordEvent('select-paper', $event)"
      />
    </section>

    <!-- Benchmark Playground -->
    <section v-else class="ps-playground__panel">
      <div class="ps-playground__subbar ps-card">
        <label class="ps-playground__control">
          <span>性能对比数据源</span>
          <select v-model="benchmarkSource" class="ps-playground__select">
            <option value="live">真实后端接口 (POST /api/v1/benchmarks/search)</option>
            <option
              v-for="item in BENCHMARK_FIXTURE_SCENARIOS"
              :key="item.id"
              :value="item.id"
            >
              {{ item.label }}
            </option>
          </select>
        </label>
      </div>

      <SearchBenchmarkTable
        :key="`bench-${benchmarkSource}`"
        :run-benchmark-api="activeBenchmarkApi"
        @completed="recordEvent('benchmark-completed', { document_count: $event?.document_count, rows: $event?.items?.length })"
        @error="recordEvent('benchmark-error', $event)"
      />
    </section>

    <aside class="ps-playground__events ps-card" aria-label="组件事件验收日志">
      <div class="ps-playground__events-head">
        <strong>组件跳转载荷日志（用于核对 preview_url、detail 与 select-paper 载荷）</strong>
        <button type="button" class="ps-btn ps-btn--sm ps-btn--ghost" @click="eventLogs = []">
          清空日志
        </button>
      </div>
      <p v-if="eventLogs.length === 0" class="ps-playground__empty">
        暂无触发事件。点击搜索结果标题、版本化预览链接、记录详情或关联文献节点后，此处将显示完整事件载荷。
      </p>
      <ul v-else class="ps-playground__log-list">
        <li v-for="entry in eventLogs" :key="entry.id" class="ps-playground__log-item">
          <span class="ps-badge ps-badge--primary">{{ entry.event }}</span>
          <code class="ps-playground__code">{{ entry.payload }}</code>
        </li>
      </ul>
    </aside>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue';
import '../styles/search-tokens.css';
import { downloadSearchExport, searchPapers } from '../api/search.js';
import { getRelatedPapers } from '../api/related.js';
import { runSearchBenchmark } from '../api/benchmarks.js';
import { createSearchFixtureAdapter, SEARCH_FIXTURE_SCENARIOS } from '../fixtures/searchFixtures.js';
import { createRelatedFixtureAdapter, RELATED_FIXTURE_SCENARIOS } from '../fixtures/relatedFixtures.js';
import {
  BENCHMARK_FIXTURE_SCENARIOS,
  createBenchmarkFixtureAdapter
} from '../fixtures/benchmarkFixtures.js';
import SearchView from './SearchView.vue';
import RelatedPapers from '../components/RelatedPapers.vue';
import SearchBenchmarkTable from '../components/SearchBenchmarkTable.vue';

const activeTab = ref('search');
const searchSource = ref('success');
const relatedSource = ref('multi');
const liveRelatedPaperId = ref(1);
const benchmarkSource = ref('success');
const eventLogs = ref([]);
let logSeq = 0;

const activeSearchApi = computed(() =>
  searchSource.value === 'live' ? searchPapers : createSearchFixtureAdapter(searchSource.value)
);

const activeExportApi = computed(() => {
  if (searchSource.value === 'live') {
    return downloadSearchExport;
  }
  return async (filters) => {
    recordEvent('offline-export-csv', filters);
    return { filename: 'fixture-search-results.csv', size: 512 };
  };
});

const activeRelatedApi = computed(() =>
  relatedSource.value === 'live'
    ? getRelatedPapers
    : createRelatedFixtureAdapter(relatedSource.value)
);

const activeRelatedPaperId = computed(() => {
  if (relatedSource.value === 'live') {
    return liveRelatedPaperId.value || 1;
  }
  const match = RELATED_FIXTURE_SCENARIOS.find((s) => s.id === relatedSource.value);
  return match ? match.paperId : 17;
});

const activeBenchmarkApi = computed(() =>
  benchmarkSource.value === 'live'
    ? runSearchBenchmark
    : createBenchmarkFixtureAdapter(benchmarkSource.value)
);

function recordEvent(eventName, payload) {
  eventLogs.value.unshift({
    id: ++logSeq,
    event: eventName,
    payload: JSON.stringify(payload)
  });
  if (eventLogs.value.length > 10) {
    eventLogs.value.length = 10;
  }
}
</script>

<style scoped>
.ps-playground {
  min-height: 100vh;
  padding: 20px;
  background: var(--ps-bg);
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.ps-playground__bar,
.ps-playground__panel,
.ps-playground__events {
  max-width: 980px;
  width: 100%;
  margin: 0 auto;
}

.ps-playground__bar {
  padding: 12px 16px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.ps-playground__brand {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  font-size: 14px;
}

.ps-playground__tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.ps-playground__panel {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.ps-playground__subbar {
  padding: 10px 16px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 16px;
}

.ps-playground__control {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: var(--ps-text-secondary);
}

.ps-playground__select,
.ps-playground__input {
  padding: 6px 10px;
  font-size: 13px;
  border: 1px solid var(--ps-border-strong);
  border-radius: var(--ps-radius-sm);
  background: var(--ps-surface);
  color: var(--ps-text);
}

.ps-playground__input {
  width: 96px;
}

.ps-playground__events {
  padding: 12px 16px;
}

.ps-playground__events-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 13px;
  margin-bottom: 8px;
}

.ps-playground__empty {
  margin: 0;
  font-size: 12px;
  color: var(--ps-text-muted);
}

.ps-playground__log-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.ps-playground__log-item {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  font-size: 12px;
}

.ps-playground__code {
  font-family: var(--ps-font-mono);
  word-break: break-all;
  color: var(--ps-text-secondary);
}
</style>
