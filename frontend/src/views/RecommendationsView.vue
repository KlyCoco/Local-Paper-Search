<template>
  <div class="lw lw-page lw-recommendations">
    <header class="lw-page-head lw-rss-head">
      <div>
        <p class="lw-eyebrow">RSS · 学术发现中心</p>
        <h1>RSS 推荐</h1>
        <p class="lw-sub">
          从已启用的学术订阅源获取新论文，并按本地文献兴趣排序。
          <strong>内容相似度仅供排序参考，不代表准确率或录用概率。</strong>
        </p>
      </div>
      <div class="lw-head-actions">
        <button class="lw-btn lw-btn--primary" :disabled="busy" @click="load(true)">
          <LwIcon name="refresh" :size="15" />
          {{ refreshing ? '正在刷新…' : '刷新推荐' }}
        </button>
      </div>
    </header>

    <section class="lw-rss-statusbar" aria-label="推荐获取状态">
      <div class="lw-stat">
        <span class="lw-stat__label"><LwIcon name="clock" :size="13" />最近成功获取</span>
        <span class="lw-stat__value lw-stat__value--text" data-test="rss-updated">
          <time v-if="cache.updated_at" :datetime="cache.updated_at">{{ formatLibraryDate(cache.updated_at) }}</time>
          <template v-else>尚未更新</template>
        </span>
        <span class="lw-stat__hint">{{ showingCache ? '当前展示上次成功缓存' : '时间来自本地推荐缓存' }}</span>
      </div>
      <div class="lw-stat">
        <span class="lw-stat__label"><LwIcon name="rss" :size="13" />缓存文献</span>
        <span class="lw-stat__value">{{ totalCount }}<span style="font-size: 11.5px; font-weight: 500; color: var(--lw-ink-3)"> 篇</span></span>
        <span class="lw-stat__hint">本次读取 {{ cache.items?.length ?? 0 }} 篇个性化推荐</span>
      </div>
      <div class="lw-stat">
        <span class="lw-stat__label"><LwIcon name="sparkles" :size="13" />本次新增</span>
        <span class="lw-stat__value">{{ cache.new_count == null ? '—' : `${cache.new_count} 篇` }}</span>
        <span class="lw-stat__hint">仅在联网刷新后统计</span>
      </div>
      <div class="lw-stat">
        <span class="lw-stat__label"><LwIcon name="sliders" :size="13" />推荐模式</span>
        <span class="lw-stat__value lw-stat__value--text">{{ cache.mode === 'latest' ? '最新文献' : '个性化匹配' }}</span>
        <span class="lw-stat__hint">{{ cache.mode === 'latest' ? '本地文献不足，按发布时间排序' : '依据本地文献关键词与摘要' }}</span>
      </div>
      <div class="lw-stat lw-stat--status">
        <span class="lw-stat__label"><LwIcon name="link" :size="13" />联网状态</span>
        <span class="lw-stat__value">
          <span class="lw-dot-indicator" :class="connectionTone" />
          {{ networkStatus }}
        </span>
        <span class="lw-stat__hint">{{ error ? '可稍后重试刷新' : '刷新会请求已启用的订阅源' }}</span>
      </div>
    </section>

    <div class="lw-rss-toolbar">
      <nav class="lw-tabs" role="tablist" aria-label="文献发现视图">
        <button
          v-for="view in views"
          :key="view.id"
          type="button"
          class="lw-tab"
          :class="{ 'is-active': active === view.id }"
          role="tab"
          :aria-selected="active === view.id"
          @click="active = view.id"
        >
          <LwIcon :name="view.icon" :size="14" />
          {{ view.label }}
          <span v-if="view.id !== 'settings'" class="lw-tab__count">{{ counts[view.id] ?? 0 }}</span>
        </button>
      </nav>
      <p v-if="active !== 'settings'" class="lw-disclaimer">
        <LwIcon name="info" :size="14" />
        相似度由标题、摘要与关键词向量计算；推荐原因为匹配依据，不代表论文质量评价。
      </p>
    </div>

    <DiscoverySettings v-if="active === 'settings'" @saved="reloadSettings" />

    <p v-if="error" class="lw-status lw-status--danger" role="alert">
      <LwIcon name="alert" :size="15" />{{ error }}
    </p>

    <template v-if="active !== 'settings'">
      <div class="lw-rss-filterbar">
        <label class="lw-search">
          <LwIcon name="search" :size="15" />
          <input v-model="query" class="lw-input" type="search" placeholder="搜索标题、作者、关键词、摘要…" aria-label="搜索推荐文献">
          <button v-if="query" type="button" class="lw-search__clear" aria-label="清空搜索" @click="query = ''">
            <LwIcon name="x" :size="13" />
          </button>
        </label>
        <select v-model="sourceFilter" class="lw-select" aria-label="按来源筛选">
          <option value="all">全部来源</option>
          <option v-for="source in sources" :key="source" :value="source">{{ source }}</option>
        </select>
        <span class="lw-stat__hint" aria-live="polite">
          显示 {{ filtered.length }} / {{ displayed.length }} 篇
        </span>
      </div>

      <details class="lw-about">
        <summary><LwIcon name="download" :size="14" />按 arXiv 编号下载或直接入库</summary>
        <form class="arxiv-form" @submit.prevent="download(arxivInput.trim())">
          <label class="lw-field">arXiv 编号或链接
            <input v-model="arxivInput" class="lw-input" maxlength="512" placeholder="例如 1810.04805" required>
          </label>
          <button class="lw-btn" :disabled="!!downloading || !arxivInput.trim()">下载 arXiv PDF</button>
          <button type="button" class="lw-btn lw-btn--primary" :disabled="!!downloading || !arxivInput.trim()"
                  @click="download(arxivInput.trim(), true)">下载并加入文献库</button>
        </form>
      </details>

      <p v-if="downloading || downloadNotice" class="lw-notice" role="status">
        <LwIcon name="clock" :size="15" />{{ downloading ? '正在从 arXiv 获取 PDF…' : downloadNotice }}
      </p>
      <p v-if="downloadError" class="lw-status lw-status--danger" role="alert">
        <LwIcon name="alert" :size="15" />{{ downloadError }}
      </p>
      <p v-if="busy" class="lw-notice" role="status">
        <LwIcon name="refresh" :size="15" />{{ refreshing ? '正在从学术订阅源获取文献…' : '正在读取推荐缓存…' }}
      </p>
      <p v-else-if="cache.no_enabled_feeds && !error" class="lw-notice" role="status">
        <LwIcon name="info" :size="15" />尚未启用订阅源。请在「订阅与兴趣」中配置并启用 RSS / Atom 地址。
      </p>
      <p v-else-if="cache.no_new_items && !error" class="lw-notice" role="status">
        <LwIcon name="info" :size="15" />订阅源暂时没有文章。{{ cache.updated_at ? '仍显示上次成功获取的缓存。' : '可稍后刷新。' }}
      </p>
      <p v-else-if="active === 'personal' && cache.mode === 'latest' && cache.items.length" class="lw-notice" role="status">
        <LwIcon name="info" :size="15" />本地文献库为空，当前显示订阅源的最新论文。
      </p>

      <div v-if="!busy && !filtered.length" class="lw-empty">
        <span class="lw-empty__icon"><LwIcon :name="filteredOut ? 'search' : 'rss'" :size="19" /></span>
        <template v-if="filteredOut">
          <strong>没有匹配的文献</strong>
          <p>调整搜索关键词或来源筛选，查看其他推荐结果。</p>
        </template>
        <template v-else-if="cache.updated_at || (!error && !cache.no_new_items)">
          <strong>{{ emptyTitle }}</strong>
          <p>{{ emptyHint }}</p>
        </template>
      </div>

      <div v-if="pageItems.length" class="lw-feed-list">
        <article v-for="item in pageItems" :key="item.url" class="lw-feed-card">
          <div class="lw-feed-card__top">
            <span class="lw-feed-card__source"><LwIcon name="rss" :size="13" />{{ item.source || '订阅源' }}</span>
            <time v-if="item.published_at" class="lw-feed-card__date" :datetime="item.published_at">{{ formatLibraryDate(item.published_at) }}</time>
            <span v-else class="lw-feed-card__date">发布日期未知</span>
            <button
              class="lw-btn lw-btn--ghost lw-btn--sm lw-fav"
              :disabled="favoriteBusy"
              :aria-pressed="favoriteUrls.has(item.url)"
              @click="favorite(item)"
            >
              <LwIcon name="star" :size="13" />
              {{ favoriteUrls.has(item.url) ? '已收藏' : '收藏' }}
            </button>
          </div>

          <h2 class="lw-feed-card__title"><MathText :text="item.title" /></h2>
          <p class="lw-feed-card__authors">{{ item.authors?.join('、') || '作者未知' }}</p>
          <p v-if="item.categories?.length" class="lw-stat__hint">分类：{{ item.categories.join('、') }}</p>

          <div class="lw-feed-card__actions">
            <button
              v-if="isArxiv(item.url)"
              class="lw-btn lw-btn--primary"
              :disabled="!!downloading"
              @click="download(item.url, true)"
            ><LwIcon name="download" :size="15" />下载并加入文献库</button>
            <button v-if="isArxiv(item.url)" class="lw-btn" :disabled="!!downloading" @click="download(item.url)">
              下载 PDF
            </button>
            <a v-if="isWebLink(item.url)" :href="item.url" target="_blank" rel="noopener noreferrer" class="lw-btn">
              <LwIcon name="external" :size="14" />查看原文
            </a>
          </div>

          <div class="lw-feed-card__signals">
            <SimilarityMeter v-if="item.relevance != null" :value="item.relevance" />
            <span class="lw-disclaimer">
              <LwIcon name="info" :size="13" />余弦相似度，仅用于排序，不代表准确率或概率。
            </span>
          </div>

          <p v-if="item.reason" class="lw-reason">
            <LwIcon name="sparkles" :size="14" />
            <span><strong>推荐原因：</strong>{{ item.reason }}</span>
          </p>

          <div v-if="item.matched_keywords?.length" class="lw-chip-row">
            <span class="lw-stat__hint" style="margin-right: 2px">匹配关键词</span>
            <span v-for="keyword in item.matched_keywords" :key="keyword" class="lw-chip lw-chip--accent">{{ keyword }}</span>
          </div>

          <div v-if="item.related_papers?.length" class="lw-related">
            <strong>关联本地文献</strong>
            <ul aria-label="关联本地文献">
              <li v-for="paper in item.related_papers" :key="paper.paper_id">
                <RouterLink :to="{ name: 'paper', params: { paperId: paper.paper_id } }">{{ paper.title }}</RouterLink>
              </li>
            </ul>
          </div>

          <details v-if="item.abstract" class="lw-feed-card__abstract">
            <summary>摘要</summary>
            <p><MathText :text="item.abstract" /></p>
          </details>
        </article>
      </div>

      <nav v-if="pageCount > 1" class="lw-pagination" aria-label="推荐列表分页">
        <span>共 {{ filtered.length }} 篇 · 第 {{ safePage }} / {{ pageCount }} 页</span>
        <div class="lw-pagination__pages">
          <button class="lw-page-chip" :disabled="safePage <= 1" @click="page = safePage - 1">上一页</button>
          <span class="lw-page-chip is-active" aria-current="page">{{ safePage }}</span>
          <button class="lw-page-chip" :disabled="safePage >= pageCount" @click="page = safePage + 1">下一页</button>
        </div>
      </nav>
    </template>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { requestJson } from '../api/client.js';
