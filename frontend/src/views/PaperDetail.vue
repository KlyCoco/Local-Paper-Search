<template>
  <div class="library-page">
    <RouterLink class="library-back" :to="{ name: 'search' }">← 返回检索</RouterLink>
    <p v-if="loading" role="status">正在读取文献…</p>
    <div v-else-if="error" class="ps-alert ps-alert--danger" role="alert">
      <span>{{ error }}</span>
      <button class="ps-btn" @click="reload++">重试</button>
    </div>
    <template v-else-if="paper">
      <header class="library-title">
        <div>
          <p class="library-context">文献详情 <span>／</span> #{{ paper.paper_id }}</p>
          <h1>{{ paper.title }}</h1>
        </div>
        <a v-if="resolveLibraryLink(paper.file_url)" class="ps-btn" :href="resolveLibraryLink(paper.file_url)">下载当前原件</a>
      </header>

      <section v-if="hit" class="ps-card library-panel library-preview" aria-labelledby="preview-heading">
        <header class="library-section-head">
          <div>
            <h2 id="preview-heading">命中预览</h2>
            <p>V{{ hit.version }} · {{ hit.position }}</p>
          </div>
          <RouterLink class="ps-btn" :to="{ name: 'paper', params: { paperId } }">关闭预览</RouterLink>
        </header>
        <p v-if="previewError" class="ps-alert ps-alert--danger" role="alert">预览加载失败，请返回检索并重新打开定位。</p>
        <img v-else :key="hit.src" :src="hit.src" :alt="`${paper.title} V${hit.version} ${hit.position}`" @error="previewError = true">
      </section>
      <p v-else-if="route.query.preview" class="ps-alert ps-alert--danger" role="alert">该预览地址与文献不匹配，请从检索结果重新打开。</p>

      <div class="library-detail-grid">
        <section class="ps-card library-panel" aria-labelledby="metadata-heading">
          <h2 id="metadata-heading">文献资料</h2>
          <dl class="library-metadata">
            <dt>作者</dt><dd>{{ paper.authors.join('、') || '未填写' }}</dd>
            <dt>年份</dt><dd>{{ paper.year ?? '未填写' }}</dd>
            <dt>关键词</dt>
            <dd v-if="paper.keywords.length" class="library-keywords">
              <span v-for="(keyword, index) in paper.keywords" :key="index" class="ps-badge ps-badge--primary">{{ keyword }}</span>
            </dd>
            <dd v-else>未填写</dd>
            <dt>来源</dt><dd>{{ paper.source_name || '未填写' }}</dd>
          </dl>
          <h3>摘要</h3>
          <p class="library-abstract">{{ paper.abstract || '暂无摘要' }}</p>
        </section>
        <section class="ps-card library-panel" aria-labelledby="versions-heading">
          <h2 id="versions-heading">版本记录</h2>
          <p class="library-muted">当前版本 V{{ paper.version }} · 共 {{ paper.version_count }} 版</p>
          <ol class="library-versions">
            <li v-for="entry in versions" :key="entry.version">
              <div>
                <strong>V{{ entry.version }}</strong>
                <span v-if="entry.is_current" class="ps-badge ps-badge--primary">当前版</span>
                <time :datetime="entry.created_at">{{ formatDate(entry.created_at) }}</time>
              </div>
              <a v-if="resolveLibraryLink(entry.file_url)" :href="resolveLibraryLink(entry.file_url)" class="ps-btn"
                 :aria-label="`下载 V${entry.version} 原件`">下载原件</a>
            </li>
          </ol>
        </section>
      </div>
      <RelatedPapers :paper-id="paperId" @select-paper="openRelated" />
    </template>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import RelatedPapers from '../components/RelatedPapers.vue';
import { getPaper, getVersions, resolveLibraryLink } from '../api/library.js';
import { formatLocationLabel } from '../utils/location.js';

const props = defineProps({ paperId: { type: String, required: true } });
const route = useRoute();
const router = useRouter();
const paper = ref(null);
const versions = ref([]);
const loading = ref(false);
const error = ref('');
const reload = ref(0);
const previewError = ref(false);
const dateFormat = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'medium', timeStyle: 'short' });

const hit = computed(() => {
  const raw = route.query.preview;
  if (typeof raw !== 'string') return null;
  const parts = /^\/api\/v1\/papers\/(\d+)\/versions\/([1-9]\d*)\/preview\?page=([1-9]\d*)$/.exec(raw);
  if (!parts || parts[1] !== props.paperId) return null;
  const kind = route.query.kind;
  const location = ['pdf_page', 'slide', 'preview_page'].includes(kind) ? { kind, number: parts[3] } : null;
  return { src: resolveLibraryLink(raw), version: parts[2], position: formatLocationLabel(location, parts[3]) };
});

watch(hit, () => { previewError.value = false; });
watch([() => props.paperId, reload], async ([paperId], _, onCleanup) => {
  const controller = new AbortController();
  onCleanup(() => controller.abort());
  loading.value = true;
  error.value = '';
  paper.value = null;
  try {
    const options = { signal: controller.signal };
    const [record, history] = await Promise.all([getPaper(paperId, options), getVersions(paperId, options)]);
    if (controller.signal.aborted) return;
    paper.value = record;
    versions.value = history.items;
  } catch (failure) {
    if (!controller.signal.aborted) error.value = failure.message || '无法读取文献详情。';
  } finally {
    if (!controller.signal.aborted) loading.value = false;
  }
}, { immediate: true });

function formatDate(value) {
  const date = new Date(value);
  return value && !Number.isNaN(date.getTime()) ? dateFormat.format(date) : '日期未知';
}

function openRelated(record) {
  router.push({ name: 'paper', params: { paperId: record.paper_id } });
}
</script>
