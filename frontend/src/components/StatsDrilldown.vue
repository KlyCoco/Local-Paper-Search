<template>
  <Teleport to="body">
    <Transition name="stats-drawer" appear>
      <div class="stats-drawer ps-scope">
        <div class="stats-drawer__backdrop" aria-hidden="true" @click="emit('close')"></div>
        <aside class="stats-drawer__panel" role="dialog" aria-modal="true" aria-labelledby="stats-drawer-heading">
          <header class="stats-drawer__head">
            <div class="stats-drawer__eyebrow">{{ selection.label }} · 文献下钻</div>
            <h2 id="stats-drawer-heading" ref="heading" tabindex="-1">{{ selection.value }}{{ selection.relatedKeyword ? ` ↔ ${selection.relatedKeyword}` : '' }}</h2>
            <p class="stats-drawer__summary" role="status">
              <template v-if="loading">正在读取文献…</template>
              <template v-else-if="result">共 {{ result.total }} 篇相关文献</template>
              <template v-else>统计当前筛选结果</template>
            </p>
            <button class="stats-drawer__close" type="button" aria-label="关闭文献列表" @click="emit('close')">
              <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="none"
                stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
                <path d="M6 6l12 12M18 6L6 18" />
              </svg>
            </button>
          </header>

          <div class="stats-drawer__body">
            <p v-if="loading" class="stats-drawer__state">正在加载文献列表…</p>
            <div v-else-if="error" class="stats-drawer__state stats-drawer__state--error" role="alert">
              <span>{{ error }}</span>
              <button class="ps-btn ps-btn--sm" type="button" @click="retry++">重试</button>
            </div>
            <template v-else-if="result?.items.length">
              <ul class="drill-list">
                <li v-for="paper in result.items" :key="paper.paper_id">
                  <RouterLink class="drill-item" :to="{ name: 'paper', params: { paperId: paper.paper_id } }"
                    @click="emit('close')">
                    <span class="drill-item__title">{{ paper.title }}</span>
                    <span class="drill-item__meta">{{ paperMeta(paper) }}</span>
                    <span v-if="paper.keywords?.length" class="drill-item__tags">
                      <span v-for="keyword in paper.keywords.slice(0, 3)" :key="keyword">{{ keyword }}</span>
                    </span>
                  </RouterLink>
                </li>
              </ul>
              <SearchPagination v-model:page="page" :page-size="pageSize" :total="result.total"
                :page-size-options="[10, 20, 50]" @update:page-size="changePageSize" />
            </template>
            <p v-else class="stats-drawer__state">暂无匹配文献</p>
          </div>
        </aside>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { listPapers } from '../api/library.js';
import SearchPagination from './SearchPagination.vue';

const props = defineProps({ selection: { type: Object, required: true } });
const emit = defineEmits(['close']);
const heading = ref(null);
const page = ref(1);
const pageSize = ref(10);
const retry = ref(0);
const result = ref(null);
const loading = ref(false);
const error = ref('');
let previousFocus;
let previousOverflow;

function paperMeta(paper) {
  const authors = paper.authors?.length
    ? `${paper.authors.slice(0, 3).join('、')}${paper.authors.length > 3 ? ' 等' : ''}`
    : '作者未录入';
  return [paper.year ? `${paper.year} 年` : null, authors].filter(Boolean).join(' · ');
}

function onKeydown(event) {
  if (event.key === 'Escape') emit('close');
}

onMounted(() => {
  previousFocus = document.activeElement;
  previousOverflow = document.body.style.overflow;
  document.body.style.overflow = 'hidden';
  window.addEventListener('keydown', onKeydown);
  heading.value?.focus();
});

onBeforeUnmount(() => {
  document.body.style.overflow = previousOverflow;
  window.removeEventListener('keydown', onKeydown);
  previousFocus?.focus?.();
});

watch([() => props.selection, page, pageSize, retry], async ([selection, currentPage, size], _, onCleanup) => {
  const controller = new AbortController();
  onCleanup(() => controller.abort());
  loading.value = true;
  error.value = '';
  try {
    const query = { [selection.field]: selection.value, page: currentPage, page_size: size };
    if (selection.relatedKeyword) query.related_keyword = selection.relatedKeyword;
    const response = await listPapers(query, { signal: controller.signal });
    if (controller.signal.aborted) return;
    const lastPage = Math.max(1, Math.ceil(response.total / size));
    if (currentPage > lastPage) page.value = lastPage;
    result.value = response;
  } catch (failure) {
    if (!controller.signal.aborted) error.value = failure.message || '无法读取文献。';
  } finally {
    if (!controller.signal.aborted) loading.value = false;
  }
}, { immediate: true });

