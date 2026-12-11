<template>
  <div class="rc-page">
    <header class="rc-hero">
      <div class="rc-hero__intro">
        <p class="rc-kicker">RSS · ACADEMIC DISCOVERY</p>
        <div class="rc-hero__titleline">
          <h1>学术订阅与个性化发现</h1>
          <span class="rc-mode-pill" :class="{ 'is-latest': cache.mode === 'latest' }">
            <LwIcon :name="cache.mode === 'latest' ? 'rss' : 'sparkles'" :size="12" />
            {{ cache.mode === 'latest' ? '最新文献兜底' : '个性化推荐' }}
          </span>
        </div>
        <p class="rc-hero__sub">
          从真实订阅源获取论文元数据，按本地文献与研究兴趣计算推荐。
          <strong>相似度只表示内容匹配程度，不代表准确率或论文质量。</strong>
        </p>
      </div>
      <div class="rc-hero__actions">
        <span class="rc-net-pill" :class="`is-${network.tone}`" data-test="rss-network">
          <i aria-hidden="true" />
          {{ network.text }}
        </span>
        <button
          type="button"
          class="rc-btn rc-btn--primary rc-refresh"
          data-test="rss-refresh"
          :disabled="busy || settingsBusy"
          @click="refresh"
        >
          <LwIcon name="refresh" :size="15" :class="{ 'rc-spin': busy }" />
          {{ busy ? (phase === 'ranking' ? '正在计算推荐…' : '正在获取文献…') : '刷新推荐' }}
        </button>
      </div>
    </header>

    <section class="rc-overview" aria-label="订阅与推荐概览">
      <article class="rc-metric rc-metric--network">
        <span class="rc-metric__label"><LwIcon name="link" :size="12" />网络状态</span>
        <strong class="rc-metric__value">
          <i class="rc-status-dot" :class="`is-${network.tone}`" aria-hidden="true" />
          {{ network.text }}
        </strong>
        <span class="rc-metric__hint">{{ network.hint }}</span>
      </article>
      <article class="rc-metric">
        <span class="rc-metric__label"><LwIcon name="clock" :size="12" />最近成功获取</span>
        <strong class="rc-metric__value rc-metric__value--text" data-test="rss-updated">
          <time v-if="cache.updated_at" :datetime="cache.updated_at">{{ formatLibraryDate(cache.updated_at) }}</time>
          <template v-else>尚未更新</template>
        </strong>
        <span class="rc-metric__hint">{{ cache.updated_at ? '仅在订阅源成功响应后更新' : '尚无成功获取记录' }}</span>
      </article>
      <article class="rc-metric">
        <span class="rc-metric__label"><LwIcon name="database" :size="12" />候选文献库</span>
        <strong class="rc-metric__value">{{ candidateCount }}<em>篇</em></strong>
        <span class="rc-metric__hint">订阅元数据缓存，非 PDF 或正式馆藏</span>
      </article>
      <article class="rc-metric">
        <span class="rc-metric__label"><LwIcon name="layers" :size="12" />启用订阅频道</span>
        <strong class="rc-metric__value">{{ enabledChannels }}<em>/ {{ totalChannels }} 个</em></strong>
        <span class="rc-metric__hint">{{ platformCount }} 个平台 · 停用频道不参与推荐</span>
      </article>
      <article class="rc-metric">
        <span class="rc-metric__label"><LwIcon name="plus" :size="12" />上次刷新新增</span>
        <strong class="rc-metric__value" data-test="rss-new-count">{{ newCountLabel }}</strong>
        <span class="rc-metric__hint">按 arXiv ID / 规范链接去重</span>
      </article>
      <article class="rc-metric">
        <span class="rc-metric__label"><LwIcon name="sparkles" :size="12" />个性化推荐</span>
        <strong class="rc-metric__value">{{ personalizedCount }}<em>篇</em></strong>
        <span class="rc-metric__hint">{{ recommendationHint }}</span>
      </article>
    </section>

    <div v-if="refreshError" class="rc-alert" role="alert">
      <LwIcon name="alert" :size="15" />
      <p>{{ refreshError }}</p>
      <button type="button" class="rc-alert__close" aria-label="关闭提示" @click="refreshError = ''">
        <LwIcon name="x" :size="12" />
      </button>
    </div>
    <div v-if="dataError" class="rc-alert" role="alert">
      <LwIcon name="alert" :size="15" />
      <p>{{ dataError }}</p>
    </div>
    <div
      v-if="actionNotice || actionError"
      class="rc-actionbar"
      :class="actionError ? 'is-error' : 'is-ok'"
      :role="actionError ? 'alert' : 'status'"
      data-test="rss-action-feedback"
    >
      <LwIcon :name="actionError ? 'alert' : 'check-circle'" :size="14" />
      <p>{{ actionError || actionNotice }}</p>
      <button type="button" class="rc-actionbar__close" aria-label="关闭操作提示"
              @click="actionNotice = ''; actionError = ''">
        <LwIcon name="x" :size="12" />
      </button>
    </div>

    <section v-if="lastFetch" class="rc-runreport" :class="`is-${lastFetch.status}`" aria-label="上次刷新请求记录">
      <header class="rc-runreport__head">
        <div>
          <span class="rc-runreport__badge">
            <LwIcon :name="reportIcon" :size="12" />{{ reportTitle }}
          </span>
          <time v-if="lastFetch.attempted_at" :datetime="lastFetch.attempted_at">
            请求于 {{ formatLibraryDate(lastFetch.attempted_at) }}
          </time>
          <span v-if="lastFetch.feed_total" class="rc-runreport__summary">
            成功 {{ lastFetch.feed_ok }}/{{ lastFetch.feed_total }} · 响应 {{ reportFetchedCount }} 篇 ·
            新增 {{ lastFetch.new_count }} 篇 · 候选 {{ lastFetch.candidate_count }} 篇
          </span>
        </div>
        <p>{{ reportNote }}</p>
      </header>
      <ul v-if="lastFetch.feeds?.length" class="rc-runreport__feeds">
        <li v-for="feed in lastFetch.feeds" :key="feed.url" :class="{ 'is-fail': !feed.ok }">
          <i aria-hidden="true" />
          <b>{{ feed.channel || feed.name || hostOf(feed.url) }}</b>
          <span>{{ feed.ok ? `${feed.count} 篇` : feed.error || '请求失败' }}</span>
        </li>
      </ul>
    </section>

    <div class="rc-workspace" :class="{ 'is-refreshing': busy }">
      <RssSourcePanel
        :settings="settings"
        :feed-counts="feedCounts"
        :busy="busy || settingsBusy"
        :checking="checking"
        :feed-notice="feedNotice"
        :feed-error="feedError"
        @toggle-feed="toggleFeed"
        @remove-feed="removeFeed"
        @add-feed="addFeed"
        @add-interest="addInterest"
        @remove-interest="removeInterest"
      />

      <RssDiscoveryList
        v-model:active="active"
        v-model:query="query"
        v-model:source-filter="sourceFilter"
        v-model:sort-by="sortBy"
        :items="filteredItems"
        :counts="counts"
        :sources="sources"
        :sort-options="sortOptions"
        :favorite-urls="favoriteUrls"
        :selected-url="selectedUrl"
        :action-url="actionUrl"
        :loading="loading && !ready"
        @select="selectItem"
        @favorite="favorite"
        @import="importItem"
      />

      <RssArticleDetail
        :item="selectedItem"
        :favorite-urls="favoriteUrls"
        :action-busy="actionBusy"
        @favorite="favorite"
        @import="importItem"
        @download="downloadPdf"
      />
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { requestJson } from '../api/client.js';
import { downloadArxivPdf } from '../api/library.js';
import {
  checkDiscoveryFeed,
  fetchRecommendations,
  getDiscoverySettings,
  getRecommendations,
  saveDiscoverySettings,
  setRecommendationFavorite
} from '../api/recommendations.js';
import LwIcon from '../components/library/LwIcon.vue';
import RssArticleDetail from '../components/rss/RssArticleDetail.vue';
import RssDiscoveryList from '../components/rss/RssDiscoveryList.vue';
import RssSourcePanel from '../components/rss/RssSourcePanel.vue';
import { formatLibraryDate } from '../utils/library-date.js';
import { arxivId, hostOf, itemDateOrder } from '../utils/rss.js';
import '../styles/rss-center.css';