import { downloadArxivPdf } from '../api/library.js';
import MathText from '../components/MathText.vue';
import DiscoverySettings from '../components/DiscoverySettings.vue';
import LwIcon from '../components/library/LwIcon.vue';
import SimilarityMeter from '../components/library/SimilarityMeter.vue';
import { formatLibraryDate } from '../utils/library-date.js';

const cache = ref({ updated_at: null, items: [] });
const views = [
  { id: 'personal', label: '个性化推荐', icon: 'sparkles' },
  { id: 'latest', label: '最新文献', icon: 'rss' },
  { id: 'saved', label: '收藏', icon: 'star' },
  { id: 'settings', label: '订阅与兴趣', icon: 'sliders' }
];
const active = ref('personal');
const displayed = computed(() => ({ personal: cache.value.items, latest: cache.value.latest_items,
  saved: cache.value.favorites }[active.value] || []));
const counts = computed(() => ({
  personal: cache.value.items?.length ?? 0,
  latest: cache.value.latest_items?.length ?? 0,
  saved: cache.value.favorites?.length ?? 0
}));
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
const downloadNotice = ref('');
const downloadError = ref('');
const query = ref('');
const sourceFilter = ref('all');
const page = ref(1);
const PAGE_SIZE = 8;
let controller;

const totalCount = computed(() => cache.value.fetched_count ?? cache.value.items?.length ?? 0);
const sources = computed(() => [...new Set(displayed.value.map((item) => item.source).filter(Boolean))].sort());
const filtered = computed(() => {
  const term = query.value.trim().toLowerCase();
  return displayed.value.filter((item) => {
    if (sourceFilter.value !== 'all' && item.source !== sourceFilter.value) return false;
    if (!term) return true;
    return [item.title, ...(item.authors || []), item.source, ...(item.categories || []),
      ...(item.matched_keywords || []), item.reason, item.abstract]
      .filter(Boolean).join(' ').toLowerCase().includes(term);
  });
});
const pageCount = computed(() => Math.max(1, Math.ceil(filtered.value.length / PAGE_SIZE)));
const safePage = computed(() => Math.min(page.value, pageCount.value));
const pageItems = computed(() => filtered.value.slice((safePage.value - 1) * PAGE_SIZE, safePage.value * PAGE_SIZE));
const filteredOut = computed(() => !!displayed.value.length && !filtered.value.length);
const emptyTitle = computed(() => (active.value === 'saved' ? '暂无收藏'
  : active.value === 'latest' ? '暂无订阅文献' : cache.value.updated_at ? '暂无与当前文献库匹配的文章' : '暂无推荐缓存'));
