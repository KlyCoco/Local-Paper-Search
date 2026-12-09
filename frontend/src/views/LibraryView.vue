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
    </section>
    <section v-if="folder" class="ps-card library-panel library-operation">
      <header class="library-section-head">
        <h2>选择导入文件</h2>
        <button class="ps-btn ps-btn--primary" :disabled="!!busy || !selected.length" @click="importSelected">
          导入所选文件（{{ selected.length }}）
        </button>
      </header>
      <p v-if="!paths.length" class="library-muted">暂无可选文件。</p>
      <ul v-else class="library-file-list">
        <li v-for="path in paths" :key="path">
          <label class="library-file-choice"><input v-model="selected" type="checkbox" :value="path" :disabled="!!busy"> {{ path }}</label>
        </li>
      </ul>
    </section>
    <section v-if="batch" class="ps-card library-panel library-operation" aria-labelledby="import-results">
      <h2 id="import-results">逐项导入结果</h2>
      <ul class="library-keywords library-summary" aria-label="导入结果汇总">
        <li v-for="(label, status) in statuses" :key="status" class="ps-badge">{{ label }} {{ batch[status] }}</li>
      </ul>
      <div class="library-table-scroll">
        <table class="library-table">
          <thead><tr><th scope="col">来源</th><th scope="col">结果</th><th scope="col">说明</th></tr></thead>
          <tbody>
            <tr v-for="(item, index) in batch.items" :key="index">
              <th scope="row">
                <RouterLink v-if="item.paper_id" :to="{ name: 'paper', params: { paperId: item.paper_id } }">{{ item.source_name }}</RouterLink>
                <template v-else>{{ item.source_name }}</template>
                <span v-if="item.row"> · 第 {{ item.row }} 条</span>
              </th>
              <td>{{ item.metadata_updated ? '已补录元数据' : statuses[item.status] }}</td><td>{{ item.message }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue';
import { importFiles, listFolderFiles, selectFolder, syncFolder } from '../api/library.js';

const bindingKey = 'paper-search-managed-folder';
const statuses = { imported: '已导入', versioned: '已更新版本', skipped: '已跳过', failed: '失败' };
const folder = ref(readBinding());
const paths = ref([]);
const selected = ref([]);
const batch = ref(null);
const busy = ref('');
const notice = ref('');
const error = ref('');

function readBinding() {
  try {
    const binding = JSON.parse(sessionStorage.getItem(bindingKey));
    return Number.isSafeInteger(binding?.folder_id) && binding.folder_id > 0 ? binding : null;
  } catch {
    return null;
  }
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
  paths.value = data.items.map((entry) => entry.relative_path);
  const available = new Set(paths.value);
  selected.value = selected.value.filter((value) => available.has(value));
}

function chooseFolder() {
  return run('请在本机窗口选择资料目录…', async () => {
    const binding = await selectFolder();
    if (!binding) {
      notice.value = '已取消目录选择。';
      return;
    }
    folder.value = binding;
    sessionStorage.setItem(bindingKey, JSON.stringify(binding));
    paths.value = [];
    selected.value = [];
    batch.value = null;
    await readFiles();
  });
}

function importSelected() {
  return run('正在导入所选文件…', async () => {
    batch.value = await importFiles(folder.value.folder_id, selected.value);
    selected.value = [];
  });
}

function synchronize() {
  return run('正在同步目录…', async () => {
    const result = await syncFolder(folder.value.folder_id);
    notice.value = `同步完成。更新 ${result.versioned} 篇，回收 ${result.trashed} 篇。`;
    await readFiles();
  });
}

onMounted(() => {
  if (folder.value) run('正在读取文件…', readFiles);
});
</script>
