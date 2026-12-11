<template>
  <section class="rc-panel rc-discovery" aria-labelledby="rss-discovery-title">
    <header class="rc-discovery__head">
      <div class="rc-discovery__title">
        <p class="rc-kicker">Discovery</p>
        <h2 id="rss-discovery-title">学术文献发现</h2>
      </div>
      <span class="rc-result-count" aria-live="polite">{{ items.length }} 篇</span>
    </header>

    <nav class="rc-tabs" role="tablist" aria-label="文献发现视图">
      <button
        v-for="view in views"
        :key="view.id"
        type="button"
        class="rc-tab"
        :class="{ 'is-active': active === view.id }"
        role="tab"
        :aria-selected="active === view.id"
        @click="emit('update:active', view.id)"
      >
        <LwIcon :name="view.icon" :size="13" />
        <span>{{ view.label }}</span>
        <em>{{ counts[view.id] ?? 0 }}</em>
      </button>
    </nav>

    <div class="rc-filters">
      <label class="rc-search">
        <LwIcon name="search" :size="14" />
        <input
          :value="query"
          class="rc-input"
          type="search"
          placeholder="搜索标题、作者、关键词、摘要"
          aria-label="搜索候选文献"
          @input="emit('update:query', $event.target.value)"
        >
        <button v-if="query" type="button" class="rc-search__clear" aria-label="清空搜索"
                @click="emit('update:query', '')">
          <LwIcon name="x" :size="12" />
        </button>
      </label>
      <div class="rc-filters__row">
        <label class="rc-select-wrap">
          <LwIcon name="filter" :size="12" />
          <select :value="sourceFilter" class="rc-select" aria-label="按来源平台筛选"
                  @change="emit('update:sourceFilter', $event.target.value)">
            <option value="all">全部来源</option>
            <option v-for="source in sources" :key="source" :value="source">{{ source }}</option>
          </select>
        </label>
        <label class="rc-select-wrap">
          <LwIcon name="sort-asc" :size="12" />
          <select :value="sortBy" class="rc-select" aria-label="排序方式"
                  @change="emit('update:sortBy', $event.target.value)">
            <option v-for="option in sortOptions" :key="option.id" :value="option.id">{{ option.label }}</option>
          </select>
        </label>
      </div>
    </div>

    <div class="rc-list" role="listbox" aria-label="文献列表">
      <p v-if="loading" class="rc-list-state">
        <LwIcon name="refresh" :size="15" class="rc-spin" />正在读取候选文献…
      </p>
      <div v-else-if="!items.length" class="rc-empty">
        <span class="rc-empty__icon"><LwIcon :name="emptyIcon" :size="20" /></span>
        <strong>{{ emptyTitle }}</strong>
        <p>{{ emptyHint }}</p>
      </div>

      <template v-else>
        <article
          v-for="item in items"
          :key="item.url"
          class="rc-item"
          :class="{ 'is-selected': selectedUrl === item.url }"
          role="option"
          tabindex="0"
          :aria-selected="selectedUrl === item.url"
          :aria-label="item.title"
          @click="emit('select', item)"
          @keydown.enter.prevent="emit('select', item)"
          @keydown.space.prevent="emit('select', item)"
        >
          <div class="rc-item__top">
            <span class="rc-source-badge"><LwIcon name="rss" :size="11" />{{ item.source || '订阅源' }}</span>
            <span v-if="item.channel" class="rc-channel-badge">{{ shortChannel(item.channel) }}</span>
            <time v-if="item.published_at" class="rc-item__date" :datetime="item.published_at">{{ shortDate(item.published_at) }}</time>
            <span v-else class="rc-item__date">日期未知</span>
            <span v-if="item.relevance != null" class="rc-score" :title="scoreTitle(item)">
              {{ percent(item.relevance) }}
            </span>
          </div>

          <h3 class="rc-item__title"><MathText :text="item.title" /></h3>
          <p class="rc-item__authors">{{ item.authors?.slice(0, 4).join('、') || '作者未知' }}<span v-if="item.authors?.length > 4"> 等</span></p>

          <div class="rc-item__meta">
            <span v-if="item.categories?.length" class="rc-cats">{{ item.categories.slice(0, 2).join(' · ') }}</span>
            <span v-for="keyword in (item.matched_keywords || []).slice(0, 2)" :key="keyword" class="rc-match-tag">{{ keyword }}</span>
          </div>

          <div class="rc-item__actions">
            <button
              type="button"
              class="rc-iconbtn rc-item__action"
              :class="{ 'is-on': favoriteUrls.has(item.url) }"
              :aria-label="favoriteUrls.has(item.url) ? `取消收藏 ${item.title}` : `收藏 ${item.title}`"
              :aria-pressed="favoriteUrls.has(item.url)"
              :disabled="actionUrl === item.url"
              @click.stop="emit('favorite', item)"
            >
              <LwIcon name="star" :size="13" />
              <span>{{ favoriteUrls.has(item.url) ? '已收藏' : '收藏' }}</span>
            </button>
            <button
              v-if="isArxiv(item.url)"
              type="button"
              class="rc-iconbtn rc-item__action"
              :aria-label="`下载并入库 ${item.title}`"
              :disabled="actionUrl === item.url"
              @click.stop="emit('import', item)"
            >
              <LwIcon name="download" :size="13" />
              <span>入库</span>
            </button>
          </div>
        </article>
      </template>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue';
import LwIcon from '../library/LwIcon.vue';
import MathText from '../MathText.vue';
import { percent, shortDate, isArxiv } from '../../utils/rss.js';

const props = defineProps({
  items: { type: Array, default: () => [] },
  active: { type: String, default: 'personal' },
  counts: { type: Object, default: () => ({}) },
  query: { type: String, default: '' },
  sourceFilter: { type: String, default: 'all' },
  sortBy: { type: String, default: 'relevance' },
  sources: { type: Array, default: () => [] },
  sortOptions: { type: Array, default: () => [] },
  favoriteUrls: { type: Set, default: () => new Set() },
  selectedUrl: { type: String, default: '' },
  actionUrl: { type: String, default: '' },
  loading: { type: Boolean, default: false }
});
const emit = defineEmits(['update:active', 'update:query', 'update:sourceFilter', 'update:sortBy', 'select', 'favorite', 'import']);

const views = [
  { id: 'personal', label: '个性化推荐', icon: 'sparkles' },
  { id: 'latest', label: '最新文献', icon: 'rss' },
  { id: 'saved', label: '我的收藏', icon: 'star' }
];

const emptyIcon = computed(() => {
  if (props.query || props.sourceFilter !== 'all') return 'search';
  return props.active === 'saved' ? 'star' : 'rss';
});
const emptyTitle = computed(() => {
  if (props.query || props.sourceFilter !== 'all') return '没有匹配的文献';
  if (props.active === 'saved') return '还没有收藏';
  if (props.active === 'latest') return '暂无订阅文献';
  return '暂无个性化推荐';
});
const emptyHint = computed(() => {
  if (props.query || props.sourceFilter !== 'all') return '调整搜索词、来源或排序条件后再试。';
  if (props.active === 'saved') return '在文献列表或右侧详情中收藏感兴趣的论文。';
  return '点击右上角「刷新推荐」向已启用的订阅频道获取最新文献。';
});

function shortChannel(channel) {
  return channel.split(/\s+/)[0] || channel;
}

function scoreTitle(item) {
  return `内容相似度 ${percent(item.relevance)}：仅表示标题、摘要与关键词向量的匹配程度，不代表准确率或论文质量`;
}
</script>
