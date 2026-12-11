<template>
  <div class="library-page stats-page">
    <header class="stats-head">
      <div class="stats-head__intro">
        <h1>统计分析</h1>
        <p>基于本地文献库的真实馆藏数据 · 明确统计口径 · 点击图表与排行条目可下钻查看文献</p>
      </div>
      <div class="stats-head__actions">
        <div class="stats-mode" role="group" aria-label="分析模式">
          <button type="button" class="stats-mode__item is-active" aria-pressed="true">
            <svg viewBox="0 0 24 24" width="13" height="13" aria-hidden="true" fill="none"
              stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
              <rect x="3" y="3" width="7" height="7" rx="1.5" />
              <rect x="14" y="3" width="7" height="7" rx="1.5" />
              <rect x="3" y="14" width="7" height="7" rx="1.5" />
              <rect x="14" y="14" width="7" height="7" rx="1.5" />
            </svg>
            标准分析
          </button>
          <RouterLink :to="{ name: 'universe' }" class="stats-mode__item"
            title="切换到三维文献知识宇宙">
            <svg viewBox="0 0 24 24" width="13" height="13" aria-hidden="true" fill="none"
              stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
              <circle cx="12" cy="12" r="3" />
              <ellipse cx="12" cy="12" rx="9" ry="4.5" transform="rotate(-28 12 12)" />
            </svg>
            知识宇宙
          </RouterLink>
        </div>

        <div ref="exportMenu" class="stats-export">
          <button ref="exportButton" class="ps-btn ps-btn--primary stats-export__button" type="button"
            aria-haspopup="menu" :aria-expanded="exportMenuOpen" :disabled="Boolean(exporting)"
            @click="toggleExportMenu">
            <svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true" fill="none"
              stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
              <path d="M12 3v12m0 0 4-4m-4 4-4-4M5 19h14" />
            </svg>
            {{ exporting ? '正在生成…' : '导出分析报告' }}
            <svg class="stats-export__chevron" viewBox="0 0 24 24" width="13" height="13" aria-hidden="true"
              fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <path d="m6 9 6 6 6-6" />
            </svg>
          </button>
          <Transition name="stats-menu">
            <div v-if="exportMenuOpen" class="stats-export__menu" role="menu" aria-label="选择导出格式"
              @keydown.esc="closeExportMenu(true)">
              <button type="button" role="menuitem" :disabled="Boolean(exporting)"
                @click="exportStats('csv')">
                <span class="stats-export__format">CSV</span>
                <span class="stats-export__option">
                  <strong>CSV 原始统计</strong>
                  <small>关键词、作者与年度计数</small>
                </span>
              </button>
              <button type="button" role="menuitem" :disabled="Boolean(exporting)"
                @click="exportStats('xlsx')">
                <span class="stats-export__format stats-export__format--xlsx">XLSX</span>
                <span class="stats-export__option">
                  <strong>Excel 可视化报告</strong>
                  <small>4 个工作表 · 图表与完整明细</small>
                </span>
              </button>
            </div>
          </Transition>
        </div>
      </div>
    </header>

    <p v-if="downloadError" class="ps-alert ps-alert--danger" role="alert">{{ downloadError }}</p>

    <div v-if="loading" class="stats-loading" role="status">
      <span class="stats-spinner" aria-hidden="true"></span>
      正在读取统计数据…
    </div>
    <div v-else-if="error" class="ps-alert ps-alert--danger" role="alert">
      <span>{{ error }}</span>
      <button class="ps-btn" @click="reload++">重试</button>
    </div>

    <template v-else>
      <section class="stats-overview" aria-label="馆藏统计概览">
        <div v-for="item in overview" :key="item.label" class="stats-kpi">
          <span class="stats-kpi__icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor"
              stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
              <path :d="item.icon" />
            </svg>
          </span>
          <div class="stats-kpi__body">
            <span class="stats-kpi__label">{{ item.label }}</span>
            <strong class="stats-kpi__value ps-tabular">{{ item.value }}<small v-if="item.unit">{{ item.unit }}</small></strong>
            <span class="stats-kpi__hint">{{ item.hint }}</span>
          </div>
        </div>
      </section>

      <CollectionInsights v-if="stats.insights" :insights="stats.insights"
        @select="openDrilldown('keyword', $event)" @select-link="openLink" />

      <div class="stats-grid stats-grid--primary">
        <section class="stats-card stats-card--cloud chart-card">
          <header class="stats-card__head chart-card__head">
            <div class="chart-card__identity">
              <span class="chart-card__icon" aria-hidden="true">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"
                  stroke-linecap="round" stroke-linejoin="round">
                  <path d="m12 3 1.6 4.9L18.5 9.5l-4.9 1.6L12 16l-1.6-4.9L5.5 9.5l4.9-1.6z" />
                  <path d="m18 16.5.7 2.1 2.1.7-2.1.7-.7 2.1-.7-2.1-2.1-.7 2.1-.7z" />
                </svg>
              </span>
              <div class="chart-card__copy">
                <h2>研究热点词云</h2>
                <p>字号映射覆盖文献数 · 点击关键词下钻</p>
              </div>
            </div>
            <div class="chart-card__metric" aria-label="关键词总量与最高频关键词">
              <span>关键词总量</span>
              <strong class="ps-tabular">{{ stats.hot_keywords.length }}<small>个</small></strong>
              <em v-if="topKeyword"
                :title="`最高频「${topKeyword.keyword}」，${topKeyword.count} 篇，覆盖 ${percent(topKeyword.count)}`">
                最高频 {{ topKeyword.keyword }} · {{ topKeyword.count }} 篇
              </em>
            </div>
          </header>
          <KeywordCloud :keywords="cloudKeywords" @select="openDrilldown('keyword', $event.keyword)"
            @layout="onCloudLayout" />
          <p class="stats-footnote">{{ cloudSummary }}；完整频次与覆盖率见下方排行。</p>
        </section>

        <section class="stats-card stats-card--years chart-card">
          <header class="stats-card__head chart-card__head">
            <div class="chart-card__identity">
              <span class="chart-card__icon" aria-hidden="true">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"
                  stroke-linecap="round" stroke-linejoin="round">
                  <rect x="3.5" y="4.5" width="17" height="16" rx="2" />
                  <path d="M8 14v3m4-7v7m4-4v4M3.5 9h17" />
                </svg>
              </span>
              <div class="chart-card__copy">
                <h2>发表年份分布</h2>
                <p>按发表年份统计 · 年份缺口按 0 补齐</p>
              </div>
            </div>
          </header>
          <div class="chart-summary chart-summary--years" aria-label="年度数据摘要">
            <div class="chart-summary__stat">
              <span>有年份记录</span>
              <strong class="ps-tabular">{{ yearSeries.known }}<small> 篇</small></strong>
            </div>
            <div class="chart-summary__stat">
              <span>峰值年份</span>
              <strong v-if="yearPeak" class="ps-tabular">{{ yearPeak.year }}<small>· {{ yearPeak.count }} 篇</small></strong>
              <strong v-else>—</strong>
            </div>
          </div>
          <ResearchChart v-if="yearSeries.rows.length" :option="yearlyOption(yearSeries.rows)"
            label="按发表年份统计的文献数量" :height="244" :palette="STATS_COLORS" @select="onYearClick" />
          <p v-else class="stats-empty">暂无可统计的发表年份</p>
          <p class="stats-footnote">{{ yearNote }}</p>
        </section>

        <section class="stats-card stats-card--types chart-card">
          <header class="stats-card__head chart-card__head">
            <div class="chart-card__identity">
              <span class="chart-card__icon" aria-hidden="true">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"
                  stroke-linecap="round" stroke-linejoin="round">
                  <path d="M12 3a9 9 0 1 0 9 9h-9z" />
                  <path d="M15 3.5A9 9 0 0 1 20.5 9H15z" />
                </svg>
              </span>
              <div class="chart-card__copy">
                <h2>文件类型构成</h2>
                <p>按文件扩展名统计 · 占比以馆藏总数为分母</p>
              </div>
            </div>
          </header>
          <div v-if="topFileType" class="stats-type-lead" aria-label="主导文件类型">
            <span class="stats-type-lead__dot" aria-hidden="true"
              :style="{ background: fileTypeColor(topFileType.type, 0) }"></span>
            <span class="stats-type-lead__label">主导类型</span>
            <strong>{{ topFileType.type }}</strong>
            <span class="stats-type-lead__count">{{ topFileType.count }} 篇</span>
            <em>{{ percent(topFileType.count) }}</em>
          </div>
          <div v-if="fileTypes.length" class="stats-donut">
            <ResearchChart :option="fileTypeOption(fileTypes)" label="文件类型构成" :height="179"
              :palette="STATS_COLORS" @select="openDrilldown('file_type', $event.name)" />
            <div class="stats-donut__center" aria-hidden="true">
              <strong class="ps-tabular">{{ stats.total ?? 0 }}</strong>
              <span>馆藏总数</span>
              <small v-if="topFileType" class="stats-donut__lead">
                <i :style="{ background: fileTypeColor(topFileType.type, 0) }"></i>
                {{ topFileType.type }} · {{ percent(topFileType.count) }}
              </small>
            </div>
          </div>
          <ul v-if="fileTypes.length" class="stats-legend">
            <li v-for="(row, index) in fileTypes" :key="row.type">
              <button type="button" :title="`查看 ${row.type} 文件的相关文献`"
                @click="openDrilldown('file_type', row.type)">
                <span class="stats-legend__dot" :style="{ background: fileTypeColor(row.type, index) }"></span>
                <span class="stats-legend__name">{{ row.type }}</span>
                <span class="stats-legend__count ps-tabular"><strong>{{ row.count }}</strong> · {{ percent(row.count) }}</span>
              </button>
            </li>
          </ul>
          <p v-else class="stats-empty">暂无文件类型数据</p>
        </section>
      </div>

      <div class="stats-grid stats-grid--detail">
        <section class="stats-card stats-card--authors">
          <header class="stats-card__head">
            <div>
              <h2>馆藏作者排行</h2>
              <p>按馆藏署名文献数排序 · 不代表作者全部发表量</p>
            </div>
            <span class="stats-chip">{{ stats.authors.length }} 位作者</span>
          </header>
          <ol v-if="stats.authors.length" class="rank-list" aria-label="馆藏作者排行">
            <li v-for="(row, index) in stats.authors" :key="row.author">
              <button class="rank-row" type="button"
                :title="`查看 ${row.author} 的相关文献（馆藏内 ${row.count} 篇，不代表全部发表量）`"
                :aria-label="`第 ${authorRanks[index]} 名，${row.author}，馆藏内 ${row.count} 篇`"
                @click="openDrilldown('author', row.author)">
                <span class="rank-row__index" :class="{ 'is-top': authorRanks[index] <= 3 }">{{ authorRanks[index] }}</span>
                <span class="rank-row__body">
                  <span class="rank-row__name">{{ row.author }}</span>
                  <span class="rank-row__track" aria-hidden="true">
                    <span class="rank-row__fill" :class="{ 'is-top': authorRanks[index] <= 3 }"
                      :style="{ width: barWidth(row.count, maxAuthor) }"></span>
                  </span>
                </span>
                <span class="rank-row__count ps-tabular">
                  <strong>{{ row.count }}</strong><small>篇</small>
                </span>
              </button>
            </li>
          </ol>
          <p v-else class="stats-empty">暂无作者数据</p>
        </section>

        <section class="stats-card stats-card--keywords">
          <header class="stats-card__head">
            <div>
              <h2>关键词频次排行</h2>
              <p>覆盖率 = 覆盖文献数 / 馆藏 {{ stats.total ?? 0 }} 篇 · 同频关键词并列</p>
            </div>
            <span class="stats-chip">{{ stats.hot_keywords.length }} 个关键词</span>
          </header>
          <ol v-if="stats.hot_keywords.length" class="rank-list rank-list--keywords" aria-label="关键词频次排行">
            <li v-for="(row, index) in stats.hot_keywords" :key="row.keyword">
              <button class="rank-row" type="button"
                :title="`查看 ${row.keyword} 的相关文献（覆盖 ${row.count}/${stats.total ?? 0} 篇）`"
                :aria-label="`第 ${keywordRanks[index]} 名，${row.keyword}，覆盖 ${row.count} 篇，覆盖率 ${percent(row.count)}`"
                @click="openDrilldown('keyword', row.keyword)">
                <span class="rank-row__index" :class="{ 'is-top': keywordRanks[index] <= 3 }">{{ keywordRanks[index] }}</span>
                <span class="rank-row__body">
                  <span class="rank-row__name">{{ row.keyword }}</span>
                  <span class="rank-row__track" aria-hidden="true">
                    <span class="rank-row__fill" :class="{ 'is-top': keywordRanks[index] <= 3 }"
                      :style="{ width: barWidth(row.count, maxKeyword) }"></span>
                  </span>
                </span>
                <span class="rank-row__count ps-tabular">
                  <strong>{{ row.count }}</strong><small>篇 · {{ percent(row.count) }}</small>
                </span>
              </button>
            </li>
          </ol>
          <p v-else class="stats-empty">暂无关键词数据</p>
        </section>
      </div>

      <details class="ps-card stats-supplement" @toggle="networkOpen = $event.target.open">
        <summary>
          <span class="stats-supplement__title">关键词共现网络</span>
          <span class="stats-supplement__meta">
            {{ stats.keyword_network?.nodes?.length ?? 0 }} 个节点 ·
            {{ stats.keyword_network?.links?.length ?? 0 }} 条关联 · 辅助分析
          </span>
        </summary>
        <div class="stats-supplement__body">
          <p class="stats-supplement__note">
            二维共现只表示关键词出现在同一文献中，不代表因果。展开后可搜索关键词、调整最低共现篇数并查看共同文献；
            未展开时不加载图形，避免干扰主分析。
          </p>
          <KeywordNetwork v-if="networkOpen" :nodes="stats.keyword_network?.nodes ?? []"
            :links="stats.keyword_network?.links ?? []" @select="openDrilldown('keyword', $event)"
            @select-link="openLink" />
        </div>
      </details>
    </template>

    <details class="ps-card library-panel stats-benchmark">
      <summary>检索性能分析</summary>
      <p class="library-muted">实验使用独立的万条模拟检索数据集。两种方法在同一组查询和筛选条件下运行，比较结果一致性、查询耗时和加速比，并单列索引构建耗时。</p>
      <SearchBenchmarkTable />
    </details>

    <Transition name="stats-toast">
      <p v-if="notice" class="stats-toast" role="status">{{ notice }}</p>
    </Transition>

    <StatsDrilldown v-if="selection" :key="JSON.stringify(selection)"
      :selection="selection" @close="selection = null" />
  </div>
