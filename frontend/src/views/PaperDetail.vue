<template>
  <div class="lw lw-page lw-detail-page">
    <nav class="lw-breadcrumb" aria-label="面包屑">
      <RouterLink :to="{ name: 'library' }"><LwIcon name="arrow-left" :size="14" />文献库</RouterLink>
      <LwIcon name="chevron-right" :size="13" />
      <span>{{ paper ? `文献 #${paper.paper_id}` : '文献详情' }}</span>
    </nav>

    <div v-if="loading" class="lw-detail-hero" aria-busy="true">
      <div class="lw-skeleton" style="height: 12px; width: 18%" />
      <div class="lw-skeleton" style="height: 30px; width: 86%" />
      <div class="lw-skeleton" style="height: 14px; width: 54%" />
      <div class="lw-skeleton" style="height: 34px; width: 320px; margin-top: 6px" />
    </div>

    <div v-else-if="error" class="lw-status lw-status--danger" role="alert">
      <LwIcon name="alert" :size="16" />
      <span style="flex: 1 1 auto">{{ error }}</span>
      <button class="lw-btn lw-btn--sm" @click="reload++">重试</button>
    </div>

    <template v-else-if="paper">
      <header class="lw-detail-hero">
        <div class="lw-detail-hero__top">
          <div class="lw-chip-row">
            <span class="lw-badge lw-badge--accent">当前版本 V{{ paper.version }}</span>
            <span class="lw-badge">{{ fileType }} 文件</span>
            <span v-if="paper.arxiv" class="lw-badge">arXiv</span>
            <span v-if="paper.text_status !== 'ready'" class="lw-badge lw-badge--warn">仅元数据</span>
          </div>
          <div class="lw-detail-hero__actions">
            <RouterLink v-if="paper.page_count > 0" class="lw-btn lw-btn--primary" :to="readerRoute(paper.version, 1)">
              <LwIcon name="book-open" :size="15" />阅读原文
            </RouterLink>
            <a v-if="resolveLibraryLink(paper.file_url)" class="lw-btn" :href="resolveLibraryLink(paper.file_url)">
              <LwIcon name="download" :size="15" />下载当前原件
            </a>
            <button class="lw-btn" :disabled="saving" @click="startEdit">
              <LwIcon name="file-text" :size="15" />编辑元数据
            </button>
            <button class="lw-btn lw-btn--danger" :disabled="saving" @click="confirmDialog.showModal()">
              <LwIcon name="trash" :size="15" />移入回收站
            </button>
          </div>
        </div>
        <div>
          <p class="lw-eyebrow" style="margin-bottom: 4px">文献详情</p>
          <h1>{{ paper.title }}</h1>
          <MetadataSource :source="paper.metadata_sources?.title" />
        </div>
        <div class="lw-detail-hero__meta">
          <span><LwIcon name="user" :size="14" /> {{ paper.authors.join('、') || '作者未填写' }}</span>
          <span class="lw-dot">·</span>
          <span><LwIcon name="calendar" :size="14" /> {{ paper.year ?? '年份未知' }}</span>
          <span class="lw-dot">·</span>
          <span><LwIcon name="file" :size="14" /> {{ paper.source_name }}</span>
          <span class="lw-dot">·</span>
          <span><LwIcon name="layers" :size="14" /> 共 {{ paper.version_count }} 版</span>
        </div>
      </header>

      <p v-if="saveNotice" class="lw-status lw-status--ok" role="status">
        <LwIcon name="check-circle" :size="15" />{{ saveNotice }}
      </p>

      <form v-if="draft" class="lw-detail-card lw-edit-form" @submit.prevent="saveMetadata">
        <h2 style="margin: 0; font-size: 15px">编辑元数据</h2>
        <label class="lw-field">标题<input v-model="draft.title" class="lw-input" required :disabled="saving"></label>
        <div class="lw-edit-grid">
          <label class="lw-field">作者（每行一位）<textarea v-model="draft.authors" rows="3" :disabled="saving" /></label>
          <label class="lw-field">关键词（每行一个）<textarea v-model="draft.keywords" rows="3" :disabled="saving" /></label>
        </div>
        <label class="lw-field lw-edit-year">年份<input v-model="draft.year" class="lw-input" type="number" min="1" max="9999" step="1" :disabled="saving"></label>
        <label class="lw-field">摘要<textarea v-model="draft.abstract" rows="5" :disabled="saving" /></label>
        <p v-if="saveError" class="lw-status lw-status--danger" role="alert">
          <LwIcon name="alert" :size="15" />{{ saveError }}
        </p>
        <div class="lw-inline-actions">
          <button class="lw-btn lw-btn--primary" :disabled="saving">{{ saving ? '正在保存…' : '保存元数据' }}</button>
          <button type="button" class="lw-btn" :disabled="saving" @click="draft = null">取消编辑</button>
        </div>
      </form>

      <dialog ref="confirmDialog" class="lw lw-confirm-dialog" aria-labelledby="delete-heading" @cancel="blockCancel" @close="deleteError = ''">
        <div class="lw-confirm-dialog__body" style="color: var(--lw-ink); font-family: var(--ps-font-sans)">
          <h2 id="delete-heading">移入回收站</h2>
          <p>《{{ paper.title }}》 · 当前版本 V{{ paper.version }}</p>
          <div class="lw-path-box"><strong>源路径</strong>{{ paper.source_path || '无独立源路径（结构化记录）' }}</div>
          <p>{{ paper.file_url ? '文献及历史版本将移入平台回收站。其他有效文献共用此原件时保留磁盘文件，最后一篇回收时原件移入 Windows 回收站。' : '仅回收这条文献记录，批量源文件保留。' }}</p>
          <p v-if="deleteError" class="lw-status lw-status--danger" role="alert">{{ deleteError }}</p>
          <div class="lw-confirm-dialog__actions">
            <button class="lw-btn" autofocus :disabled="deleting" @click="confirmDialog.close()">取消</button>
            <button class="lw-btn lw-btn--fill-danger" :disabled="deleting" @click="moveToTrash">
              {{ deleting ? '正在移入…' : '确认移入回收站' }}
            </button>
          </div>
        </div>
      </dialog>

      <PaperReader v-if="reader" :key="paperId" :reader="reader" :title="paper.title"
                  @navigate="(page) => router.replace(readerRoute(reader.version, page, reader.kind))" />
      <p v-else-if="route.query.preview" class="lw-status lw-status--danger" role="alert">
        <LwIcon name="alert" :size="15" />此预览不可用。请打开当前版本，或从检索结果重新定位。
      </p>

      <p v-if="pageWarnings.length" class="lw-status lw-status--warn" role="status">
        <LwIcon name="warning" :size="15" />
        V{{ reader?.version ?? paper.version }} 部分页面未提取正文。{{ pageWarnings.join('；') }}
      </p>

      <div class="lw-detail-layout">
        <main class="lw-detail-main">
          <section class="lw-detail-card" aria-labelledby="metadata-heading">
            <h2 id="metadata-heading"><LwIcon name="database" :size="16" />文献资料</h2>

            <dl class="lw-meta-grid">
              <div class="lw-meta-grid__cell lw-meta-grid__cell--wide">
                <dt>作者</dt>
                <dd>{{ paper.authors.join('、') || '未填写' }}<MetadataSource :source="paper.metadata_sources?.authors" /></dd>
              </div>
              <div class="lw-meta-grid__cell">
                <dt>年份</dt>
                <dd>{{ paper.year ?? '未填写' }}<MetadataSource :source="paper.metadata_sources?.year" /></dd>
              </div>
              <div class="lw-meta-grid__cell">
                <dt>来源</dt>
                <dd>{{ paper.source_name || '未填写' }}</dd>
              </div>
              <template v-if="paper.arxiv">
                <div class="lw-meta-grid__cell">
                  <dt>arXiv</dt>
                  <dd>{{ paper.arxiv.identifier }}</dd>
                </div>
                <div class="lw-meta-grid__cell">
                  <dt>DOI</dt>
                  <dd>{{ paper.arxiv.doi || paper.arxiv.arxiv_doi || '未填写' }}</dd>
                </div>
              </template>
              <div class="lw-meta-grid__cell lw-meta-grid__cell--wide">
                <dt>关键词</dt>
                <dd>
                  <div v-if="paper.keywords.length" class="lw-chip-row">
                    <span v-for="(keyword, index) in paper.keywords" :key="index" class="lw-chip lw-chip--accent">{{ keyword }}</span>
                  </div>
                  <template v-else>未填写</template>
                  <MetadataSource :source="paper.metadata_sources?.keywords" />
                </dd>
              </div>
            </dl>

            <h3 class="lw-section-title" style="margin-top: 16px">摘要</h3>
            <p class="lw-detail-abstract" style="margin-top: 6px">{{ paper.abstract || '暂无摘要' }}</p>
            <MetadataSource :source="paper.metadata_sources?.abstract" />
          </section>

          <RelatedPapers :key="relatedRevision" :paper-id="paperId" @select-paper="openRelated" />
        </main>

        <aside class="lw-detail-side">
          <section class="lw-detail-card" aria-labelledby="file-heading">
            <h2 id="file-heading"><LwIcon name="file" :size="16" />文件信息</h2>
            <dl class="lw-detail-list">
              <div class="lw-detail-list__row"><dt>当前版本</dt><dd>V{{ paper.version }} · 共 {{ paper.version_count }} 版</dd></div>
              <div class="lw-detail-list__row"><dt>页数</dt><dd>{{ paper.page_count ?? 0 }} 页</dd></div>
              <div class="lw-detail-list__row"><dt>正文</dt><dd>{{ paper.text_status === 'ready' ? '已提取' : '仅元数据' }}</dd></div>
              <div class="lw-detail-list__row"><dt>原件</dt><dd>{{ paper.source_name }}</dd></div>
              <div v-if="paper.source_path" class="lw-detail-list__row"><dt>路径</dt><dd>{{ paper.source_path }}</dd></div>
            </dl>
            <div class="lw-inline-actions" style="margin-top: 10px">
              <a v-if="resolveLibraryLink(paper.file_url)" class="lw-btn lw-btn--sm" :href="resolveLibraryLink(paper.file_url)">
                <LwIcon name="download" :size="14" />下载原件
              </a>
              <RouterLink v-if="paper.page_count > 0" class="lw-btn lw-btn--sm" :to="readerRoute(paper.version, 1)">
                <LwIcon name="book-open" :size="14" />打开阅读器
              </RouterLink>
            </div>
          </section>

          <section class="lw-detail-card" aria-labelledby="versions-heading">
            <h2 id="versions-heading"><LwIcon name="history" :size="16" />版本记录</h2>
            <ol class="lw-timeline">
              <li v-for="entry in versions" :key="entry.version" :class="{ 'is-current': entry.is_current }">
                <div class="lw-timeline__head">
                  <strong>V{{ entry.version }}</strong>
                  <span v-if="entry.is_current" class="lw-badge lw-badge--accent">当前版</span>
                  <span v-if="entry.arxiv_id" class="lw-badge">arXiv {{ entry.arxiv_id }}</span>
                </div>
                <time :datetime="entry.created_at">{{ formatLibraryDate(entry.created_at) }}</time>
                <div class="lw-timeline__actions">
                  <RouterLink v-if="entry.page_count" class="lw-btn lw-btn--ghost lw-btn--sm" :to="readerRoute(entry.version, 1)"
                              :aria-label="`预览 V${entry.version} 原件`">预览</RouterLink>
                  <a v-if="resolveLibraryLink(entry.file_url)" class="lw-btn lw-btn--ghost lw-btn--sm"
                     :href="resolveLibraryLink(entry.file_url)" :aria-label="`下载 V${entry.version} 原件`">下载原件</a>
                </div>
              </li>
            </ol>
          </section>
        </aside>
      </div>
    </template>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import RelatedPapers from '../components/RelatedPapers.vue';
import PaperReader from '../components/PaperReader.vue';
import MetadataSource from '../components/MetadataSource.vue';
import LwIcon from '../components/library/LwIcon.vue';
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

const fileType = computed(() => {
  const name = paper.value?.source_name || '';
  return name.includes('.') ? name.split('.').pop().toUpperCase() : '记录';
});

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
.lw-detail-hero__meta > span { display: inline-flex; align-items: center; gap: 4px; min-width: 0; }
.lw-detail-hero__meta > span:last-child { overflow-wrap: anywhere; }
:deep(.library-preview) { border-radius: var(--lw-radius); }
</style>
