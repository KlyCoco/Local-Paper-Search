<template>
  <form class="ps-filters ps-card" @submit.prevent="handleSubmit" novalidate>
    <div class="ps-filters__primary">
      <div class="ps-field ps-field--grow">
        <label class="ps-sr-only" for="ps-search-q">检索词或口语描述</label>
        <input
          id="ps-search-q"
          class="ps-input ps-input--query"
          type="search"
          :value="modelValue.q"
          placeholder="输入关键词或口语描述，例如：好像是按词反查文章的课件"
          autocomplete="off"
          @input="updateField('q', $event.target.value)"
        />
      </div>

      <div class="ps-mode-group" role="radiogroup" aria-label="检索模式">
        <button
          type="button"
          class="ps-mode-btn"
          :class="{ 'is-active': modelValue.mode === 'fuzzy' }"
          :aria-pressed="modelValue.mode === 'fuzzy'"
          data-test="mode-fuzzy"
          @click="selectMode('fuzzy')"
        >
          模糊检索
        </button>
        <button
          type="button"
          class="ps-mode-btn"
          :class="{ 'is-active': modelValue.mode === 'exact' }"
          :aria-pressed="modelValue.mode === 'exact'"
          data-test="mode-exact"
          @click="selectMode('exact')"
        >
          精确匹配
        </button>
      </div>

      <button
        type="submit"
        class="ps-btn ps-btn--primary"
        :disabled="loading"
        data-test="search-submit"
      >
        {{ loading ? '检索中...' : '搜索' }}
      </button>

      <button
        type="button"
        class="ps-btn ps-btn--ghost"
        data-test="search-reset"
        @click="$emit('reset')"
      >
        重置
      </button>
    </div>

    <div class="ps-filters__advanced">
      <div class="ps-field">
        <label class="ps-label" for="ps-filter-keyword">关键词（完整匹配）</label>
        <input
          id="ps-filter-keyword"
          class="ps-input"
          type="text"
          :value="modelValue.keyword"
          placeholder="如：倒排索引"
          @input="updateField('keyword', $event.target.value)"
        />
      </div>

      <div class="ps-field">
        <label class="ps-label" for="ps-filter-author">作者（完整匹配）</label>
        <input
          id="ps-filter-author"
          class="ps-input"
          type="text"
          :value="modelValue.author"
          placeholder="如：陈老师"
          @input="updateField('author', $event.target.value)"
        />
      </div>

      <div class="ps-field ps-field--year">
        <label class="ps-label" for="ps-filter-year-from">起始年份</label>
        <input
          id="ps-filter-year-from"
          class="ps-input ps-tabular"
          :class="{ 'is-warning': isReversedYearRange || hasYearError }"
          type="number"
          inputmode="numeric"
          :value="modelValue.year_from"
          placeholder="如：2020"
          @input="updateField('year_from', $event.target.value)"
        />
      </div>

      <div class="ps-field ps-field--year">
        <label class="ps-label" for="ps-filter-year-to">结束年份</label>
        <input
          id="ps-filter-year-to"
          class="ps-input ps-tabular"
          :class="{ 'is-warning': isReversedYearRange || hasYearError }"
          type="number"
          inputmode="numeric"
          :value="modelValue.year_to"
          placeholder="如：2025"
          @input="updateField('year_to', $event.target.value)"
        />
      </div>
    </div>

    <p v-if="isReversedYearRange" class="ps-filters__hint" data-test="year-range-hint">
      提示：起始年份（{{ modelValue.year_from }}）大于结束年份（{{ modelValue.year_to }}），提交后将由后端返回 422 参数校验提示。
    </p>
  </form>
</template>

<script setup>
import { computed } from 'vue';

const props = defineProps({
  modelValue: {
    type: Object,
    required: true
  },
  loading: {
    type: Boolean,
    default: false
  },
  hasYearError: {
    type: Boolean,
    default: false
  },
  hasPendingChanges: {
    type: Boolean,
    default: false
  }
});

const emit = defineEmits(['update:modelValue', 'submit', 'mode-change', 'reset']);

const isReversedYearRange = computed(() => {
  const from = String(props.modelValue.year_from ?? '').trim();
  const to = String(props.modelValue.year_to ?? '').trim();
  if (!from || !to) return false;
  const fromNum = Number(from);
  const toNum = Number(to);
  return Number.isFinite(fromNum) && Number.isFinite(toNum) && fromNum > toNum;
});

function updateField(key, value) {
  emit('update:modelValue', {
    ...props.modelValue,
    [key]: value
  });
}

function selectMode(mode) {
  if (props.modelValue.mode === mode) {
    if (props.hasPendingChanges) {
      emit('submit');
    }
    return;
  }
  const next = { ...props.modelValue, mode };
  emit('update:modelValue', next);
  emit('mode-change', mode);
}

function handleSubmit() {
  emit('submit');
}
</script>

<style scoped>
.ps-filters {
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.ps-filters__primary {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.ps-filters__advanced {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
  padding-top: 10px;
  border-top: 1px dashed var(--ps-border);
}

.ps-field {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.ps-field--grow {
  flex: 1 1 280px;
}

.ps-label {
  font-size: 12px;
  font-weight: 500;
  color: var(--ps-text-secondary);
}

.ps-input {
  width: 100%;
  padding: 8px 11px;
  font-size: 14px;
  color: var(--ps-text);
  background: var(--ps-surface);
  border: 1px solid var(--ps-border-strong);
  border-radius: var(--ps-radius-sm);
  outline: none;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}

.ps-input--query {
  padding: 9px 12px;
}

.ps-input:focus {
  border-color: var(--ps-primary);
  box-shadow: 0 0 0 3px rgba(29, 78, 216, 0.12);
}

.ps-input.is-warning {
  border-color: var(--ps-danger);
  background: var(--ps-danger-soft);
}

.ps-mode-group {
  display: inline-flex;
  border: 1px solid var(--ps-border-strong);
  border-radius: var(--ps-radius-sm);
  overflow: hidden;
  background: var(--ps-surface-subtle);
}

.ps-mode-btn {
  border: none;
  background: transparent;
  padding: 8px 12px;
  font-size: 13px;
  font-weight: 500;
  color: var(--ps-text-secondary);
  cursor: pointer;
}

.ps-mode-btn.is-active {
  background: var(--ps-surface);
  color: var(--ps-primary);
  font-weight: 600;
  box-shadow: inset 0 0 0 1px var(--ps-primary-border);
}

.ps-filters__hint {
  margin: 0;
  font-size: 12px;
  color: var(--ps-warning);
}

.ps-sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}

@media (max-width: 760px) {
  .ps-filters__advanced {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
