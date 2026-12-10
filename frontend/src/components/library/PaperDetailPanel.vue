<template>
  <aside class="lw lw-inspector" aria-label="文献详情面板">
    <header class="lw-inspector__head">
      <span>文献详情{{ paperId ? ` · #${paperId}` : '' }}</span>
      <button type="button" class="lw-btn lw-btn--ghost lw-btn--icon lw-btn--sm" aria-label="关闭详情面板" @click="$emit('close')">
        <LwIcon name="x" :size="15" />
      </button>
    </header>

    <div v-if="loading && !record" class="lw-inspector__body" aria-busy="true">
      <div class="lw-skeleton" style="height: 14px; width: 42%" />
      <div class="lw-skeleton" style="height: 20px; width: 94%" />
      <div class="lw-skeleton" style="height: 20px; width: 72%" />
      <div class="lw-skeleton" style="height: 12px; width: 58%" />
      <div class="lw-skeleton" style="height: 12px; width: 100%" />
      <div class="lw-skeleton" style="height: 12px; width: 100%" />
      <div class="lw-skeleton" style="height: 84px; width: 100%; margin-top: 6px" />
    </div>

    <div v-else-if="error && !record" class="lw-inspector__body">
      <p class="lw-status lw-status--danger" role="alert"><LwIcon name="alert" :size="15" />{{ error }}</p>
      <button type="button" class="lw-btn" @click="retry++">重新加载</button>
    </div>

    <div v-else-if="display" class="lw-inspector__body">
      <div>
        <h2 class="lw-inspector__title">{{ display.title }}</h2>
        <p class="lw-inspector__authors">{{ authorsLabel }}</p>
      </div>

      <div class="lw-inspector__meta">
        <span class="lw-badge lw-badge--accent">V{{ display.version }}</span>
        <span class="lw-badge">{{ fileType }} 文件</span>
        <span v-if="display.year" class="lw-badge">{{ display.year }}</span>
        <span v-if="display.page_count" class="lw-badge">{{ display.page_count }} 页</span>
      </div>

      <div class="lw-inspector__actions">
        <RouterLink class="lw-btn lw-btn--primary" :to="{ name: 'paper', params: { paperId } }">打开完整详情</RouterLink>
        <RouterLink v-if="display.page_count > 0" class="lw-btn" :to="previewRoute">阅读原文</RouterLink>
        <a v-if="downloadUrl" class="lw-btn" :href="downloadUrl">下载原件</a>
      </div>

      <section v-if="display.keywords?.length" aria-label="关键词">
        <h3 class="lw-section-title">关键词 <span>{{ display.keywords.length }} 个</span></h3>
        <div class="lw-chip-row" style="margin-top: 6px">
          <span v-for="keyword in display.keywords.slice(0, 8)" :key="keyword" class="lw-chip lw-chip--accent">{{ keyword }}</span>
        </div>
      </section>

      <section v-if="display.abstract" aria-label="摘要">
        <h3 class="lw-section-title">摘要</h3>
        <p class="lw-abstract" :class="{ 'is-clamped': !expanded }" style="margin-top: 6px">{{ display.abstract }}</p>
        <button v-if="display.abstract.length > 120" type="button" class="lw-expand" @click="expanded = !expanded">
          {{ expanded ? '收起摘要' : '展开完整摘要' }}
        </button>
      </section>

      <section aria-label="文件信息">
        <h3 class="lw-section-title">文件信息</h3>
        <dl class="lw-detail-list" style="margin-top: 6px">
          <div class="lw-detail-list__row"><dt>来源</dt><dd>{{ display.source_name || '结构化记录' }}</dd></div>
          <div v-if="display.source_path" class="lw-detail-list__row"><dt>路径</dt><dd>{{ display.source_path }}</dd></div>
          <div class="lw-detail-list__row"><dt>版本</dt><dd>共 {{ display.version_count || display.version }} 版 · 当前 V{{ display.version }}</dd></div>
          <div class="lw-detail-list__row"><dt>正文</dt><dd>{{ display.text_status === 'ready' ? '已提取' : '仅元数据' }}</dd></div>
        </dl>
      </section>

      <section aria-label="版本记录">
        <h3 class="lw-section-title">版本记录 <span>{{ versions.length }} 条</span></h3>
        <ol class="lw-version-list" style="margin-top: 2px">
          <li v-for="entry in versions.slice(0, 5)" :key="entry.version">
            <div>
              <strong>V{{ entry.version }}</strong>
              <span v-if="entry.is_current" class="lw-badge lw-badge--accent" style="margin-left: 5px">当前</span>
              <time :datetime="entry.created_at">{{ formatLibraryDate(entry.created_at) }}</time>
            </div>
            <RouterLink
              v-if="entry.page_count"
              class="lw-btn lw-btn--ghost lw-btn--sm"
              :to="{ name: 'paper', params: { paperId }, query: { preview: `/api/v1/papers/${paperId}/versions/${entry.version}/preview?page=1` } }"
            >预览</RouterLink>
          </li>
        </ol>
        <RouterLink v-if="versions.length" class="lw-link" style="font-size: 12px; display: inline-block; margin-top: 7px"
                    :to="{ name: 'paper', params: { paperId } }">查看完整版本与元数据</RouterLink>
      </section>

      <p v-if="error" class="lw-status lw-status--warn" role="status"><LwIcon name="warning" :size="15" />{{ error }}</p>
    </div>
  </aside>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import LwIcon from './LwIcon.vue';
import { getPaper, getVersions, resolveLibraryLink } from '../../api/library.js';
import { formatLibraryDate } from '../../utils/library-date.js';

const props = defineProps({
  paperId: { type: Number, required: true },
  paper: { type: Object, default: null }
});
defineEmits(['close']);

const record = ref(null);
const versions = ref([]);
const loading = ref(false);
const error = ref('');
const expanded = ref(false);
const retry = ref(0);

const display = computed(() => record.value || props.paper || null);
const authorsLabel = computed(() => {
  const authors = display.value?.authors || [];
  if (!authors.length) return '作者未知';
  return authors.length > 5 ? `${authors.slice(0, 5).join('、')} 等 ${authors.length} 位作者` : authors.join('、');
});
const fileType = computed(() => {
  const name = display.value?.source_name || '';
  const extension = name.includes('.') ? name.split('.').pop().toUpperCase() : '';
  return extension || '记录';
});
const downloadUrl = computed(() => resolveLibraryLink(display.value?.file_url));
const previewRoute = computed(() => ({
  name: 'paper',
  params: { paperId: props.paperId },
  query: { preview: `/api/v1/papers/${props.paperId}/versions/${display.value?.version || 1}/preview?page=1` }
}));

watch([() => props.paperId, retry], async ([paperId], _, onCleanup) => {
  const controller = new AbortController();
  onCleanup(() => controller.abort());
  record.value = null;
  versions.value = [];
  expanded.value = false;
  error.value = '';
  if (!paperId) return;
  loading.value = true;
  try {
    const options = { signal: controller.signal };
    const [detail, history] = await Promise.all([getPaper(paperId, options), getVersions(paperId, options)]);
    if (controller.signal.aborted) return;
    record.value = detail;
    versions.value = history.items || [];
  } catch (failure) {
    if (!controller.signal.aborted) error.value = failure.message || '无法读取文献详情';
  } finally {
    if (!controller.signal.aborted) loading.value = false;
  }
}, { immediate: true });
</script>
