<template>
  <div class="lw lw-page library-workspace-page">
    <header class="lw-page-head">
      <div>
        <p class="lw-eyebrow">文献管理</p>
        <h1>文献库</h1>
        <p class="lw-sub">
          <strong>{{ counts.all ?? papers?.total ?? '—' }}</strong> 篇文献
          <span class="lw-dot">·</span>
          {{ folder ? '已绑定资料目录' : '尚未绑定资料目录' }}
          <template v-if="papers?.total != null && papers.total !== counts.all">
            <span class="lw-dot">·</span>当前筛选 <strong>{{ papers.total }}</strong> 篇
          </template>
        </p>
      </div>
      <div class="lw-head-actions">
        <button type="button" class="lw-btn lw-btn--primary" :disabled="!!busy" @click="importOpen = true">
          <LwIcon name="upload" :size="16" />导入文献
        </button>
        <button type="button" class="lw-btn" @click="historyOpen = true">
          <LwIcon name="history" :size="16" />导入历史
        </button>
        <button type="button" class="lw-btn" @click="settingsOpen = true">
          <LwIcon name="sliders" :size="16" />目录与工具
        </button>
      </div>
    </header>

    <p v-if="busy" class="lw-status" role="status">
      <LwIcon name="sync" :size="15" />{{ busy }}
    </p>
    <p v-if="error" class="lw-status lw-status--danger" role="alert">
      <LwIcon name="alert" :size="15" />{{ error }}
    </p>
    <p v-else-if="notice" class="lw-status lw-status--ok" role="status">
      <LwIcon name="check-circle" :size="15" />{{ notice }}
    </p>
    <div v-if="syncFailures.length" class="lw-status lw-status--danger" role="alert">
      <LwIcon name="warning" :size="15" />
      <div>
        同步部分失败，以下原件已保留旧版。
        <ul style="margin: 5px 0 0; padding-left: 18px">
          <li v-for="item in syncFailures" :key="item.paper_id">
            <RouterLink class="lw-link" :to="paperRoute(item.paper_id)">{{ item.source_path || item.source_name }}</RouterLink>
            · 保留 V{{ item.version }} · {{ item.message }}
          </li>
        </ul>
      </div>
    </div>

    <div class="lw-workspace" :class="{ 'has-detail': !!selectedPaperId }">
      <aside class="lw-sidebar" aria-label="文献分类">
        <nav>
          <div v-for="group in categoryGroups" v-show="group.items.length" :key="group.label" class="lw-nav-group">
            <p class="lw-nav-label">{{ group.label }}</p>
            <button
              v-for="item in group.items"
              :key="item.id"
              type="button"
              class="lw-nav-item"
              :class="{ 'is-active': activeCategory === item.id }"
              :aria-pressed="activeCategory === item.id"
              :title="item.description"
              @click="selectCategory(item.id)"
            >
              <LwIcon :name="item.icon" :size="15" />
              <span>{{ item.label }}</span>
              <span class="lw-nav-count">{{ item.count == null ? '—' : item.count }}</span>
            </button>
          </div>
          <div class="lw-sidebar__rule" />
          <RouterLink class="lw-nav-item" :to="{ name: 'trash' }">
            <LwIcon name="trash" :size="15" />
            <span>回收站</span>
            <span class="lw-nav-count">{{ counts.trash == null ? '—' : counts.trash }}</span>
          </RouterLink>
        </nav>

        <div class="lw-sidebar__foot">
          <strong>资料目录</strong>
          <p v-if="folder" class="lw-sidebar__path" :title="folder.display_path">{{ folder.display_path }}</p>
          <p v-else style="margin: 0">尚未绑定资料目录，导入前请先选择目录。</p>
          <button type="button" class="lw-btn lw-btn--sm" @click="settingsOpen = true">
            <LwIcon name="folder" :size="14" />{{ folder ? '管理目录' : '绑定目录' }}
          </button>
        </div>
      </aside>

      <section class="lw-panel lw-list" aria-label="文献列表">
        <p v-if="categoryDescription" class="lw-sub library-category-description">{{ categoryDescription }}</p>
        <div class="lw-list-toolbar">
          <form class="lw-search" role="search" @submit.prevent="applyPaperFilters">
            <LwIcon name="search" :size="15" />
            <input
              v-model="paperQuery"
              class="lw-input"
              :disabled="!!busy"
              maxlength="200"
              type="search"
              placeholder="搜索标题、作者或文件名"
              aria-label="搜索标题、作者或文件名"
            >
            <button v-if="paperQuery" type="button" class="lw-search__clear" aria-label="清空搜索" @click="clearSearch">
              <LwIcon name="x" :size="14" />
            </button>
          </form>
          <label class="lw-toolbar-meta">
            <LwIcon name="sort-asc" :size="15" />
            <select v-model="sortBy" class="lw-select" style="width: auto; min-height: 32px; padding-block: 4px" aria-label="当前页排序">
              <option value="default">入库顺序</option>
              <option value="title">标题 A–Z</option>
              <option value="year">年份从新到旧</option>
            </select>
          </label>
          <span class="lw-toolbar-meta">
            <strong>{{ papers?.total ?? '—' }}</strong> 篇
            <template v-if="papers"> · 第 {{ papers.page }} 页</template>
          </span>
        </div>

        <div v-if="!papers" class="lw-list__loading" aria-busy="true" aria-label="正在读取文献">
          <div v-for="index in 6" :key="index" class="lw-skeleton-row">
            <div class="lw-skeleton" />
            <div class="lw-skeleton" />
            <div class="lw-skeleton" />
          </div>
        </div>
        <ManagedPaperList
          v-else
          :key="paperScope"
          :papers="sortedPapers"
          :busy="!!busy"
          :paper-route="paperRoute"
          :run="run"
          :refresh="refreshPaperBatch"
          :selected-id="selectedPaperId"
          @open="openPaper"
          @selection-change="onSelectionChange"
        />

        <div v-if="papers && papers.total > papers.page_size" class="lw-pagination">
          <span>第 <strong>{{ papers.page }}</strong> / {{ pageCount }} 页 · 共 {{ papers.total }} 篇</span>
          <div class="lw-pagination__pages">
            <button class="lw-page-chip" :disabled="!!busy || papers.page === 1" aria-label="上一页" @click="changePaperPage(papers.page - 1)">
              <LwIcon name="chevron-left" :size="14" />
            </button>
            <button
              v-for="page in pageNumbers"
              :key="page"
              class="lw-page-chip"
              :class="{ 'is-active': page === papers.page }"
              :aria-current="page === papers.page ? 'page' : undefined"
              :disabled="!!busy || page === papers.page"
              @click="changePaperPage(page)"
            >{{ page }}</button>
            <button class="lw-page-chip" :disabled="!!busy || papers.page >= pageCount" aria-label="下一页"
                    @click="changePaperPage(papers.page + 1)">
              <LwIcon name="chevron-right" :size="14" />
            </button>
          </div>
        </div>
      </section>

      <PaperDetailPanel
        v-if="selectedPaperId"
        :key="metadataRevision"
        :paper-id="selectedPaperId"
        :paper="selectedPaper"
        @close="selectedPaperId = null"
      />
    </div>
    <div v-if="selectedPaperId" class="lw-inspector__scrim" @click="selectedPaperId = null" />

    <LwDrawer v-model:open="importOpen" title="导入文献" subtitle="从资料目录选择文件，或把文件直接拖入下方区域" :width="640">
      <template #footer>
        <span class="lw-toolbar-meta">
          已选 <strong>{{ selected.length }}</strong> 个文件
          <template v-if="selectableFiles.length"> · 可导入 {{ selectableFiles.length }} 个</template>
        </span>
        <button class="lw-btn lw-btn--primary" :disabled="!!busy || !selected.length" @click="importSelected">
          <LwIcon name="upload" :size="15" />导入所选文件（{{ selected.length }}）
        </button>
      </template>

      <section v-if="!folder" class="lw-empty">
        <span class="lw-empty__icon"><LwIcon name="folder" :size="19" /></span>
        <strong>先绑定一个资料目录</strong>
        <p>导入、同步与重复检测都以资料目录为基准。目录中的原件不会被修改。</p>
        <button type="button" class="lw-btn lw-btn--primary" :disabled="!!busy" @click="chooseFolder">
          <LwIcon name="folder" :size="15" />绑定资料目录
        </button>
      </section>

      <template v-else>
        <section class="lw-section lw-section--subtle">
          <div class="lw-section__head">
            <div>
              <h3>当前资料目录</h3>
              <p class="lw-path-box" style="margin-top: 6px" :title="folder.display_path">{{ folder.display_path }}</p>
            </div>
            <div class="lw-inline-actions">
              <button class="lw-btn lw-btn--sm" :disabled="!!busy" @click="settingsOpen = true">
                <LwIcon name="sliders" :size="14" />目录设置
              </button>
            </div>
          </div>
        </section>

        <div class="lw-drop" :class="{ 'is-dragging': dragging }" @dragover.prevent="dragging = true"
             @dragleave.self="dragging = false" @drop.prevent="dropFiles">
          <div>
            <strong>拖入一个或多个文件</strong>
            <p>添加的文件会复制到当前资料目录；同名内容会按版本规则处理。</p>
          </div>
          <input ref="filePicker" type="file" multiple hidden :disabled="!!busy" @change="pickFiles">
          <button type="button" class="lw-btn lw-btn--primary" :disabled="!!busy" @click="filePicker?.click()">
            <LwIcon name="plus" :size="15" />添加文献
          </button>
        </div>

        <div v-if="progress" class="library-import-progress lw-progress" role="status">
          <progress :value="progress.done" :max="progress.total" aria-label="导入进度" />
          <p>{{ progress.current ? `正在处理 ${progress.current} · ` : '' }}{{ progress.done }} / {{ progress.total }} 个文件</p>
          <p>成功 {{ progress.imported + progress.versioned }} · 跳过 {{ progress.skipped }} · 已保留 {{ progress.retained ?? 0 }} · 失败 {{ progress.failed }} 条</p>
          <ul v-if="retainedNotices.length">
            <li v-for="(item, index) in retainedNotices" :key="index">{{ item.relative_path || item.source_name }} · {{ item.message }}</li>
          </ul>
        </div>

        <div class="lw-filter-row">
          <label class="lw-field" style="font-size: 12px">文件状态
            <select v-model="fileFilter" class="lw-select" :disabled="!!busy" aria-label="按文件状态筛选">
              <option value="">全部文件</option>
              <option v-for="(label, state) in fileStates" :key="state" :value="state">{{ label }}</option>
            </select>
          </label>
          <span class="lw-toolbar-meta" style="margin-left: auto">
            当前目录 · {{ fileStates[fileFilter] || '全部文件（含未入库）' }} · 已选 {{ selected.length }} / {{ selectableFiles.length }} 个可导入文件
          </span>
        </div>

        <div v-if="visibleFiles.length" class="lw-inline-actions">
          <button type="button" class="lw-btn lw-btn--sm" :disabled="!!busy || !selectableFiles.length" @click="selectVisible(false)">全选当前列表</button>
          <button type="button" class="lw-btn lw-btn--sm" :disabled="!!busy" @click="selectVisible(true)">全选未导入文件</button>
          <button type="button" class="lw-btn lw-btn--ghost lw-btn--sm" :disabled="!!busy || !selected.length" @click="selected = []">取消选择</button>
        </div>

        <p v-if="!visibleFiles.length" class="lw-notice">
          <LwIcon name="info" :size="15" />{{ files.length ? '没有符合筛选条件的文件。' : '暂无可选文件。' }}
        </p>
        <ul v-else ref="fileList" class="lw-file-list">
          <li v-for="file in visibleFiles" :key="file.relative_path" class="lw-file-row inventory-row">
            <label class="lw-file-row__choice library-file-choice">
              <input v-model="selected" type="checkbox" :value="file.relative_path" :disabled="!!busy || !canImport(file)">
              <span class="lw-file-row__path">{{ file.relative_path }}</span>
            </label>
            <span class="lw-badge" :class="fileStateClass(file.status)" data-test="file-state">{{ fileStates[file.status] }}</span>
            <span v-if="file.version" class="lw-toolbar-meta">V{{ file.version }}</span>
            <span v-if="file.last_error" class="lw-file-row__error">{{ file.last_error }}</span>
          </li>
        </ul>
      </template>
    </LwDrawer>

    <LwDrawer v-model:open="historyOpen" title="导入历史" subtitle="按批次查看真实的导入结果与逐项状态" :width="760">
      <section aria-labelledby="import-results" style="display: grid; gap: 10px">
        <h3 id="import-results" class="lw-section-title" style="font-size: 13.5px">
          逐项导入结果
          <span v-if="batch?.failed && (batch.imported || batch.versioned || batch.skipped)">部分导入</span>
        </h3>
        <p v-if="!batch" class="lw-notice"><LwIcon name="info" :size="15" />暂无导入记录。</p>
        <template v-else>
          <div v-if="history?.items.length" class="lw-filter-row">
            <label class="lw-field" style="font-size: 12px">查看导入批次
              <select v-model="batchIndex" class="lw-select" style="min-width: 230px" aria-label="查看导入批次">
                <option v-for="(record, index) in history.items" :key="record.batch_id" :value="index">
                  {{ history.page === 1 && index === 0 ? '最近一次 · ' : '' }}{{ formatLibraryDate(record.started_at) }} · #{{ record.batch_id }}
                </option>
              </select>
            </label>
            <button v-if="history.page > 1" class="lw-btn lw-btn--sm" :disabled="!!busy"
                    @click="run('正在读取导入历史…', () => readHistory(history.page - 1))">较新批次</button>
            <button v-if="history.page * history.page_size < history.total" class="lw-btn lw-btn--sm" :disabled="!!busy"
                    @click="run('正在读取导入历史…', () => readHistory(history.page + 1))">更早批次</button>
          </div>

          <ul class="library-summary lw-summary-badges" aria-label="导入结果汇总">
            <li v-for="(label, status) in statuses" :key="status" class="lw-badge" :class="statusBadgeClass(status)">
              {{ label }} {{ batch[status] ?? 0 }}
            </li>
          </ul>

          <label class="lw-field" style="font-size: 12px; max-width: 240px">筛选逐项结果
            <select v-model="resultFilter" class="lw-select" aria-label="筛选逐项结果">
              <option value="">全部结果</option>
              <option v-for="(label, status) in statuses" :key="status" :value="status">{{ label }}</option>
            </select>
          </label>

          <div style="overflow-x: auto; border: 1px solid var(--lw-line); border-radius: 8px">
            <table class="lw-history-table">
              <thead><tr><th scope="col">来源</th><th scope="col">结果</th><th scope="col">说明</th></tr></thead>
              <tbody>
                <tr v-for="(item, index) in filteredResults" :key="index">
                  <th scope="row">
                    <RouterLink v-if="item.paper_id && !item.in_trash" :to="paperRoute(item.paper_id)">{{ item.relative_path || item.source_name }}</RouterLink>
                    <template v-else>{{ item.relative_path || item.source_name }}</template>
                    <span v-if="item.row" style="color: var(--lw-ink-3)"> · 第 {{ item.row }} 条</span>
                  </th>
                  <td>
                    <span class="lw-badge" :class="statusBadgeClass(item.status)">
                      {{ item.metadata_updated ? '已补录元数据' : statuses[item.status] }}
                    </span>
                  </td>
                  <td>{{ item.message }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>
      </section>
    </LwDrawer>

    <LwDrawer v-model:open="settingsOpen" title="资料目录与工具" subtitle="目录绑定、同步以及库内 PDF 元数据补全" :width="560">
      <section class="lw-section">
        <div class="lw-section__head">
          <div>
            <h3>资料目录</h3>
            <p>资料目录中的原件不会被修改；同步会核对内容并追加新版本。</p>
          </div>
        </div>
        <p v-if="folder" class="lw-path-box" :title="folder.display_path">
          <strong>当前路径</strong>{{ folder.display_path }}
        </p>
        <p v-else class="lw-notice"><LwIcon name="info" :size="15" />绑定本机资料目录后，可选择其中的原件或同步已入库文件。</p>
        <div class="lw-inline-actions">
          <button class="lw-btn lw-btn--primary" :disabled="!!busy" @click="chooseFolder">
            <LwIcon name="folder" :size="15" />{{ folder ? '更换资料目录' : '绑定资料目录' }}
          </button>
          <button v-if="folder" class="lw-btn" :disabled="!!busy" @click="run('正在读取文件…', readFiles)">
            <LwIcon name="refresh" :size="15" />刷新文件列表
          </button>
          <button v-if="folder" class="lw-btn" :disabled="!!busy" @click="synchronize">
            <LwIcon name="sync" :size="15" />同步目录
          </button>
        </div>
      </section>

      <section class="lw-section lw-section--subtle">
        <details>
          <summary style="display: flex; align-items: center; gap: 6px; cursor: pointer; font-size: 13.5px; font-weight: 600">
            <LwIcon name="sparkles" :size="15" />批量补全 PDF 元数据
          </summary>
          <p class="lw-sub" style="margin-top: 7px">读取库内当前版本的 PDF 快照，保留人工填写的字段。</p>
          <div class="lw-inline-actions" style="margin-top: 8px">
            <label class="lw-switch"><input v-model="useExternalMetadata" type="checkbox" :disabled="!!busy"> 联网核对学术文献元数据</label>
            <button class="lw-btn lw-btn--sm" :disabled="!!busy" @click="backfillMetadata">开始补全</button>
          </div>
          <p class="lw-sub">依次核对 arXiv、Crossref 和 OpenAlex。仅为本地缺失字段查询，匹配不足时保留原值。</p>
          <template v-if="metadataResult">
            <div class="metadata-counts" role="status">
              <span v-for="(label, status) in completionStatuses" :key="status">
                {{ label }} <strong>{{ metadataResult.counts[status] }}</strong> 篇
              </span>
            </div>
            <p v-if="!metadataResult.items.length" class="lw-sub">库中暂无带 PDF 快照的文献。</p>
            <details v-else class="metadata-results">
              <summary>查看逐篇结果（{{ metadataResult.items.length }} 篇）</summary>
              <div class="metadata-results__list">
                <details v-for="item in metadataResult.items" :key="item.paper_id">
                  <summary>{{ completionStatuses[item.status] }} · {{ item.title }}</summary>
                  <p v-if="item.warning">{{ item.warning }}<template v-if="item.missing_fields.length">
                    （{{ item.missing_fields.map(field => metadataFields[field]).join('、') }}）</template>
                  </p>
                  <dl v-if="item.changes.length">
                    <template v-for="change in item.changes" :key="change.field">
                      <dt>{{ metadataFields[change.field] }} · {{ change.source.detail }}</dt>
                      <dd><span>原值</span> {{ displayMetadataValue(change.previous) }}</dd>
                      <dd><span>新值</span> {{ displayMetadataValue(change.value) }}</dd>
                    </template>
                  </dl>
                  <RouterLink class="lw-link" :to="paperRoute(item.paper_id)">打开文献详情</RouterLink>
                </details>
              </div>
            </details>
          </template>
        </details>
      </section>
    </LwDrawer>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import {
  completePdfMetadata, getSelectedFolder, importWithProgress, listFolderFiles, listImports,
  listPapers, listTrash, selectFolder, syncFolder
} from '../api/library.js';
import ManagedPaperList from '../components/ManagedPaperList.vue';
import LwDrawer from '../components/library/LwDrawer.vue';
import LwIcon from '../components/library/LwIcon.vue';
import PaperDetailPanel from '../components/library/PaperDetailPanel.vue';
import { formatLibraryDate } from '../utils/library-date.js';

const bindingKey = 'paper-search-managed-folder';
const viewKey = 'paper-search-library-view';
const FILE_TYPES = ['PDF', 'DOCX', 'PPTX', 'TXT', 'CSV', 'MD'];
const statuses = { imported: '已导入', versioned: '已更新版本', skipped: '已跳过', retained: '已保留', failed: '失败' };
const fileStates = { imported: '已导入', partial: '部分导入', not_imported: '未导入', needs_update: '待更新', failed: '导入失败',
  trashed: '已回收', unavailable: '暂不可读', duplicate: '重复文献' };
const preferences = readStorage(localStorage, viewKey) || {};
const folder = ref(readBinding());
const files = ref([]);
const fileFilter = ref(preferences.fileFilter || '');
const paperQuery = ref(preferences.paperQuery || '');
const appliedQuery = ref(paperQuery.value);
const paperScope = ref(0);
const activeCategory = ref(preferences.activeCategory || 'all');
const paperKind = ref(categoryKind(activeCategory.value));
const fileType = ref(categoryFileType(activeCategory.value));
const sortBy = ref(preferences.sortBy || 'default');
const fileList = ref(null);
const filePicker = ref(null);
const selected = ref([]);
const dragging = ref(false);
const progress = ref(null);
const retainedNotices = ref([]);
const syncFailures = ref([]);
const useExternalMetadata = ref(false);
const metadataResult = ref(null);
const metadataRevision = ref(0);
const completionStatuses = {
  updated: '成功补全', complete: '信息已完整', not_found: '未找到有效元数据',
  low_confidence: '匹配置信度不足', network_failed: '网络请求失败', parse_failed: '文件解析失败'
};
const metadataFields = { title: '标题', authors: '作者', year: '年份', keywords: '关键词', abstract: '摘要' };
const categoryDescriptions = {
  all: '包含已入库的文件原件和结构化记录。',
  file: '已入库且有独立原件的文献，可在详情中查看原件。',
  record: '通过结构化文件导入的单条文献数据，无独立原件。'
};
const categoryDescription = computed(() => categoryDescriptions[activeCategory.value]);
const history = ref(null);
const batchIndex = ref(0);
const immediateResult = ref(null);
const batch = computed(() => immediateResult.value || history.value?.items[batchIndex.value]);
const resultFilter = ref('');
const filteredResults = computed(() => batch.value?.items.filter(item => !resultFilter.value || item.status === resultFilter.value));
watch(batch, () => { resultFilter.value = ''; });
const papers = ref(null);
const counts = ref({ all: null, file: null, record: null, types: {}, trash: null });
const visibleFiles = computed(() => files.value.filter((file) => !fileFilter.value || file.status === fileFilter.value));
const selectableFiles = computed(() => visibleFiles.value.filter(canImport));
const busy = ref('');
const notice = ref('');
const error = ref('');
const importOpen = ref(false);
const historyOpen = ref(false);
const settingsOpen = ref(false);
const selectedPaperId = ref(null);
const selectedPaper = computed(() => papers.value?.items.find(paper => paper.paper_id === selectedPaperId.value) || null);
const sortedPapers = computed(() => {
  if (!papers.value) return null;
  if (sortBy.value === 'default') return papers.value;
  const items = [...papers.value.items];
  if (sortBy.value === 'title') items.sort((a, b) => String(a.title).localeCompare(String(b.title), 'zh-Hans-CN'));
  if (sortBy.value === 'year') items.sort((a, b) => (b.year || 0) - (a.year || 0));
  return { ...papers.value, items };
});
const pageCount = computed(() => papers.value ? Math.max(1, Math.ceil(papers.value.total / papers.value.page_size)) : 1);
const pageNumbers = computed(() => {
  if (!papers.value) return [];
  const total = pageCount.value;
  const current = papers.value.page;
  const start = Math.max(1, Math.min(current - 2, total - 4));
  return Array.from({ length: Math.min(5, total) }, (_, index) => start + index);
});
const categoryGroups = computed(() => [
  {
    label: '资料库',
    items: [
      { id: 'all', label: '全部文献', icon: 'database', count: counts.value.all, description: categoryDescriptions.all },
      { id: 'file', label: '文件原件', icon: 'file', count: counts.value.file, description: categoryDescriptions.file },
      { id: 'record', label: '结构化记录', icon: 'layers', count: counts.value.record, description: categoryDescriptions.record }
    ]
  },
  {
    label: '文件类型',
    items: FILE_TYPES
      .filter(type => counts.value.types[type] !== 0 || activeCategory.value === `type:${type}`)
      .map(type => ({
        id: `type:${type}`, label: type, icon: 'file-text', count: counts.value.types[type] ?? null
      }))
  }
]);
let mounted = true;

function categoryKind(category) {
  return category === 'file' || category === 'record' ? category : '';
}
function categoryFileType(category) {
  return category.startsWith('type:') ? category.slice(5) : '';
}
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
  const state = {
    fileFilter: fileFilter.value, paperQuery: appliedQuery.value, activeCategory: activeCategory.value,
    sortBy: sortBy.value, page: papers.value?.page || preferences.page || 1,
    scroll: window.scrollY, fileScroll: fileList.value?.scrollTop || 0
  };
  try { localStorage.setItem(viewKey, JSON.stringify(state)); } catch { /* Preferences are optional. */ }
}
function paperRoute(paperId, version) {
  return { name: 'paper', params: { paperId },
    query: version ? { preview: `/api/v1/papers/${paperId}/versions/${version}/preview?page=1` } : {} };
}
function statusBadgeClass(status) {
  return { imported: 'lw-badge--ok', versioned: 'lw-badge--accent', skipped: 'lw-badge--neutral',
    retained: 'lw-badge--warn', failed: 'lw-badge--danger' }[status] || 'lw-badge--neutral';
}
function fileStateClass(status) {
  return { imported: 'lw-badge--accent', partial: 'lw-badge--warn', failed: 'lw-badge--danger',
    needs_update: 'lw-badge--warn', duplicate: 'lw-badge--neutral', trashed: 'lw-badge--neutral' }[status] || '';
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
async function countOne(query) {
  const data = await listPapers({ page: 1, page_size: 1, ...query });
  return data.total;
}
async function readCounts() {
  const tasks = [
    countOne({}), countOne({ kind: 'file' }), countOne({ kind: 'record' }),
    ...FILE_TYPES.map(type => countOne({ file_type: type })),
    listTrash(1).then(data => data.total)
  ];
  const settled = await Promise.allSettled(tasks);
  const value = (index) => settled[index]?.status === 'fulfilled' ? settled[index].value : null;
  counts.value = {
    all: value(0), file: value(1), record: value(2),
    types: Object.fromEntries(FILE_TYPES.map((type, index) => [type, value(3 + index)])),
    trash: value(3 + FILE_TYPES.length)
  };
}
function applyPaperFilters() {
  appliedQuery.value = paperQuery.value.trim();
  return changePaperPage(1);
}
function clearSearch() {
  paperQuery.value = '';
  appliedQuery.value = '';
  return changePaperPage(1);
}
function selectCategory(category) {
  if (activeCategory.value === category) return;
  activeCategory.value = category;
  paperKind.value = categoryKind(category);
  fileType.value = categoryFileType(category);
  return changePaperPage(1);
}
function changePaperPage(page) {
  selectedPaperId.value = null;
  return run('正在读取文献…', async () => {
    paperScope.value++;
    papers.value = null;
    await readPapers(page);
  });
}
function refreshPaperBatch(trash) {
  if (trash) selectedPaperId.value = null;
  return refreshSections(trash && folder.value ? [readPapers, readFiles, readCounts] : [readPapers, readCounts]);
}
function queryFor(page) {
  const query = { page };
  if (appliedQuery.value) query.q = appliedQuery.value;
  if (paperKind.value) query.kind = paperKind.value;
  if (fileType.value) query.file_type = fileType.value;
  return query;
}
async function readPapers(page = papers.value?.page || 1) {
  const query = queryFor(page);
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
function openPaper(paper) {
  selectedPaperId.value = paper.paper_id;
}
function onSelectionChange() {
  /* Selection is private to the batch toolbar; the inspector follows row clicks. */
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
    await readCounts();
  });
}
function importSelected() {
  return importBatch([...selected.value], false);
}
function canImport(file) {
  return file.status !== 'trashed' && file.status !== 'unavailable';
}
function selectVisible(onlyNew) {
  const scope = onlyNew ? selectableFiles.value.filter(file => file.status === 'not_imported') : selectableFiles.value;
  selected.value = scope.map((file) => file.relative_path);
}
function pickFiles(event) {
  importBatch([...event.target.files], true);
  event.target.value = '';
}
function dropFiles(event) {
  dragging.value = false;
  importBatch([...event.dataTransfer.files], true);
}
function importBatch(fileBatch, dropped) {
  if (!fileBatch.length) return;
  return run(dropped ? '正在传送文件…' : '正在准备导入…', async () => {
    progress.value = null;
    retainedNotices.value = [];
    try {
      immediateResult.value = await importWithProgress(folder.value.folder_id, fileBatch, dropped, (event) => {
        progress.value = event;
        retainedNotices.value.push(...(event.items || []).filter(item => item.status === 'retained'));
        busy.value = '正在处理导入批次…';
      });
    } finally {
      progress.value = null;
    }
    selected.value = [];
    await refreshSections([readFiles, readHistory, readPapers, readCounts]);
  });
}
function synchronize() {
  return run('正在同步目录…', async () => {
    syncFailures.value = [];
    const result = await syncFolder(folder.value.folder_id);
    syncFailures.value = result.failures || [];
    notice.value = `${result.failed ? '同步结束' : '同步完成'}。更新 ${result.versioned} 篇，回收 ${result.trashed} 篇。`;
    await refreshSections([readFiles, readPapers, readCounts]);
  });
}
function backfillMetadata() {
  return run('正在读取库内 PDF 并补全元数据…', async () => {
    metadataResult.value = null;
    metadataResult.value = await completePdfMetadata(useExternalMetadata.value);
    await readPapers();
    metadataRevision.value += 1;
  });
}

