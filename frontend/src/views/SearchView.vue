<template>
  <section class="ps-scope ps-search-view" aria-label="本地文献检索">
    <header class="ps-search-view__header">
      <div>
        <h1 class="ps-search-view__title">文献全文检索</h1>
        <p class="ps-search-view__subtitle">
          支持口语模糊扩展与精确匹配、完整作者/关键词和年份组合筛选
        </p>
      </div>
    </header>

    <SearchFilters
      v-model="draft"
      :loading="status === 'loading'"
      :has-year-error="errorState?.status === 422 && (errorState?.code?.includes('year') || /year|年份/i.test(errorState?.message || ''))"
      :has-pending-changes="hasDraftChanges"
      @submit="handleSearchSubmit"
      @mode-change="handleModeChange"
      @reset="handleReset"
    />

    <div
      v-if="hasDraftChanges"
      class="ps-search-view__pending"
      role="status"
      data-test="search-draft-pending"
    >
      <span>
        输入框条件已修改但尚未提交，下方结果与导出仍对应：
        <strong>{{ appliedQuery ? `查询“${appliedQuery}”` : '筛选浏览模式（空查询）' }}</strong>
        · {{ appliedModeLabel }}。
      </span>
      <button
        type="button"
        class="ps-btn ps-btn--sm ps-btn--primary"
        data-test="search-apply-pending"
        @click="handleSearchSubmit"
      >
        按当前输入搜索
      </button>
    </div>

    <!-- Error state (422 validation or network/server failure with retry) -->
    <div
      v-if="status === 'error' && errorState"
      class="ps-alert ps-alert--danger"
      role="alert"
      data-test="search-error"
    >
      <div>
        <strong>{{ errorState.status === 422 ? '筛选参数有误' : '检索失败' }}</strong>
        <p class="ps-search-view__error-msg">{{ errorState.message }}</p>
      </div>
      <button
        type="button"
        class="ps-btn ps-btn--sm"
        data-test="search-retry"
        @click="retryLastSearch"
      >
        重试
      </button>
    </div>

    <!-- Export feedback banner -->
    <div
      v-if="exportError"
      class="ps-alert ps-alert--danger"
      role="alert"
      data-test="export-error"
    >
      <div>
        <strong>CSV 导出失败</strong>
        <p class="ps-search-view__error-msg">{{ exportError }}</p>
      </div>
      <button
        type="button"
        class="ps-btn ps-btn--sm ps-btn--ghost"
        @click="exportError = ''"
      >
        关闭
      </button>
    </div>

    <!-- Loading state -->
    <div v-if="status === 'loading'" class="ps-search-view__loading ps-card" data-test="search-loading">
      <div class="ps-spinner" aria-hidden="true"></div>
      <span>正在检索文献，请稍候...</span>
    </div>

    <!-- Idle initial state -->
    <div v-else-if="status === 'idle'" class="ps-search-view__state ps-card" data-test="search-idle">
      <p class="ps-search-view__state-title">输入关键词或筛选条件开始检索</p>
      <p class="ps-search-view__state-desc">
        留空搜索框可直接按作者、关键词或年份浏览文献；按 Enter 键即可提交。
      </p>
      <div class="ps-search-view__quick-actions">
        <button
          type="button"
          class="ps-btn ps-btn--sm"
          data-test="quick-demo-query"
          @click="runQuickQuery('好像是按词反查文章的课件')"
        >
          试试口语查询：“好像是按词反查文章的课件”
        </button>
      </div>
    </div>

    <!-- Empty state -->
    <div v-else-if="status === 'empty'" class="ps-search-view__state ps-card" data-test="search-empty">
      <p class="ps-search-view__state-title">未找到匹配的文献</p>
      <p class="ps-search-view__empty-meta" data-test="search-empty-summary">
        <template v-if="appliedQuery">
          查询：“{{ appliedQuery }}” · {{ appliedModeLabel }} · 命中 0 篇
        </template>
        <template v-else>
          筛选浏览模式（未输入检索词） · {{ appliedModeLabel }} · 命中 0 篇
        </template>
      </p>
      <p class="ps-search-view__state-desc">
        <template v-if="appliedQuery && applied.mode === 'exact'">
          精确匹配要求全部查询词同时出现；可以尝试切换为“模糊检索”、简化检索词，或放宽筛选条件。
        </template>
        <template v-else>
          可以尝试更换关键词、放宽年份范围，或清空部分筛选条件后重新搜索。
        </template>
      </p>
      <button type="button" class="ps-btn ps-btn--sm" @click="handleResetAndSearch">
        清空筛选并浏览全部
      </button>
    </div>

    <!-- Success state -->
    <div v-else-if="status === 'success'" class="ps-search-view__results" data-test="search-results">
      <div class="ps-search-view__toolbar">
        <span class="ps-search-view__count ps-tabular" data-test="search-total">
          共命中 <strong>{{ total }}</strong> 篇文献
          <template v-if="appliedQuery"> · 查询：“{{ appliedQuery }}”</template>
          <template v-else> · 筛选浏览模式（未输入检索词）</template>
          · {{ appliedModeLabel }}
        </span>

        <div class="ps-search-view__toolbar-actions">
          <span v-if="exportNotice" class="ps-search-view__export-notice" data-test="export-notice">
            {{ exportNotice }}
          </span>
          <button
            type="button"
            class="ps-btn ps-btn--sm"
            :disabled="exporting || total === 0"
            data-test="export-csv-btn"
            @click="handleExportCsv"
          >
            {{ exporting ? '正在导出 CSV...' : `导出全部匹配 CSV (${total} 条)` }}
          </button>
        </div>
      </div>

      <!-- Out-of-range page guard (items empty while total > 0) -->
      <div
        v-if="items.length === 0 && total > 0"
        class="ps-search-view__state ps-card"
        data-test="search-page-out-of-range"
      >
        <p class="ps-search-view__state-title">当前第 {{ page }} 页没有更多记录</p>
        <p class="ps-search-view__state-desc">总共有 {{ total }} 篇匹配文献，请返回有效页码查看。</p>
        <button type="button" class="ps-btn ps-btn--sm" @click="handlePageChange(1)">
          返回第一页
        </button>
      </div>

      <ol v-else class="ps-result-list">
        <li v-for="item in items" :key="`${item.paper_id}-${item.version ?? 'v'}`">
          <SearchResultItem
            :item="item"
            :intercept-preview="interceptPreview"
            @open-detail="emit('open-detail', $event)"
            @open-preview="emit('open-preview', $event)"
          />
        </li>
      </ol>

      <SearchPagination
        :total="total"
        :page="page"
        :page-size="pageSize"
        :disabled="status === 'loading'"
        @update:page="handlePageChange"
        @update:page-size="handlePageSizeChange"
      />
    </div>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue';