const emptyHint = computed(() => (cache.value.updated_at ? '可在顶部刷新推荐，或前往「订阅与兴趣」调整数据源。'
  : '点击「刷新推荐」获取学术文献。'));
const connectionTone = computed(() => {
  if (refreshing.value) return 'is-busy';
  if (networkStatus.value === '联网获取成功') return 'is-live';
  if (cache.value.updated_at) return 'is-cache';
  return '';
});

watch([active, query, sourceFilter], () => { page.value = 1; });
watch(() => displayed.value.length, () => {
  if (page.value > pageCount.value) page.value = pageCount.value;
});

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
  downloadNotice.value = '';
  downloadError.value = '';
  downloading.value = true;
  try {
    if (addToLibrary) {
      const result = await requestJson('/arxiv/import', { method: 'POST', body: { identifier } });
      downloadNotice.value = result.failed ? result.items[0].message : result.skipped ? '库内已有相同原件，已跳过。' : '已下载并加入文献库。';
    } else {
      downloadNotice.value = `已下载 ${await downloadArxivPdf(identifier)}`;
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
.arxiv-form {
  display: flex;
  align-items: flex-end;
  gap: 8px;
  flex-wrap: wrap;
  padding: 0 11px 10px;
}
.arxiv-form .lw-field { flex: 1 1 240px; font-size: 12px; }
.arxiv-form .lw-btn { min-height: 34px; }
.lw-feed-card__abstract summary {
  width: fit-content;
  color: var(--lw-ink-2);
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
}
.lw-feed-card__abstract summary:hover { color: var(--lw-accent); }
.lw-rss-filterbar input[type='search']::-webkit-search-cancel-button { display: none; }
@media (max-width: 720px) {
  .arxiv-form { align-items: stretch; }
  .lw-feed-card__actions .lw-btn--primary { flex: 1 1 100%; }
}
</style>