</template>

<script setup>
import {
  computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, ref, watch
} from 'vue';
import KeywordCloud from '../components/KeywordCloud.vue';
import CollectionInsights from '../components/CollectionInsights.vue';
import SearchBenchmarkTable from '../components/SearchBenchmarkTable.vue';
import StatsDrilldown from '../components/StatsDrilldown.vue';
import { downloadStats, downloadStatsReport, getStats } from '../api/library.js';
import { buildYearSeries, formatPercent, rankWithTies } from '../utils/stats.js';

const ResearchChart = defineAsyncComponent(() => import('../components/ResearchChart.vue'));
const KeywordNetwork = defineAsyncComponent(() => import('../components/KeywordNetwork.vue'));

const STATS_COLORS = ['#4f46e5', '#0f766e', '#2563eb', '#b45309', '#64748b', '#7c3aed', '#be123c', '#0e7490'];
const FILE_TYPE_COLORS = {
  PDF: '#0f766e', DOCX: '#14b8a6', DOC: '#2dd4bf',
  CSV: '#2563eb', XLSX: '#1d4ed8', XLS: '#60a5fa',
  PPTX: '#d97706', PPT: '#f59e0b',
  MD: '#64748b', TXT: '#94a3b8', HTML: '#7c3aed', TEX: '#be123c'
};
const FILE_TYPE_FALLBACK = ['#0f766e', '#2563eb', '#14b8a6', '#d97706', '#64748b', '#7c3aed', '#be123c'];
const TOOLTIP_STYLE = { backgroundColor: '#111b33', borderColor: '#2b3d60', borderWidth: 1,
  padding: [8, 10], textStyle: { color: '#f8fafc', fontSize: 11.5 } };
