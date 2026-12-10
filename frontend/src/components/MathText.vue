<template>
  <span class="math-text"><template v-for="(part, index) in parts" :key="index"><span
    v-if="part.markup" :class="{ 'math-display': part.display }" v-html="part.markup"
  ></span><template v-else>{{ part.text }}</template></template></span>
</template>

<script setup>
import { ref, watch } from 'vue';

const props = defineProps({ text: { type: String, required: true } });
const parts = ref([]);
const math = /(?<!\\)(?:\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\]|\\\(([\s\S]+?)\\\)|\$(?![\s$])((?:\\.|[^\\$\n])+?)(?<!\s)\$)/g;

watch(() => props.text, async (text, _, onCleanup) => {
  parts.value = [{ text }];
  const matches = [...text.matchAll(math)];
  if (!matches.length) return;
  let stale = false;
  onCleanup(() => { stale = true; });
  const katex = await import('katex').then((module) => module.default).catch(() => null);
  if (!katex || stale) return;
  const rendered = [];
  let end = 0;
  for (const match of matches) {
    rendered.push({ text: text.slice(end, match.index) });
    const display = match[1] !== undefined || match[2] !== undefined;
    const formula = match[1] ?? match[2] ?? match[3] ?? match[4];
    try {
      rendered.push({ display, markup: katex.renderToString(formula, {
        displayMode: display, output: 'mathml', trust: false, maxExpand: 200, maxSize: 10,
      }) });
    } catch {
      rendered.push({ text: match[0] });
    }
    end = match.index + match[0].length;
  }
  parts.value = [...rendered, { text: text.slice(end) }];
}, { immediate: true });
</script>

<style scoped>
.math-display { display: block; overflow-x: auto; max-width: 100%; }
</style>
