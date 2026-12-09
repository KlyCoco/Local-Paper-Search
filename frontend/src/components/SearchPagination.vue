<template>
  <nav
    v-if="total > 0"
    class="ps-pagination"
    aria-label="搜索结果分页"
    data-test="search-pagination"
  >
    <div class="ps-pagination__summary ps-tabular">
      共 <strong>{{ total }}</strong> 条 · 第 <strong>{{ page }}</strong> / {{ totalPages }} 页
    </div>

    <div class="ps-pagination__controls">
      <button
        type="button"
        class="ps-btn ps-btn--sm"
        :disabled="disabled || page <= 1"
        data-test="page-prev"
        @click="$emit('update:page', page - 1)"
      >
        上一页
      </button>

      <template v-for="entry in visiblePages" :key="entry.key">
        <span v-if="entry.ellipsis" class="ps-pagination__ellipsis" aria-hidden="true">…</span>
        <button
          v-else
          type="button"
          class="ps-btn ps-btn--sm ps-tabular"
          :class="{ 'ps-btn--primary': entry.num === page }"
          :aria-current="entry.num === page ? 'page' : undefined"
          :disabled="disabled || entry.num === page"
          :data-test="`page-num-${entry.num}`"
          @click="$emit('update:page', entry.num)"
        >
          {{ entry.num }}
        </button>
      </template>

      <button
        type="button"
        class="ps-btn ps-btn--sm"
        :disabled="disabled || page >= totalPages"
        data-test="page-next"
        @click="$emit('update:page', page + 1)"
      >
        下一页
      </button>

      <label class="ps-pagination__size">
        <span>每页</span>
        <select
          class="ps-select ps-tabular"
          :value="pageSize"
          :disabled="disabled"
          data-test="page-size-select"
          @change="$emit('update:pageSize', Number($event.target.value))"
        >
          <option v-for="size in pageSizeOptions" :key="size" :value="size">
            {{ size }} 条
          </option>
        </select>
      </label>
    </div>
  </nav>
</template>

<script setup>
import { computed } from 'vue';

const props = defineProps({
  total: {
    type: Number,
    required: true
  },
  page: {
    type: Number,
    required: true
  },
  pageSize: {
    type: Number,
    default: 20
  },
  pageSizeOptions: {
    type: Array,
    default: () => [10, 20, 50, 100]
  },
  disabled: {
    type: Boolean,
    default: false
  }
});

defineEmits(['update:page', 'update:pageSize']);

const totalPages = computed(() => Math.max(1, Math.ceil(props.total / Math.max(1, props.pageSize))));

const visiblePages = computed(() => {
  const count = totalPages.value;
  const current = props.page;
  const pages = new Set([1, count]);

  for (let p = current - 1; p <= current + 1; p += 1) {
    if (p >= 1 && p <= count) pages.add(p);
  }

  const sorted = Array.from(pages).sort((a, b) => a - b);
  const result = [];
  for (let i = 0; i < sorted.length; i += 1) {
    if (i > 0 && sorted[i] - sorted[i - 1] > 1) {
      result.push({ key: `e-${sorted[i - 1]}`, ellipsis: true });
    }
    result.push({ key: `p-${sorted[i]}`, num: sorted[i], ellipsis: false });
  }
  return result;
});
</script>

<style scoped>
.ps-pagination {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 0;
}

.ps-pagination__summary {
  font-size: 13px;
  color: var(--ps-text-secondary);
}

.ps-pagination__controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.ps-pagination__ellipsis {
  padding: 0 4px;
  color: var(--ps-text-muted);
}

.ps-pagination__size {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-left: 8px;
  font-size: 13px;
  color: var(--ps-text-secondary);
}

.ps-select {
  padding: 5px 8px;
  font-size: 13px;
  border: 1px solid var(--ps-border-strong);
  border-radius: var(--ps-radius-sm);
  background: var(--ps-surface);
  color: var(--ps-text);
}
</style>
