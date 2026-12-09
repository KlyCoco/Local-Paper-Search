<template>
  <article class="ps-card ps-result-item" :data-paper-id="item.paper_id">
    <header class="ps-result-item__head">
      <h2 class="ps-result-item__title-wrap">
        <button
          type="button"
          class="ps-result-item__title"
          data-test="result-title-btn"
          @click="$emit('open-detail', navigation.detailPayload)"
        >
          <HighlightText :text="item.title || '未命名文献'" :terms="item.matched_terms" />
        </button>
      </h2>

      <div class="ps-result-item__badges">
        <span
          v-if="item.version != null"
          class="ps-badge ps-badge--primary ps-tabular"
          data-test="result-version"
        >
          V{{ item.version }}
        </span>
        <span
          v-if="navigation.locationLabel"
          class="ps-badge ps-tabular"
          data-test="result-location"
        >
          {{ navigation.locationLabel }}
        </span>
        <span
          v-if="scoreText"
          class="ps-badge ps-tabular"
          data-test="result-score"
        >
          {{ scoreText }}
        </span>
      </div>
    </header>

    <div class="ps-result-item__meta">
      <span data-test="result-authors">{{ authorsText }}</span>
      <span aria-hidden="true">·</span>
      <span class="ps-tabular" data-test="result-year">{{ item.year ?? '年份未知' }}</span>
      <span aria-hidden="true">·</span>
      <span class="ps-tabular">ID #{{ item.paper_id }}</span>
    </div>

    <p
      v-if="item.snippet"
      class="ps-result-item__snippet"
      data-test="result-snippet"
    >
      <HighlightText :text="item.snippet" :terms="item.matched_terms" />
    </p>

    <footer class="ps-result-item__footer">
      <div v-if="matchedTerms.length > 0" class="ps-result-item__terms" data-test="result-terms">
        <span class="ps-result-item__terms-label">命中词：</span>
        <span
          v-for="term in matchedTerms"
          :key="term"
          class="ps-badge ps-badge--warning"
        >
          {{ term }}
        </span>
      </div>
      <div v-else class="ps-result-item__terms-empty">
        <span v-if="!item.snippet" class="ps-result-item__muted">仅按筛选条件匹配</span>
      </div>

      <div class="ps-result-item__actions">
        <a
          v-if="navigation.action === 'preview'"
          class="ps-btn ps-btn--sm ps-btn--primary"
          :href="navigation.previewUrl"
          target="_blank"
          rel="noopener noreferrer"
          data-test="result-preview-link"
          @click="handlePreviewClick"
        >
          {{ navigation.label }}
        </a>

        <button
          v-else-if="navigation.action === 'record_detail'"
          type="button"
          class="ps-btn ps-btn--sm ps-btn--primary"
          data-test="result-record-detail"
          @click="$emit('open-detail', navigation.detailPayload)"
        >
          {{ navigation.label }}
        </button>

        <button
          type="button"
          class="ps-btn ps-btn--sm"
          data-test="result-detail-btn"
          @click="$emit('open-detail', navigation.detailPayload)"
        >
          查看详情
        </button>
      </div>
    </footer>
  </article>
</template>

<script setup>
import { computed } from 'vue';
import { resolveResultNavigation } from '../utils/location.js';
import HighlightText from './HighlightText.vue';

const props = defineProps({
  item: {
    type: Object,
    required: true
  },
  /** When true, clicking preview link prevents default new-tab navigation so host can open an in-app viewer */
  interceptPreview: {
    type: Boolean,
    default: false
  }
});

const emit = defineEmits(['open-detail', 'open-preview']);

const navigation = computed(() => resolveResultNavigation(props.item));

const authorsText = computed(() => {
  const authors = props.item.authors;
  return Array.isArray(authors) && authors.length > 0 ? authors.join('、') : '未知作者';
});

const matchedTerms = computed(() => {
  const terms = props.item.matched_terms;
  return Array.isArray(terms) ? terms.filter((t) => typeof t === 'string' && t.trim() !== '') : [];
});

const scoreText = computed(() => {
  if (props.item.score === null || props.item.score === undefined) return null;
  const num = Number(props.item.score);
  if (!Number.isFinite(num)) return null;
  return num > 0 ? `相关度 ${num.toFixed(2)}` : '筛选匹配';
});

function handlePreviewClick(event) {
  if (props.interceptPreview) {
    event.preventDefault();
  }
  emit('open-preview', navigation.value.previewPayload);
}
</script>

<style scoped>
.ps-result-item {
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}

.ps-result-item:hover {
  border-color: var(--ps-primary-border);
  box-shadow: var(--ps-shadow-md);
}

.ps-result-item__head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.ps-result-item__title-wrap {
  margin: 0;
  flex: 1 1 260px;
}

.ps-result-item__title {
  border: none;
  background: transparent;
  padding: 0;
  text-align: left;
  font-size: 16px;
  font-weight: 600;
  line-height: 1.4;
  color: var(--ps-primary);
  cursor: pointer;
}

.ps-result-item__title:hover {
  text-decoration: underline;
}

.ps-result-item__badges {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.ps-result-item__meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: var(--ps-text-secondary);
}

.ps-result-item__snippet {
  margin: 0;
  padding: 10px 14px;
  border-radius: var(--ps-radius-sm);
  border-left: 3px solid var(--ps-primary-border);
  background: var(--ps-surface-subtle);
  font-size: 14px;
  color: var(--ps-text);
  word-break: break-word;
}

.ps-result-item__footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding-top: 4px;
}

.ps-result-item__terms {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.ps-result-item__terms-label {
  font-size: 12px;
  color: var(--ps-text-muted);
}

.ps-result-item__muted {
  font-size: 12px;
  color: var(--ps-text-muted);
}

.ps-result-item__actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.ps-result-item__actions a {
  text-decoration: none;
}
</style>