import '../styles/search-tokens.css';
import { isAbortError } from '../api/client.js';
import {
  DEFAULT_PAGE,
  DEFAULT_PAGE_SIZE,
  DEFAULT_SEARCH_MODE,
  downloadSearchExport,
  searchPapers
} from '../api/search.js';
import SearchFilters from '../components/SearchFilters.vue';
import SearchPagination from '../components/SearchPagination.vue';
import SearchResultItem from '../components/SearchResultItem.vue';

function createDefaultFilters(overrides = {}) {
  return {
    q: overrides.q ?? '',
    mode: overrides.mode ?? DEFAULT_SEARCH_MODE,
    keyword: overrides.keyword ?? '',
    author: overrides.author ?? '',
    year_from: overrides.year_from ?? '',
    year_to: overrides.year_to ?? ''
  };
}

const props = defineProps({
  /** Injectable search function; defaults to real GET /api/v1/search */
  searchApi: {
    type: Function,
    default: searchPapers
  },
  /** Injectable CSV export function; defaults to real GET /api/v1/search/export */
  exportApi: {
    type: Function,
    default: downloadSearchExport
  },
  /** Optional initial query/filter values */
  initialFilters: {
    type: Object,
    default: () => ({})
  },
  /** Whether to execute an initial search automatically on mount */
  autoSearch: {
    type: Boolean,
    default: false
  },
  /** When true, clicking preview_url emits open-preview without opening a new tab */
  interceptPreview: {
    type: Boolean,
    default: false
  }
});