function displayMetadataValue(value) {
  return (Array.isArray(value) ? value.join('、') : value) || '未填写';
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
    readCounts,
    () => readPapers(preferences.page || 1)
  ]));
  await nextTick();
  if (!mounted) return;
  if (fileList.value) fileList.value.scrollTop = preferences.fileScroll || 0;
  if (preferences.scroll) window.scrollTo(0, preferences.scroll);
});
watch([fileFilter, appliedQuery, activeCategory, sortBy], saveView, { flush: 'post' });
watch(selectableFiles, (availableFiles) => {
  const available = new Set(availableFiles.map((file) => file.relative_path));
  selected.value = selected.value.filter((value) => available.has(value));
});
onBeforeUnmount(() => {
  mounted = false;
  saveView();
  window.removeEventListener('pagehide', saveView);
});
</script>
<style scoped>
.library-category-description { margin: 8px 14px 0; }
.metadata-counts { display: flex; flex-wrap: wrap; gap: 4px 12px; margin: 10px 0; font-size: 13px; }
.metadata-results { margin-top: 6px; font-size: 13px; }
.metadata-results summary { cursor: pointer; overflow-wrap: anywhere; }
.metadata-results__list { max-height: 330px; overflow: auto; margin-top: 6px; }
.metadata-results__list details { padding: 8px 6px; border-top: 1px solid var(--lw-line, #e2e8f0); }
.metadata-results__list p, .metadata-results__list dl { margin: 6px 0; overflow-wrap: anywhere; }
.metadata-results__list dt { margin-top: 6px; font-weight: 600; }
.metadata-results__list dd { margin: 2px 0 2px 12px; }
.metadata-results__list dd span { color: var(--lw-ink-3); }
</style>