const ICONS = {
  book: 'M4 19.5V5a2 2 0 0 1 2-2h13v18H6.5A2.5 2.5 0 0 1 4 19.5zM19 17H6.5a2.5 2.5 0 0 0 0 5H19',
  tag: 'M20.59 13.41 13.42 20.58a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82zM7 7h.01',
  users: 'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75',
  shield: 'M12 3l7 3v5c0 4.6-3 7.7-7 10-4-2.3-7-5.4-7-10V6l7-3zM9 12l2 2 4-4'
};

const stats = ref({
  total: 0, file_types: [], hot_keywords: [], authors: [], yearly: [],
  keyword_network: { nodes: [], links: [] }, metadata_quality: null, insights: null
});
const loading = ref(false);
const error = ref('');
const reload = ref(0);
const exporting = ref('');
const downloadError = ref('');
const exportMenuOpen = ref(false);
const exportMenu = ref(null);
const exportButton = ref(null);
const selection = ref(null);
const notice = ref('');
const cloudPlaced = ref(null);
const networkOpen = ref(false);
let noticeTimer;
const filterLabels = { keyword: '关键词', author: '作者', year: '年份', file_type: '文件类型' };

const total = computed(() => stats.value.total ?? 0);
const quality = computed(() => stats.value.metadata_quality ?? {
  complete: 0, complete_rate: 0, missing_fields: []
});
const fileTypes = computed(() => [...stats.value.file_types]
  .sort((left, right) => right.count - left.count || left.type.localeCompare(right.type)));
