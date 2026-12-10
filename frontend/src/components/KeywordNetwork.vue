<template>
  <div ref="host" class="keyword-network">
    <div v-if="links.length" class="library-actions">
      <label>搜索关键词 <input v-model.trim="query" type="search" /></label>
      <label>最低共现篇数
        <select v-model.number="minimum">
          <option v-for="count in strengths" :key="count" :value="count">{{ count }}</option>
        </select>
      </label>
      <button v-if="selected" class="ps-btn ps-btn--sm" type="button" @click="selected = ''">清除高亮</button>
    </div>
    <ResearchChart v-if="visibleLinks.length" :option="option" label="关键词共现网络" :height="compact ? 280 : 320"
      :palette="['#4338ca', '#6366f1', '#0e7490']" :animation="true" @select="selectNode" />
    <p v-else class="library-muted">{{ links.length ? '暂无符合筛选条件的关联' : '暂无关键词共现数据' }}</p>
    <button v-if="selected" class="ps-btn ps-btn--sm" type="button" @click="emit('select', selected)">
      查看「{{ selected }}」的文献
    </button>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue';
import { use } from 'echarts/core';
import { GraphChart } from 'echarts/charts';
import ResearchChart from './ResearchChart.vue';

use([GraphChart]);

const props = defineProps({
  nodes: { type: Array, required: true },
  links: { type: Array, required: true }
});
const emit = defineEmits(['select', 'select-link']);
const query = ref('');
const minimum = ref(1);
const selected = ref('');
const strengths = computed(() => [...new Set([1, ...props.links.map(({ count }) => count)])].sort((a, b) => a - b));
const visibleLinks = computed(() => {
  const term = query.value.normalize('NFKC').toLowerCase();
  return props.links.filter(({ source, target, count }) => count >= minimum.value &&
    [source, target].some((word) => word.normalize('NFKC').toLowerCase().includes(term)));
});
const host = ref(null);
const compact = ref(false);
const hostWidth = ref(0);
let observer;

function measure() {
  if (!host.value) return;
  hostWidth.value = host.value.clientWidth;
  compact.value = host.value.clientWidth < 400;
}

onMounted(() => {
  measure();
  if (typeof ResizeObserver !== 'undefined') {
    observer = new ResizeObserver(measure);
    observer.observe(host.value);
  }
});
onBeforeUnmount(() => observer?.disconnect());

function selectNode(item) {
  if (item.dataType === 'node') selected.value = item.name;
  if (item.dataType === 'edge') emit('select-link', item.data);
}

function shortLabel(name) {
  const limit = compact.value ? 13 : 18;
  return name.length > limit ? `${name.slice(0, limit)}…` : name;
}

function placeLabel({ rect, labelRect }, width) {
  const height = compact.value ? 280 : 320;
  let x = labelRect.x;
  let y = rect.y + rect.height / 2 - labelRect.height / 2;
  let align = 'left';
  if (x + labelRect.width > width - 4) {
    const rightAnchor = rect.x - 6;
    if (rightAnchor - labelRect.width >= 4) {
      x = rightAnchor;
      align = 'right';
    } else {
      x = width - 4;
      align = 'right';
    }
  } else if (x < 4) {
    x = 4;
  }
  if (y + labelRect.height > height - 4) y = height - 4 - labelRect.height;
  if (y < 4) y = 4;
  return { x, y, align, verticalAlign: 'middle', hideOverlap: true };
}

function tooltip({ dataType, data }) {
  const content = document.createElement('div');
  content.style.lineHeight = '1.5';
  if (dataType === 'edge') {
    content.textContent = `${data.source} ↔ ${data.target} · 共现 ${data.value} 篇`;
  } else {
    content.textContent = `${data.name} · ${data.value} 篇文献`;
  }
  return content;
}

const option = computed(() => {
  const chartWidth = hostWidth.value || 480;
  const degree = Object.fromEntries(props.nodes.map((node) => [node.keyword, 0]));
  for (const { source, target } of visibleLinks.value) {
    degree[source] = (degree[source] ?? 0) + 1;
    degree[target] = (degree[target] ?? 0) + 1;
  }
  const maxScore = Math.max(1, ...props.nodes.map((node) => node.count));
  const neighbors = new Set(visibleLinks.value.filter(({ source, target }) =>
    [source, target].includes(selected.value)).flatMap(({ source, target }) => [source, target]));
  const maxLink = Math.max(1, ...props.links.map((link) => link.count));

  return {
    tooltip: { trigger: 'item', confine: true, formatter: tooltip, backgroundColor: '#1f2937',
      borderWidth: 0, textStyle: { color: '#f8fafc', fontSize: 12 } },
    series: [{
      type: 'graph',
      layout: 'force',
      left: compact.value ? 28 : 46, right: compact.value ? 38 : 60, top: 40, bottom: compact.value ? 80 : 100,
      roam: true,
      draggable: true,
      scaleLimit: { min: 0.65, max: 2.4 },
      force: { initLayout: 'circular', repulsion: compact.value ? 115 : 145,
        gravity: 0.13, edgeLength: compact.value ? [42, 82] : [52, 102],
        friction: 0.24, layoutAnimation: false },
      label: {
        show: true, position: 'right', distance: 5, fontSize: compact.value ? 10 : 11, color: '#334155',
        backgroundColor: 'rgba(255, 255, 255, 0.85)', padding: [2, 4], borderRadius: 4,
        formatter: (params) => shortLabel(params.name)
      },
      labelLayout: (params) => placeLabel(params, chartWidth),
      emphasis: {
        focus: 'adjacency',
        itemStyle: { borderColor: '#4338ca', borderWidth: 2 },
        label: { show: true, fontWeight: 600, color: '#1e1b4b' },
        lineStyle: { opacity: 1 }
      },
      blur: { itemStyle: { opacity: 0.3 }, lineStyle: { opacity: 0.12 }, label: { opacity: 0.35 } },
      lineStyle: { color: '#c7d2fe', opacity: 0.9, curveness: 0.12 },
      data: props.nodes.filter(({ keyword }) => degree[keyword]).map(({ keyword, count }) => {
        const links = degree[keyword] ?? 0;
        return {
          id: keyword,
          name: keyword,
          value: count,
          symbolSize: 9 + 18 * Math.sqrt(count / maxScore),
          label: {
            show: neighbors.has(keyword) || links >= (compact.value ? 4 : 3),
            fontWeight: links >= 4 ? 600 : 500,
            color: links >= 4 ? '#312e81' : '#475569'
          },
          itemStyle: {
            color: keyword === selected.value ? '#0e7490' : '#6366f1',
            opacity: neighbors.size && !neighbors.has(keyword) ? 0.25 : 1,
            borderColor: '#ffffff',
            borderWidth: 1.5,
            shadowBlur: 6,
            shadowColor: 'rgba(67, 56, 202, 0.18)'
          }
        };
      }),
      links: visibleLinks.value.map(({ source, target, count }) => ({
        source, target, value: count,
        lineStyle: { width: 1 + 2.4 * Math.sqrt(count / maxLink),
          opacity: neighbors.size && ![source, target].includes(selected.value) ? 0.12 : 0.9 }
      }))
    }]
  };
});
</script>

<style scoped>
.keyword-network { width: 100%; min-width: 0; }
</style>
