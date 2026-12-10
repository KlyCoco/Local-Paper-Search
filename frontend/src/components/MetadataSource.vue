<template>
  <small v-if="source && labels[source.kind]" class="metadata-source">
    {{ labels[source.kind] }}<template v-if="source.detail && source.kind !== 'manual'"> · {{ source.detail }}</template>
  </small>
</template>

<script setup>
defineProps({ source: { type: Object, default: null } });
const labels = { original: '原文提取', generated: '算法生成', manual: '人工填写',
  external: '外部补全', filename: '文件名回退', legacy: '来源未记录' };
</script>

<style scoped>
.metadata-source { display: block; margin-top: 3px; color: var(--ps-text-secondary); font-size: 12px; }
</style>
