<template>
  <div ref="host" class="research-chart" role="img" :aria-label="label"></div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { init, use } from 'echarts/core';
import { BarChart, LineChart } from 'echarts/charts';
import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components';
import { SVGRenderer } from 'echarts/renderers';

use([BarChart, LineChart, GridComponent, LegendComponent, TooltipComponent, SVGRenderer]);
const props = defineProps({ option: { type: Object, required: true }, label: { type: String, required: true } });
const host = ref(null);
let chart;
let observer;

function update() {
  if (host.value?.clientWidth) {
    chart ??= init(host.value, null, { renderer: 'svg' });
    chart.resize();
    chart.setOption({ animation: false, color: ['#1d4ed8', '#a16207'], ...props.option }, true);
  }
}

onMounted(() => {
  update();
  if (typeof ResizeObserver !== 'undefined') {
    observer = new ResizeObserver(update);
    observer.observe(host.value);
  }
});
watch(() => props.option, update, { flush: 'post' });
onBeforeUnmount(() => {
  observer?.disconnect();
  chart?.dispose();
});
</script>

<style scoped>
.research-chart { width: 100%; min-width: 0; height: 240px; }
</style>