const cache = ref({
  updated_at: null, mode: 'latest', items: [], latest_items: [], favorites: [],
  candidate_count: 0, feed_counts: {}, feeds: [], feed_summary: null
});
const settings = ref(null);
const lastFetch = ref(null);
const ready = ref(false);
const loading = ref(false);
const busy = ref(false);
const phase = ref('idle');
const refreshError = ref('');
const dataError = ref('');
const feedError = ref('');
const feedNotice = ref('');
const checking = ref(false);
const settingsBusy = ref(false);
const active = ref('personal');
const query = ref('');
const sourceFilter = ref('all');
const sortBy = ref('relevance');
const selectedUrl = ref('');
const actionBusy = ref(false);
const actionUrl = ref('');
const actionNotice = ref('');
const actionError = ref('');
const lastAttemptFailed = ref(false);
let dataController;

const displayed = computed(() => ({
  personal: cache.value.items || [],
  latest: cache.value.latest_items || [],
  saved: cache.value.favorites || []
}[active.value] || []));
const counts = computed(() => ({
  personal: cache.value.items?.length ?? 0,
  latest: cache.value.latest_items?.length ?? 0,
  saved: cache.value.favorites?.length ?? 0
}));
const favoriteUrls = computed(() => new Set((cache.value.favorites || []).map((item) => item.url)));
const candidateCount = computed(() => cache.value.candidate_count ?? cache.value.fetched_count ?? 0);
const feedCounts = computed(() => cache.value.feed_counts || {});
const enabledChannels = computed(() => cache.value.feed_summary?.enabled_channels
  ?? cache.value.feeds?.filter((feed) => feed.enabled).length ?? 0);
