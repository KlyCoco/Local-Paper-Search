<script setup>
import { colors } from './universeConfig.js';
</script>

<template>
  <details class="universe-legend">
    <summary>图例</summary>
    <ul>
      <li><i :style="{ '--star': colors.core }"></i>核心关键词</li>
      <li><i :style="{ '--star': colors.inner }"></i>内环关键词</li>
      <li><i :style="{ '--star': colors.outer }"></i>外围关键词</li>
      <li><i class="universe-edge-key"></i>关键词共现</li>
      <li><i class="universe-orbit-key"></i>装饰轨道</li>
      <li><i class="universe-shell-key"></i>空间边界</li>
    </ul>
    <p>星体越大，覆盖的文献越多。</p>
  </details>
</template>
