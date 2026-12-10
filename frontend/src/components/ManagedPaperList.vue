<template>
  <div class="library-actions">
    <span role="status">第 {{ papers.page }} 页 · 已选 {{ targets.length }} / {{ papers.items.length }} 篇</span>
    <button class="ps-btn" :disabled="busy || !papers.items.length" @click="selected = papers.items.map(p => p.paper_id)">全选当前页</button>
    <button class="ps-btn" :disabled="busy || !targets.length" @click="selected = []">取消选择</button>
  </div>
  <p class="library-muted">仅操作当前页勾选的文献。翻页或重新筛选会清空选择。</p>
  <div class="library-actions">
    <label class="library-field">追加标签<input v-model="tagText" placeholder="多个标签用分号分隔" :disabled="busy"></label>
    <button class="ps-btn" :disabled="busy || !targets.length || !tags.length" @click="start('tags')">批量追加标签</button>
    <button class="ps-btn" :disabled="busy || !targets.length" @click="start('trash')">批量移入回收站</button>
  </div>
  <section v-if="pending" class="batch-panel" aria-label="确认批量回收">
    <h3>确认回收 {{ pending.papers.length }} 篇文献？</h3>
    <p>文件型文献若仍有其他有效记录引用，磁盘原件会保留。最后一个引用被回收时，系统核对版本和内容，再将原件移入 Windows 回收站。版本或原件冲突的文献将保留。</p>
    <ul><li v-for="paper in pending.papers" :key="paper.paper_id">
      #{{ paper.paper_id }} {{ paper.title }} · V{{ paper.version }} ·
      {{ paper.file_url ? '按共享状态核对原件' : '仅回收库内记录，保留源文件' }} · {{ paper.source_path || paper.source_name }}
    </li></ul>
    <div class="library-actions">
      <button class="ps-btn" :disabled="busy" @click="pending = null">取消回收</button>
      <button class="ps-btn ps-btn--primary" :disabled="busy" @click="execute(pending)">确认移入回收站</button>
    </div>
  </section>
  <section v-if="outcomes.length" class="batch-panel" aria-label="逐篇操作结果">
    <h3>{{ lastBatch.kind === 'trash' ? '回收结果' : '标签追加结果' }}</h3>
    <p role="status">{{ summary }}</p>
    <ul><li v-for="row in outcomes" :key="row.paper.paper_id">
      #{{ row.paper.paper_id }} {{ row.paper.title }} · {{ labels[row.status] }} · {{ row.message }}
      <button v-if="['failed', 'unknown'].includes(row.status)"
              class="ps-btn ps-btn--sm" :disabled="busy" @click="retry(row.paper)">重试此篇</button>
    </li></ul>
  </section>
  <p v-if="!papers.items.length" class="library-muted">没有符合条件的已入库文献。</p>
  <div v-if="papers.items.length" class="library-table-scroll">
    <table class="library-table paper-list">
      <colgroup><col class="paper-select-col"><col><col class="paper-version-col"><col class="paper-actions-col"></colgroup>
      <thead><tr><th scope="col">选择</th><th scope="col">文献</th><th scope="col">当前版本</th><th scope="col">操作</th></tr></thead>
      <tbody>
        <tr v-for="paper in papers.items" :key="paper.paper_id">
          <td><input v-model="selected" type="checkbox" :value="paper.paper_id" :disabled="busy"
                     :aria-label="'选择文献 ' + paper.title + ' #' + paper.paper_id"></td>
          <th scope="row">
            {{ paper.title }}
            <p v-if="paper.keywords?.length" class="paper-tags">{{ paper.keywords.join(' · ') }}</p>
            <p v-if="paper.authors.length" class="library-muted paper-authors">
              {{ paper.authors.slice(0, 3).join('、') }}{{ paper.authors.length > 3 ? ' 等...' : '' }}
            </p>
          </th>
          <td class="paper-version">V{{ paper.version }}<span class="library-muted"> · 共 {{ paper.version_count }} 版</span></td>
          <td>
            <div class="paper-actions">
              <RouterLink class="ps-btn ps-btn--sm" :to="paperRoute(paper.paper_id)">详情与版本</RouterLink>
              <RouterLink v-if="paper.has_preview" class="ps-btn ps-btn--sm" :to="paperRoute(paper.paper_id, paper.version)">预览原文</RouterLink>
            </div>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import { batchAppendKeywords, batchTrashPapers } from '../api/library.js';

const props = defineProps({
  papers: { type: Object, required: true }, busy: Boolean,
  paperRoute: { type: Function, required: true }, run: { type: Function, required: true },
  refresh: { type: Function, required: true }
});
const selected = ref([]);
const tagText = ref('');
const tags = computed(() => tagText.value.split(/[;；]/).map(tag => tag.trim()).filter(Boolean));
const targets = computed(() => props.papers.items.filter(paper => selected.value.includes(paper.paper_id)));
const pending = ref(null);
const outcomes = ref([]);
const lastBatch = ref(null);
const labels = { success: '成功', skipped: '跳过', failed: '失败', unknown: '待核实' };
const summary = computed(() => Object.entries(labels)
  .map(([status, label]) => [label, outcomes.value.filter(row => row.status === status).length])
  .filter(([label, count]) => label !== labels.unknown || count)
  .map(([label, count]) => label + ' ' + count).join(' · '));

watch(() => props.papers, () => { selected.value = []; });
watch(selected, () => { pending.value = null; });

function start(kind) {
  const batch = { kind, papers: [...targets.value], keywords: [...tags.value] };
  if (kind === 'trash') pending.value = batch;
  else execute(batch);
}

function retry(paper) {
  const batch = { ...lastBatch.value, papers: [paper], retry: true };
  if (batch.kind === 'trash') pending.value = batch;
  else execute(batch);
}

function execute(batch) {
  return props.run('正在处理选中的文献…', async () => {
    pending.value = null;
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

<style scoped>
.batch-panel { padding: 12px; border: 1px solid var(--ps-border); border-radius: var(--ps-radius-sm); overflow-wrap: anywhere; }
.batch-panel li { margin-block: 4px; }
.paper-select-col { width: 3.5rem; }
.paper-tags { font-size: 13px; font-weight: normal; margin: 3px 0; overflow-wrap: anywhere; }
.paper-list { min-width: 30rem; table-layout: fixed; }
.paper-list :is(th, td) { padding: 6px 10px; }
.paper-version-col { width: 8.5rem; }
.paper-actions-col { width: 13rem; }
.paper-version { white-space: nowrap; }
.paper-authors { margin: 2px 0 0; font-size: 13px; }
.paper-actions { display: flex; flex-wrap: nowrap; gap: 6px; white-space: nowrap; }
.paper-actions .ps-btn { min-height: 30px; text-decoration: none; }
</style>