const emit = defineEmits(['open-detail', 'open-preview']);

const draft = ref(createDefaultFilters(props.initialFilters));
const applied = reactive(createDefaultFilters(props.initialFilters));

const page = ref(DEFAULT_PAGE);
const pageSize = ref(DEFAULT_PAGE_SIZE);
const status = ref('idle'); // 'idle' | 'loading' | 'success' | 'empty' | 'error'
const items = ref([]);
const total = ref(0);
const errorState = ref(null);

const exporting = ref(false);
const exportError = ref('');
const exportNotice = ref('');

let activeController = null;
let latestRequestSeq = 0;

function trimField(value) {
  if (value === null || value === undefined) return '';
  return String(value).trim();
}

const appliedQuery = computed(() => trimField(applied.q));
const appliedModeLabel = computed(() => (applied.mode === 'exact' ? '精确匹配' : '模糊检索'));
const hasDraftChanges = computed(() => {
  if (status.value === 'idle' || status.value === 'loading') return false;
  return (
    trimField(draft.value.q) !== trimField(applied.q) ||
    draft.value.mode !== applied.mode ||
    trimField(draft.value.keyword) !== trimField(applied.keyword) ||
    trimField(draft.value.author) !== trimField(applied.author) ||
    trimField(draft.value.year_from) !== trimField(applied.year_from) ||
    trimField(draft.value.year_to) !== trimField(applied.year_to)
  );
});

function syncAppliedFromDraft() {
  Object.assign(applied, {
    q: trimField(draft.value.q),
    mode: draft.value.mode,
    keyword: trimField(draft.value.keyword),
    author: trimField(draft.value.author),
    year_from: trimField(draft.value.year_from),
    year_to: trimField(draft.value.year_to)
  });
}

async function executeSearch({ targetPage = page.value, targetPageSize = pageSize.value } = {}) {
  if (activeController) {
    activeController.abort();
  }
  activeController = typeof AbortController !== 'undefined' ? new AbortController() : null;
  const requestSeq = ++latestRequestSeq;

  page.value = targetPage;
  pageSize.value = targetPageSize;
  status.value = 'loading';
  errorState.value = null;
  exportError.value = '';
  exportNotice.value = '';

  try {
    const response = await props.searchApi(
      {
        q: applied.q,
        mode: applied.mode,
        keyword: applied.keyword,
        author: applied.author,
        year_from: applied.year_from,
        year_to: applied.year_to,
        page: targetPage,
        page_size: targetPageSize
      },
      { signal: activeController?.signal }
    );

    if (requestSeq !== latestRequestSeq) {
      return;
    }

    const nextItems = Array.isArray(response?.items) ? response.items : [];
    const nextTotal = Number(response?.total ?? nextItems.length);
    items.value = nextItems;
    total.value = nextTotal;
    page.value = Number(response?.page ?? targetPage);
    pageSize.value = Number(response?.page_size ?? targetPageSize);
    status.value = nextTotal === 0 ? 'empty' : 'success';
  } catch (err) {
    if (isAbortError(err) || requestSeq !== latestRequestSeq) {
      return;
    }
    errorState.value = {
      status: err?.status ?? 0,
      code: err?.code ?? 'unknown_error',
      message: err?.message ?? '检索请求失败，请重试'
    };
    status.value = 'error';
  }
}

async function handleExportCsv() {
  if (exporting.value || total.value === 0) return;
  exporting.value = true;
  exportError.value = '';
  exportNotice.value = '';

  try {
    const result = await props.exportApi({
      q: applied.q,
      mode: applied.mode,
      keyword: applied.keyword,
      author: applied.author,
      year_from: applied.year_from,
      year_to: applied.year_to
    });
    const filename = result?.filename || 'search-results.csv';
    exportNotice.value = `已触发下载：${filename}`;
  } catch (err) {
    if (!isAbortError(err)) {
      exportError.value = err?.message || '导出失败，请稍后重试';
    }
  } finally {
    exporting.value = false;
  }
}

