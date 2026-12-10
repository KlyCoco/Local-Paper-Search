<template>
  <div class="lw-list-meta">
    <span>
      第 <strong>{{ papers.page }}</strong> 页
      <span class="lw-dot">·</span>
      已选 <strong>{{ targets.length }}</strong> / {{ papers.items.length }} 篇
    </span>
    <span class="lw-inline-actions">
      <button class="lw-btn lw-btn--ghost lw-btn--sm" :disabled="busy || !papers.items.length"
              @click="selected = papers.items.map(p => p.paper_id)">全选当前页</button>
      <button class="lw-btn lw-btn--ghost lw-btn--sm" :disabled="busy || !targets.length" @click="selected = []">取消选择</button>
    </span>
  </div>

  <div v-if="!papers.items.length" class="lw-empty" style="margin: 12px">
    <span class="lw-empty__icon"><LwIcon name="database" :size="19" /></span>
    <strong>没有符合条件的已入库文献</strong>
    <p>调整左侧分类、搜索关键词，或通过「导入文献」添加原件。</p>
  </div>

  <div v-else class="lw-rows">
    <div
      v-for="paper in papers.items"
      :key="paper.paper_id"
      class="lw-row"
      :class="{ 'is-open': paper.paper_id === selectedId }"
    >
      <div class="lw-row__check">
        <input
          v-model="selected"
          type="checkbox"
          :value="paper.paper_id"
          :disabled="busy"
          :aria-label="`选择文献 ${paper.title}`"
        >
      </div>
      <button type="button" class="lw-row__main" @click="$emit('open', paper)">
        <span class="lw-file-icon" :data-type="fileType(paper)">
          <LwIcon name="file-text" :size="15" />
        </span>
        <span class="lw-row__body">
          <span class="lw-row__title" :title="paper.title">{{ paper.title }}</span>
          <span class="lw-row__meta">
            <span class="lw-row__authors" :title="paper.authors?.join('、') || '作者未知'">
              {{ authorsLabel(paper) }}
            </span>
            <template v-if="paper.year"><span class="lw-dot">·</span><span>{{ paper.year }}</span></template>
            <template v-if="paper.page_count"><span class="lw-dot">·</span><span>{{ paper.page_count }} 页</span></template>
          </span>
          <span v-if="paper.keywords?.length" class="lw-row__tags">
            <span v-for="keyword in paper.keywords.slice(0, 3)" :key="keyword" class="lw-chip lw-chip--muted" :title="keyword">{{ keyword }}</span>
            <span v-if="paper.keywords.length > 3" class="lw-chip lw-chip--muted">+{{ paper.keywords.length - 3 }}</span>
          </span>
        </span>
      </button>
      <div class="lw-row__side">
        <span class="lw-badge lw-badge--neutral">V{{ paper.version }}</span>
        <RouterLink
          v-if="paper.has_preview"
          class="lw-row__quick"
          :to="paperRoute(paper.paper_id, paper.version)"
          :aria-label="`预览 ${paper.title}`"
          title="预览原文"
        ><LwIcon name="eye" :size="15" /></RouterLink>
        <RouterLink
          class="lw-row__quick lw-row__quick--text"
          :to="paperRoute(paper.paper_id)"
          title="打开完整详情"
        >详情</RouterLink>
      </div>
    </div>
  </div>

  <div v-if="targets.length" class="lw-batch" role="toolbar" aria-label="批量操作">
    <span class="lw-batch__count"><LwIcon name="check-circle" :size="15" />已选 {{ targets.length }} 篇</span>
    <input
      v-model="tagText"
      class="lw-input"
      placeholder="追加标签，分号分隔"
      :disabled="busy"
      aria-label="批量追加的标签"
    >
    <button class="lw-btn lw-btn--soft lw-btn--sm" :disabled="busy || !tags.length" @click="start('tags')">批量追加标签</button>
    <span class="lw-batch__spacer" />
    <button class="lw-btn lw-btn--danger lw-btn--sm" :disabled="busy" @click="start('trash')">批量移入回收站</button>
    <button class="lw-btn lw-btn--ghost lw-btn--sm" :disabled="busy" @click="selected = []">取消</button>
  </div>

  <section v-if="outcomes.length" class="lw-batch-result" aria-label="逐篇操作结果">
    <h3>{{ lastBatch?.kind === 'trash' ? '回收结果' : '标签追加结果' }}</h3>
    <p style="margin: 0" role="status">{{ summary }}</p>
    <ul>
      <li v-for="row in outcomes" :key="row.paper.paper_id">
        <span class="lw-badge" :class="statusClass(row.status)">{{ labels[row.status] }}</span>
        #{{ row.paper.paper_id }} {{ row.paper.title }} · {{ row.message }}
        <button
          v-if="['failed', 'unknown'].includes(row.status)"
          class="lw-btn lw-btn--ghost lw-btn--sm"
          :disabled="busy"
          @click="retry(row.paper)"
        >重试此篇</button>
      </li>
    </ul>
  </section>

  <dialog ref="confirmDialog" class="lw lw-confirm-dialog" aria-labelledby="lw-batch-trash-heading">
    <div v-if="pending" class="lw-confirm-dialog__body" style="color: var(--lw-ink); font-family: var(--ps-font-sans)">
      <h2 id="lw-batch-trash-heading">确认回收 {{ pending.papers.length }} 篇文献？</h2>
      <p>文件型文献若仍有其他有效记录引用，磁盘原件会保留。最后一个引用被回收时，系统核对版本和内容，再将原件移入 Windows 回收站。版本或原件冲突的文献将保留。</p>
      <ul style="margin: 0; padding-left: 18px; max-height: 220px; overflow-y: auto; font-size: 12.5px; color: var(--lw-ink-2)">
        <li v-for="paper in pending.papers" :key="paper.paper_id" style="margin-block: 4px">
          #{{ paper.paper_id }} {{ paper.title }} · V{{ paper.version }} ·
          {{ paper.file_url ? '按共享状态核对原件' : '仅回收库内记录，保留源文件' }} · {{ paper.source_path || paper.source_name }}
        </li>
      </ul>
      <div class="lw-confirm-dialog__actions">
        <button class="lw-btn" :disabled="busy" @click="closePending">取消回收</button>
        <button class="lw-btn lw-btn--fill-danger" :disabled="busy" @click="execute(pending)">确认移入回收站</button>
      </div>
    </div>
  </dialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import { batchAppendKeywords, batchTrashPapers } from '../api/library.js';
