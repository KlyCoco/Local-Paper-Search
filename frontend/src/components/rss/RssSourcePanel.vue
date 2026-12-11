<template>
  <aside class="rc-panel rc-sources" aria-labelledby="rss-subscriptions-title">
    <header class="rc-panel__head">
      <div>
        <p class="rc-kicker">Subscriptions</p>
        <h2 id="rss-subscriptions-title">学术订阅</h2>
      </div>
      <button
        type="button"
        class="rc-iconbtn rc-iconbtn--accent"
        aria-label="添加订阅源"
        :aria-expanded="addOpen"
        :disabled="busy || checking"
        @click="addOpen = !addOpen"
      >
        <LwIcon name="plus" :size="15" />
      </button>
    </header>

    <p class="rc-panel__summary" data-test="rss-feed-counts">
      {{ platformCount }} 个平台 · {{ channelCount }} 个频道 · {{ enabledCount }} 个启用
    </p>

    <form v-if="addOpen" class="rc-addfeed" @submit.prevent="submitFeed">
      <div class="rc-addfeed__title">
        <LwIcon name="rss" :size="14" />
        <strong>验证并添加订阅源</strong>
      </div>
      <label class="rc-field">
        <span>RSS / Atom 地址</span>
        <input v-model.trim="feedUrl" class="rc-input" type="url" maxlength="2048"
               placeholder="https://example.org/feed.xml" required>
      </label>
      <label class="rc-field">
        <span>显示名称（可选）</span>
        <input v-model.trim="feedName" class="rc-input" maxlength="80" placeholder="例如 Nature">
      </label>
      <div class="rc-addfeed__actions">
        <button type="button" class="rc-btn rc-btn--quiet" :disabled="checking" @click="addOpen = false">取消</button>
        <button class="rc-btn rc-btn--primary" :disabled="busy || checking || !feedUrl">
          <LwIcon :name="checking ? 'refresh' : 'check'" :size="14" :class="{ 'rc-spin': checking }" />
          {{ checking ? '正在联网验证…' : '验证并添加' }}
        </button>
      </div>
      <p class="rc-hint">保存前会真实请求并解析该地址，不会接入未经验证的来源。</p>
    </form>

    <p v-if="feedError" class="rc-inline-alert" role="alert">
      <LwIcon name="alert" :size="13" />{{ feedError }}
    </p>
    <p v-if="feedNotice" class="rc-inline-ok" role="status">
      <LwIcon name="check-circle" :size="13" />{{ feedNotice }}
    </p>

    <div class="rc-block">
      <div class="rc-block__head">
        <h3><LwIcon name="layers" :size="14" />订阅频道</h3>
        <span>{{ enabledCount }}/{{ channelCount }}</span>
      </div>

      <p v-if="!groups.length" class="rc-empty-mini">
        暂无订阅源。添加一个真实可访问的 RSS / Atom 地址后即可刷新推荐。
      </p>

      <div v-for="group in groups" :key="group.platform" class="rc-platform">
        <button
          type="button"
          class="rc-platform__toggle"
          :aria-expanded="!collapsed.has(group.key)"
          @click="togglePlatform(group.key)"
        >
          <LwIcon name="chevron-down" :size="13" :class="{ 'is-collapsed': collapsed.has(group.key) }" />
          <span class="rc-platform__name">{{ group.platform }}</span>
          <span class="rc-platform__count">{{ group.enabled }}/{{ group.feeds.length }}</span>
        </button>
        <ul v-if="!collapsed.has(group.key)" class="rc-channels">
          <li v-for="feed in group.feeds" :key="feed.url" class="rc-channel" :class="{ 'is-off': !feed.enabled }">
            <label class="rc-switch" :title="feed.enabled ? '停用该频道' : '启用该频道'">
              <input
                type="checkbox"
                :checked="feed.enabled"
                :disabled="busy"
                :aria-label="`${feed.enabled ? '停用' : '启用'} ${feedLabel(feed)}`"
                @change="emit('toggle-feed', feed)"
              >
              <span aria-hidden="true" />
            </label>
            <div class="rc-channel__body">
              <div class="rc-channel__title">
                <b v-if="channelParts(feed).code">{{ channelParts(feed).code }}</b>
                <span>{{ channelParts(feed).label }}</span>
              </div>
              <p>{{ feedCounts[feed.url] ?? 0 }} 篇候选<span v-if="feed.name && feed.name !== channelParts(feed).code"> · {{ feed.name }}</span></p>
            </div>
            <button
              type="button"
              class="rc-iconbtn rc-iconbtn--danger rc-channel__remove"
              :aria-label="`删除 ${feedLabel(feed)}`"
              :disabled="busy"
              @click="emit('remove-feed', feed)"
            >
              <LwIcon name="trash" :size="12" />
            </button>
          </li>
        </ul>
      </div>
    </div>

    <div class="rc-block rc-interests">
      <div class="rc-block__head">
        <h3><LwIcon name="sparkles" :size="14" />研究兴趣</h3>
        <span>{{ automatic.length }} 自动 · {{ manual.length }} 手动</span>
      </div>

      <div class="rc-interest-group">
        <div class="rc-interest-label">
          <span>自动提取</span>
          <em>来自 {{ settings?.local_paper_count ?? 0 }} 篇本地文献</em>
        </div>
        <div v-if="automatic.length" class="rc-tags">
          <span v-for="term in automatic" :key="term" class="rc-tag rc-tag--auto">{{ term }}</span>
        </div>
        <p v-else class="rc-hint">导入本地文献后会自动提取研究兴趣。</p>
      </div>

      <div class="rc-interest-group">
        <div class="rc-interest-label">
          <span>手动兴趣</span>
          <em>真实参与推荐排序</em>
        </div>
        <div v-if="manual.length" class="rc-tags">
          <span v-for="(term, index) in manual" :key="`${term}-${index}`" class="rc-tag rc-tag--manual">
            {{ term }}
            <button
              type="button"
              :aria-label="`删除兴趣 ${term}`"
              :disabled="busy"
              @click="emit('remove-interest', index)"
            ><LwIcon name="x" :size="10" /></button>
          </span>
        </div>
        <form class="rc-interest-form" @submit.prevent="submitInterest">
          <input
            v-model.trim="interestInput"
            class="rc-input"
            maxlength="80"
            placeholder="添加研究方向词"
            aria-label="添加手动研究兴趣"
            :disabled="busy || manual.length >= 30"
          >
          <button class="rc-btn rc-btn--quiet" :disabled="busy || !interestInput || manual.length >= 30" aria-label="添加研究兴趣">
            <LwIcon name="plus" :size="13" />
          </button>
        </form>
        <p class="rc-hint">添加或删除后会立即重新计算个性化推荐。</p>
      </div>
    </div>
  </aside>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import LwIcon from '../library/LwIcon.vue';
