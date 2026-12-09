<template>
  <div class="library-page">
    <header class="library-title">
      <div>
        <h1>RSS 推荐</h1>
        <p class="library-muted" data-test="rss-updated">
          最后更新 <time v-if="cache.updated_at" :datetime="cache.updated_at">{{ formatLibraryDate(cache.updated_at) }}</time>
          <template v-else>尚未更新</template>
        </p>
      </div>
      <button class="ps-btn ps-btn--primary" :disabled="busy" @click="load(true)">
        {{ refreshing ? '正在刷新…' : '刷新推荐' }}
      </button>
    </header>
    <p v-if="error" class="ps-alert ps-alert--danger" role="alert">{{ error }}</p>
    <p v-if="busy && !refreshing" role="status">正在读取推荐缓存…</p>
    <p v-else-if="!cache.items.length && !error" class="ps-card library-panel">
      {{ cache.updated_at ? '暂无与当前文献库匹配的文章。' : '暂无推荐缓存。导入带关键词的文献后，可刷新订阅查看推荐。' }}
    </p>
    <article v-for="item in cache.items" :key="item.url" class="ps-card library-panel library-recommendation">
      <header class="library-section-head">
        <div>
          <h2>{{ item.title }}</h2>
          <p>{{ item.source }} · {{ item.published_at ? formatLibraryDate(item.published_at) : '发布日期未知' }}</p>
        </div>
        <a v-if="isWebLink(item.url)" :href="item.url" target="_blank" rel="noopener noreferrer" class="ps-btn">打开原文</a>
      </header>
      <div class="library-keywords">
        <strong>匹配关键词</strong>
        <span v-for="keyword in item.matched_keywords" :key="keyword" class="ps-badge ps-badge--primary">{{ keyword }}</span>
      </div>
      <ul class="library-link-list" aria-label="关联文献">
        <li v-for="paper in item.related_papers" :key="paper.paper_id">
          <RouterLink :to="{ name: 'paper', params: { paperId: paper.paper_id } }">{{ paper.title }}</RouterLink>
        </li>
      </ul>
    </article>
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue';
import { requestJson } from '../api/client.js';
import { formatLibraryDate } from '../utils/library-date.js';

const cache = ref({ updated_at: null, items: [] });
const busy = ref(false);
const refreshing = ref(false);
const error = ref('');
let controller;

function isWebLink(url) {
  return typeof url === 'string' && /^https?:\/\//i.test(url);
}

async function load(refresh = false) {
  if (busy.value) return;
  controller = new AbortController();
  busy.value = true;
  refreshing.value = refresh;
  error.value = '';
  try {
    cache.value = await requestJson(refresh ? '/recommendations/refresh' : '/recommendations', {
      method: refresh ? 'POST' : 'GET', signal: controller.signal
    });
  } catch (failure) {
    if (!controller.signal.aborted) {
      error.value = failure.message;
      if (refresh && cache.value.updated_at) error.value += '。仍显示上次成功更新的推荐。';
    }
  } finally {
    busy.value = false;
    refreshing.value = false;
  }
}

onMounted(() => load());
onBeforeUnmount(() => controller?.abort());
</script>
