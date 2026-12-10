<template>
  <div ref="host" class="research-chart" role="img" :aria-label="label" :style="{ height: `${height}px` }"></div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { init, use } from 'echarts/core';
import { BarChart, LineChart, PieChart } from 'echarts/charts';
import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components';
import { SVGRenderer } from 'echarts/renderers';

use([BarChart, LineChart, PieChart, GridComponent, LegendComponent, TooltipComponent, SVGRenderer]);
const props = defineProps({
  option: { type: Object, required: true },
  label: { type: String, required: true },
  height: { type: Number, default: 240 },
  palette: { type: Array, default: () => ['#1d4ed8', '#a16207'] },
  animation: { type: Boolean, default: false }
});
const emit = defineEmits(['select']);
const host = ref(null);
let chart;
let observer;

function update() {
  if (host.value?.clientWidth) {
    if (!chart) {
      chart = init(host.value, null, { renderer: 'svg' });
      chart.on('click', 'series', (item) => emit('select', item));
    }
    chart.resize();
    chart.setOption({ animation: props.animation, color: props.palette, ...props.option }, true);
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
.research-chart { width: 100%; min-width: 0; }
</style>
