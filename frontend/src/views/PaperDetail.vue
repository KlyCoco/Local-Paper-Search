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
          <MetadataSource :source="paper.metadata_sources?.title" />
        </div>
        <div class="library-actions">
          <RouterLink v-if="paper.page_count > 0" class="ps-btn ps-btn--primary" :to="readerRoute(paper.version, 1)">阅读原文</RouterLink>
          <a v-if="resolveLibraryLink(paper.file_url)" class="ps-btn" :href="resolveLibraryLink(paper.file_url)">下载当前原件</a>
          <button class="ps-btn" :disabled="saving" @click="startEdit">编辑元数据</button>
          <button class="ps-btn library-danger" :disabled="saving" @click="confirmDialog.showModal()">移入回收站</button>
        </div>
      </header>
      <p v-if="saveNotice" role="status">{{ saveNotice }}</p>

      <form v-if="draft" class="ps-card library-panel library-operation" @submit.prevent="saveMetadata">
        <h2>编辑元数据</h2>
        <label class="library-field">标题<input v-model="draft.title" required :disabled="saving"></label>
        <div class="library-fields">
          <label class="library-field">作者（每行一位）<textarea v-model="draft.authors" rows="3" :disabled="saving"></textarea></label>
          <label class="library-field">关键词（每行一个）<textarea v-model="draft.keywords" rows="3" :disabled="saving"></textarea></label>
        </div>
        <label class="library-field library-year">年份<input v-model="draft.year" type="number" min="1" max="9999" step="1" :disabled="saving"></label>
        <label class="library-field">摘要<textarea v-model="draft.abstract" rows="5" :disabled="saving"></textarea></label>
        <p v-if="saveError" class="ps-alert ps-alert--danger" role="alert">{{ saveError }}</p>
        <div class="library-actions">
          <button class="ps-btn ps-btn--primary" :disabled="saving">保存元数据</button>
          <button type="button" class="ps-btn" :disabled="saving" @click="draft = null">取消编辑</button>
        </div>
      </form>

      <dialog ref="confirmDialog" class="library-confirm" aria-labelledby="delete-heading" @cancel="blockCancel" @close="deleteError = ''">
        <div class="library-operation">
          <h2 id="delete-heading">移入回收站</h2>
          <p>《{{ paper.title }}》 · 当前版本 V{{ paper.version }}</p>
          <div class="library-path"><strong>源路径</strong><br>{{ paper.source_path || '无独立源路径（结构化记录）' }}</div>
          <p class="library-muted">{{ paper.file_url ? '文献及历史版本将移入平台回收站。其他有效文献共用此原件时保留磁盘文件，最后一篇回收时原件移入 Windows 回收站。' : '仅回收这条文献记录，批量源文件保留。' }}</p>
          <p v-if="deleteError" class="ps-alert ps-alert--danger" role="alert">{{ deleteError }}</p>
          <div class="library-actions">
            <button class="ps-btn" autofocus :disabled="deleting" @click="confirmDialog.close()">取消</button>
            <button class="ps-btn library-danger-fill" :disabled="deleting" @click="moveToTrash">
              {{ deleting ? '正在移入…' : '确认移入回收站' }}
            </button>
          </div>
        </div>
      </dialog>

      <section v-if="reader" ref="previewPanel" class="ps-card library-panel library-preview" aria-labelledby="preview-heading">
        <header class="library-section-head library-reader-toolbar">
          <div>
            <h2 id="preview-heading">{{ reader.kind ? '命中预览' : '原文阅读' }}</h2>
            <p role="status">V{{ reader.version }} · {{ reader.position }} / 共 {{ reader.pageCount }} 页</p>
          </div>
          <div class="library-actions" role="group" aria-label="原文翻页">
            <button class="ps-btn" :disabled="reader.page <= 1" @click="turnPage(-1)">上一页</button>
            <button class="ps-btn" :disabled="reader.page >= reader.pageCount" @click="turnPage(1)">下一页</button>
            <RouterLink class="ps-btn" :to="{ name: 'paper', params: { paperId } }">关闭预览</RouterLink>
          </div>
        </header>
        <div v-if="previewError" class="ps-alert ps-alert--danger" role="alert">
          <span>此页预览加载失败。</span>
          <button class="ps-btn" @click="previewError = false">重新加载</button>
        </div>
        <img v-else :key="reader.src" :src="reader.src" :alt="`${paper.title} V${reader.version} ${reader.position}`" @error="previewError = true">
      </section>
      <p v-else-if="route.query.preview" class="ps-alert ps-alert--danger" role="alert">此预览不可用。请打开当前版本，或从检索结果重新定位。</p>

      <div class="library-detail-grid">
        <section class="ps-card library-panel" aria-labelledby="metadata-heading">
          <h2 id="metadata-heading">文献资料</h2>
          <dl class="library-metadata">
            <dt>作者</dt><dd>{{ paper.authors.join('、') || '未填写' }}<MetadataSource :source="paper.metadata_sources?.authors" /></dd>
            <dt>年份</dt><dd>{{ paper.year ?? '未填写' }}<MetadataSource :source="paper.metadata_sources?.year" /></dd>
            <dt>关键词</dt>
            <dd>
              <div v-if="paper.keywords.length" class="library-keywords">
                <span v-for="(keyword, index) in paper.keywords" :key="index" class="ps-badge ps-badge--primary">{{ keyword }}</span>
              </div>
              <template v-else>未填写</template>
              <MetadataSource :source="paper.metadata_sources?.keywords" />
            </dd>
            <dt>来源</dt><dd>{{ paper.source_name || '未填写' }}</dd>
            <template v-if="paper.arxiv">
              <dt>arXiv</dt><dd>{{ paper.arxiv.identifier }}</dd>
              <dt>DOI</dt><dd>{{ paper.arxiv.doi || paper.arxiv.arxiv_doi }}</dd>
            </template>
          </dl>
          <h3>摘要</h3>
          <p class="library-abstract">{{ paper.abstract || '暂无摘要' }}</p>
          <MetadataSource :source="paper.metadata_sources?.abstract" />
        </section>
        <section class="ps-card library-panel" aria-labelledby="versions-heading">
          <h2 id="versions-heading">版本记录</h2>
          <p class="library-muted">当前版本 V{{ paper.version }} · 共 {{ paper.version_count }} 版</p>
          <ol class="library-versions">
            <li v-for="entry in versions" :key="entry.version">
              <div>
                <strong>V{{ entry.version }}</strong>
                <span v-if="entry.is_current" class="ps-badge ps-badge--primary">当前版</span>
                <span v-if="entry.arxiv_id" class="ps-badge">arXiv {{ entry.arxiv_id }}</span>
                <time :datetime="entry.created_at">{{ formatLibraryDate(entry.created_at) }}</time>
              </div>
              <div class="library-actions">
                <RouterLink v-if="entry.page_count" :to="readerRoute(entry.version, 1)" class="ps-btn"
                            :aria-label="`预览 V${entry.version} 原件`">预览</RouterLink>
                <a v-if="resolveLibraryLink(entry.file_url)" :href="resolveLibraryLink(entry.file_url)" class="ps-btn"
                   :aria-label="`下载 V${entry.version} 原件`">下载原件</a>
              </div>
            </li>
          </ol>
        </section>
      </div>
      <RelatedPapers :key="relatedRevision" :paper-id="paperId" @select-paper="openRelated" />
    </template>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import RelatedPapers from '../components/RelatedPapers.vue';