const totalChannels = computed(() => cache.value.feed_summary?.channels ?? cache.value.feeds?.length ?? 0);
const platformCount = computed(() => cache.value.feed_summary?.platforms
  ?? new Set((cache.value.feeds || []).map((feed) => feed.platform || feed.name)).size);
const personalizedCount = computed(() => (cache.value.mode === 'personalized' ? cache.value.items?.length ?? 0 : 0));
const recommendationHint = computed(() => {
  if (cache.value.mode !== 'personalized') return '本地文献为空，当前按发布时间展示';
  const papers = settings.value?.local_paper_count ?? 0;
  const manual = settings.value?.interests?.length ?? 0;
  return manual ? `基于 ${papers} 篇本地文献与 ${manual} 个手动兴趣` : `基于 ${papers} 篇本地文献，尚未设置手动兴趣`;
});
const newCountLabel = computed(() => {
  if (!lastFetch.value || !['success', 'partial'].includes(lastFetch.value.status)) return '—';
  return `${lastFetch.value.new_count} 篇`;
});
const reportFetchedCount = computed(() => (lastFetch.value?.feeds || [])
  .filter((feed) => feed.ok).reduce((total, feed) => total + (feed.count || 0), 0));
const reportIcon = computed(() => ({
  success: 'check-circle', partial: 'warning', failed: 'alert', no_feeds: 'info'
}[lastFetch.value?.status] || 'info'));
const reportTitle = computed(() => ({
  success: '联网获取成功', partial: '部分频道失败', failed: '全部频道请求失败', no_feeds: '未启用订阅频道'
}[lastFetch.value?.status] || '刷新记录'));
const reportNote = computed(() => {
  const run = lastFetch.value;
  if (!run) return '';
  if (run.status === 'no_feeds') return '没有发起网络请求；请在左侧启用至少一个订阅频道。';
  if (run.status === 'failed') {
    return run.from_cache
      ? '所有频道均未响应，未更新成功时间，继续展示上次成功获取的缓存。'
      : '所有频道均未响应，候选库仍为空。请检查网络或订阅地址后重试。';
  }
  if (run.status === 'partial') {
    return run.new_count === 0
      ? `部分频道失败，成功频道的数据已去重合并；本次未发现新增文章。`
      : `部分频道失败，成功频道的 ${run.new_count} 篇新增已去重合并并保存，失败频道保留原缓存。`;
  }
  if (run.new_count === 0) return '频道请求与解析均已完成，本次未发现新增文章；零新增不是失败。';
  return '请求、解析、稳定标识去重与持久化均已完成，推荐结果已按本地文献与兴趣重算。';
});
const network = computed(() => {
  if (phase.value === 'fetching') {
    return { tone: 'busy', text: '正在请求订阅源', hint: `${enabledChannels.value} 个启用的频道正在联网获取` };
  }
  if (phase.value === 'ranking') {
    return { tone: 'busy', text: '正在重算推荐', hint: '按本地文献与手动兴趣计算相似度' };
  }
  if (lastAttemptFailed.value) {
    return { tone: 'bad', text: '本地服务请求失败', hint: '未能取得刷新结果，仍展示已有缓存' };
  }
  if (ready.value && enabledChannels.value === 0) {
    return { tone: 'idle', text: '无启用频道', hint: '在左侧启用订阅频道后再刷新' };
  }
  const run = lastFetch.value;
  if (!run) return { tone: 'idle', text: '本次尚未联网验证', hint: '点击刷新请求已启用的订阅频道' };
  if (run.status === 'no_feeds') {
    return { tone: 'idle', text: '本次未联网', hint: '上次刷新时没有启用频道，点击刷新重新获取' };
  }
  if (run.status === 'failed') return { tone: 'bad', text: '刷新失败 · 使用缓存', hint: '所有频道请求失败，未更新时间' };
  if (run.status === 'partial') return { tone: 'warn', text: '部分频道失败', hint: `${run.feed_ok}/${run.feed_total} 个频道成功响应` };
  return { tone: 'good', text: '联网获取成功', hint: `${run.feed_ok}/${run.feed_total} 个频道有响应` };
});
const sortOptions = computed(() => (active.value === 'personal'
  ? [{ id: 'relevance', label: '内容相似度' }, { id: 'published', label: '发布时间' }, { id: 'title', label: '标题' }]
  : [{ id: 'published', label: '发布时间' }, { id: 'title', label: '标题' }]));