import LwIcon from './library/LwIcon.vue';

const props = defineProps({
  papers: { type: Object, required: true },
  busy: Boolean,
  paperRoute: { type: Function, required: true },
  run: { type: Function, required: true },
  refresh: { type: Function, required: true },
  selectedId: { type: Number, default: null }
});
const emit = defineEmits(['open', 'selection-change']);

const selected = ref([]);
const tagText = ref('');
const tags = computed(() => tagText.value.split(/[;；]/).map(tag => tag.trim()).filter(Boolean));
const targets = computed(() => props.papers.items.filter(paper => selected.value.includes(paper.paper_id)));
const pending = ref(null);
const outcomes = ref([]);
const lastBatch = ref(null);
const confirmDialog = ref(null);
const labels = { success: '成功', skipped: '跳过', failed: '失败', unknown: '待核实' };
const summary = computed(() => Object.entries(labels)
  .map(([status, label]) => [label, outcomes.value.filter(row => row.status === status).length])
  .filter(([label, count]) => label !== labels.unknown || count)
  .map(([label, count]) => label + ' ' + count).join(' · '));

watch(() => props.papers, () => {
  selected.value = [];
  pending.value = null;
  closePending();
}, { deep: false });
watch(selected, (value) => {
  pending.value = null;
  emit('selection-change', [...value]);
});

function fileType(paper) {
  const name = paper.source_name || '';
  const index = name.lastIndexOf('.');
  return index > -1 ? name.slice(index + 1).toLowerCase() : 'record';
}

function authorsLabel(paper) {
  const authors = paper.authors || [];
  if (!authors.length) return '作者未知';
  return authors.length > 3 ? `${authors.slice(0, 3).join('、')} 等 ${authors.length} 位` : authors.join('、');
}

function statusClass(status) {
  return { success: 'lw-badge--ok', skipped: 'lw-badge--neutral', failed: 'lw-badge--danger', unknown: 'lw-badge--warn' }[status];
}

function start(kind) {
  const batch = { kind, papers: [...targets.value], keywords: [...tags.value] };
  if (kind === 'trash') {
    pending.value = batch;
    if (typeof confirmDialog.value?.showModal === 'function') confirmDialog.value.showModal();
    else confirmDialog.value?.setAttribute('open', '');
  } else {
    execute(batch);
  }
}

function closePending() {
  pending.value = null;
  if (typeof confirmDialog.value?.close === 'function' && confirmDialog.value.open) confirmDialog.value.close();
}

function retry(paper) {
  const batch = { ...lastBatch.value, papers: [paper], retry: true };
  if (batch.kind === 'trash') {
    pending.value = batch;
    if (typeof confirmDialog.value?.showModal === 'function') confirmDialog.value.showModal();
    else confirmDialog.value?.setAttribute('open', '');
  } else {
    execute(batch);
  }
}

function execute(batch) {
  return props.run('正在处理选中的文献…', async () => {
    closePending();
    const trash = batch.kind === 'trash';
    let items;
    try {
      const response = trash
        ? await batchTrashPapers(batch.papers.map(p => ({ paper_id: p.paper_id, expected_version: p.version })))
        : await batchAppendKeywords(batch.papers.map(p => p.paper_id), batch.keywords);
      items = new Map(response.items.map(item => [item.paper_id, item]));
    } catch (error) {
      items = new Map(batch.papers.map(paper => [paper.paper_id, { status: 'unknown', message: error.message }]));
    }
    const rows = batch.papers.map(paper => ({
      paper, ...(items.get(paper.paper_id) || { status: 'unknown', message: '未收到此篇的结果' })
    }));
    if (batch.retry) {
      outcomes.value = outcomes.value.map(row => row.paper.paper_id === rows[0].paper.paper_id ? rows[0] : row);
    } else {
      lastBatch.value = batch;
      outcomes.value = rows;
    }
    selected.value = [];
    await props.refresh(trash);
  });
}
</script>