import MetadataSource from '../components/MetadataSource.vue';
import { deletePaper, getPaper, getVersions, resolveLibraryLink, updatePaper } from '../api/library.js';
import { formatLocationLabel } from '../utils/location.js';
import { formatLibraryDate } from '../utils/library-date.js';

const props = defineProps({ paperId: { type: String, required: true } });
const route = useRoute();
const router = useRouter();
const paper = ref(null);
const versions = ref([]);
const loading = ref(false);
const error = ref('');
const reload = ref(0);
const previewError = ref(false);
const previewPanel = ref(null);
const draft = ref(null);
const saving = ref(false);
const saveNotice = ref('');
const saveError = ref('');
const relatedRevision = ref(0);
const confirmDialog = ref(null);
const deleting = ref(false);
const deleteError = ref('');

const reader = computed(() => {
  const raw = route.query.preview;
  if (typeof raw !== 'string') return null;
  const parts = /^\/api\/v1\/papers\/(\d+)\/versions\/([1-9]\d*)\/preview\?page=([1-9]\d*)$/.exec(raw);
  if (!parts || parts[1] !== props.paperId) return null;
  const version = Number(parts[2]);
  const page = Number(parts[3]);
  const pageCount = versions.value.find((entry) => entry.version === version)?.page_count ?? 0;
  if (!Number.isSafeInteger(page) || page > pageCount) return null;
  const kind = ['pdf_page', 'slide', 'preview_page'].includes(route.query.kind) ? route.query.kind : null;
  const position = formatLocationLabel(kind && { kind, number: page }, page);
  return { src: resolveLibraryLink(raw), version, page, pageCount, kind, position };
});

