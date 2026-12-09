import { describe, expect, it } from 'vitest';
import { mount } from '@vue/test-utils';
import { escapeRegExp, normalizeHighlightTerms, splitHighlightSegments } from '../utils/highlight.js';
import HighlightText from '../components/HighlightText.vue';

describe('utils/highlight & HighlightText.vue', () => {
  it('escapes regex metacharacters safely', () => {
    expect(escapeRegExp('C++ (TF-IDF) [1] A* $5 a.b?')).toBe(
      'C\\+\\+ \\(TF-IDF\\) \\[1\\] A\\* \\$5 a\\.b\\?'
    );
  });

  it('prefers longer terms when terms overlap (倒排索引 vs 倒排)', () => {
    const terms = normalizeHighlightTerms(['倒排', '倒排索引', '倒排']);
    expect(terms).toEqual(['倒排索引', '倒排']);

    const segments = splitHighlightSegments('倒排索引可以根据词查找文献，也称倒排表。', ['倒排', '倒排索引']);
    expect(segments).toEqual([
      { text: '倒排索引', matched: true },
      { text: '可以根据词查找文献，也称', matched: false },
      { text: '倒排', matched: true },
      { text: '表。', matched: false }
    ]);
  });

  it('matches ASCII case-insensitively while preserving original text casing', () => {
    const segments = splitHighlightSegments('对比 Inverted Index 与 FIFO 的延迟。', ['inverted index', 'fifo']);
    expect(segments.filter((s) => s.matched).map((s) => s.text)).toEqual(['Inverted Index', 'FIFO']);
  });

  it('handles regex special characters in terms such as C++, TF-IDF, A*, (a+b)', () => {
    const segments = splitHighlightSegments(
      '使用 C++ 实现 TF-IDF 与 A* 搜索，公式为 (a+b)。',
      ['C++', 'TF-IDF', 'A*', '(a+b)']
    );
    expect(segments.filter((s) => s.matched).map((s) => s.text)).toEqual([
      'C++',
      'TF-IDF',
      'A*',
      '(a+b)'
    ]);
  });

  it('renders HTML-like content as safe text nodes without v-html XSS execution', () => {
    const malicious = '示例 <img src=x onerror=alert(1)> 与 倒排索引 文本';
    const wrapper = mount(HighlightText, {
      props: {
        text: malicious,
        terms: ['倒排索引']
      }
    });

    expect(wrapper.find('img').exists()).toBe(false);
    expect(wrapper.findAll('mark')).toHaveLength(1);
    expect(wrapper.find('mark').text()).toBe('倒排索引');
    expect(wrapper.text()).toBe(malicious);
  });
});