function handleSearchSubmit() {
  syncAppliedFromDraft();
  executeSearch({ targetPage: 1, targetPageSize: pageSize.value });
}

function handleModeChange() {
  syncAppliedFromDraft();
  executeSearch({ targetPage: 1, targetPageSize: pageSize.value });
}

function handleReset() {
  draft.value = createDefaultFilters();
  syncAppliedFromDraft();
  page.value = DEFAULT_PAGE;
  items.value = [];
  total.value = 0;
  errorState.value = null;
  exportError.value = '';
  exportNotice.value = '';
  status.value = 'idle';
  if (activeController) {
    activeController.abort();
    activeController = null;
  }
  latestRequestSeq += 1;
}

function handleResetAndSearch() {
  draft.value = createDefaultFilters();
  syncAppliedFromDraft();
  executeSearch({ targetPage: 1, targetPageSize: pageSize.value });
}

function handlePageChange(nextPage) {
  executeSearch({ targetPage: nextPage, targetPageSize: pageSize.value });
}

function handlePageSizeChange(nextPageSize) {
  executeSearch({ targetPage: 1, targetPageSize: nextPageSize });
}

function retryLastSearch() {
  executeSearch({ targetPage: page.value, targetPageSize: pageSize.value });
}

function runQuickQuery(text) {
  draft.value = { ...draft.value, q: text };
  handleSearchSubmit();
}

onMounted(() => {
  if (props.autoSearch) {
    handleSearchSubmit();
  }
});

onBeforeUnmount(() => {
  if (activeController) {
    activeController.abort();
  }
});

defineExpose({
  executeSearch,
  handleSearchSubmit,
  handleExportCsv,
  handleReset
});
</script>

<style scoped>
.ps-search-view {
  max-width: 980px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.ps-search-view__header {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px;
}

.ps-search-view__title {
  margin: 0;
  font-size: 28px;
  line-height: 1.25;
  font-weight: 700;
  color: var(--ps-text);
}

.ps-search-view__subtitle {
  margin: 4px 0 0;
  font-size: 14px;
  color: var(--ps-text-body);
}

.ps-search-view__error-msg {
  margin: 4px 0 0;
}

.ps-search-view__loading {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding: 36px 20px;
  color: var(--ps-text-secondary);
}

.ps-spinner {
  width: 18px;
  height: 18px;
  border: 2px solid var(--ps-border-strong);
  border-top-color: var(--ps-primary);
  border-radius: 50%;
  animation: ps-spin 0.8s linear infinite;
}

@keyframes ps-spin {
  to {
    transform: rotate(360deg);
  }
}

.ps-search-view__state {
  padding: 36px 24px;
  text-align: center;
}

.ps-search-view__state-title {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
}

.ps-search-view__empty-meta {
  margin: 8px 0 4px;
  font-size: 13px;
  font-weight: 500;
  color: var(--ps-text);
}

.ps-search-view__pending {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 14px;
  border: 1px solid var(--ps-primary-border);
  border-radius: var(--ps-radius-sm);
  background: var(--ps-primary-soft);
  font-size: 13px;
  color: var(--ps-text);
}

.ps-search-view__state-desc {
  margin: 6px 0 14px;
  font-size: 13px;
  color: var(--ps-text-secondary);
}

.ps-search-view__quick-actions {
  display: flex;
  justify-content: center;
  flex-wrap: wrap;
  gap: 8px;
}

.ps-search-view__toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}

.ps-search-view__toolbar-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.ps-search-view__export-notice {
  font-size: 12px;
  color: var(--ps-success-ink);
}

.ps-search-view__count {
  font-size: 13px;
  color: var(--ps-text-body);
}

.ps-result-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
</style>