import { channelParts, feedPlatform } from '../../utils/rss.js';

const props = defineProps({
  settings: { type: Object, default: null },
  feedCounts: { type: Object, default: () => ({}) },
  busy: { type: Boolean, default: false },
  checking: { type: Boolean, default: false },
  feedNotice: { type: String, default: '' },
  feedError: { type: String, default: '' }
});
const emit = defineEmits(['toggle-feed', 'remove-feed', 'add-feed', 'add-interest', 'remove-interest']);

const collapsed = ref(new Set());
const addOpen = ref(false);
const feedUrl = ref('');
const feedName = ref('');
const interestInput = ref('');

const groups = computed(() => {
  const grouped = new Map();
  for (const feed of props.settings?.feeds ?? []) {
    const platform = feedPlatform(feed);
    if (!grouped.has(platform)) grouped.set(platform, []);
    grouped.get(platform).push(feed);
  }
  return [...grouped.entries()].map(([platform, feeds]) => ({
    platform,
    key: platform,
    feeds,
    enabled: feeds.filter((feed) => feed.enabled).length
  }));
});
const channelCount = computed(() => props.settings?.feeds?.length ?? 0);
const platformCount = computed(() => groups.value.length);
const enabledCount = computed(() => props.settings?.feeds?.filter((feed) => feed.enabled).length ?? 0);
const automatic = computed(() => props.settings?.automatic_interests ?? []);
const manual = computed(() => props.settings?.interests ?? []);

function togglePlatform(key) {
  const next = new Set(collapsed.value);
  if (next.has(key)) next.delete(key);
  else next.add(key);
  collapsed.value = next;
}

function feedLabel(feed) {
  const parts = channelParts(feed);
  return [parts.code, parts.label].filter(Boolean).join(' ');
}

function submitFeed() {
  if (!feedUrl.value || props.checking || props.busy) return;
  emit('add-feed', { url: feedUrl.value, name: feedName.value });
}

function submitInterest() {
  if (!interestInput.value || props.busy) return;
  emit('add-interest', interestInput.value);
  interestInput.value = '';
}

watch(() => props.feedNotice, (notice) => {
  if (notice.startsWith('已添加')) {
    feedUrl.value = '';
    feedName.value = '';
    addOpen.value = false;
  }
});
</script>