const sources = computed(() => [...new Set(displayed.value.map((item) => item.source).filter(Boolean))].sort());
const filteredItems = computed(() => {
  const term = query.value.trim().toLowerCase();
  const items = displayed.value.filter((item) => {
    if (sourceFilter.value !== 'all' && item.source !== sourceFilter.value) return false;
    if (!term) return true;
    return [item.title, ...(item.authors || []), item.source, item.channel, ...(item.categories || []),
      ...(item.matched_keywords || []), item.reason, item.abstract]
      .filter(Boolean).join(' ').toLowerCase().includes(term);
  });
  return [...items].sort((left, right) => {
    if (sortBy.value === 'relevance') {
      return (right.relevance ?? -1) - (left.relevance ?? -1) || itemDateOrder(left, right);
    }
    if (sortBy.value === 'title') return String(left.title).localeCompare(String(right.title), 'zh-CN');
    return itemDateOrder(left, right);
  });
});
const selectedItem = computed(() => {
  if (!selectedUrl.value) return null;
  return displayed.value.find((item) => item.url === selectedUrl.value)
    || (cache.value.items || []).find((item) => item.url === selectedUrl.value)
    || (cache.value.latest_items || []).find((item) => item.url === selectedUrl.value)
    || (cache.value.favorites || []).find((item) => item.url === selectedUrl.value)
    || null;
});

watch(active, () => {
  sortBy.value = active.value === 'personal' ? 'relevance' : 'published';
  sourceFilter.value = 'all';
  selectedUrl.value = '';
});
watch(filteredItems, (items) => {
  if (!items.some((item) => item.url === selectedUrl.value)) selectedUrl.value = items[0]?.url || '';
}, { flush: 'post' });

