<template>
  <section class="lw lw-settings" aria-labelledby="discovery-settings">
    <header class="lw-page-head">
      <div>
        <p class="lw-eyebrow">Discovery settings</p>
        <h2 id="discovery-settings" style="margin: 2px 0 4px; font-size: 20px; letter-spacing: -0.015em">
          <LwIcon name="sliders" :size="17" style="vertical-align: -2px; margin-right: 4px" />订阅与研究兴趣
        </h2>
        <p class="lw-sub">研究兴趣用于计算推荐内容相似度；启用订阅源后，刷新推荐会从对应 RSS / Atom 地址获取论文。</p>
      </div>
    </header>

    <div v-if="loading" class="lw-detail-card" aria-busy="true">
      <div class="lw-skeleton" style="height: 14px; width: 30%" />
      <div class="lw-skeleton" style="height: 48px; width: 100%" />
      <div class="lw-skeleton" style="height: 48px; width: 100%" />
    </div>

    <p v-if="error" class="lw-status lw-status--danger" role="alert">
      <LwIcon name="alert" :size="15" />{{ error }}
    </p>
    <button v-if="!settings && !loading" class="lw-btn" @click="load">
      <LwIcon name="refresh" :size="15" />重新读取
    </button>

    <form v-if="settings" class="lw-settings" @submit.prevent="save">
      <fieldset class="lw-detail-card setting-group" :disabled="saving">
        <legend><LwIcon name="sparkles" :size="16" />研究兴趣</legend>
        <div class="setting-group__body">
          <div>
            <h3 class="lw-section-title">从本地文献自动提取 <span>{{ settings.automatic_interests.length }} 个</span></h3>
            <p class="lw-stat__hint" style="margin: 5px 0 0">根据已入库文献的关键词与摘要生成，自动随文献库更新。</p>
            <div v-if="settings.automatic_interests.length" class="lw-auto-terms" style="margin-top: 8px">
              <span v-for="term in settings.automatic_interests" :key="term" class="lw-chip lw-chip--muted">{{ term }}</span>
            </div>
            <p v-else class="lw-stat__hint" style="margin-top: 8px">导入文献后会自动提取研究兴趣词。</p>
          </div>

          <div>
            <h3 class="lw-section-title">手动兴趣 <span>{{ settings.interests.length }} / 30</span></h3>
            <p class="lw-stat__hint" style="margin: 5px 0 0">手动补充方向词，和自动兴趣一起参与推荐排序。</p>
            <ul v-if="settings.interests.length" class="lw-interest-list" style="margin-top: 8px">
              <li v-for="(_, index) in settings.interests" :key="index" class="lw-interest-tag">
                <input
                  v-model.trim="settings.interests[index]"
                  class="interest-input"
                  maxlength="80"
                  required
                  :aria-label="`兴趣 ${index + 1}`"
                  :size="Math.max(5, settings.interests[index].length || 5)"
                  :placeholder="`兴趣 ${index + 1}`"
                >
                <button type="button" aria-label="删除兴趣" @click="settings.interests.splice(index, 1)">
                  <LwIcon name="x" :size="11" />
                </button>
              </li>
            </ul>
            <p v-else class="lw-stat__hint" style="margin-top: 8px">暂未添加手动兴趣。</p>
            <button
              type="button"
              class="lw-btn lw-btn--ghost lw-btn--sm"
              style="margin-top: 8px"
              :disabled="settings.interests.length >= 30"
              @click="settings.interests.push('')"
            ><LwIcon name="plus" :size="13" />添加兴趣</button>
          </div>
        </div>
      </fieldset>

      <fieldset class="lw-detail-card setting-group" :disabled="saving">
        <legend><LwIcon name="rss" :size="16" />RSS / Atom 订阅源 <span class="lw-stat__hint">{{ settings.feeds.filter(feed => feed.enabled).length }} 个启用 / {{ settings.feeds.length }} 个</span></legend>
        <div class="setting-group__body">
          <p class="lw-stat__hint">默认订阅 arXiv 的 cs.IR、cs.CL、cs.LG 和 stat.ML。可添加其他 arXiv 学科地址或期刊提供的 RSS / Atom 地址。</p>
          <p v-if="!settings.feeds.length" class="lw-stat__hint">暂无订阅源。添加后启用，刷新推荐时会从该地址获取论文。</p>
          <div v-else class="lw-feed-list">
            <div v-for="(feed, index) in settings.feeds" :key="index" class="lw-feed-setting">
              <label class="lw-field">订阅地址 {{ index + 1 }}
                <input v-model.trim="feed.url" class="lw-input" type="url" maxlength="2048" placeholder="https://example.org/feed.xml" required>
              </label>
              <label class="lw-field">名称
                <input v-model.trim="feed.name" class="lw-input" maxlength="80" placeholder="可选">
              </label>
              <label class="lw-switch"><input v-model="feed.enabled" type="checkbox">启用</label>
              <button type="button" class="lw-btn lw-btn--ghost lw-btn--icon" aria-label="删除订阅" @click="settings.feeds.splice(index, 1)">
                <LwIcon name="trash" :size="15" />
              </button>
            </div>
          </div>
          <button
            type="button"
            class="lw-btn lw-btn--ghost lw-btn--sm"
            :disabled="settings.feeds.length >= 16"
            @click="settings.feeds.push({ url: '', name: '', enabled: true })"
          ><LwIcon name="plus" :size="13" />添加订阅</button>
        </div>
      </fieldset>

      <div class="lw-settings-foot">
        <button class="lw-btn lw-btn--primary" :disabled="saving">
          <LwIcon name="check" :size="15" />{{ saving ? '正在保存…' : '保存发现设置' }}
        </button>
        <p v-if="notice" class="lw-status lw-status--ok" role="status" style="margin: 0">
          <LwIcon name="check-circle" :size="15" />{{ notice }}
        </p>
        <span class="lw-stat__hint" style="margin-left: auto">兴趣最多 30 个 · 订阅源最多 16 个</span>
      </div>
    </form>
  </section>
