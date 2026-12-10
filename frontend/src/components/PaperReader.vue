<template>
  <section class="ps-card library-panel library-preview" aria-labelledby="preview-heading">
    <header class="library-section-head">
      <div>
        <h2 id="preview-heading">{{ reader.kind ? '命中预览' : '原文阅读' }}</h2>
        <p>V{{ reader.version }} · {{ reader.position }} / 共 {{ reader.pageCount }} 页</p>
      </div>
      <RouterLink class="ps-btn" :to="{ name: 'paper', params: { paperId: $route.params.paperId } }">关闭阅读器</RouterLink>
    </header>
    <div class="library-reader-toolbar">
      <div class="library-actions" role="group" aria-label="原文翻页">
        <button class="ps-btn" :disabled="targetPage <= 1" @click="navigate(targetPage - 1)">上一页</button>
        <button class="ps-btn" :disabled="targetPage >= reader.pageCount" @click="navigate(targetPage + 1)">下一页</button>
        <form class="library-reader-jump" @submit.prevent="navigate(Number(jump))">
          <input v-model="jump" type="number" required min="1" :max="reader.pageCount" aria-label="目标页码">
          <button class="ps-btn">跳页</button>
        </form>
        <label v-if="reader.pageCount > 1" class="library-reader-slider">
          <input type="range" min="1" :max="reader.pageCount" :value="slider" aria-label="页码滑块"
                 @input="slider = Number($event.target.value)" @change="navigate(Number($event.target.value))">
          <span>{{ slider }} / {{ reader.pageCount }}</span>
        </label>
      </div>
      <div class="library-actions" role="group" aria-label="缩放">
        <button class="ps-btn" :disabled="zoomIndex === 0" @click="zoomIndex--">缩小</button>
        <span class="ps-tabular">{{ zoom }}%</span>
        <button class="ps-btn" :disabled="zoomIndex === steps.length - 1" @click="zoomIndex++">放大</button>
        <button class="ps-btn" @click="zoomIndex = fit">适应宽度</button>
      </div>
    </div>
    <div class="library-reader-status" role="status">
      <template v-if="error">第 {{ reader.page }} 页加载失败。<button class="ps-btn" @click="retry++">重试</button></template>
      <template v-else-if="loading">正在加载 V{{ reader.version }} 第 {{ reader.page }} 页…</template>
      <span v-if="(loading || error) && displayed">当前显示 V{{ displayed.version }} 第 {{ displayed.page }} 页。</span>
    </div>
    <div ref="viewport" class="library-reader-viewport" :aria-busy="loading">
      <img v-if="displayed" :src="displayed.src" :alt="displayed.alt" :style="{ width: zoom + '%' }">
    </div>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue';

const props = defineProps({ reader: { type: Object, required: true }, title: { type: String, required: true } });
const emit = defineEmits(['navigate']);
const steps = [50, 75, 100, 125, 150, 200, 250, 300];
const fit = steps.indexOf(100);
const zoomIndex = ref(fit);
const zoom = computed(() => steps[zoomIndex.value]);
const src = computed(() => props.reader.src + '&scale=' + Math.min(4, Math.max(1.5, zoom.value / 50)));
const targetPage = ref(1);
const jump = ref(1);
const slider = ref(1);
const viewport = ref(null);
const displayed = ref(null);
const loading = ref(false);
const error = ref(false);
const retry = ref(0);

watch(() => props.reader.src, () => {
  targetPage.value = jump.value = slider.value = props.reader.page;
}, { immediate: true });

function navigate(page) {
  if (!Number.isInteger(page) || page < 1 || page > props.reader.pageCount) return;
  targetPage.value = page;
  emit('navigate', page);
}

// Commit a decoded image only while its URL still represents the active selection.
watch([src, retry], async ([url], _, onCleanup) => {
  let active = true;
  onCleanup(() => { active = false; });
  error.value = false;
  loading.value = displayed.value?.src !== url;
  if (!loading.value) return;
  const { version, page, position } = props.reader;
  const image = new Image();
  image.src = url;
  try {
    await image.decode();
    if (!active || src.value !== url) return;
    const changed = displayed.value?.page !== page || displayed.value?.version !== version;
    displayed.value = { src: url, version, page, alt: props.title + ' V' + version + ' ' + position };
    if (changed) viewport.value?.scrollTo(0, 0);
  } catch {
    if (active) error.value = true;
  } finally {
    if (active) loading.value = false;
  }
}, { immediate: true });
</script>
