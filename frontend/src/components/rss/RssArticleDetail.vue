<template>
  <aside ref="panel" class="rc-panel rc-detail" aria-labelledby="rss-detail-title">
    <div v-if="!item" class="rc-detail__empty">
      <span class="rc-empty__icon"><LwIcon name="book-open" :size="22" /></span>
      <strong>选择一篇文献查看详情</strong>
      <p>推荐依据、原文摘要、关联本地文献与下载操作会显示在这里。</p>
    </div>

    <template v-else>
      <header class="rc-detail__head">
        <div class="rc-detail__eyebrow">
          <span class="rc-source-badge"><LwIcon name="rss" :size="11" />{{ item.source || '订阅源' }}</span>
          <span v-if="item.channel" class="rc-channel-badge">{{ item.channel }}</span>
          <span v-if="item.relevance != null" class="rc-score rc-score--large">{{ percent(item.relevance) }}</span>
        </div>
        <h2 id="rss-detail-title"><MathText :text="item.title" /></h2>
        <p class="rc-detail__authors">
          <LwIcon name="user" :size="12" />{{ item.authors?.join('、') || '作者未知' }}
        </p>
        <dl class="rc-detail__meta">
          <div><dt>发表时间</dt><dd>{{ fullDate(item.published_at) }}</dd></div>
          <div v-if="identifier"><dt>文献标识</dt><dd>{{ identifier }}</dd></div>
          <div v-if="item.categories?.length"><dt>学科分类</dt><dd>{{ item.categories.join(' · ') }}</dd></div>
          <div><dt>来源地址</dt><dd>{{ hostOf(item.url) }}</dd></div>
        </dl>
      </header>

      <div class="rc-detail__actions">
        <button v-if="isArxiv(item.url)" type="button" class="rc-btn rc-btn--primary" :disabled="actionBusy"
                @click="emit('import', item)">
          <LwIcon name="download" :size="14" />{{ actionBusy ? '正在处理…' : '下载并加入文献库' }}
        </button>
        <button v-if="isArxiv(item.url)" type="button" class="rc-btn rc-btn--quiet" :disabled="actionBusy"
                @click="emit('download', item)">
          <LwIcon name="file-text" :size="14" />下载 PDF
        </button>
        <a v-if="isWebLink(item.url)" :href="item.url" target="_blank" rel="noopener noreferrer" class="rc-btn rc-btn--quiet">
          <LwIcon name="external" :size="14" />查看原文
        </a>
        <button
          type="button"
          class="rc-btn rc-btn--quiet"
          :class="{ 'is-favorite': favoriteUrls.has(item.url) }"
          :disabled="actionBusy"
          :aria-pressed="favoriteUrls.has(item.url)"
          @click="emit('favorite', item)"
        >
          <LwIcon name="star" :size="14" />{{ favoriteUrls.has(item.url) ? '已收藏' : '收藏' }}
        </button>
      </div>

      <section v-if="item.relevance != null" class="rc-similarity" aria-label="内容相似度">
        <div class="rc-similarity__head">
          <div>
            <span>内容相似度</span>
            <strong>{{ percent(item.relevance) }}</strong>
          </div>
          <em>仅表示内容匹配程度</em>
        </div>
        <div class="rc-similarity__track" aria-hidden="true">
          <div :style="{ width: `${Math.min(100, Math.round(item.relevance * 1000) / 10)}%` }" />
        </div>
        <p>由标题、摘要与关键词向量计算；不代表推荐准确率、论文质量或录用概率。</p>
      </section>

      <section class="rc-reason" aria-labelledby="rss-reason-title">
        <header>
          <span class="rc-reason__icon"><LwIcon name="sparkles" :size="15" /></span>
          <div>
            <p class="rc-kicker">Evidence</p>
            <h3 id="rss-reason-title">为什么推荐这篇论文？</h3>
          </div>
        </header>

        <template v-if="item.match_source === 'local_paper'">
          <p class="rc-reason__lead">{{ item.reason }}</p>
          <div v-if="item.matched_keywords?.length" class="rc-evidence-row">
            <span>匹配关键词</span>
            <div class="rc-tags">
              <span v-for="keyword in item.matched_keywords" :key="keyword" class="rc-tag rc-tag--accent">{{ keyword }}</span>
            </div>
          </div>
          <div v-if="item.related_evidence?.length > 1" class="rc-related-scores">
            <p>同一篇论文还关联到：</p>
            <ul>
              <li v-for="reference in item.related_evidence.slice(1)" :key="reference.paper_id">
                <RouterLink :to="{ name: 'paper', params: { paperId: reference.paper_id } }">
                  {{ reference.title }}
                </RouterLink>
                <span>{{ percent(reference.relevance) }}</span>
              </li>
            </ul>
          </div>
        </template>
        <template v-else-if="item.match_source === 'interest'">
          <p class="rc-reason__lead">{{ item.reason }}</p>
          <div class="rc-evidence-row">
            <span>命中的手动兴趣</span>
            <div class="rc-tags">
              <span v-for="keyword in (item.evidence?.interest_terms || []).slice(0, 6)" :key="keyword"
                    class="rc-tag rc-tag--accent">{{ keyword }}</span>
            </div>
          </div>
          <div v-if="item.matched_keywords?.length" class="rc-evidence-row">
            <span>匹配关键词</span>
            <div class="rc-tags">
              <span v-for="keyword in item.matched_keywords" :key="keyword" class="rc-tag">{{ keyword }}</span>
            </div>
          </div>
        </template>
        <template v-else>
          <p class="rc-reason__lead">当前为最新文献视图，按订阅源的发布时间排序，尚未进行内容相似度匹配。</p>
          <p class="rc-reason__note">切换到「个性化推荐」可查看基于本地文献与研究兴趣的计算结果。</p>
        </template>

        <div v-if="item.evidence?.terms?.length" class="rc-terms">
          <p>真实命中的文本特征共 {{ item.evidence.shared_term_count }} 项，前 {{ item.evidence.terms.length }} 项：</p>
          <div class="rc-tags">
            <span v-for="term in item.evidence.terms" :key="term.term" class="rc-tag rc-tag--term">
              {{ term.term }}<em>{{ term.weight.toFixed(3) }}</em>
            </span>
          </div>
        </div>
      </section>

      <section v-if="item.related_papers?.length" class="rc-section" aria-labelledby="rss-related-title">
        <h3 id="rss-related-title"><LwIcon name="link" :size="14" />关联本地文献</h3>
        <ul class="rc-related-list">
          <li v-for="paper in item.related_papers" :key="paper.paper_id">
            <RouterLink :to="{ name: 'paper', params: { paperId: paper.paper_id } }">{{ paper.title }}</RouterLink>
            <span v-if="relatedScore(paper.paper_id) != null">{{ percent(relatedScore(paper.paper_id)) }}</span>
          </li>
        </ul>
      </section>

      <section v-if="item.abstract" class="rc-section" aria-labelledby="rss-abstract-title">
        <h3 id="rss-abstract-title"><LwIcon name="file-text" :size="14" />原文摘要</h3>
        <p class="rc-abstract"><MathText :text="item.abstract" /></p>
      </section>

      <section v-if="item.matched_keywords?.length || item.categories?.length" class="rc-section" aria-labelledby="rss-keywords-title">
        <h3 id="rss-keywords-title"><LwIcon name="tag" :size="14" />关键词与分类</h3>
        <div class="rc-tags">
          <span v-for="keyword in item.matched_keywords" :key="`k-${keyword}`" class="rc-tag rc-tag--accent">{{ keyword }}</span>
          <span v-for="category in item.categories" :key="`c-${category}`" class="rc-tag">{{ category }}</span>
        </div>
      </section>

      <p class="rc-detail__disclaimer">
        <LwIcon name="info" :size="12" />候选文献仅保存订阅源返回的元数据，不代表 PDF 已下载或已加入正式文献库。
      </p>
    </template>
  </aside>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import LwIcon from '../library/LwIcon.vue';
import MathText from '../MathText.vue';
import { arxivId, fullDate, hostOf, isArxiv, isWebLink, percent } from '../../utils/rss.js';

const props = defineProps({
  item: { type: Object, default: null },
  favoriteUrls: { type: Set, default: () => new Set() },
  actionBusy: { type: Boolean, default: false }
});
const emit = defineEmits(['favorite', 'import', 'download']);
const panel = ref(null);
const identifier = computed(() => (props.item ? arxivId(props.item.url) : ''));

function relatedScore(paperId) {
  return props.item?.related_evidence?.find((entry) => entry.paper_id === paperId)?.relevance;
}

watch(() => props.item?.url, () => {
  if (panel.value) panel.value.scrollTop = 0;
});
</script>