function failureText(failure) {
  return failure?.status ? failure.message : '无法连接本地服务，请确认后端已启动后重试。';
}

function applyData(data) {
  cache.value = { ...cache.value, ...data };
  lastFetch.value = data.last_fetch ?? lastFetch.value;
}

async function loadData({ quiet = false } = {}) {
  dataController?.abort();
  const request = new AbortController();
  dataController = request;
  if (!quiet) loading.value = true;
  if (!quiet) dataError.value = '';
  try {
    applyData(await getRecommendations({ signal: request.signal }));
  } catch (failure) {
    if (!request.signal.aborted) dataError.value = `读取候选文献失败：${failureText(failure)}`;
  } finally {
    if (dataController === request) {
      loading.value = false;
      ready.value = true;
    }
  }
}

async function loadSettings() {
  try {
    settings.value = await getDiscoverySettings();
  } catch (failure) {
    if (!failure?.message?.includes('abort')) feedError.value = `读取订阅设置失败：${failureText(failure)}`;
  }
}

async function refresh() {
  if (busy.value || settingsBusy.value) return;
  busy.value = true;
  phase.value = 'fetching';
  refreshError.value = '';
  actionNotice.value = '';
  lastAttemptFailed.value = false;
  try {
    const summary = await fetchRecommendations();
    lastFetch.value = summary;
    if (summary.status === 'failed') {
      refreshError.value = `本次刷新失败：${summary.error || '所有订阅频道均无响应'}。${summary.from_cache
        ? '继续展示上次成功获取的缓存。' : '候选文献库仍为空。'}`;
    } else if (summary.status !== 'no_feeds') {
      phase.value = 'ranking';
      await loadData({ quiet: true });
    }
  } catch (failure) {
    lastAttemptFailed.value = true;
    refreshError.value = `${failureText(failure)}${cache.value.updated_at ? ' 当前继续展示上次成功缓存。' : ''}`;
  } finally {
    busy.value = false;
    phase.value = 'idle';
  }
}

async function persistSettings(interests, feeds, notice) {
  settingsBusy.value = true;
  feedError.value = '';
  feedNotice.value = '';
  const previousScores = new Map((cache.value.items || []).map((item) => [item.url, item.relevance]));
  try {
    const saved = await saveDiscoverySettings(interests, feeds.map((feed) => ({
      url: feed.url,
      name: feed.name || '',
      platform: feed.platform || '',
      channel: feed.channel || '',
      enabled: feed.enabled !== false
    })));
    settings.value = saved;
    await loadData({ quiet: true });
    const changed = notice.changed
      ? (cache.value.items || []).filter((item) => previousScores.get(item.url) !== item.relevance).length
      : 0;
    feedNotice.value = `${notice.text}${changed ? `（${changed} 篇推荐分数发生变化）` : ''}`;
  } catch (failure) {
    feedError.value = failureText(failure);
  } finally {
    settingsBusy.value = false;
  }
}

function toggleFeed(feed) {
  const next = !feed.enabled;
  persistSettings(
    settings.value?.interests ?? [],
    (settings.value?.feeds || []).map((entry) => (entry.url === feed.url ? { ...entry, enabled: next } : entry)),
    { text: `已${next ? '启用' : '停用'}「${feed.channel || feed.name}」，推荐范围已更新。` }
  );
}

function removeFeed(feed) {
  if (!window.confirm(`确定删除订阅频道「${feed.channel || feed.name}」吗？候选缓存会保留，但不再参与刷新与推荐。`)) return;
  persistSettings(
    settings.value?.interests ?? [],
    (settings.value?.feeds || []).filter((entry) => entry.url !== feed.url),
    { text: `已删除「${feed.channel || feed.name}」。` }
  );
}

