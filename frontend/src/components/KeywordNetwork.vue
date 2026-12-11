<template>
  <div class="keyword-network">
    <div v-if="links.length" class="keyword-network__controls">
      <label>搜索关键词 <input v-model.trim="query" type="search" /></label>
      <label>最低共现篇数
        <select v-model.number="minimum">
          <option v-for="count in strengths" :key="count" :value="count">{{ count }}</option>
        </select>
      </label>
      <button v-if="visibleLinks.length" class="ps-btn ps-btn--sm" type="button" @click="resetView">重置视图</button>
    </div>
    <div v-if="visibleLinks.length" class="keyword-network__surface">
      <ResearchChart :key="viewRevision" ref="chart" :option="option" label="关键词共现网络" :height="392" live-label-layout
        @select="selectItem" @leave="restoreHighlight" />
      <p class="keyword-network__hint">拖动节点 · 拖动空白处平移 · 滚轮缩放</p>
    </div>
    <p v-else class="library-muted">{{ links.length ? '暂无符合筛选条件的关联' : '暂无关键词共现数据' }}</p>
    <div v-if="selected" class="keyword-network__selection">
      <button class="ps-btn ps-btn--sm" type="button" @click="emit('select', selected)">
        查看「{{ selected }}」的文献
      </button>
      <button class="ps-btn ps-btn--sm" type="button" @click="selectKeyword('')">清除高亮</button>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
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
const chart = ref(null);
const viewRevision = ref(0);
const strengths = computed(() => [...new Set([1, ...props.links.map(({ count }) => count)])].sort((a, b) => a - b));
const visibleLinks = computed(() => {
  const term = query.value.normalize('NFKC').toLowerCase();
  return props.links.filter(({ source, target, count }) => count >= minimum.value &&
    [source, target].some((word) => word.normalize('NFKC').toLowerCase().includes(term)));
});

watch(strengths, (values) => {
  if (!values.includes(minimum.value)) minimum.value = 1;
});
watch([visibleLinks, () => props.nodes], () => { selected.value = ''; });

function resetView() {
  selected.value = '';
  viewRevision.value += 1;
}

function restoreHighlight() {
  if (selected.value) {
    chart.value?.dispatch({ type: 'highlight', seriesIndex: 0, name: selected.value, highlightKey: 'keyword' });
  }
}

function selectKeyword(name) {
  if (selected.value) {
    chart.value?.dispatch({ type: 'downplay', seriesIndex: 0, name: selected.value, highlightKey: 'keyword' });
    chart.value?.dispatch({ type: 'unselect', seriesIndex: 0, name: selected.value });
  }
  selected.value = name;
  if (name) {
    chart.value?.dispatch({ type: 'select', seriesIndex: 0, name });
    restoreHighlight();
  }
}

function selectItem(item) {
  if (item.dataType === 'node') selectKeyword(item.name);
  if (item.dataType === 'edge') emit('select-link', item.data);
}

const related = computed(() => {
  const adjacency = new Map();
  for (const { source, target, count } of visibleLinks.value) {
    if (!adjacency.has(source)) adjacency.set(source, []);
    if (!adjacency.has(target)) adjacency.set(target, []);
    adjacency.get(source).push({ name: target, count });
    adjacency.get(target).push({ name: source, count });
  }
  for (const neighbors of adjacency.values()) neighbors.sort((a, b) => b.count - a.count);
  return adjacency;
});

function tooltip({ dataType, data }) {
  const content = document.createElement('div');
  content.className = 'keyword-network-tip';
  const title = document.createElement('strong');
  title.textContent = dataType === 'edge' ? `${data.source} ↔ ${data.target}` : data.name;
  content.append(title);
  const frequency = document.createElement('div');
  frequency.textContent = dataType === 'edge' ? `共同文献 ${data.value} 篇` : `覆盖文献 ${data.value} 篇`;
  content.append(frequency);
  if (dataType === 'node') {
    const neighbors = related.value.get(data.name) || [];
    const list = document.createElement('ul');
    for (const { name, count } of neighbors.slice(0, 5)) {
      const row = document.createElement('li');
      row.textContent = `${name} · 共现 ${count} 篇`;
      list.append(row);
    }
    content.append(list);
    if (neighbors.length > 5) {
      const more = document.createElement('div');
      more.textContent = `另有 ${neighbors.length - 5} 个关联关键词`;
      content.append(more);
    }
  }
  return content;
}