watch(reader, () => { previewError.value = false; });
watch([() => props.paperId, reload], async ([paperId], _, onCleanup) => {
  const controller = new AbortController();
  onCleanup(() => controller.abort());
  loading.value = true;
  error.value = '';
  paper.value = null;
  versions.value = [];
  draft.value = null;
  saveError.value = '';
  saveNotice.value = '';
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

function readerRoute(version, page, kind) {
  return {
    name: 'paper', params: { paperId: props.paperId },
    query: { preview: `/api/v1/papers/${props.paperId}/versions/${version}/preview?page=${page}`, kind: kind || undefined }
  };
}

async function turnPage(offset) {
  const { version, page, pageCount, kind } = reader.value;
  const next = page + offset;
  if (next < 1 || next > pageCount) return;
  await router.replace(readerRoute(version, next, kind));
  previewPanel.value?.scrollIntoView?.({ block: 'start' });
}

function startEdit() {
  const record = paper.value;
  saveNotice.value = '';
  saveError.value = '';
  draft.value = {
    title: record.title, authors: record.authors.join('\n'), keywords: record.keywords.join('\n'),
    year: record.year ?? '', abstract: record.abstract ?? ''
  };
}

async function saveMetadata() {
  if (saving.value || deleting.value) return;
  const paperId = props.paperId;
  const { title, authors, keywords, year, abstract } = draft.value;
  const lines = (value) => value.split('\n').map((part) => part.trim()).filter(Boolean);
  const edited = {
    title: title.trim(), authors: lines(authors), keywords: lines(keywords),
    year: year === '' ? null : Number(year), abstract
  };
  const patch = Object.fromEntries(Object.entries(edited).filter(
    ([field, value]) => JSON.stringify(value) !== JSON.stringify(paper.value[field])
  ));
  if (!Object.keys(patch).length) {
    draft.value = null;
    return;
  }
  saving.value = true;
  saveError.value = '';
  try {
    const saved = await updatePaper(paperId, patch);
    if (props.paperId !== paperId || !paper.value) return;
    paper.value = saved;
    draft.value = null;
    saveNotice.value = '元数据已保存。';
    relatedRevision.value++;
  } catch (failure) {
    if (props.paperId === paperId) saveError.value = failure.message;
  } finally {
    saving.value = false;
  }
}

function blockCancel(event) {
  if (deleting.value) event.preventDefault();
}

async function moveToTrash() {
  if (deleting.value || saving.value) return;
  const paperId = props.paperId;
  deleting.value = true;
  deleteError.value = '';
  try {
    await deletePaper(paperId, paper.value.version);
    if (props.paperId !== paperId || route.name !== 'paper') return;
    confirmDialog.value?.close();
    await router.push({ name: 'trash' });
  } catch (failure) {
    if (props.paperId === paperId) deleteError.value = failure.message;
  } finally {
    deleting.value = false;
  }
}

function openRelated(record) {
  router.push({ name: 'paper', params: { paperId: record.paper_id } });
}
</script>