const topFileType = computed(() => fileTypes.value[0] ?? null);
const cloudKeywords = computed(() => stats.value.hot_keywords.map((row) => ({
  ...row, sources: stats.value.keyword_sources?.[row.keyword],
})));
const cloudSummary = computed(() => {
  const count = cloudPlaced.value;
  const total = cloudKeywords.value.length;
  if (count > 0 && count < total) {
    return `已展示 ${count} / ${total} 个关键词`;
  }
  return '词云展示适配空间的高频词';
});
const topKeyword = computed(() => [...stats.value.hot_keywords]
  .sort((left, right) => right.count - left.count || left.keyword.localeCompare(right.keyword))[0] ?? null);
const maxAuthor = computed(() => Math.max(1, ...stats.value.authors.map((row) => row.count)));
const maxKeyword = computed(() => Math.max(1, ...stats.value.hot_keywords.map((row) => row.count)));
const authorRanks = computed(() => rankWithTies(stats.value.authors));
const keywordRanks = computed(() => rankWithTies(stats.value.hot_keywords));
const yearSeries = computed(() => buildYearSeries(stats.value.yearly, total.value));
const yearPeak = computed(() => yearSeries.value.rows.reduce(
  (best, row) => (row.count > (best?.count ?? 0) ? row : best), null));
const yearNote = computed(() => {
  const { known, unknown, filled } = yearSeries.value;
  if (!known) {
    return unknown
      ? `馆藏 ${unknown} 篇均未录入发表年份，暂无年度分布。`
      : '暂无发表年份数据。';
  }
  const note = unknown > 0
    ? `仅统计已录入发表年份的 ${known} 篇；${unknown} 篇年份未知，未按 0 计入。`
    : `已录入发表年份的 ${known} 篇全部计入。`;
  return filled ? note : `${note} 年份跨度超过 50 年，图中仅保留实际出现的年份。`;
});
const overview = computed(() => {
  const missing = Math.max(0, total.value - (quality.value.complete ?? 0));
  return [
    { icon: ICONS.book, label: '馆藏文献', value: total.value, unit: '篇', hint: '当前有效文献' },
    { icon: ICONS.tag, label: '研究关键词', value: stats.value.hot_keywords.length, unit: '个', hint: '去重后关键词' },
    { icon: ICONS.users, label: '馆藏作者', value: stats.value.authors.length, unit: '位', hint: '去重后署名作者' },
    { icon: ICONS.shield, label: '元数据完整', value: quality.value.complete ?? 0, unit: '篇',
      hint: total.value
        ? `完整率 ${formatPercent(quality.value.complete ?? 0, total.value)} · ${missing} 篇待补全`
        : '暂无馆藏' }
  ];
});

function percent(count) {
  return formatPercent(count, total.value);
}

function fileTypeColor(type, index = 0) {
  return FILE_TYPE_COLORS[String(type).toUpperCase()]
    ?? FILE_TYPE_FALLBACK[index % FILE_TYPE_FALLBACK.length];
}

function onCloudLayout({ placedCount }) {
  cloudPlaced.value = placedCount;
}

function openDrilldown(field, value) {
  if (value === null || value === undefined || value === '') return;
  selection.value = { field, value, label: filterLabels[field] };
}

function openLink({ source, target, value }) {
  selection.value = { field: 'keyword', value: source, relatedKeyword: target, label: `共现 ${value} 篇` };
}

function barWidth(count, maximum) {
  return `${100 * count / maximum}%`;
}

function onYearClick(item) {
  if (!Number(item?.value)) return;
  const year = Number(item.name);
  if (Number.isFinite(year)) openDrilldown('year', year);
}

