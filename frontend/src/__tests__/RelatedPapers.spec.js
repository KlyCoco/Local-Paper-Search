import { describe, expect, it, vi } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import RelatedPapers from '../components/RelatedPapers.vue';
import {
  RELATED_FIXTURE_404_ERROR,
  RELATED_FIXTURE_ISOLATED,
  RELATED_FIXTURE_MULTI
} from '../fixtures/relatedFixtures.js';
import { ApiError } from '../api/client.js';

describe('RelatedPapers.vue', () => {
  it('renders center node, weighted edges (2 and 1), shared keywords, and emits select-paper on click', async () => {
    const fetchRelated = vi.fn().mockResolvedValue(RELATED_FIXTURE_MULTI);
    const wrapper = mount(RelatedPapers, {
      props: {
        paperId: 17,
        limit: 10,
        fetchRelated
      }
    });
    await flushPromises();

    expect(fetchRelated).toHaveBeenCalledWith(17, expect.objectContaining({ limit: 10 }));
    expect(wrapper.find('[data-test="graph-center-node"]').exists()).toBe(true);

    const weights = wrapper.findAll('[data-test="graph-edge-weight"]').map((w) => w.text());
    expect(weights).toEqual(['2', '1', '1']);

    const rows = wrapper.findAll('[data-test="related-list"] li');
    expect(rows).toHaveLength(3);
    expect(rows[0].text()).toContain('倒排表基础与查询优化');
    expect(rows[0].text()).toContain('信息检索');
    expect(rows[0].text()).toContain('倒排索引');

    // Click neighbor in SVG graph
    await wrapper.find('[data-test="graph-node-21"]').trigger('click');
    // Click neighbor in adjacency list
    await wrapper.find('[data-test="related-item-3"]').trigger('click');

    expect(wrapper.emitted('select-paper')).toEqual([
      [{ paper_id: 21, title: '倒排表基础与查询优化' }],
      [{ paper_id: 3, title: '机构知识库中的同义词扩展评估' }]
    ]);
  });

  it('renders isolated center node cleanly when edges array is empty', async () => {
    const fetchRelated = vi.fn().mockResolvedValue(RELATED_FIXTURE_ISOLATED);
    const wrapper = mount(RelatedPapers, {
      props: { paperId: 99, fetchRelated }
    });
    await flushPromises();

    expect(wrapper.find('[data-test="related-isolated"]').exists()).toBe(true);
    expect(wrapper.text()).toContain('孤立主题实验记录');
    expect(wrapper.text()).toContain('暂无与其他有效文献共享关键词的关联边');
  });

  it('distinguishes empty state when center paper has no keywords vs has keywords without shared neighbors', async () => {
    const fetchNoKeywords = vi.fn().mockResolvedValue({
      nodes: [{ paper_id: 10, title: '未填关键词文献' }],
      edges: [],
      center_keywords: []
    });
    const wrapperA = mount(RelatedPapers, {
      props: { paperId: 10, fetchRelated: fetchNoKeywords }
    });
    await flushPromises();

    expect(wrapperA.find('[data-test="related-isolated"]').exists()).toBe(true);
    expect(wrapperA.find('[data-test="related-empty-no-keywords"]').exists()).toBe(true);
    expect(wrapperA.find('[data-test="related-empty-no-keywords"]').text()).toContain('这篇文献还没有关键词');
    expect(wrapperA.find('[data-test="related-empty-no-shared"]').exists()).toBe(false);

    const fetchNoShared = vi.fn().mockResolvedValue({
      nodes: [{ paper_id: 11, title: '已有关键词但无邻居文献' }],
      edges: [],
      center_keywords: ['Explainable AI', 'XAI']
    });
    const wrapperB = mount(RelatedPapers, {
      props: { paperId: 11, fetchRelated: fetchNoShared }
    });
    await flushPromises();

    expect(wrapperB.find('[data-test="related-isolated"]').exists()).toBe(true);
    expect(wrapperB.find('[data-test="related-empty-no-shared"]').exists()).toBe(true);
    expect(wrapperB.find('[data-test="related-empty-no-shared"]').text()).toContain('Explainable AI、XAI');
    expect(wrapperB.find('[data-test="related-empty-no-shared"]').text()).toContain('其他文献暂时没有相同关键词');
    expect(wrapperB.find('[data-test="related-empty-no-keywords"]').exists()).toBe(false);
  });

  it('renders 404 error message for unknown or trashed paper', async () => {
    const fetchRelated = vi.fn().mockRejectedValue(new ApiError(RELATED_FIXTURE_404_ERROR));
    const wrapper = mount(RelatedPapers, {
      props: { paperId: 9999, fetchRelated }
    });
    await flushPromises();

    expect(wrapper.find('[data-test="related-error"]').exists()).toBe(true);
    expect(wrapper.find('[data-test="related-error"]').text()).toContain('文献不存在或已移入回收站');
  });

  it('refetches when limit selector or paperId prop changes', async () => {
    const fetchRelated = vi.fn().mockResolvedValue(RELATED_FIXTURE_MULTI);
    const wrapper = mount(RelatedPapers, {
      props: { paperId: 17, limit: 10, fetchRelated }
    });
    await flushPromises();

    await wrapper.find('[data-test="related-limit-select"]').setValue('5');
    await flushPromises();
    expect(fetchRelated).toHaveBeenLastCalledWith(17, expect.objectContaining({ limit: 5 }));

    await wrapper.setProps({ paperId: 21 });
    await flushPromises();
    expect(fetchRelated).toHaveBeenLastCalledWith(21, expect.objectContaining({ limit: 5 }));
  });

  it('supports keyboard Enter on neighbor SVG node and ignores stale responses on rapid paperId switch', async () => {
    let resolveSlow;
    let resolveFast;
    const fetchRelated = vi
      .fn()
      .mockImplementationOnce(() => new Promise((r) => { resolveSlow = r; }))
      .mockImplementationOnce(() => new Promise((r) => { resolveFast = r; }));

    const wrapper = mount(RelatedPapers, {
      props: { paperId: 17, fetchRelated }
    });

    await wrapper.setProps({ paperId: 21 });

    // Newer paperId resolves first
    resolveFast({
      nodes: [
        { paper_id: 21, title: '中心文献 21' },
        { paper_id: 30, title: '最新邻居 30' }
      ],
      edges: [
        { source: 21, target: 21, weight: 9, shared_keywords: ['自环应被过滤'] },
        { source: 21, target: 30, weight: 2, shared_keywords: ['倒排索引', '排序'] }
      ]
    });
    await flushPromises();

    // Older slow response resolves later -> must be ignored
    resolveSlow(RELATED_FIXTURE_MULTI);
    await flushPromises();

    expect(wrapper.findAll('[data-test="related-list"] li')).toHaveLength(1);
    expect(wrapper.text()).toContain('最新邻居 30');
    expect(wrapper.text()).not.toContain('自环应被过滤');

    await wrapper.find('[data-test="graph-node-30"]').trigger('keydown.enter');
    expect(wrapper.emitted('select-paper')?.[0]?.[0]).toEqual({
      paper_id: 30,
      title: '最新邻居 30'
    });
  });
});
