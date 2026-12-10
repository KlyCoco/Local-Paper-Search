<script setup>
import { computed, onBeforeUnmount, ref, useId, watch } from 'vue';
import { findUniverseKeywords } from './universeData.js';

const emit = defineEmits(['select', 'interact']);
const query = ref('');
const open = ref(false);
const active = ref(-1);
const results = ref([]);
const status = ref('');
const id = useId();
const show = computed(() => open.value && Boolean(query.value.trim()));
let delay;
let controller;

watch(query, value => {
  clearTimeout(delay);
  controller?.abort();
  results.value = [];
  active.value = -1;
  const text = value.trim();
  status.value = text ? '搜索中…' : '';
  if (!text) return;
  open.value = true;
  delay = setTimeout(async () => {
    const request = new AbortController();
    controller = request;
    try {
      const data = await findUniverseKeywords(text, request.signal);
      if (request.signal.aborted) return;
      results.value = data.items;
      status.value = data.items.length ? '' : '没有匹配的关键词';
    } catch {
      if (!request.signal.aborted) status.value = '搜索暂不可用';
    }
  }, 200);
});

function choose(item) {
  emit('select', item.id);
  open.value = false;
}

function keys(event) {
  if (event.key === 'Escape' && show.value) {
    event.stopPropagation();
    open.value = false;
  }
  if (!results.value.length) return;
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    event.preventDefault();
    open.value = true;
    const count = results.value.length;
    if (active.value < 0) active.value = event.key === 'ArrowDown' ? 0 : count - 1;
    else active.value = (active.value + count + (event.key === 'ArrowDown' ? 1 : -1)) % count;
  } else if (event.key === 'Enter' && show.value) {
    event.preventDefault();
    choose(results.value[Math.max(0, active.value)]);
  }
}

onBeforeUnmount(() => {
  clearTimeout(delay);
  controller?.abort();
});
</script>

<template>
  <div class="universe-search" @focusout="event => {
    if (!event.currentTarget.contains(event.relatedTarget)) open = false;
  }">
    <label class="universe-search-field">
      <span class="universe-search-icon" aria-hidden="true"></span>
      <input v-model="query" type="search" role="combobox" aria-label="搜索关键词"
        :aria-expanded="show" :aria-controls="id" aria-autocomplete="list"
        :aria-activedescendant="show && active >= 0 ? id + '-' + active : undefined"
        maxlength="200" autocomplete="off" placeholder="搜索并定位关键词"
        @focus="open = true; emit('interact')" @keydown="keys">
    </label>
    <div v-show="show" class="universe-search-results">
      <div :id="id" role="listbox" aria-label="匹配关键词">
        <button v-for="(item, index) in results" :id="id + '-' + index" :key="item.id"
          type="button" role="option" :aria-selected="active === index" tabindex="-1"
          @pointermove="active = index" @click="choose(item)">
          <span>{{ item.label }}</span><small>{{ item.count }} 篇</small>
        </button>
      </div>
      <p v-if="status" role="status">{{ status }}</p>
    </div>
  </div>
</template>