function yearlyOption(rows) {
  const last = rows.length - 1;
  const peak = rows.reduce((best, row) => (row.count > (best?.count ?? 0) ? row : best), null);
  const labelInterval = (index) => index === last || (index % 2 === 0 && index !== last - 1);
  return {
    tooltip: { trigger: 'axis', confine: true, ...TOOLTIP_STYLE,
      formatter: (params) => `${params[0].axisValue} 年<br/><b>${params[0].value}</b> 篇文献` },
    grid: { left: 34, right: 14, top: 30, bottom: 26 },
    xAxis: { type: 'category', boundaryGap: true, data: rows.map((row) => String(row.year)),
      axisLine: { lineStyle: { color: '#e5ebf3' } }, axisTick: { show: false },
      axisLabel: { color: '#7c8ba1', fontSize: 10, interval: last > 7 ? labelInterval : 0 } },
    yAxis: { type: 'value', minInterval: 1, splitNumber: 3,
      splitLine: { lineStyle: { color: '#eef2f8' } }, axisLabel: { color: '#7c8ba1', fontSize: 10 } },
    series: [{
      type: 'bar', barMaxWidth: 26,
      data: rows.map((row) => ({
        value: row.count,
        itemStyle: {
          color: peak && row.year === peak.year && row.count > 0 ? '#1d4ed8' : '#3b82f6'
        }
      })),
      itemStyle: { borderRadius: [5, 5, 0, 0] },
      label: { show: true, position: 'top', distance: 4, color: '#475569', fontSize: 10,
        fontWeight: 600 },
      emphasis: { itemStyle: { color: '#1e40af' } }
    }]
  };
}

function fileTypeOption(rows) {
  return {
    tooltip: { trigger: 'item', confine: true, ...TOOLTIP_STYLE,
      formatter: (item) => `${item.name}<br/><b>${item.value}</b> 篇 · ${percent(item.value)}` },
    series: [{
      type: 'pie', radius: ['59%', '82%'], center: ['50%', '50%'], startAngle: 90,
      avoidLabelOverlap: true, label: { show: false }, labelLine: { show: false },
      itemStyle: { borderColor: '#ffffff', borderWidth: 2, borderRadius: 4 },
      emphasis: { scale: true, scaleSize: 4, itemStyle: { borderWidth: 2 } },
      data: rows.map((row, index) => ({
        name: row.type, value: row.count,
        itemStyle: { color: fileTypeColor(row.type, index) }
      }))
    }]
  };
}

function showNotice(message) {
  notice.value = message;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => { notice.value = ''; }, 4000);
}

async function toggleExportMenu() {
  if (exporting.value) return;
  if (exportMenuOpen.value) {
    closeExportMenu(true);
    return;
  }
  exportMenuOpen.value = true;
  await nextTick();
  exportMenu.value?.querySelector('[role="menuitem"]')?.focus();
}

function closeExportMenu(restoreFocus = false) {
  exportMenuOpen.value = false;
  if (restoreFocus) exportButton.value?.focus();
}

function onDocumentPointerDown(event) {
  if (exportMenuOpen.value && !exportMenu.value?.contains(event.target)) closeExportMenu();
}

function onDocumentKeydown(event) {
  if (event.key === 'Escape' && exportMenuOpen.value) closeExportMenu(true);
}

async function exportStats(format) {
  if (exporting.value) return;
  closeExportMenu();
  exporting.value = format;
  downloadError.value = '';
  try {
    const filename = format === 'xlsx' ? await downloadStatsReport() : await downloadStats();
    showNotice(`已导出 ${filename}`);
  } catch (failure) {
    downloadError.value = failure.message || '无法导出分析报告。';
  } finally {
    exporting.value = '';
  }
}

watch(reload, async (_, _previous, onCleanup) => {
  const controller = new AbortController();
  onCleanup(() => controller.abort());
  loading.value = true;
  error.value = '';
  try {
    const response = await getStats({ signal: controller.signal });
    if (!controller.signal.aborted) stats.value = response;
  } catch (failure) {
    if (!controller.signal.aborted) error.value = failure.message || '无法读取统计数据。';
  } finally {
    if (!controller.signal.aborted) loading.value = false;
  }
}, { immediate: true });

onMounted(() => {
  document.addEventListener('pointerdown', onDocumentPointerDown);
  document.addEventListener('keydown', onDocumentKeydown);
});
onBeforeUnmount(() => {
  clearTimeout(noticeTimer);
  document.removeEventListener('pointerdown', onDocumentPointerDown);
  document.removeEventListener('keydown', onDocumentKeydown);
});
</script>

