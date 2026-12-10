<template>
  <div class="library-page recommendations-page">
    <header class="library-title">
      <div>
        <h1>RSS 推荐</h1>
        <p class="library-muted" data-test="rss-updated">
          最近成功获取论文 · <time v-if="cache.updated_at" :datetime="cache.updated_at">{{ formatLibraryDate(cache.updated_at) }}</time>
          <template v-else>尚未更新</template>
          · 当前 {{ cache.fetched_count ?? cache.items.length }} 篇
          · 本次新增 {{ cache.new_count == null ? '—' : `${cache.new_count} 篇` }}
          · {{ networkStatus }}
        </p>
        <p v-if="showingCache" class="library-muted" role="status">当前展示历史缓存。</p>
      </div>
      <button class="ps-btn ps-btn--primary" :disabled="busy" @click="load(true)">
        {{ refreshing ? '正在刷新…' : '刷新推荐' }}
      </button>
    </header>
    <nav class="discovery-switch" aria-label="文献发现视图">
      <button v-for="view in views" :key="view.id" type="button" class="ps-btn"
              :class="{ 'ps-btn--primary': active === view.id }" :aria-pressed="active === view.id"
              @click="active = view.id">{{ view.label }}</button>
    </nav>
    <DiscoverySettings v-if="active === 'settings'" @saved="reloadSettings" />
    <p v-if="error" class="ps-alert ps-alert--danger" role="alert">{{ error }}</p>
    <template v-if="active !== 'settings'">
    <details class="ps-card arxiv-download">
      <summary>按 arXiv 编号下载</summary>
      <form class="library-actions" @submit.prevent="download(arxivInput.trim())">
        <label class="library-field">arXiv 编号或链接
          <input v-model="arxivInput" maxlength="512" placeholder="1810.04805" required>
        </label>
        <button class="ps-btn" :disabled="!!downloading || !arxivInput.trim()">下载 arXiv PDF</button>
        <button type="button" class="ps-btn" :disabled="!!downloading || !arxivInput.trim()"
                @click="download(arxivInput.trim(), true)">下载并入库</button>
      </form>
    </details>
    <p v-if="downloading || downloaded" class="library-muted" role="status">{{ downloading ? '正在从 arXiv 获取 PDF…' : downloaded }}</p>
    <p v-if="downloadError" class="ps-alert ps-alert--danger" role="alert">{{ downloadError }}</p>
    <p v-if="busy" class="library-muted" role="status">{{ refreshing ? '正在从学术订阅源获取文献…' : '正在读取推荐缓存…' }}</p>
    <p v-else-if="cache.no_enabled_feeds && !error" class="library-muted" role="status">请在订阅设置中启用数据源。</p>
    <p v-else-if="cache.no_new_items && !error" class="library-muted" role="status">
      订阅源暂时没有文章。{{ cache.updated_at ? '仍显示上次成功获取的缓存。' : '可稍后刷新。' }}
    </p>
    <p v-else-if="active === 'personal' && cache.mode === 'latest' && cache.items.length" class="library-muted" role="status">本地文献库为空，当前显示订阅源的最新论文。</p>
    <p v-if="!busy && !displayed.length && (cache.updated_at || (!error && !cache.no_new_items))" class="ps-card library-panel" role="status">
      {{ active === 'saved' ? '暂无收藏。' : active === 'latest' ? '暂无订阅文献。' : cache.updated_at ? '暂无与当前文献库匹配的文章。' : '暂无推荐缓存。点击「刷新推荐」获取学术文献。' }}
    </p>
    <article v-for="item in displayed" :key="item.url" class="ps-card library-panel library-recommendation">
      <header class="library-section-head">
        <div class="recommendation-heading">
          <h2><MathText :text="item.title" /></h2>
          <p>{{ item.authors?.join('、') || '作者未知' }}</p>
          <p>
            {{ item.source }} ·
            <time v-if="item.published_at" :datetime="item.published_at">{{ formatLibraryDate(item.published_at) }}</time>
            <span v-else>发布日期未知</span>
            <template v-if="item.categories?.length"> · {{ item.categories.join('、') }}</template>
          </p>
        </div>
        <div class="recommendation-actions">
          <div v-if="item.relevance != null" class="recommendation-score">
            <strong>相关度 {{ percent.format(item.relevance) }}</strong>
            <meter :value="item.relevance" min="0" max="1" aria-label="余弦相似度"></meter>
          </div>
          <a v-if="isWebLink(item.url)" :href="item.url" target="_blank" rel="noopener noreferrer" class="ps-btn">查看原文</a>
          <button v-if="isArxiv(item.url)" class="ps-btn" :disabled="!!downloading" @click="download(item.url)">下载 PDF</button>
          <button v-if="isArxiv(item.url)" class="ps-btn" :disabled="!!downloading" @click="download(item.url, true)">下载并入库</button>
          <button class="ps-btn" :disabled="favoriteBusy" :aria-pressed="favoriteUrls.has(item.url)"
                  @click="favorite(item)">{{ favoriteUrls.has(item.url) ? '取消收藏' : '收藏' }}</button>
        </div>
      </header>
      <p v-if="item.reason" class="recommendation-reason">{{ item.reason }}</p>
      <div v-if="item.matched_keywords.length" class="library-keywords">
        <strong>匹配关键词</strong>
        <span v-for="keyword in item.matched_keywords" :key="keyword" class="ps-badge ps-badge--primary">{{ keyword }}</span>
      </div>
      <div v-if="item.related_papers.length" class="recommendation-links">
        <strong>关联文献</strong>
        <ul class="library-link-list" aria-label="关联文献">
          <li v-for="paper in item.related_papers" :key="paper.paper_id">
            <RouterLink :to="{ name: 'paper', params: { paperId: paper.paper_id } }">{{ paper.title }}</RouterLink>
          </li>
        </ul>
      </div>
      <details v-if="item.abstract" @toggle="expanded[item.url] = $event.currentTarget.open">
        <summary>摘要</summary>
        <p v-if="expanded[item.url]" class="library-abstract"><MathText :text="item.abstract" /></p>
      </details>
    </article>
    </template>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue';
