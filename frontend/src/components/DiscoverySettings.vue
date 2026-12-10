<template>
  <section class="ps-card library-panel library-operation" aria-labelledby="discovery-settings">
    <h2 id="discovery-settings">订阅与研究兴趣</h2>
    <p v-if="loading" role="status">正在读取设置…</p>
    <p v-if="error" class="ps-alert ps-alert--danger" role="alert">{{ error }}</p>
    <button v-if="!settings && !loading" class="ps-btn library-retry" @click="load">重新读取</button>
    <form v-if="settings" class="library-operation" @submit.prevent="save">
      <fieldset :disabled="saving">
        <legend>研究兴趣</legend>
        <p class="library-muted">从本地文献提取</p>
        <ul v-if="settings.automatic_interests.length" class="library-keywords library-summary">
          <li v-for="term in settings.automatic_interests" :key="term" class="ps-badge">{{ term }}</li>
        </ul>
        <p v-else class="library-muted">导入文献后会自动提取研究词。</p>
        <p>手动兴趣</p>
        <div v-for="(_, index) in settings.interests" :key="index" class="settings-row">
          <label class="library-field">兴趣 {{ index + 1 }}
            <input v-model.trim="settings.interests[index]" maxlength="80" required>
          </label>
          <button type="button" class="ps-btn" @click="settings.interests.splice(index, 1)">删除兴趣</button>
        </div>
        <button type="button" class="ps-btn" :disabled="settings.interests.length >= 30" @click="settings.interests.push('')">添加兴趣</button>
      </fieldset>
      <fieldset :disabled="saving">
        <legend>RSS / Atom 订阅源</legend>
        <p v-if="!settings.feeds.length" class="library-muted">暂无订阅源。</p>
        <div v-for="(feed, index) in settings.feeds" :key="index" class="settings-row feed-row">
          <label class="library-field">订阅地址 {{ index + 1 }}
            <input v-model.trim="feed.url" type="url" maxlength="2048" required>
          </label>
          <label class="library-field">名称<input v-model.trim="feed.name" maxlength="80"></label>
          <label class="settings-enabled"><input v-model="feed.enabled" type="checkbox"> 启用</label>
          <button type="button" class="ps-btn" @click="settings.feeds.splice(index, 1)">删除订阅</button>
        </div>
        <button type="button" class="ps-btn" :disabled="settings.feeds.length >= 16"
                @click="settings.feeds.push({ url: '', name: '', enabled: true })">添加订阅</button>
      </fieldset>
      <div class="library-actions">
        <button class="ps-btn ps-btn--primary" :disabled="saving">{{ saving ? '正在保存…' : '保存发现设置' }}</button>
        <p v-if="notice" class="library-muted" role="status">{{ notice }}</p>
      </div>
    </form>
  </section>
</template>

<script setup>
import { onMounted, ref } from 'vue';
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
fieldset { min-width: 0; border: 1px solid var(--ps-border); border-radius: var(--ps-radius-sm); padding: 12px 14px; }
legend { font-weight: 650; padding-inline: 6px; }
.settings-row { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: end; gap: 10px; margin: 10px 0; }
.feed-row { grid-template-columns: minmax(0, 2fr) minmax(0, 1fr) auto auto; }
.settings-enabled { white-space: nowrap; align-self: center; }
fieldset > .ps-btn { margin-top: 8px; }
@media (max-width: 680px) { .feed-row { grid-template-columns: minmax(0, 1fr) auto; } }
</style>
