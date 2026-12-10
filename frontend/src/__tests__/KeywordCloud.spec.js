import { describe, expect, it, vi } from 'vitest';
import { mount } from '@vue/test-utils';
import { nextTick } from 'vue';
import KeywordCloud from '../components/KeywordCloud.vue';
import {
  CHINA_MAP_ASPECT,
  TEN_DASH_LINE_WGS84,
  buildChinaMapOverlay,
  buildChinaMask,
  fitChinaBounds
} from '../components/chinaMapSilhouette.js';

function mockContainerAndButtons(wrapper, width = 520, height = 312) {
  const host = wrapper.find('.keyword-cloud').element;
  Object.defineProperty(host, 'clientWidth', { configurable: true, value: width });
  Object.defineProperty(host, 'clientHeight', { configurable: true, value: height });
  for (const btn of host.querySelectorAll('button.keyword-cloud__word')) {
    const text = btn.textContent.trim();
    const fontSize = parseFloat(btn.style.fontSize) || 14;
    let units = 0;
    for (let i = 0; i < text.length; i += 1) {
      units += text.charCodeAt(i) > 255 ? 1 : 0.58;
    }
    const w = Math.round(units * fontSize + 6);
    const h = Math.round(fontSize * 1.15 + 2);
    Object.defineProperty(btn, 'offsetWidth', { configurable: true, value: w });
    Object.defineProperty(btn, 'offsetHeight', { configurable: true, value: h });
  }
}

describe('chinaMapSilhouette', () => {
  it('scales proportionally and separates interior from exterior points', () => {
    const bounds = fitChinaBounds(600, 320, 4);
    expect(bounds.mapW / bounds.mapH).toBeCloseTo(CHINA_MAP_ASPECT, 2);

    const mask = buildChinaMask(520, 312, 4);
    const [cx, cy] = mask.toCanvas(0.50, 0.52); // Central China
    const [nex, ney] = mask.toCanvas(0.85, 0.18); // Northeast
    const [nwx, nwy] = mask.toCanvas(0.22, 0.38); // Northwest
    const [seaX, seaY] = mask.toCanvas(0.08, 0.90); // Outside (SW ocean/foreign)
    const [topLeftX, topLeftY] = mask.toCanvas(0.05, 0.05); // Outside (NW corner)

    expect(mask.containsPoint(cx, cy)).toBe(true);
    expect(mask.containsPoint(nex, ney)).toBe(true);
    expect(mask.containsPoint(nwx, nwy)).toBe(true);
    expect(mask.containsPoint(seaX, seaY)).toBe(false);
    expect(mask.containsPoint(topLeftX, topLeftY)).toBe(false);
  });

  it('builds island overlay, 10-segment Ten-Dash Line, and excludes inset from placement mask', () => {
    const overlay = buildChinaMapOverlay(885, 520, 4);
    expect(overlay.islands.hainanPath).toMatch(/^M/);
    expect(overlay.islands.taiwanPath).toMatch(/^M/);
    expect(overlay.islands.diaoyuPoints.length).toBeGreaterThanOrEqual(2);
    expect(overlay.scs.dashPaths).toHaveLength(10);
    expect(TEN_DASH_LINE_WGS84).toHaveLength(10);

    const mask = buildChinaMask(885, 520, 4, 2, {
      bounds: overlay.bounds,
      excludeRect: overlay.inset,
      excludeMargin: 5
    });
    const insetCx = overlay.inset.x + overlay.inset.width / 2;
    const insetCy = overlay.inset.y + overlay.inset.height / 2;
    expect(mask.containsPoint(insetCx, insetCy)).toBe(false);
  });
});