</template>

<script setup>
import { onMounted, ref } from 'vue';
import LwIcon from './library/LwIcon.vue';
import { requestJson } from '../api/client.js';

const emit = defineEmits(['saved']);
const settings = ref(null);
const loading = ref(false);
const saving = ref(false);
const error = ref('');
const notice = ref('');
let enabledUrls = '';

function enabledFeedUrls(feeds) {
  return JSON.stringify(feeds.filter(feed => feed.enabled).map(feed => feed.url).sort());
}

async function load() {
  loading.value = true;
  error.value = '';
  try {
    settings.value = await requestJson('/recommendations/settings');
    enabledUrls = enabledFeedUrls(settings.value.feeds);
  } catch (failure) {
    error.value = failure.message;
  } finally {
    loading.value = false;
  }
}

async function save() {
  saving.value = true;
  notice.value = '';
  error.value = '';
  try {
    const { interests, feeds } = settings.value;
    settings.value = await requestJson('/recommendations/settings', { method: 'PUT', body: { interests, feeds } });
    const savedUrls = enabledFeedUrls(settings.value.feeds);
    const feedsChanged = savedUrls !== enabledUrls;
    enabledUrls = savedUrls;
    notice.value = feedsChanged ? '订阅已保存。刷新状态见页面顶部。' : '设置已保存。';
    emit('saved', feedsChanged);
  } catch (failure) {
    error.value = failure.message;
  } finally {
    saving.value = false;
  }
}

onMounted(load);
</script>

<style scoped>
.setting-group {
  min-width: 0;
  padding: 0;
  border: 1px solid var(--lw-line);
  border-radius: var(--lw-radius);
  background: var(--lw-surface);
  box-shadow: var(--lw-shadow-sm);
}
.setting-group > legend {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-left: 6px;
  padding-inline: 6px;
  color: var(--lw-ink);
  font-size: 14px;
  font-weight: 650;
  letter-spacing: -0.01em;
}
.setting-group > legend svg { color: var(--lw-ink-3); }
.setting-group > legend :deep(.lw-stat__hint) { font-weight: 400; }
.setting-group__body { display: grid; gap: 14px; padding: 12px 16px 16px; }
.lw-interest-tag .interest-input {
  width: auto;
  min-width: 2ch;
  max-width: 60ch;
  padding: 0;
  border: 0;
  background: transparent;
  color: inherit;
  font: inherit;
  outline: none;
}
.lw-interest-tag .interest-input:focus { box-shadow: 0 1px 0 currentColor; }
.lw-interest-tag .interest-input::placeholder { color: rgb(29 78 216 / 55%); }
.lw-settings-foot {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  padding: 12px 14px;
  border: 1px solid var(--lw-line);
  border-radius: var(--lw-radius);
  background: var(--lw-surface-2);
}
</style>