<style scoped>
.stats-page {
  --stats-line: #dfe6f0;
  --stats-ink: #17213a;
  --stats-muted: #6f7f95;
  --stats-brand: #4f46e5;
  --stats-brand-deep: #3730a3;
  --stats-brand-soft: #eef2ff;
  position: relative;
  width: 1184px;
  min-width: 1184px;
  gap: 16px;
  padding: 22px;
  background: #edf2f9;
  border: 1px solid #dfe7f1;
  border-radius: 18px;
  box-shadow: 0 1px 2px rgb(23 37 66 / 3%), inset 0 1px 0 rgb(255 255 255 / 65%);
}
.stats-head {
  display: flex; align-items: center; justify-content: space-between; gap: 20px;
  flex-wrap: nowrap; min-width: 0;
}
.stats-head__intro { min-width: 0; }
.stats-head__intro h1 {
  margin: 0; font-size: 30px; line-height: 1.2;
  letter-spacing: -0.03em; color: #111c33;
}
.stats-head__intro p {
  margin: 6px 0 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  font-size: 12.5px; color: var(--stats-muted);
}
.stats-head__actions { display: flex; align-items: center; gap: 10px; flex: 0 0 auto; flex-wrap: nowrap; }
.stats-mode {
  display: inline-flex; padding: 3px; gap: 2px;
  background: #e4ebf4; border: 1px solid #d4deea; border-radius: 10px;
}
.stats-mode__item {
  display: inline-flex; align-items: center; gap: 5px;
  padding: 7px 12px; border: 0; border-radius: 7px; background: transparent;
  font: inherit; font-size: 12.5px; color: #64748b; cursor: pointer; text-decoration: none;
  transition: background-color 0.15s ease, color 0.15s ease;
}
.stats-mode__item:is(:hover, :focus-visible) { color: var(--stats-brand-deep); }
.stats-mode__item.is-active {
  background: #ffffff; color: var(--stats-brand-deep); font-weight: 600;
  box-shadow: 0 1px 3px rgb(15 23 42 / 10%);
}
.stats-export { position: relative; flex: 0 0 auto; }
.stats-export__button {
  display: inline-flex; align-items: center; gap: 7px;
  background: var(--stats-brand); border-color: var(--stats-brand);
  min-height: 38px; padding-inline: 15px; white-space: nowrap;
}
.stats-export__button:hover:not(:disabled) { background: var(--stats-brand-deep); border-color: var(--stats-brand-deep); }
.stats-export__chevron { margin-left: 1px; opacity: 0.8; }
.stats-export__menu {
  position: absolute; top: calc(100% + 6px); right: 0; z-index: 45;
  width: 250px; padding: 5px;
  background: #ffffff; border: 1px solid var(--stats-line); border-radius: 11px;
  box-shadow: 0 10px 28px rgb(15 23 42 / 14%);
}
.stats-export__menu button {
  display: flex; align-items: flex-start; gap: 10px; width: 100%;
  padding: 9px 10px; border: 0; border-radius: 7px; background: transparent;
  font: inherit; text-align: left; cursor: pointer;
}
.stats-export__menu button:is(:hover, :focus-visible) { background: #f8faff; }
.stats-export__menu button:focus-visible { outline: 2px solid var(--stats-brand); outline-offset: -2px; }
.stats-export__menu button:disabled { opacity: 0.55; cursor: wait; }
.stats-export__format {
  flex: 0 0 auto; min-width: 40px; margin-top: 1px; padding: 3px 5px; border-radius: 5px;
  background: #f1f5f9; color: #475569; font-size: 9.5px; font-weight: 700;
  letter-spacing: 0.04em; text-align: center;
}
.stats-export__format--xlsx { background: #ecfdf5; color: #0f766e; }
.stats-export__option { display: grid; gap: 2px; min-width: 0; }
.stats-export__option strong { font-size: 12.5px; color: var(--stats-ink); }
.stats-export__option small { font-size: 10.5px; color: var(--stats-muted); }
.stats-menu-enter-active, .stats-menu-leave-active { transition: opacity 0.15s ease, transform 0.15s ease; }
.stats-menu-enter-from, .stats-menu-leave-to { opacity: 0; transform: translateY(-4px); }

.stats-loading {
  display: flex; align-items: center; gap: 10px; padding: 28px 20px;
  background: #ffffff; border: 1px solid var(--stats-line); border-radius: 14px;
  font-size: 13px; color: var(--stats-muted);
}
.stats-spinner {
  width: 16px; height: 16px; border-radius: 50%;
  border: 2px solid #e0e7ff; border-top-color: var(--stats-brand);
  animation: stats-spin 0.8s linear infinite;
}
@keyframes stats-spin { to { transform: rotate(360deg); } }

.stats-overview {
  display: grid; grid-template-columns: repeat(4, minmax(0, 1fr));
  background: #111b33; border: 1px solid #263655; border-top-color: #4353a0;
  border-radius: 16px;
  box-shadow: 0 12px 26px rgb(16 27 51 / 14%);
  overflow: hidden;
}
.stats-kpi { display: flex; align-items: center; gap: 13px; padding: 18px 20px; min-width: 0; }
.stats-kpi + .stats-kpi { border-left: 1px solid rgb(255 255 255 / 9%); }
.stats-kpi__icon {
  display: grid; place-items: center; flex: 0 0 auto;
  width: 42px; height: 42px; border-radius: 11px;
  background: rgb(129 140 248 / 13%); border: 1px solid rgb(165 180 252 / 15%);
  color: #c7d2fe;
}
.stats-kpi:last-child .stats-kpi__icon {
  background: rgb(13 148 136 / 14%); border-color: rgb(94 234 212 / 15%); color: #99f6e4;
}
.stats-kpi__body { display: grid; min-width: 0; }
.stats-kpi__label { font-size: 11px; letter-spacing: 0.02em; color: #a4b1ca; }
.stats-kpi__value {
  font-size: 27px; line-height: 1.22; letter-spacing: -0.03em; color: #f8fafc;
}
.stats-kpi:first-child .stats-kpi__value { font-size: 30px; }
.stats-kpi__value small { margin-left: 2px; font-size: 12px; font-weight: 500; color: #9eacc6; }
.stats-kpi__hint {
  font-size: 10.5px; color: #8291ab;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}

.stats-grid { display: grid; gap: 16px; min-width: 0; }
.stats-grid--primary { grid-template-columns: minmax(0, 1.45fr) minmax(0, 1.02fr) minmax(0, 0.88fr); }
.stats-grid--detail { grid-template-columns: minmax(0, 0.9fr) minmax(0, 1.35fr); }
.stats-card {
  --card-accent: #4f46e5;
  --card-wash: #f7f9fc;
  --card-line: #e9eef6;
  --rank-strong: var(--stats-brand-deep);
  --rank-soft: #a5b4fc;
  --rank-tint: #f7f9fc;
  display: flex; flex-direction: column; min-width: 0;
  padding: 16px 18px 15px; background: #ffffff;
  border: 1px solid #dfe6f0; border-radius: 15px;
  box-shadow: 0 1px 2px rgb(23 37 66 / 4%);
}
.stats-card--cloud {
  --card-accent: #7c3aed; --card-wash: #f7f4ff; --card-line: #ebe4fb;
}
.stats-card--years {
  --card-accent: #2563eb; --card-wash: #f4f8ff; --card-line: #e0ebfd;
}
.stats-card--types {
  --card-accent: #0f766e; --card-wash: #f1faf8; --card-line: #d8f0ea;
}
.stats-card--authors {
  --card-accent: #52627f; --rank-strong: #405372;
  --rank-soft: #dfe7f2; --rank-tint: #edf2f8;
}
.stats-card--keywords {
  --card-accent: #0f766e; --rank-strong: #0f766e;
  --rank-soft: #c9e8e2; --rank-tint: #eff8f6;
}
.stats-card__head {
  display: flex; align-items: flex-start; justify-content: space-between; gap: 10px;
  margin-bottom: 10px; padding-bottom: 10px; border-bottom: 1px solid #eef2f7;
}
.stats-grid--primary .stats-card__head { min-height: 69px; align-items: flex-start; }
.stats-card__head h2 {
  display: flex; align-items: center; gap: 8px;
  margin: 0; font-size: 14.5px; font-weight: 650; letter-spacing: -0.01em; color: var(--stats-ink);
}
.stats-card__head h2::before {
  content: ""; flex: 0 0 auto; width: 3px; height: 14px;
  border-radius: 999px; background: var(--card-accent);
}
.stats-grid--primary .stats-card__head h2::before { display: none; }
.stats-card__head p { margin: 4px 0 0; font-size: 11px; line-height: 1.45; color: #728198; }

.chart-card__identity { display: flex; align-items: flex-start; gap: 10px; min-width: 0; }
.chart-card__icon {
  display: grid; place-items: center; flex: 0 0 auto;
  width: 31px; height: 31px; border-radius: 9px;
  background: var(--card-wash); border: 1px solid var(--card-line); color: var(--card-accent);
}
.chart-card__icon svg { width: 16px; height: 16px; }
.chart-card__copy { min-width: 0; }
.chart-card__copy h2 { min-height: 18px; }
.chart-card__copy p { margin-top: 3px; line-height: 1.4; }

.chart-card__metric {
  display: grid; justify-items: end; align-content: start; flex: 0 0 auto;
  min-width: 0; max-width: 174px; padding-left: 12px;
  border-left: 1px solid var(--card-line); text-align: right;
}
.chart-card__metric > span {
  font-size: 9.5px; letter-spacing: 0.03em; color: #7b8799;
}
.chart-card__metric strong {
  font-size: 22px; line-height: 1.18; letter-spacing: -0.03em; color: var(--card-accent);
}
.chart-card__metric strong small {
  margin-left: 2px; font-size: 10px; font-weight: 600; letter-spacing: 0; color: #6f7f95;
}
.chart-card__metric em {
  display: block; max-width: 100%; margin-top: 2px;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  font-style: normal; font-size: 9.5px; color: #64748b;
}

.chart-summary {
  display: flex; align-items: stretch; min-width: 0;
  margin: 0 0 9px; overflow: hidden;
  border: 1px solid var(--card-line); border-radius: 8px; background: var(--card-wash);
}
.chart-summary__stat {
  display: flex; flex: 1 1 0; align-items: baseline; justify-content: space-between; gap: 8px;
  min-width: 0; padding: 6px 10px;
}
.chart-summary__stat + .chart-summary__stat { border-left: 1px solid var(--card-line); }
.chart-summary__stat > span {
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  font-size: 9.5px; color: #708096;
}
.chart-summary__stat strong {
  flex: 0 0 auto; font-size: 14px; letter-spacing: -0.02em; color: var(--card-accent);
}
.chart-summary__stat strong small {
  margin-left: 2px; font-size: 9.5px; font-weight: 500; letter-spacing: 0; color: #64748b;
}

.stats-type-lead {
  display: flex; align-items: center; gap: 6px; min-width: 0;
  margin: 0 0 8px; padding: 6px 9px; overflow: hidden; white-space: nowrap;
  border: 1px solid var(--card-line); border-radius: 8px; background: var(--card-wash);
  font-size: 10px; color: #64748b;
}
.stats-type-lead__dot { flex: 0 0 auto; width: 8px; height: 8px; border-radius: 3px; }
.stats-type-lead__label { color: #708096; }
.stats-type-lead strong { color: var(--card-accent); font-size: 12px; }
.stats-type-lead__count { color: #64748b; }
.stats-type-lead em {
  flex: 0 0 auto; margin-left: auto; padding: 1px 6px; border-radius: 999px;
  border: 1px solid var(--card-line); background: #ffffff;
  font-style: normal; font-weight: 650; color: var(--card-accent);
}
.stats-chip {
  display: inline-flex; align-items: center; gap: 5px;
  flex: 0 0 auto; padding: 3px 8px; border-radius: 999px;
  background: #f8fafc; border: 1px solid #e5eaf2;
  font-size: 10.5px; font-weight: 500; color: #52627a; white-space: nowrap;
}
.stats-chip::before {
  content: ""; width: 5px; height: 5px; border-radius: 50%; background: var(--card-accent);
}
.stats-empty { margin: 12px 0; font-size: 12.5px; color: #94a3b8; }
.stats-footnote {
  margin: 10px 0 0; padding-top: 8px; border-top: 1px solid #f0f3f8;
  font-size: 10.2px; line-height: 1.55; color: #8794a8;
}

.stats-donut { position: relative; }
.stats-donut__center {
  position: absolute; inset: 0; display: flex; flex-direction: column;
  align-items: center; justify-content: center; pointer-events: none;
}
.stats-donut__center strong {
  font-size: 28px; line-height: 1.08; letter-spacing: -0.04em; color: var(--card-accent);
}
.stats-donut__center > span { margin-top: 2px; font-size: 10px; color: #7b8799; }
.stats-donut__lead {
  display: inline-flex; align-items: center; gap: 4px; margin-top: 4px;
  padding: 2px 6px; border-radius: 999px;
  background: var(--card-wash); color: #0f5f57; font-size: 9px; font-weight: 600;
}
.stats-donut__lead i { width: 5px; height: 5px; border-radius: 50%; }
.stats-legend {
  display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0 6px;
  margin: 6px 0 0; padding: 0; list-style: none;
}
.stats-legend button {
  display: flex; align-items: center; gap: 5px; width: 100%; min-height: 24px;
  padding: 2px 5px; border: 0; border-radius: 5px; background: transparent;
  font: inherit; font-size: 11px; color: #3f4d63; text-align: left; cursor: pointer;
}
.stats-legend button:is(:hover, :focus-visible) { background: var(--card-wash); }
.stats-legend button:focus-visible { outline: 2px solid var(--card-accent); outline-offset: -2px; }
.stats-legend__dot { flex: 0 0 auto; width: 8px; height: 8px; border-radius: 2.5px; }
.stats-legend__name {
  flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  font-weight: 550;
}
.stats-legend__count { flex: 0 0 auto; font-size: 9.5px; color: #7b8799; white-space: nowrap; }
.stats-legend__count strong { color: var(--card-accent); font-weight: 650; }

.rank-list {
  display: grid; gap: 1px; margin: 0; padding: 0; list-style: none;
  max-height: 360px; overflow-y: auto; overscroll-behavior: contain;
  scrollbar-width: thin;
}
.rank-row {
  display: grid; grid-template-columns: 24px minmax(0, 1fr) auto;
  align-items: center; gap: 10px; width: 100%;
  padding: 6px 8px; border: 0; border-radius: 7px; background: transparent;
  font: inherit; color: inherit; text-align: left; cursor: pointer;
  transition: background-color 0.15s ease;
}
.rank-row:is(:hover, :focus-visible) { background: var(--rank-tint); }
.rank-row:focus-visible { outline: 2px solid var(--stats-brand); outline-offset: -2px; }
.rank-row__index {
  display: grid; place-items: center; height: 20px; border-radius: 5px;
  font-size: 11px; font-variant-numeric: tabular-nums; color: #94a3b8;
}
.rank-row__index.is-top {
  background: var(--rank-tint); color: var(--rank-strong); font-weight: 700;
}
.rank-row__body { min-width: 0; }
.rank-row__name {
  display: block; font-size: 13px; color: #334155;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.rank-row__track {
  display: block; height: 4px; margin-top: 4px;
  border-radius: 999px; background: #f1f5f9; overflow: hidden;
}
.rank-row__fill { display: block; min-width: 3px; height: 100%; border-radius: inherit; background: var(--rank-soft); }
.rank-row__fill.is-top { background: var(--rank-strong); }
.rank-row__count {
  display: grid; justify-items: end; min-width: 46px;
  line-height: 1.2; font-variant-numeric: tabular-nums;
}
.rank-row__count strong { font-size: 12px; font-weight: 650; color: var(--rank-strong); }
.rank-row__count small { margin-top: 1px; font-size: 9.5px; color: #8794a8; white-space: nowrap; }
.rank-list--keywords .rank-row__count { min-width: 86px; }

.stats-supplement { padding: 0; overflow: hidden; }
.stats-supplement summary {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 16px 20px; cursor: pointer; list-style: none;
}
.stats-supplement summary::-webkit-details-marker { display: none; }
.stats-supplement summary:focus-visible { outline: 2px solid var(--stats-brand); outline-offset: -2px; }
.stats-supplement__title { font-size: 15px; font-weight: 650; color: var(--stats-ink); }
.stats-supplement__meta { font-size: 11.5px; color: var(--stats-muted); }
.stats-supplement__body { padding: 0 20px 20px; border-top: 1px solid var(--stats-line); }
.stats-supplement__note {
  margin: 12px 0; font-size: 11.5px; line-height: 1.65; color: #64748b;
}
.stats-benchmark summary {
  font-size: 15px; font-weight: 650; color: var(--stats-ink); cursor: pointer;
}

.stats-toast {
  position: fixed; right: 24px; bottom: 24px; z-index: 70;
  margin: 0; padding: 11px 16px; border-radius: 10px;
  background: #ffffff; border: 1px solid var(--stats-line);
  box-shadow: 0 8px 24px rgb(15 23 42 / 12%);
  font-size: 13px; color: #334155;
}
.stats-toast-enter-active, .stats-toast-leave-active { transition: opacity 0.2s ease, transform 0.2s ease; }
.stats-toast-enter-from, .stats-toast-leave-to { opacity: 0; transform: translateY(6px); }

@media (prefers-reduced-motion: reduce) {
  .stats-spinner { animation: none; }
  .stats-toast-enter-active, .stats-toast-leave-active,
  .stats-menu-enter-active, .stats-menu-leave-active { transition: none; }
}
</style>