describe('KeywordCloud.vue', () => {
  it('renders empty state when keywords array is empty', () => {
    const wrapper = mount(KeywordCloud, { props: { keywords: [] } });
    expect(wrapper.text()).toContain('暂无关键词数据');
    expect(wrapper.find('.keyword-cloud').exists()).toBe(false);
  });

  it('preserves original keywords, source tooltip, select event, and deterministic placement', async () => {
    const keywords = [
      { keyword: '自然语言处理', count: 12, sources: { original: 8, generated: 4 } },
      { keyword: 'Graph neural networks', count: 9, sources: { original: 9 } },
      { keyword: '分类器', count: 7, sources: { manual: 2, original: 5 } },
      { keyword: 'NLP', count: 5 },
      { keyword: 'Python', count: 4 },
      { keyword: 'Transformer', count: 4 },
      { keyword: '知识图谱', count: 3 }
    ];

    const mountOnce = async () => {
      const wrapper = mount(KeywordCloud, { props: { keywords } });
      mockContainerAndButtons(wrapper, 520, 312);
      // Trigger relayout via prop update or resize observer mock
      await wrapper.setProps({ keywords: [...keywords] });
      await nextTick();
      await nextTick();
      return wrapper;
    };

    const w1 = await mountOnce();
    const w2 = await mountOnce();

    const buttons1 = w1.findAll('button.keyword-cloud__word');
    const buttons2 = w2.findAll('button.keyword-cloud__word');
    expect(buttons1).toHaveLength(keywords.length);

    // Deterministic colors & positions
    for (let i = 0; i < buttons1.length; i += 1) {
      expect(buttons1[i].attributes('style')).toBe(buttons2[i].attributes('style'));
    }

    // Source tooltip & aria-label preserved
    expect(buttons1[0].attributes('title')).toContain('自然语言处理 · 12 篇文献');
    expect(buttons1[0].attributes('title')).toContain('原文 8');
    expect(buttons1[0].attributes('title')).toContain('自动提取 4');

    // Long English term stays horizontal
    const longEnBtn = buttons1.find((b) => b.text() === 'Graph neural networks');
    expect(longEnBtn.attributes('style')).toContain('transform: none');

    // Click emits original keyword payload
    await longEnBtn.trigger('click');
    expect(w1.emitted('select')).toBeTruthy();
    expect(w1.emitted('select')[0][0]).toMatchObject({
      keyword: 'Graph neural networks',
      count: 9,
      sources: { original: 9 }
    });
  });

  it('uses multi-hue palette without purple-only monochrome', async () => {
    const keywords = [
      { keyword: '深度学习', count: 10 },
      { keyword: '知识图谱', count: 8 },
      { keyword: '推荐系统', count: 7 },
      { keyword: '故障诊断', count: 6 },
      { keyword: '语义检索', count: 5 },
      { keyword: '图神经网络', count: 4 }
    ];
    const wrapper = mount(KeywordCloud, { props: { keywords } });
    mockContainerAndButtons(wrapper, 520, 312);
    await wrapper.setProps({ keywords: [...keywords] });
    await nextTick();

    const colors = new Set(wrapper.findAll('button.keyword-cloud__word').map((b) => b.element.style.color));
    expect(colors.size).toBeGreaterThanOrEqual(4);
  });

  it('assigns identical font size to tied-frequency top keywords and emits layout counts', async () => {
    const keywords = [
      { keyword: '自然语言处理', count: 12 },
      { keyword: '计算机视觉', count: 12 },
      { keyword: '数据结构', count: 12 },
      { keyword: '信息检索', count: 12 },
      { keyword: '系统性能', count: 12 },
      { keyword: '图学习', count: 12 },
      { keyword: '倒排索引', count: 6 },
      { keyword: '语义检索', count: 3 }
    ];
    const wrapper = mount(KeywordCloud, { props: { keywords } });
    mockContainerAndButtons(wrapper, 885, 520);
    await wrapper.setProps({ keywords: [...keywords] });
    await nextTick();
    await nextTick();

    const placed = wrapper.findAll('button.keyword-cloud__word--placed');
    expect(placed.length).toBe(keywords.length);

    const topButtons = placed.filter((b) =>
      ['自然语言处理', '计算机视觉', '数据结构', '信息检索', '系统性能', '图学习'].includes(b.text())
    );
    const topSizes = new Set(topButtons.map((b) => b.element.style.fontSize));
    expect(topSizes.size).toBe(1);
    for (const btn of topButtons) {
      expect(btn.attributes('style')).toContain('transform: none');
    }

    const layoutEvents = wrapper.emitted('layout');
    expect(layoutEvents).toBeTruthy();
    const lastLayout = layoutEvents[layoutEvents.length - 1][0];
    expect(lastLayout).toEqual({ placedCount: keywords.length, totalCount: keywords.length });

    expect(wrapper.find('svg.keyword-cloud__geo').attributes('aria-hidden')).toBe('true');
    expect(wrapper.find('[data-geo="taiwan"]').exists()).toBe(true);
    expect(wrapper.find('[data-geo="hainan"]').exists()).toBe(true);
    expect(wrapper.find('[data-geo="south-china-sea-inset"]').exists()).toBe(true);
    expect(wrapper.findAll('[data-geo="ten-dash-segment"]')).toHaveLength(10);
  });
});
