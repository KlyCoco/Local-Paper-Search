<script setup>
defineProps({
  orbit: Boolean,
  threshold: Number,
  thresholdOptions: Array,
  showLabels: Boolean,
  fullscreen: Boolean,
  fullscreenAvailable: Boolean
});
const emit = defineEmits(['orbit', 'threshold', 'labels', 'home', 'fullscreen']);
</script>

<template>
  <details class="universe-tools" role="group" aria-label="宇宙工具">
    <summary class="universe-control universe-tools-toggle">
      <span class="universe-tool-icon" aria-hidden="true">✦</span>探索工具
    </summary>
    <div class="universe-tools-body">
      <button class="universe-control" type="button" :aria-pressed="orbit" @click="emit('orbit')">
        <span class="universe-tool-icon" aria-hidden="true">{{ orbit ? 'Ⅱ' : '↻' }}</span>
        {{ orbit ? '暂停环绕' : '自动环绕' }}
      </button>
      <label class="universe-control universe-tool-field">
        <span>最少共现</span>
        <select aria-label="最少共现文献数" :value="threshold"
          @change="emit('threshold', Number($event.target.value))">
          <option v-for="value in thresholdOptions" :key="value" :value="value">{{ value }} 篇</option>
        </select>
      </label>
      <button class="universe-control" type="button" :aria-pressed="showLabels" @click="emit('labels')">
        <span class="universe-tool-icon" aria-hidden="true">Aa</span>
        {{ showLabels ? '隐藏标签' : '显示标签' }}
      </button>
      <label class="universe-control universe-tool-field">
        <span>观察角度</span>
        <select aria-label="观察角度" value=""
          @change="emit('home', $event.target.value); $event.target.value = ''">
          <option value="" disabled>选择</option>
          <option value="front">正面</option>
          <option value="side">侧面</option>
          <option value="top">俯视</option>
        </select>
      </label>
      <button class="universe-control" type="button" @click="emit('home', 'front')">
        <span class="universe-tool-icon" aria-hidden="true">⊹</span>镜头复位
      </button>
      <button v-if="fullscreenAvailable" class="universe-control" type="button"
        :aria-pressed="fullscreen" @click="emit('fullscreen')">
        <span class="universe-frame-icon" aria-hidden="true"></span>
        {{ fullscreen ? '退出全屏' : '全屏' }}
      </button>
    </div>
  </details>
</template>
