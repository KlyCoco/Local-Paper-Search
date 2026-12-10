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
          <button class="ps-btn ps-btn--primary" :disabled="saving">{{ saving ? '正在保存…' : '保存元数据' }}</button>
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

      <PaperReader v-if="reader" :key="paperId" :reader="reader" :title="paper.title"
                  @navigate="(page) => router.replace(readerRoute(reader.version, page, reader.kind))" />
      <p v-else-if="route.query.preview" class="ps-alert ps-alert--danger" role="alert">此预览不可用。请打开当前版本，或从检索结果重新定位。</p>

      <p v-if="pageWarnings.length" class="ps-alert" role="status">
        V{{ reader?.version ?? paper.version }} 部分页面未提取正文。{{ pageWarnings.join('；') }}
      </p>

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
              <dt>DOI</dt><dd>{{ paper.arxiv.doi || paper.arxiv.arxiv_doi || '未填写' }}</dd>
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
              <div class="version-meta">
                <strong>V{{ entry.version }}</strong>
                <span v-if="entry.is_current" class="ps-badge ps-badge--primary">当前版</span>
                <span v-if="entry.arxiv_id" class="ps-badge">arXiv {{ entry.arxiv_id }}</span>
                <time :datetime="entry.created_at">{{ formatLibraryDate(entry.created_at) }}</time>
              </div>
              <div class="version-actions">
                <RouterLink v-if="entry.page_count" :to="readerRoute(entry.version, 1)" class="version-action"
                            :aria-label="`打开阅读器，V${entry.version}`">
                  <svg class="version-action__icon" viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <path d="M2 3.5h4a2 2 0 0 1 2 2V13a1.5 1.5 0 0 0-1.5-1.5H2z" />
                    <path d="M14 3.5h-4a2 2 0 0 0-2 2V13a1.5 1.5 0 0 1 1.5-1.5H14z" />
                  </svg>
                  <span>打开阅读器</span>
                </RouterLink>
                <a v-if="resolveLibraryLink(entry.file_url)" :href="resolveLibraryLink(entry.file_url)" class="version-action"
                   :aria-label="`下载 V${entry.version} 原件`">
                  <svg class="version-action__icon" viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <path d="M8 2.5v7.5" />
                    <path d="M5 7.5 8 10.5l3-3" />
                    <path d="M2.5 12.5h11" />
                  </svg>
                  <span>下载原件</span>
                </a>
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
import PaperReader from '../components/PaperReader.vue';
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

const pageWarnings = computed(() => reader.value
  ? versions.value.find((entry) => entry.version === reader.value.version)?.page_warnings ?? []
  : paper.value?.page_warnings ?? []);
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

<style scoped>
.library-detail-grid {
  grid-template-columns: minmax(0, 1fr) minmax(240px, 310px);
  align-items: start;
}
.library-versions li {
  display: grid;
  justify-content: stretch;
  align-items: start;
  gap: 6px;
}
.version-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 2px 8px;
  margin-left: -6px;
}
.version-action {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: 28px;
  padding: 3px 6px;
  border: none;
  border-radius: var(--ps-radius-sm);
  background: transparent;
  color: var(--ps-text-secondary);
  font-size: 13px;
  font-weight: 500;
  line-height: 1.2;
  text-decoration: none;
  white-space: nowrap;
  transition: background-color 0.15s ease, color 0.15s ease;
}
.version-action:hover {
  background: var(--ps-primary-soft);
  color: var(--ps-primary);
}
.version-action__icon {
  flex: none;
}
@media (max-width: 760px) {
  .library-detail-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