import { requestJson } from '../api/client.js';
import { downloadArxivPdf } from '../api/library.js';
import MathText from '../components/MathText.vue';
import DiscoverySettings from '../components/DiscoverySettings.vue';
import { formatLibraryDate } from '../utils/library-date.js';

const cache = ref({ updated_at: null, items: [] });
const views = [{ id: 'personal', label: '个性化推荐' }, { id: 'latest', label: '最新文献' },
  { id: 'settings', label: '订阅与研究兴趣管理' }, { id: 'saved', label: '收藏' }];
const active = ref('personal');
const displayed = computed(() => ({ personal: cache.value.items, latest: cache.value.latest_items,
  saved: cache.value.favorites }[active.value] || []));
const favoriteUrls = computed(() => new Set(cache.value.favorites?.map((item) => item.url)));
const favoriteBusy = ref(false);
const networkStatus = ref('未请求订阅源');
const liveResults = ref(false);
const showingCache = computed(() => !!cache.value.fetched_count && !liveResults.value);
const busy = ref(false);
const refreshing = ref(false);
const error = ref('');
const arxivInput = ref('');
const downloading = ref(false);
const downloaded = ref('');
const downloadError = ref('');
const expanded = ref({});
const percent = new Intl.NumberFormat('zh-CN', { style: 'percent', maximumFractionDigits: 1 });
let controller;

function isWebLink(url) {
  return typeof url === 'string' && /^https?:\/\//i.test(url);
}

function isArxiv(url) {
  try {
    const link = new URL(url);
    return isWebLink(url) && ['arxiv.org', 'www.arxiv.org', 'export.arxiv.org'].includes(link.hostname)
      && /^\/(abs|pdf)\//.test(link.pathname);
  } catch {
    return false;
  }
}

