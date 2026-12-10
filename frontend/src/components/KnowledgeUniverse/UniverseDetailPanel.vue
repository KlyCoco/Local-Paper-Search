<script setup>
import { nextTick, onMounted, useTemplateRef, watch } from 'vue';

const props = defineProps({ data: Object, node: Object, loading: Boolean, error: String, threshold: Number, thresholdOptions: Array });
const emit = defineEmits(['close', 'select', 'page', 'threshold']);

const closeButton = useTemplateRef('closeButton');
function focusPanel() {
  nextTick(() => closeButton.value?.focus({ preventScroll: true }));
}
onMounted(focusPanel);
watch(() => props.node?.id, focusPanel);
</script>

<template>
  <aside class="universe-detail" aria-label="关键词详情">
    <header>
      <div>
        <h2>{{ node?.label || '关键词详情' }}</h2>
        <p v-if="node">{{ node.count }} 篇关联文献</p>
      </div>
      <button ref="closeButton" type="button" class="universe-close" aria-label="关闭关键词详情" @click="emit('close')">×</button>
    </header>
    <p v-if="loading && !data" class="universe-detail-message" role="status">正在载入关联文献…</p>
    <p v-if="error" class="universe-detail-message" role="alert">{{ error }}</p>
    <template v-if="data">
      <section>
        <div class="universe-detail-filter">
          <h3>关联关键词 <span>{{ data.neighbor_count }}</span></h3>
          <label class="universe-tool-field">
            最少共现
            <select aria-label="详情最少共现文献数" :value="threshold"
              @change="emit('threshold', Number($event.target.value))">
              <option v-for="value in thresholdOptions" :key="value" :value="value">{{ value }} 篇</option>
            </select>
          </label>
        </div>
        <div v-if="data.neighbors.some(item => item.cooccurrences >= threshold)" class="universe-neighbors">
          <button v-for="item in data.neighbors.filter(item => item.cooccurrences >= threshold)"
            :key="item.id" type="button" @click="emit('select', item.id)">
            {{ item.label }} <small>{{ item.cooccurrences }} 篇共现</small>
          </button>
        </div>
        <p v-else>当前条件下暂无共现关键词。</p>
        <p v-if="data.neighbor_count > data.neighbors.length">展示共现次数最多的 {{ data.neighbors.length }} 项。</p>
      </section>
      <section>
        <h3>相关文献 <span>{{ data.node.count }}</span></h3>
        <ul class="universe-papers">
          <li v-for="paper in data.papers" :key="paper.paper_id">
            <RouterLink :to="{ name: 'paper', params: { paperId: paper.paper_id } }">
              {{ paper.title }}
              <small v-if="paper.year">{{ paper.year }}</small>
            </RouterLink>
          </li>
        </ul>
        <div v-if="data.node.count > data.page_size" class="universe-pagination">
          <button type="button" :disabled="loading || data.page === 1" @click="emit('page', data.page - 1)">上一页</button>
          <span>{{ data.page }} / {{ Math.ceil(data.node.count / data.page_size) }}</span>
          <button type="button" :disabled="loading || data.page * data.page_size >= data.node.count"
            @click="emit('page', data.page + 1)">下一页</button>
        </div>
      </section>
    </template>
  </aside>
</template>
