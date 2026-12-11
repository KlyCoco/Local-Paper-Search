<template>
  <section v-if="insights" class="ps-card library-panel stats-insights" aria-labelledby="collection-insights-heading">
    <header class="stats-insights__head">
      <div class="stats-insights__identity">
        <h2 id="collection-insights-heading">馆藏洞察</h2>
        <span class="stats-insights__badge" :class="{ 'is-small': insights.small_sample }">
          {{ insights.small_sample ? '小样本' : '馆藏样本' }}
        </span>
        <p class="stats-insights__scope">从高频主题、关键词共现与元数据缺口生成 · 只描述当前馆藏</p>
      </div>
      <details class="stats-insights__sample">
        <summary>样本说明</summary>
        <p>{{ insights.sample_note }}</p>
      </details>
    </header>

    <div class="stats-insights__grid">
      <article v-for="(area, index) in areas" :key="area.id"
        class="stats-insights__area" :class="`stats-insights__area--${area.id}`">
        <header class="stats-insights__area-head">
          <span class="stats-insights__index" aria-hidden="true">0{{ index + 1 }}</span>
          <h3>{{ area.title }}</h3>
        </header>

        <p class="stats-insights__fact">
          <span class="stats-insights__label">事实</span>{{ area.fact }}
        </p>

        <p class="stats-insights__conclusion">
          <span class="stats-insights__label">结论</span>{{ area.interpretation }}
        </p>

        <div v-if="area.id === 'directions' && area.evidence.length"
          class="stats-insights__evidence stats-insights__evidence--topics" aria-label="高频主题证据">
          <button v-for="topic in area.evidence" :key="topic.keyword" type="button"
            class="stats-insights__topic" :title="`查看「${topic.keyword}」的相关文献`"
            @click="emit('select', topic.keyword)">
            <span>{{ topic.keyword }}</span>
            <span>{{ topic.count }} 篇 · {{ percent(topic.coverage) }}</span>
          </button>
        </div>

        <div v-else-if="area.id === 'associations' && area.evidence.length"
          class="stats-insights__evidence stats-insights__evidence--associations" aria-label="主题关联证据">
          <div v-for="association in area.evidence.slice(0, 3)"
            :key="`${association.source}-${association.target}`" class="stats-insights__association">
            <button type="button" class="stats-insights__pair"
              :title="`查看「${association.source}」与「${association.target}」的共同文献（占包含任一主题的 ${association.union_count} 篇中的 ${percent(association.share)}）`"
              @click="emit('select-link', { source: association.source, target: association.target, value: association.count })">
              <span>{{ association.source }} ↔ {{ association.target }}</span>
              <span class="stats-insights__association-meta">
                <strong>{{ association.count }} / {{ association.union_count }} 篇</strong>
                <small>占比 {{ percent(association.share) }}</small>
              </span>
            </button>
          </div>
        </div>

        <div v-else-if="area.id === 'quality' && area.evidence.length"
          class="stats-insights__evidence stats-insights__quality" aria-label="元数据质量证据">
          <span v-for="item in area.evidence" :key="item.field"
            :class="{ 'is-missing': item.missing > 0 }">
            {{ item.label }} · {{ item.missing > 0 ? `缺 ${item.missing} 篇` : '完整' }}
          </span>
        </div>

        <details class="stats-insights__more">
          <summary>建议与证据</summary>
          <div class="stats-insights__more-body">
            <div v-if="area.id === 'associations' && area.evidence.length" class="stats-insights__papers">
              <p v-for="association in area.evidence.slice(0, 3)"
                :key="`papers-${association.source}-${association.target}`" class="stats-insights__paper">
                <span class="stats-insights__paper-pair">{{ association.source }} ↔ {{ association.target }}</span>
                <span v-if="association.papers.length" class="stats-insights__paper-titles"
                  :title="association.papers.map((paper) => paper.title).join('；')">
                  证据：{{ association.papers.slice(0, 2).map((paper) => paper.title).join('；') }}
                </span>
              </p>
            </div>
            <div class="stats-insights__action">
              <span class="stats-insights__label">建议</span>
              <p>{{ area.action }}</p>
            </div>
          </div>
        </details>
      </article>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue';

const props = defineProps({ insights: { type: Object, required: true } });
const emit = defineEmits(['select', 'select-link']);

const areas = computed(() => ['directions', 'associations', 'quality']
  .map((key) => props.insights[key])
  .filter(Boolean));

