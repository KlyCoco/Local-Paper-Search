<template>
  <div
    class="lw-sim"
    :title="'内容相似度：标题、摘要与关键词向量的余弦相似度，不代表推荐准确率或概率'"
    :aria-label="`${label} ${formatted}`"
  >
    <div class="lw-sim__row">
      <span class="lw-sim__label">{{ label }}</span>
      <span class="lw-sim__value lw-tabular">{{ formatted }}</span>
    </div>
    <div class="lw-sim__track" role="presentation">
      <div class="lw-sim__fill" :style="{ width: `${percent}%` }" />
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue';

const props = defineProps({
  value: { type: Number, required: true },
  label: { type: String, default: '内容相似度' }
});

const percent = computed(() => Math.max(0, Math.min(100, Math.round(props.value * 1000) / 10)));
const formatted = computed(() => `${percent.value.toFixed(1)}%`);
</script>
