<template>
  <div class="library-page">
    <header class="library-title">
      <h1>文献管理</h1>
      <RouterLink class="ps-btn" :to="{ name: 'trash' }">打开回收站</RouterLink>
    </header>
    <section class="ps-card library-panel library-operation">
      <h2>资料目录</h2>
      <p v-if="folder" class="library-path">{{ folder.display_path }}</p>
      <p v-else class="library-muted">绑定本机资料目录后，可选择其中的原件或同步已入库文件。</p>
      <div class="library-actions">
        <button class="ps-btn ps-btn--primary" :disabled="!!busy" @click="chooseFolder">
          {{ folder ? '更换资料目录' : '绑定资料目录' }}
        </button>
        <button v-if="folder" class="ps-btn" :disabled="!!busy" @click="run('正在读取文件…', readFiles)">刷新文件列表</button>
        <button v-if="folder" class="ps-btn" :disabled="!!busy" @click="synchronize">同步目录</button>
      </div>
      <p v-if="busy || notice" class="library-muted" role="status">{{ busy || notice }}</p>
      <p v-if="error" class="ps-alert ps-alert--danger" role="alert">{{ error }}</p>
      <div v-if="syncFailures.length" class="ps-alert ps-alert--danger" role="alert">
        同步部分失败，以下原件已保留旧版。
        <ul><li v-for="item in syncFailures" :key="item.paper_id">
          <RouterLink :to="paperRoute(item.paper_id)">{{ item.source_path || item.source_name }}</RouterLink>
          · 保留 V{{ item.version }} · {{ item.message }}
        </li></ul>
      </div>
    </section>
    <section v-if="folder" class="ps-card library-panel library-operation">
      <header class="library-section-head">
        <h2>选择导入文件</h2>
        <button v-if="selectableFiles.length && selected.length" class="ps-btn ps-btn--primary" :disabled="!!busy" @click="importSelected">
          导入所选文件（{{ selected.length }}）
        </button>
      </header>
      <div class="library-drop" :class="{ 'is-dragging': dragging }" @dragover.prevent="dragging = true"
           @dragleave.self="dragging = false" @drop.prevent="dropFiles">
        <div>
          <strong>拖入一个或多个文件</strong>
          <p class="library-muted">添加的文件将复制到当前资料目录。</p>
        </div>
        <input ref="filePicker" type="file" multiple hidden :disabled="!!busy" @change="pickFiles">
        <button type="button" class="ps-btn ps-btn--primary" :disabled="!!busy" @click="filePicker?.click()">添加文献</button>
      </div>
      <div v-if="progress" class="library-import-progress" role="status">
        <progress :value="progress.done" :max="progress.total" aria-label="导入进度"></progress>
        <p>{{ progress.current ? `正在处理 ${progress.current} · ` : '' }}{{ progress.done }} / {{ progress.total }} 个文件</p>
        <p class="library-muted">成功 {{ progress.imported + progress.versioned }} · 跳过 {{ progress.skipped }} · 已保留 {{ progress.retained ?? 0 }} · 失败 {{ progress.failed }} 条</p>
        <ul v-if="retainedNotices.length"><li v-for="(item, index) in retainedNotices" :key="index">
          {{ item.relative_path || item.source_name }} · {{ item.message }}
        </li></ul>
      </div>
      <label class="library-field file-filter">文件状态
        <select v-model="fileFilter" class="ps-btn">
          <option value="">全部文件</option>
          <option v-for="(label, state) in fileStates" :key="state" :value="state">{{ label }}</option>
        </select>
      </label>
      <div v-if="selectableFiles.length" class="library-actions">
        <button type="button" class="ps-btn" :disabled="!!busy" @click="selectVisible">全选当前列表</button>
        <button type="button" class="ps-btn" :disabled="!!busy || !selected.length" @click="selected = []">取消选择</button>
      </div>
      <p v-if="!visibleFiles.length" class="library-muted">{{ files.length ? '没有符合筛选条件的文件。' : '暂无可选文件。' }}</p>
      <ul v-else ref="fileList" class="library-file-list">
        <li v-for="file in visibleFiles" :key="file.relative_path" class="inventory-row">
          <label class="library-file-choice"><input v-model="selected" type="checkbox" :value="file.relative_path" :disabled="!!busy || !canImport(file)"> {{ file.relative_path }}</label>
          <span class="ps-badge" :class="{ 'ps-badge--primary': file.status === 'imported' }" data-test="file-state">{{ fileStates[file.status] }}</span>
          <span v-if="file.version" class="library-muted">V{{ file.version }}</span>
          <span v-if="file.last_error" class="library-muted inventory-error">{{ file.last_error }}</span>
        </li>
      </ul>
    </section>
    <section class="ps-card library-panel library-operation" aria-labelledby="managed-papers">
      <header class="library-section-head">
        <h2 id="managed-papers">已入库文献</h2>
        <span v-if="papers" class="library-muted">共 {{ papers.total }} 篇</span>
      </header>
      <details class="metadata-backfill">
        <summary>批量补全 PDF 元数据</summary>
        <p class="library-muted">读取库内当前版本的 PDF 快照，保留人工填写的字段。</p>
        <div class="library-actions">
          <label><input v-model="useExternalMetadata" type="checkbox" :disabled="!!busy"> 使用 arXiv 官方记录交叉核对</label>
          <button class="ps-btn" :disabled="!!busy" @click="backfillMetadata">开始补全</button>
        </div>
        <template v-if="metadataResult">
          <p role="status">已更新 {{ metadataResult.updated }} 篇 · 未变化 {{ metadataResult.unchanged }} 篇 · 失败 {{ metadataResult.failed }} 篇</p>
          <ul v-if="metadataResult.items.some(item => item.warning)">
            <li v-for="item in metadataResult.items.filter(item => item.warning)" :key="item.paper_id">
              <RouterLink :to="paperRoute(item.paper_id)">文献 #{{ item.paper_id }}</RouterLink> · {{ item.warning }}
            </li>
          </ul>
        </template>
      </details>
      <form class="library-actions paper-filters" @submit.prevent="applyPaperFilters">
        <label class="library-field">标题、作者或文件名<input v-model="paperQuery" maxlength="200" type="search"></label>
        <label class="library-field">文献类型
          <select v-model="paperKind" class="ps-btn" :disabled="!!busy" @change="applyPaperFilters">
            <option value="">全部类型</option><option value="file">文件原件</option><option value="record">结构化记录</option>
          </select>
        </label>
        <button class="ps-btn" :disabled="!!busy">筛选文献</button>
      </form>
      <p v-if="papers && !papers.items.length" class="library-muted">没有符合条件的已入库文献。</p>
      <div v-if="papers?.items.length" class="library-table-scroll">
        <table class="library-table paper-list">
          <colgroup><col><col class="paper-version-col"><col class="paper-actions-col"></colgroup>
          <thead><tr><th scope="col">文献</th><th scope="col">当前版本</th><th scope="col">操作</th></tr></thead>
          <tbody>
            <tr v-for="paper in papers.items" :key="paper.paper_id">
              <th scope="row">{{ paper.title }}<p v-if="paper.authors.length" class="library-muted paper-authors">{{ paper.authors.slice(0, 3).join('、') }}{{ paper.authors.length > 3 ? ' 等...' : '' }}</p></th>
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
      <div v-if="papers && papers.total > papers.page_size" class="library-actions">
        <button class="ps-btn" :disabled="!!busy || papers.page === 1" @click="run('正在读取文献…', () => readPapers(papers.page - 1))">上一页文献</button>
        <span>第 {{ papers.page }} 页</span>
        <button class="ps-btn" :disabled="!!busy || papers.page * papers.page_size >= papers.total" @click="run('正在读取文献…', () => readPapers(papers.page + 1))">下一页文献</button>
      </div>
    </section>
    <section class="ps-card library-panel library-operation" aria-labelledby="import-results">
      <h2 id="import-results">导入历史</h2>
      <p v-if="!batch" class="library-muted">暂无导入记录。</p>
      <template v-else>
      <div v-if="history?.items.length" class="library-actions">
        <label class="library-field">查看导入批次
          <select v-model="batchIndex" class="ps-btn">
            <option v-for="(record, index) in history.items" :key="record.batch_id" :value="index">
              {{ history.page === 1 && index === 0 ? '最近一次 · ' : '' }}{{ formatLibraryDate(record.started_at) }} · #{{ record.batch_id }}
            </option>
          </select>
        </label>
        <button v-if="history.page > 1" class="ps-btn" :disabled="!!busy" @click="run('正在读取导入历史…', () => readHistory(history.page - 1))">较新批次</button>
        <button v-if="history.page * history.page_size < history.total" class="ps-btn" :disabled="!!busy" @click="run('正在读取导入历史…', () => readHistory(history.page + 1))">更早批次</button>
      </div>
      <h3>逐项导入结果<span v-if="batch.failed && (batch.imported || batch.versioned || batch.skipped)"> · 部分导入</span></h3>
      <ul class="library-keywords library-summary" aria-label="导入结果汇总">
        <li v-for="(label, status) in statuses" :key="status" class="ps-badge">{{ label }} {{ batch[status] ?? 0 }}</li>
      </ul>
      <label class="library-field">筛选逐项结果
        <select v-model="resultFilter" class="ps-btn">
          <option value="">全部结果</option>
          <option v-for="(label, status) in statuses" :key="status" :value="status">{{ label }}</option>
        </select>
      </label>
      <div class="library-table-scroll">
        <table class="library-table">
          <thead><tr><th scope="col">来源</th><th scope="col">结果</th><th scope="col">说明</th></tr></thead>
          <tbody>
            <tr v-for="(item, index) in filteredResults" :key="index">
              <th scope="row">
                <RouterLink v-if="item.paper_id && !item.in_trash" :to="paperRoute(item.paper_id)">{{ item.relative_path || item.source_name }}</RouterLink>
                <template v-else>{{ item.relative_path || item.source_name }}</template>
                <span v-if="item.row"> · 第 {{ item.row }} 条</span>
              </th>
              <td>{{ item.metadata_updated ? '已补录元数据' : statuses[item.status] }}</td><td>{{ item.message }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      </template>
    </section>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { completePdfMetadata, getSelectedFolder, importWithProgress, listFolderFiles, listImports, listPapers, selectFolder, syncFolder } from '../api/library.js';
import { formatLibraryDate } from '../utils/library-date.js';

const bindingKey = 'paper-search-managed-folder';
const viewKey = 'paper-search-library-view';
const statuses = { imported: '已导入', versioned: '已更新版本', skipped: '已跳过', retained: '已保留', failed: '失败' };
const fileStates = { imported: '已导入', partial: '部分导入', not_imported: '未导入', needs_update: '待更新', failed: '导入失败',
  trashed: '已回收', unavailable: '暂不可读', duplicate: '重复文献' };
const preferences = readStorage(localStorage, viewKey) || {};
const folder = ref(readBinding());
const files = ref([]);
const fileFilter = ref(preferences.fileFilter || '');
const paperQuery = ref(preferences.paperQuery || '');
const paperKind = ref(preferences.paperKind || '');
const fileList = ref(null);
const filePicker = ref(null);
const selected = ref([]);
const dragging = ref(false);
const progress = ref(null);
const retainedNotices = ref([]);
const syncFailures = ref([]);
const useExternalMetadata = ref(false);
const metadataResult = ref(null);
const history = ref(null);
const batchIndex = ref(0);
const immediateResult = ref(null);
const batch = computed(() => immediateResult.value || history.value?.items[batchIndex.value]);
const resultFilter = ref('');
const filteredResults = computed(() => batch.value?.items.filter(item => !resultFilter.value || item.status === resultFilter.value));
watch(batch, () => { resultFilter.value = ''; });
const papers = ref(null);
const visibleFiles = computed(() => files.value.filter((file) => !fileFilter.value || file.status === fileFilter.value));
const selectableFiles = computed(() => visibleFiles.value.filter(canImport));
const busy = ref('');
const notice = ref('');
const error = ref('');
let mounted = true;

function readStorage(storage, key) {
  try {
    return JSON.parse(storage.getItem(key));
  } catch {
    return null;
  }
}

function readBinding() {
  const binding = readStorage(sessionStorage, bindingKey);
  return Number.isSafeInteger(binding?.folder_id) && binding.folder_id > 0 ? binding : null;
}

function saveView() {
  const state = { fileFilter: fileFilter.value, paperQuery: paperQuery.value, paperKind: paperKind.value,
    page: papers.value?.page || preferences.page || 1, scroll: window.scrollY, fileScroll: fileList.value?.scrollTop || 0 };
  try { localStorage.setItem(viewKey, JSON.stringify(state)); } catch { /* Preferences are optional. */ }
}

function paperRoute(paperId, version) {
  return { name: 'paper', params: { paperId },
    query: version ? { preview: `/api/v1/papers/${paperId}/versions/${version}/preview?page=1` } : {} };
}

async function run(label, action) {
  if (busy.value) return;
  busy.value = label;
  notice.value = '';
  error.value = '';
  try {
    await action();
  } catch (failure) {
    error.value = failure.message;
  } finally {
    busy.value = '';
  }
}

async function readFiles() {
  const data = await listFolderFiles(folder.value.folder_id);
  files.value = data.items;
}

function applyPaperFilters() {
  return run('正在筛选文献…', () => readPapers(1));
}

async function readPapers(page = papers.value?.page || 1) {
  const query = { page, q: paperQuery.value.trim() };
  if (paperKind.value) query.kind = paperKind.value;
  const data = await listPapers(query);
  papers.value = !data.items.length && page > 1 ? await listPapers({ ...query, page: 1 }) : data;
}

async function readHistory(page = 1) {
  history.value = await listImports(page);
  batchIndex.value = 0;
  immediateResult.value = null;
}

async function refreshSections(actions) {
  const results = await Promise.allSettled(actions.map((action) => action()));
  const failures = results.filter((result) => result.status === 'rejected');
  if (failures.length) throw new Error(failures.map((result) => result.reason.message).join('。'));
}

function chooseFolder() {
  return run('请在本机窗口选择资料目录…', async () => {
    const binding = await selectFolder();
    if (!binding) {
      notice.value = '已取消目录选择。';
      return;
    }
    folder.value = binding;
    syncFailures.value = [];
    sessionStorage.setItem(bindingKey, JSON.stringify(binding));
    files.value = [];
    selected.value = [];
    await readFiles();
  });
}

function importSelected() {
  return importBatch([...selected.value], false);
}

function canImport(file) {
  return file.status !== 'trashed' && file.status !== 'unavailable';
}

function selectVisible() {
  selected.value = selectableFiles.value.map((file) => file.relative_path);
}

function pickFiles(event) {
  importBatch([...event.target.files], true);
  event.target.value = '';
}

function dropFiles(event) {
  dragging.value = false;
  importBatch([...event.dataTransfer.files], true);
}

function importBatch(files, dropped) {
  if (!files.length) return;
  return run(dropped ? '正在传送文件…' : '正在准备导入…', async () => {
    progress.value = null;
    retainedNotices.value = [];
    try {
      immediateResult.value = await importWithProgress(folder.value.folder_id, files, dropped, (event) => {
        progress.value = event;
        retainedNotices.value.push(...(event.items || []).filter(item => item.status === 'retained'));
        busy.value = '正在处理导入批次…';
      });
    } finally {
      progress.value = null;
    }
    selected.value = [];
    await refreshSections([readFiles, readHistory, readPapers]);
  });
}

function synchronize() {
  return run('正在同步目录…', async () => {
    syncFailures.value = [];
    const result = await syncFolder(folder.value.folder_id);
    syncFailures.value = result.failures || [];
    notice.value = `${result.failed ? '同步结束' : '同步完成'}。更新 ${result.versioned} 篇，回收 ${result.trashed} 篇。`;
    await refreshSections([readFiles, readPapers]);
  });
}

function backfillMetadata() {
  return run('正在读取库内 PDF 并补全元数据…', async () => {
    metadataResult.value = null;
    metadataResult.value = await completePdfMetadata(useExternalMetadata.value);
    await readPapers();
  });
}

onMounted(async () => {
  window.addEventListener('pagehide', saveView);
  await run('正在读取文献库…', () => refreshSections([
    async () => {
      if (!folder.value) {
        const binding = await getSelectedFolder();
        if (binding.folder_id) folder.value = binding;
      }
      if (folder.value) await readFiles();
    },
    readHistory,
    () => readPapers(preferences.page || 1),
  ]));
  await nextTick();
  if (!mounted) return;
  if (fileList.value) fileList.value.scrollTop = preferences.fileScroll || 0;
  if (preferences.scroll) window.scrollTo(0, preferences.scroll);
});
watch([fileFilter, paperQuery, paperKind], saveView, { flush: 'post' });
watch(selectableFiles, (files) => {
  const available = new Set(files.map((file) => file.relative_path));
  selected.value = selected.value.filter((value) => available.has(value));
});
onBeforeUnmount(() => {
  mounted = false;
  saveView();
  window.removeEventListener('pagehide', saveView);
});
</script>

<style scoped>
.inventory-row { display: flex; align-items: center; flex-wrap: wrap; gap: 0 10px; border-bottom: 1px solid var(--ps-border); }
.inventory-row .library-file-choice { flex: 1 1 16rem; min-width: 0; border-bottom: 0; }
.inventory-error { flex-basis: 100%; padding-inline: 8px; overflow-wrap: anywhere; }
.file-filter { justify-self: start; }
.library-operation .library-actions { align-items: end; }
.library-drop { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px; border: 1px dashed var(--ps-border-strong); padding: 12px; border-radius: var(--ps-radius-md); }
.library-drop p { margin: 4px 0 0; }
.library-drop.is-dragging { background: var(--ps-primary-soft); border-color: var(--ps-primary); }
.paper-filters :is(input, select, button), .file-filter select { box-sizing: border-box; min-height: 36px; padding-block: 6px; font-size: 14px; }
.paper-list { min-width: 30rem; table-layout: fixed; }
.paper-list :is(th, td) { padding: 6px 10px; }
.paper-version-col { width: 8.5rem; }
.paper-actions-col { width: 13rem; }
.paper-version { white-space: nowrap; }
.paper-authors { margin: 2px 0 0; font-size: 13px; }
.paper-actions { display: flex; flex-wrap: nowrap; gap: 6px; white-space: nowrap; }
.paper-actions .ps-btn { min-height: 30px; text-decoration: none; }
.library-import-progress progress { width: 100%; accent-color: var(--ps-primary); }
.metadata-backfill { border: 1px solid var(--ps-border); border-radius: var(--ps-radius-sm); padding: 10px; }
.metadata-backfill summary { cursor: pointer; }
.metadata-backfill p { margin-block: 8px; }
</style>