async function download(identifier, addToLibrary = false) {
  if (!identifier || downloading.value) return;
  downloaded.value = '';
  downloadError.value = '';
  downloading.value = true;
  try {
    if (addToLibrary) {
      const result = await requestJson('/arxiv/import', { method: 'POST', body: { identifier } });
      downloaded.value = result.failed ? result.items[0].message : result.skipped ? '库内已有相同原件，已跳过。' : '已下载并加入文献库。';
    } else {
      downloaded.value = `已下载 ${await downloadArxivPdf(identifier)}`;
    }
  } catch (failure) {
    downloadError.value = failure.status ? failure.message : '无法连接本地服务，请稍后重试。';
  } finally {
    downloading.value = false;
  }
}

async function favorite(item) {
  favoriteBusy.value = true;
  downloadError.value = '';
  const enabled = !favoriteUrls.value.has(item.url);
  try {
    await requestJson('/recommendations/favorite', { method: 'PUT', body: { url: item.url, enabled } });
    cache.value.favorites = enabled ? [item, ...(cache.value.favorites || [])] : cache.value.favorites.filter((entry) => entry.url !== item.url);
  } catch (failure) {
    downloadError.value = failure.message;
  } finally {
    favoriteBusy.value = false;
  }
}

async function load(refresh = false) {
  controller?.abort();
  const request = new AbortController();
  controller = request;
  busy.value = true;
  refreshing.value = refresh;
  error.value = '';
  liveResults.value = false;
  networkStatus.value = refresh ? '正在请求订阅源' : '本次尚未联网验证';
  delete cache.value.new_count;
  try {
    cache.value = await requestJson(refresh ? '/recommendations/refresh' : '/recommendations', {
      method: refresh ? 'POST' : 'GET', signal: request.signal
    });
    if (refresh) {
      liveResults.value = !cache.value.no_enabled_feeds && !cache.value.no_new_items;
      networkStatus.value = cache.value.no_enabled_feeds ? '无启用订阅'
        : cache.value.no_new_items ? '联网成功，订阅源暂无论文' : '联网获取成功';
    }
  } catch (failure) {
    if (!request.signal.aborted) {
      error.value = failure.message;
      networkStatus.value = refresh ? '刷新失败' : '本地服务读取失败';
      if (refresh && cache.value.updated_at) error.value += '。仍显示上次成功更新的推荐。';
    }
  } finally {
    if (controller === request) {
      busy.value = false;
      refreshing.value = false;
    }
  }
}

async function reloadSettings(feedsChanged) {
  await load();
  if (feedsChanged && !busy.value && !controller.signal.aborted) await load(true);
}

onMounted(async () => {
  await load();
  if (!controller.signal.aborted && cache.value.mode === 'latest' && !cache.value.updated_at) await load(true);
});
onBeforeUnmount(() => controller?.abort());
</script>

<style scoped>
.recommendations-page :is(button, .library-recommendation .ps-btn) { min-height: 44px; }
.discovery-switch { display: flex; flex-wrap: wrap; gap: 8px; }
.arxiv-download { padding: 10px 16px; }
.arxiv-download summary { cursor: pointer; }
.arxiv-download form { align-items: end; margin-top: 10px; }
.arxiv-download label { flex: 1 1 16rem; }
.library-recommendation { gap: 8px; padding: clamp(12px, 2vw, 18px); }
.recommendation-heading { flex: 1 1 28rem; min-width: 0; overflow-wrap: anywhere; }
.recommendation-heading h2 { margin-bottom: 4px; }
.recommendation-actions, .recommendation-links { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.recommendation-score { display: grid; gap: 2px; font-size: 14px; }
.recommendation-score meter { width: 100%; height: 8px; }
.recommendation-links { font-size: 14px; overflow-wrap: anywhere; }
.recommendation-reason { margin: 0; font-size: 14px; color: var(--ps-text-secondary); overflow-wrap: anywhere; }
.library-recommendation summary { width: fit-content; min-height: 32px; align-content: center; cursor: pointer; }
.library-recommendation .library-abstract { margin-block: 6px 2px; line-height: 1.55; }
</style>