function percent(value) {
  return `${(Number(value || 0) * 100).toFixed(1)}%`;
}
</script>

<style scoped>
.stats-insights {
  --insight-line: #e2e8f2;
  --insight-ink: #18213a;
  --insight-muted: #708096;
  --insight-indigo: #4338ca;
  --insight-teal: #0f766e;
  padding: 18px 20px 17px;
  background: #ffffff;
  border-color: #dfe6f0;
  border-radius: 15px;
  box-shadow: 0 1px 2px rgb(23 37 66 / 4%);
}
.stats-insights__head {
  display: flex; align-items: center; justify-content: space-between; gap: 16px;
  flex-wrap: nowrap; min-width: 0;
}
.stats-insights__identity {
  display: flex; align-items: center; gap: 8px; min-width: 0;
}
.stats-insights__identity h2 {
  flex: 0 0 auto; margin: 0; font-size: 16px; letter-spacing: -0.015em; color: var(--insight-ink);
}
.stats-insights__badge {
  flex: 0 0 auto; padding: 2px 8px; border-radius: 999px; border: 1px solid #dbe3f1;
  background: #f8fafc; font-size: 10px; font-weight: 600; color: #475569;
}
.stats-insights__badge.is-small {
  border-color: #fde68a; background: #fffbeb; color: #92400e;
}
.stats-insights__scope {
  min-width: 0; margin: 0 0 0 3px; overflow: hidden; text-overflow: ellipsis;
  font-size: 11.5px; color: var(--insight-muted); white-space: nowrap;
}
.stats-insights__sample { position: relative; flex: 0 0 auto; }
.stats-insights__sample summary {
  padding: 3px 8px; border: 1px solid var(--insight-line); border-radius: 6px;
  background: #fbfcfe; font-size: 10.5px; color: var(--insight-muted);
  cursor: pointer; list-style: none; user-select: none;
}
.stats-insights__sample summary::-webkit-details-marker { display: none; }
.stats-insights__sample summary:focus-visible {
  outline: 2px solid var(--insight-indigo); outline-offset: 2px;
}
.stats-insights__sample p {
  position: absolute; top: calc(100% + 7px); right: 0; z-index: 20; width: 390px;
  margin: 0; padding: 10px 12px;
  background: #ffffff; border: 1px solid var(--insight-line); border-radius: 9px;
  box-shadow: 0 12px 30px rgb(23 37 66 / 13%);
  font-size: 11px; line-height: 1.65; color: #4b596f;
}

