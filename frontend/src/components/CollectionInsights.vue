<template>
  <section class="ps-card library-panel" aria-labelledby="collection-insights-heading">
    <h2 id="collection-insights-heading">馆藏洞察</h2>
    <ul class="collection-insights">
      <li v-for="line in insights" :key="line">{{ line }}</li>
    </ul>
  </section>
</template>

<script setup>
import { computed } from 'vue';

const props = defineProps({ stats: { type: Object, required: true } });

function peak(rows, field) {
  const count = Math.max(0, ...rows.map((row) => row.count));
  const tied = rows.filter((row) => row.count === count);
  const labels = tied.slice(0, 3).map((row) => row[field]).join('、');
  return { count, labels: tied.length > 3 ? `${labels}等 ${tied.length} 项` : labels };
}

function period({ start, end, count, total }) {
  const years = start === end ? start : `${start}–${end}`;
  return `${years} 年 ${count}/${total} 篇（${(100 * count / total).toFixed(1)}%）`;
}

const insights = computed(() => {
  const { intake_yearly: intake = [], hot_keywords: keywords, authors, file_types: types = [],
    keyword_network: graph, topic_trend: trend, total } = props.stats;
  const year = peak(intake, 'year');
  const topic = peak(keywords, 'keyword');
  const author = peak(authors, 'author');
  const type = peak(types, 'type');
  const link = graph?.links[0];
  return [
    year.count ? `按首次入库年份统计，收录高峰为 ${year.labels}，各 ${year.count} 篇。` : '缺少首次入库日期，无法判断年度收录高峰。',
    topic.count ? `覆盖最多的关键词为 ${topic.labels}，各见于 ${topic.count} 篇。` : '暂无可统计的研究热点。',
    link ? `图中共现最频繁的关联之一为「${link.source}」与「${link.target}」，共 ${link.count} 篇。` : '当前关键词网络暂无可报告的共现关系。',
    type.count ? `馆藏共有 ${types.length} 种文件类型，${type.labels} 最多，各占 ${type.count}/${total} 篇。` : '暂无文件类型分布。',
    author.count ? `共记录 ${authors.length} 个作者名称，${author.labels} 收录最多，各 ${author.count} 篇。` : '暂无作者统计。',
    trend?.keyword ? `按发表年份比较，「${trend.keyword}」的覆盖率从 ${period(trend.before)} 增至 ${period(trend.after)}。`
      : `主题变化：${trend?.reason ?? '缺少可比样本。'}`
  ];
});
</script>

<style scoped>
.collection-insights { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 250px), 1fr)); gap: 4px 24px; margin-block: 6px; }
</style>
