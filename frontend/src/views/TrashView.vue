<template>
  <div class="library-page">
    <RouterLink class="library-back" :to="{ name: 'library' }">← 返回文献管理</RouterLink>
    <header class="library-title"><h1>回收站</h1></header>
    <p v-if="error" class="ps-alert ps-alert--danger" role="alert">{{ error }}</p>
    <p v-if="notice" role="status">{{ notice }}</p>
    <p v-if="loading" role="status">正在读取回收站…</p>
    <button v-else-if="!listing" class="ps-btn library-retry" @click="load()">重试</button>
    <p v-else-if="!listing.items.length" class="ps-card library-panel">回收站为空。</p>
    <section v-else class="ps-card library-panel library-operation">
      <div class="library-table-scroll">
        <table class="library-table">
          <thead><tr><th scope="col">文献</th><th scope="col">回收时间</th><th scope="col">保留版本</th><th scope="col">操作</th></tr></thead>
          <tbody>
            <tr v-for="paper in listing.items" :key="paper.paper_id">
              <th scope="row">{{ paper.title }}</th>
              <td><time :datetime="paper.deleted_at">{{ formatLibraryDate(paper.deleted_at) }}</time></td>
              <td>{{ paper.version_count }}</td>
              <td><button class="ps-btn" :disabled="restoring !== null" :aria-label="`恢复 ${paper.title}`" @click="restore(paper)">
                {{ restoring === paper.paper_id ? '正在恢复…' : '恢复' }}
              </button></td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="listing.total > listing.page_size" class="library-actions" aria-label="回收站分页">
        <button class="ps-btn" :disabled="listing.page === 1 || restoring !== null" @click="load(listing.page - 1)">上一页</button>
        <span>第 {{ listing.page }} 页 · 共 {{ listing.total }} 篇</span>
        <button class="ps-btn" :disabled="listing.page * listing.page_size >= listing.total || restoring !== null" @click="load(listing.page + 1)">下一页</button>
      </div>
    </section>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue';
import { listTrash, restorePaper } from '../api/library.js';
import { formatLibraryDate } from '../utils/library-date.js';

const listing = ref(null);
const loading = ref(false);
const restoring = ref(null);
const notice = ref('');
const error = ref('');

async function load(page = 1) {
  if (loading.value) return;
  loading.value = true;
  error.value = '';
  try {
    let response = await listTrash(page);
    const lastPage = Math.max(1, Math.ceil(response.total / response.page_size));
    if (page > lastPage) response = await listTrash(lastPage);
    listing.value = response;
  } catch (failure) {
    error.value = failure.message;
  } finally {
    loading.value = false;
  }
}

async function restore(paper) {
  if (restoring.value !== null) return;
  restoring.value = paper.paper_id;
  notice.value = '';
  error.value = '';
  try {
    await restorePaper(paper.paper_id);
    notice.value = `已恢复《${paper.title}》。`;
    await load(listing.value.page);
  } catch (failure) {
    error.value = failure.message;
  } finally {
    restoring.value = null;
  }
}

onMounted(() => load());
</script>