.stats-insights__grid {
  display: grid; grid-template-columns: repeat(3, minmax(0, 1fr));
  margin-top: 14px;
}
.stats-insights__area {
  --area-accent: var(--insight-indigo);
  --area-surface: #f5f6ff;
  display: flex; flex-direction: column; min-width: 0; padding-inline: 18px;
}
.stats-insights__area--associations { --area-accent: var(--insight-teal); --area-surface: #f2faf8; }
.stats-insights__area--quality { --area-accent: #b45309; --area-surface: #fdf9f1; }
.stats-insights__area:first-child { padding-left: 0; }
.stats-insights__area:last-child { padding-right: 0; }
.stats-insights__area + .stats-insights__area { border-left: 1px solid var(--insight-line); }
.stats-insights__area-head { display: flex; align-items: center; gap: 8px; min-height: 22px; }
.stats-insights__index {
  display: grid; place-items: center; flex: 0 0 auto; width: 22px; height: 22px;
  border-radius: 6px; background: var(--area-surface); color: var(--area-accent);
  font-size: 9.5px; font-weight: 700; letter-spacing: 0.04em;
}
.stats-insights__area h3 {
  margin: 0; font-size: 14px; font-weight: 650; letter-spacing: -0.01em; color: var(--insight-ink);
}
.stats-insights__fact,
.stats-insights__conclusion {
  margin: 9px 0 0; font-size: 12px; line-height: 1.62; color: #46526a;
}
.stats-insights__conclusion {
  padding: 7px 9px 7px 10px; border-left: 2px solid var(--area-accent);
  border-radius: 0 6px 6px 0; background: var(--area-surface);
  color: #26334d; font-weight: 500;
}
.stats-insights__label {
  display: inline; margin-right: 6px;
  font-size: 9.5px; font-weight: 700; letter-spacing: 0.05em; color: var(--area-accent);
}
.stats-insights__evidence {
  display: flex; flex-wrap: wrap; gap: 4px; margin-top: 9px; min-width: 0;
}
.stats-insights__evidence--topics {
  display: grid; gap: 0; padding-inline: 0;
}
.stats-insights__topic {
  display: flex; align-items: baseline; justify-content: space-between; gap: 10px;
  width: 100%; min-height: 27px; padding: 4px 6px;
  border: 0; border-top: 1px dashed #e5ebf3; border-radius: 5px;
  background: transparent; font: inherit; font-size: 10.5px; color: #3b4a63;
  text-align: left; cursor: pointer;
  transition: background-color 0.15s ease, color 0.15s ease;
}
.stats-insights__evidence--topics .stats-insights__topic:first-child { border-top: 0; }
.stats-insights__topic span:first-child {
  min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.stats-insights__topic span:last-child { flex: 0 0 auto; color: #8a97aa; font-size: 9.5px; }
.stats-insights__topic:is(:hover, :focus-visible) { background: var(--area-surface); color: #26334d; }
.stats-insights__topic:focus-visible,
.stats-insights__pair:focus-visible { outline: 2px solid var(--area-accent); outline-offset: 1px; }

.stats-insights__evidence--associations { display: block; }
.stats-insights__association {
  padding: 4px 0; border-top: 1px dashed #e5ebf3;
}
.stats-insights__association:first-child { border-top: 0; }
.stats-insights__pair {
  display: flex; align-items: center; justify-content: space-between; gap: 10px;
  width: 100%; min-height: 30px; padding: 1px 0; border: 0; background: transparent;
  font: inherit; font-size: 11.5px; font-weight: 600; color: #24314a;
  text-align: left; cursor: pointer;
}
.stats-insights__pair > span:first-child { min-width: 0; overflow-wrap: anywhere; }
.stats-insights__association-meta {
  display: grid; flex: 0 0 auto; justify-items: end; gap: 1px;
  line-height: 1.2; white-space: nowrap;
}
.stats-insights__association-meta strong {
  color: var(--area-accent); font-size: 10px; font-weight: 600;
}
.stats-insights__association-meta small { color: #8895a8; font-size: 9px; font-weight: 500; }
.stats-insights__pair:is(:hover, :focus-visible) { text-decoration: underline; text-underline-offset: 2px; }
.stats-insights__quality {
  display: grid; grid-template-columns: minmax(0, 1fr); gap: 0;
}
.stats-insights__quality span {
  padding: 4px 6px; border-top: 1px dashed #e5ebf3; border-radius: 5px;
  background: transparent; font-size: 10.5px; color: #475569; white-space: nowrap;
  overflow: hidden; text-overflow: ellipsis;
}
.stats-insights__quality span:first-child { border-top: 0; }
.stats-insights__quality span.is-missing { background: #fff8ee; color: #92400e; }

.stats-insights__more {
  margin-top: 10px; padding-top: 9px; border-top: 1px solid #eef2f7;
}
.stats-insights__more summary {
  display: inline-flex; align-items: center; gap: 5px; list-style: none;
  font-size: 10.5px; font-weight: 600; color: var(--area-accent); cursor: pointer;
  user-select: none;
}
.stats-insights__more summary::-webkit-details-marker { display: none; }
.stats-insights__more summary::after {
  content: "+"; display: inline-grid; place-items: center; width: 13px; height: 13px;
  border: 1px solid currentColor; border-radius: 50%; font-size: 9px; line-height: 1;
  opacity: 0.75;
}
.stats-insights__more[open] summary::after { content: "−"; }
.stats-insights__more summary:focus-visible {
  outline: 2px solid var(--area-accent); outline-offset: 2px;
}
.stats-insights__more-body {
  display: grid; gap: 8px; margin-top: 8px; padding: 9px 10px;
  border: 1px solid #edf1f7; border-radius: 8px; background: #f8fafc;
}
.stats-insights__more-body p {
  margin: 2px 0 0; font-size: 11px; line-height: 1.6; color: #4f5c73;
}
.stats-insights__papers { display: grid; gap: 6px; }
.stats-insights__paper { display: grid; gap: 1px; }
.stats-insights__paper + .stats-insights__paper { padding-top: 6px; border-top: 1px solid #e9eef6; }
.stats-insights__paper-pair { font-size: 10.5px; color: #334155; }
.stats-insights__paper-titles {
  overflow: hidden; color: #7b879b; font-size: 10px;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical;
}
.stats-insights__action .stats-insights__label { display: block; margin: 0 0 3px; }
</style>
