<template>
  <p v-if="!words.length" class="library-muted">暂无关键词数据</p>
  <div v-else ref="host" class="keyword-cloud" role="group" aria-label="研究热点词云">
    <button v-for="(word, index) in words" :key="word.keyword" type="button"
      class="keyword-cloud__word" :class="{ 'keyword-cloud__word--placed': positions[index] }"
      :style="wordStyle(index)" :title="description(word)" :aria-label="description(word)"
      @click="emit('select', word)">
      {{ word.keyword }}
    </button>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue';

const props = defineProps({ keywords: { type: Array, required: true } });
const emit = defineEmits(['select']);
const PALETTE = ['#312e81', '#3730a3', '#4338ca', '#4f46e5', '#5b21b6', '#6d28d9', '#6366f1'];
const host = ref(null);
const positions = ref([]);
const limit = ref(28);
const words = computed(() => [...props.keywords]
  .sort((a, b) => b.count - a.count || a.keyword.localeCompare(b.keyword))
  .slice(0, limit.value));
let observer;

function description({ keyword, count, sources = {} }) {
  const labels = { original: '原文', generated: '自动提取', manual: '人工保存', unknown: '来源未知' };
  const details = Object.entries(sources).map(([source, total]) => `${labels[source] ?? source} ${total}`);
  return [`${keyword} · ${count} 篇文献`, ...details].join(' · ');
}

function fontSize(index) {
  const total = words.value.length;
  const progress = total <= 1 ? 0 : index / (total - 1);
  const base = Math.round(30 - 17 * progress ** 0.62);
  const length = words.value[index].keyword.length;
  const cap = length > 28 ? 14 : length > 20 ? 17 : length > 14 ? 22 : 30;
  return Math.min(base, cap);
}

function paletteColor(index) {
  if (index < 3) return PALETTE[0];
  if (index < 7) return PALETTE[1];
  if (index < 12) return PALETTE[2];
  if (index < 18) return PALETTE[3];
  return PALETTE[index % PALETTE.length];
}

function wordStyle(index) {
  const position = positions.value[index];
  return {
    fontSize: `${fontSize(index)}px`,
    fontWeight: index < 3 ? 700 : 600,
    color: paletteColor(index),
    left: `${position?.left ?? 0}px`,
    top: `${position?.top ?? 0}px`,
    visibility: position ? 'visible' : 'hidden'
  };
}

function collides(box, placed) {
  return placed.some((other) => box.left < other.right + 9 && box.right + 9 > other.left &&
    box.top < other.bottom + 7 && box.bottom + 7 > other.top);
}

function placeWords() {
  const node = host.value;
  if (!node) return;
  const { clientWidth: width, clientHeight: height, children } = node;
  if (!width || !height) return;

  const placed = [];
  positions.value = Array.from(children, (word) => {
    const { width: wordWidth, height: wordHeight } = word.getBoundingClientRect();
    if (!wordWidth || !wordHeight || wordWidth > width - 8 || wordHeight > height - 8) return null;
    const maxRadius = Math.hypot(width, height);
    for (let radius = 0; radius <= maxRadius; radius += 5) {
      const steps = Math.max(14, Math.ceil((2 * Math.PI * radius) / 8));
      for (let step = 0; step < steps; step += 1) {
        const angle = (step / steps) * Math.PI * 2 + radius * 0.11;
        const left = (width - wordWidth) / 2 + Math.cos(angle) * radius * 1.3;
        const top = (height - wordHeight) / 2 + Math.sin(angle) * radius * 0.86;
        const box = { left, top, right: left + wordWidth, bottom: top + wordHeight };
        if (left < 3 || top < 3 || box.right > width - 3 || box.bottom > height - 3) continue;
        if (collides(box, placed)) continue;
        placed.push(box);
        return box;
      }
    }
    return null;
  });
}

function fitLimit() {
  const node = host.value;
  if (!node) return;
  const area = node.clientWidth * node.clientHeight;
  const next = Math.max(12, Math.min(26, Math.round(area / 3900)));
  if (next !== limit.value) limit.value = next;
}

async function refresh() {
  fitLimit();
  await nextTick();
  placeWords();
}

onMounted(async () => {
  await refresh();
  if (typeof ResizeObserver !== 'undefined') {
    observer = new ResizeObserver(() => {
      fitLimit();
      placeWords();
    });
    observer.observe(host.value);
  }
});
watch(words, () => nextTick(placeWords), { flush: 'post' });
onBeforeUnmount(() => observer?.disconnect());
</script>

<style scoped>
.keyword-cloud { position: relative; height: 288px; overflow: hidden; }
.keyword-cloud:empty { height: 0; }
.keyword-cloud__word {
  position: absolute;
  width: max-content;
  max-width: calc(100% - 6px);
  box-sizing: border-box;
  padding: 2px 6px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: inherit;
  font-family: var(--ps-font-sans);
  line-height: 1.1;
  letter-spacing: -0.01em;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  cursor: pointer;
  opacity: 0;
  transition: background-color 0.15s ease, opacity 0.2s ease;
}
.keyword-cloud__word--placed { opacity: 1; }
.keyword-cloud__word:is(:hover, :focus-visible) { background: rgb(79 70 229 / 8%); }
.keyword-cloud__word:focus-visible { outline: 2px solid #4f46e5; outline-offset: 1px; }
@media (max-width: 600px) { .keyword-cloud { height: 240px; } }
@media (prefers-reduced-motion: reduce) { .keyword-cloud__word { transition: none; } }
</style>