const option = computed(() => {
  const nodes = props.nodes.filter(({ keyword }) => related.value.has(keyword));
  const maxFrequency = Math.max(1, ...props.nodes.map(({ count }) => count));
  const maxStrength = Math.max(1, ...props.links.map(({ count }) => count));
  const labelCount = Math.max(4, Math.min(14, Math.ceil(nodes.length * 0.55)));
  const important = new Set([...nodes].sort((a, b) => b.count - a.count ||
    related.value.get(b.keyword).length - related.value.get(a.keyword).length)
    .slice(0, labelCount).map(({ keyword }) => keyword));

  return {
    tooltip: { trigger: 'item', confine: true, formatter: tooltip, backgroundColor: '#fff',
      borderColor: '#cbd5e1', textStyle: { color: '#16243d', fontSize: 13 } },
    series: [{
      type: 'graph',
      layout: 'force',
      left: '7%', right: '7%', top: 34, bottom: 59,
      roam: true,
      draggable: true,
      selectedMode: 'single',
      nodeScaleRatio: 0.48,
      scaleLimit: { min: 0.5, max: 3.5 },
      force: { initLayout: 'circular', repulsion: [95, 175], gravity: 0.19,
        edgeLength: [52, 92], friction: 0.34, layoutAnimation: true },
      label: {
        position: 'bottom', distance: 5, fontSize: 12, color: '#22314e',
        formatter: ({ name }) => {
          const letters = Array.from(name);
          return letters.length > 22 ? letters.slice(0, 21).join('') + '…' : name;
        },
        backgroundColor: 'rgba(255, 255, 255, 0.94)',
        padding: [3, 5], borderRadius: 3
      },
      // ECharts keeps the label attached when no absolute chart-space x/y is supplied.
      labelLayout: { hideOverlap: true },
      emphasis: {
        focus: 'adjacency',
        blurScope: 'series',
        itemStyle: { borderColor: '#2438a3', borderWidth: 2.5 },
        label: { show: true, fontWeight: 650, color: '#172554' },
        lineStyle: { color: '#4059bf', opacity: 0.95 }
      },
      select: { itemStyle: { color: '#047b81', borderColor: '#124f59', borderWidth: 3 },
        label: { show: true, fontWeight: 700 } },
      blur: { itemStyle: { opacity: 0.22 }, lineStyle: { opacity: 0.10 }, label: { opacity: 0.22 } },
      lineStyle: { color: '#7d8fb7', curveness: 0 },
      data: nodes.map(({ keyword, count }) => ({
        id: keyword, name: keyword, value: count,
        symbolSize: 9 + 22 * Math.sqrt(count / maxFrequency),
        label: { show: important.has(keyword) },
        itemStyle: { color: '#5269cd', borderColor: '#fff', borderWidth: 1.75,
          shadowBlur: 4, shadowColor: 'rgba(38, 55, 111, 0.3)' }
      })),
      links: visibleLinks.value.map(({ source, target, count }) => {
        const strength = Math.sqrt(count / maxStrength);
        return { source, target, value: count, lineStyle: { width: 0.55 + 2.15 * strength, opacity: 0.17 + 0.58 * strength } };
      })
    }]
  };
});
</script>

<style scoped>
.keyword-network { width: 100%; min-width: 0; }
.keyword-network__controls, .keyword-network__selection {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 14px;
  margin: 8px 0;
}
.keyword-network__controls label {
  display: flex;
  align-items: center;
  gap: 6px;
  color: #3b4960;
  font-size: 13px;
}
.keyword-network__controls input, .keyword-network__controls select {
  height: 34px;
  max-width: 12em;
  padding: 0 8px;
  border: 1px solid #ccd6e6;
  border-radius: 6px;
  background: #fff;
  color: #22314e;
}
.keyword-network__surface {
  position: relative;
  overflow: hidden;
  border: 1px solid #dbe3f1;
  border-radius: 10px;
  background-color: #f8faff;
  background-image: radial-gradient(#dce5f8 0.75px, transparent 0.75px);
  background-size: 16px 16px;
}
.keyword-network__hint {
  position: absolute;
  bottom: 8px;
  left: 12px;
  margin: 0;
  color: #4d5c75;
  font-size: 12px;
  pointer-events: none;
}
:global(.keyword-network-tip) { max-width: 260px; line-height: 1.6; white-space: normal; overflow-wrap: anywhere; }
:global(.keyword-network-tip ul) { margin: 4px 0; padding-left: 18px; }
</style>