function changePageSize(size) {
  page.value = 1;
  pageSize.value = size;
}
</script>

<style scoped>
.stats-drawer { position: fixed; inset: 0; z-index: 60; }
.stats-drawer__backdrop {
  position: absolute; inset: 0; background: rgb(15 23 42 / 32%);
  backdrop-filter: blur(2px);
}
.stats-drawer__panel {
  position: absolute; top: 0; right: 0; bottom: 0;
  display: flex; flex-direction: column;
  width: min(460px, 94vw);
  background: #ffffff;
  border-left: 1px solid var(--ps-border);
  box-shadow: -18px 0 48px rgb(15 23 42 / 16%);
}
.stats-drawer__head {
  position: relative; padding: 22px 24px 16px;
  border-bottom: 1px solid var(--ps-border);
}
.stats-drawer__eyebrow { font-size: 12px; font-weight: 600; letter-spacing: 0.08em; color: #6366f1; }
.stats-drawer__head h2 {
  margin: 6px 26px 4px 0; font-size: 21px; line-height: 1.35; letter-spacing: -0.015em;
  overflow-wrap: anywhere;
}
.stats-drawer__head h2:focus { outline: none; }
.stats-drawer__summary { margin: 0; font-size: 12.5px; color: var(--ps-text-secondary); }
.stats-drawer__close {
  position: absolute; top: 18px; right: 18px;
  display: grid; place-items: center; width: 32px; height: 32px;
  border: 1px solid var(--ps-border); border-radius: 8px; background: #ffffff; color: #64748b;
  cursor: pointer; transition: background-color 0.15s ease, color 0.15s ease;
}
.stats-drawer__close:is(:hover, :focus-visible) { background: #f1f5f9; color: var(--ps-text); }
.stats-drawer__body { flex: 1; overflow-y: auto; padding: 16px 18px 24px; overscroll-behavior: contain; }
.stats-drawer__state {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  margin: 8px 0; padding: 16px; border-radius: 10px; background: #f8fafc;
  font-size: 13px; color: var(--ps-text-secondary);
}
.stats-drawer__state--error { color: #b91c1c; background: #fef2f2; }
.drill-list { margin: 0; padding: 0; list-style: none; display: grid; gap: 10px; }
.drill-item {
  display: grid; gap: 5px; padding: 13px 14px;
  border: 1px solid var(--ps-border); border-radius: 10px; background: #ffffff;
  color: inherit; text-decoration: none;
  transition: border-color 0.15s ease, background-color 0.15s ease, box-shadow 0.15s ease;
}
.drill-item:is(:hover, :focus-visible) {
  border-color: #c7d2fe; background: #fafaff; box-shadow: 0 3px 10px rgb(67 56 202 / 7%);
}
.drill-item__title { font-size: 14px; font-weight: 600; line-height: 1.45; color: var(--ps-text); }
.drill-item__meta { font-size: 12px; color: #64748b; }
.drill-item__tags { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 2px; }
.drill-item__tags span {
  padding: 1px 7px; border-radius: 999px; background: #eef2ff;
  font-size: 12px; color: #4338ca;
}
.stats-drawer :deep(.ps-pagination) { margin-top: 6px; }
.stats-drawer :deep(.ps-pagination__controls) { gap: 5px; }
.stats-drawer :deep(.ps-pagination__size) { margin-left: 2px; }
.stats-drawer-enter-active, .stats-drawer-leave-active { transition: opacity 0.2s ease; }
.stats-drawer-enter-active .stats-drawer__panel,
.stats-drawer-leave-active .stats-drawer__panel { transition: transform 0.24s cubic-bezier(0.22, 1, 0.36, 1); }
.stats-drawer-enter-from, .stats-drawer-leave-to { opacity: 0; }
.stats-drawer-enter-from .stats-drawer__panel,
.stats-drawer-leave-to .stats-drawer__panel { transform: translateX(100%); }
@media (prefers-reduced-motion: reduce) {
  .stats-drawer-enter-active, .stats-drawer-leave-active,
  .stats-drawer-enter-active .stats-drawer__panel, .stats-drawer-leave-active .stats-drawer__panel { transition: none; }
}
</style>