async function addFeed({ url, name }) {
  if (checking.value || busy.value) return;
  checking.value = true;
  feedError.value = '';
  feedNotice.value = '';
  try {
    const checked = await checkDiscoveryFeed({ url, name });
    const feeds = settings.value?.feeds || [];
    if (feeds.some((feed) => feed.url === checked.feed.url)) {
      throw new Error('该订阅地址已在列表中。');
    }
    const saved = await saveDiscoverySettings(
      settings.value?.interests ?? [],
      [...feeds.map((feed) => ({
        url: feed.url, name: feed.name || '', platform: feed.platform || '',
        channel: feed.channel || '', enabled: feed.enabled !== false
      })), { ...checked.feed, enabled: true }]
    );
    settings.value = saved;
    await loadData({ quiet: true });
    feedNotice.value = `已添加「${checked.feed.channel}」，验证时真实解析到 ${checked.article_count} 篇；刷新后纳入候选库。`;
  } catch (failure) {
    feedError.value = failure.status ? failure.message : (failure.message || '订阅源验证失败。');
  } finally {
    checking.value = false;
  }
}

function addInterest(term) {
  const value = String(term || '').trim();
  const interests = settings.value?.interests ?? [];
  if (!value) return;
  if (interests.some((entry) => entry.toLowerCase() === value.toLowerCase())) {
    feedNotice.value = `兴趣「${value}」已存在。`;
    return;
  }
  persistSettings(
    [...interests, value],
    settings.value?.feeds ?? [],
    { text: `已添加兴趣「${value}」，已按新兴趣重新计算推荐。`, changed: true }
  );
}

function removeInterest(index) {
  const interests = settings.value?.interests ?? [];
  const removed = interests[index];
  if (removed == null) return;
  persistSettings(
    interests.filter((_, position) => position !== index),
    settings.value?.feeds ?? [],
    { text: `已移除兴趣「${removed}」，已重新计算推荐。`, changed: true }
  );
}

function selectItem(item) {
  selectedUrl.value = item.url;
}

async function favorite(item) {
  if (actionBusy.value) return;
  actionBusy.value = true;
  actionUrl.value = item.url;
  actionNotice.value = '';
  actionError.value = '';
  const enabled = !favoriteUrls.value.has(item.url);
  try {
    await setRecommendationFavorite(item.url, enabled);
    await loadData({ quiet: true });
    actionNotice.value = enabled ? '已加入「我的收藏」。' : '已取消收藏。';
  } catch (failure) {
    actionError.value = failureText(failure);
  } finally {
    actionBusy.value = false;
    actionUrl.value = '';
  }
}

async function importItem(item) {
  if (actionBusy.value) return;
  const identifier = arxivId(item.url) || item.url;
  actionBusy.value = true;
  actionUrl.value = item.url;
  actionNotice.value = '正在从 arXiv 下载 PDF 并加入文献库…';
  actionError.value = '';
  try {
    const result = await requestJson('/arxiv/import', { method: 'POST', body: { identifier } });
    if (result.failed) throw new Error(result.items?.[0]?.message || '下载或入库失败。');
    actionNotice.value = result.skipped ? '库内已有相同原件，已跳过下载。' : '已下载 PDF 并加入文献库，推荐已按新增本地文献重算。';
    await Promise.all([loadData({ quiet: true }), loadSettings()]);
  } catch (failure) {
    actionNotice.value = '';
    actionError.value = failureText(failure);
  } finally {
    actionBusy.value = false;
    actionUrl.value = '';
  }
}

async function downloadPdf(item) {
  if (actionBusy.value) return;
  const identifier = arxivId(item.url) || item.url;
  actionBusy.value = true;
  actionUrl.value = item.url;
  actionNotice.value = '正在从 arXiv 下载 PDF…';
  actionError.value = '';
  try {
    const filename = await downloadArxivPdf(identifier);
    actionNotice.value = `已下载 ${filename}`;
  } catch (failure) {
    actionNotice.value = '';
    actionError.value = failureText(failure);
  } finally {
    actionBusy.value = false;
    actionUrl.value = '';
  }
}

onMounted(async () => {
  await Promise.all([loadData(), loadSettings()]);
  const hasFeeds = (settings.value?.feed_summary?.enabled_channels
    ?? settings.value?.feeds?.filter((feed) => feed.enabled).length ?? 0) > 0;
  if (!cache.value.updated_at && hasFeeds) await refresh();
});
onBeforeUnmount(() => dataController?.abort());
</script>
