import { describe, expect, it, vi } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import SearchView from '../views/SearchView.vue';
import {
  createSearchFixtureAdapter,
  SEARCH_FIXTURE_422_ERROR,
  SEARCH_FIXTURE_EMPTY,
  SEARCH_FIXTURE_ITEMS_FULL,
  SEARCH_FIXTURE_NO_PAGE,
  SEARCH_FIXTURE_SUCCESS
} from '../fixtures/searchFixtures.js';
import { ApiError } from '../api/client.js';

function createDeferred() {
  let resolve;
  let reject;
  const promise = new Promise((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

describe('SearchView (Steps 1-3: states, highlight, location, race guard & full CSV export)', () => {
  it('renders idle state initially and submits query via form submit (Enter key)', async () => {
    const searchApi = vi.fn().mockResolvedValue(SEARCH_FIXTURE_SUCCESS);
    const wrapper = mount(SearchView, { props: { searchApi } });

    expect(wrapper.find('[data-test="search-idle"]').exists()).toBe(true);

    await wrapper.find('#ps-search-q').setValue('好像是按词反查文章的课件');
    await wrapper.find('form').trigger('submit');
    await flushPromises();

    expect(searchApi).toHaveBeenCalledTimes(1);
    expect(searchApi.mock.calls[0][0]).toMatchObject({
      q: '好像是按词反查文章的课件',
      mode: 'fuzzy',
      page: 1,
      page_size: 20
    });
    expect(wrapper.find('[data-test="search-results"]').exists()).toBe(true);
    expect(wrapper.find('[data-test="search-total"]').text()).toContain('25');

    // Highlights matched term inside <mark> text node and renders versioned V2 preview link
    const firstCard = wrapper.find('[data-paper-id="17"]');
    expect(firstCard.find('[data-test="result-version"]').text()).toBe('V2');
    expect(firstCard.find('[data-test="result-location"]').text()).toBe('第 8 页 (PDF)');
    expect(firstCard.find('[data-test="result-snippet"] mark').text()).toBe('倒排索引');

    const previewLink = firstCard.find('[data-test="result-preview-link"]');
    expect(previewLink.attributes('href')).toBe('/api/v1/papers/17/versions/2/preview?page=8');
    await previewLink.trigger('click');
    expect(wrapper.emitted('open-preview')?.[0]?.[0]).toMatchObject({
      paper_id: 17,
      version: 2,
      page: 8,
      preview_url: '/api/v1/papers/17/versions/2/preview?page=8'
    });
  });

  it('routes record-type result without preview_url to open-detail', async () => {
    const searchApi = vi.fn().mockResolvedValue({
      items: [SEARCH_FIXTURE_ITEMS_FULL[3]],
      total: 1,
      page: 1,
      page_size: 20
    });
    const wrapper = mount(SearchView, {
      props: { searchApi, autoSearch: true }
    });
    await flushPromises();

    expect(wrapper.find('[data-test="result-preview-link"]').exists()).toBe(false);
    expect(wrapper.find('[data-test="result-location"]').text()).toBe('第 2 条记录');
    await wrapper.find('[data-test="result-record-detail"]').trigger('click');

    expect(wrapper.emitted('open-detail')?.[0]?.[0]).toEqual({
      paper_id: 31,
      version: 1,
      location: { kind: 'record', number: 2 }
    });
  });

  it('resets page to 1 whenever filters or query are resubmitted from page 2', async () => {
    const searchApi = vi.fn(createSearchFixtureAdapter('success', { delayMs: 0 }));
    const wrapper = mount(SearchView, {
      props: { searchApi, autoSearch: true }
    });
    await flushPromises();

    // Go to page 2
    await wrapper.find('[data-test="page-next"]').trigger('click');
    await flushPromises();
    expect(searchApi).toHaveBeenLastCalledWith(
      expect.objectContaining({ page: 2 }),
      expect.any(Object)
    );

    // Change filter and resubmit -> must reset page to 1
    await wrapper.find('#ps-filter-author').setValue('陈老师');
    await wrapper.find('form').trigger('submit');
    await flushPromises();
    expect(searchApi).toHaveBeenLastCalledWith(
      expect.objectContaining({ author: '陈老师', page: 1 }),
      expect.any(Object)
    );

    // Switch to exact mode -> must also reset to page 1
    await wrapper.find('[data-test="page-next"]').trigger('click');
    await flushPromises();
    await wrapper.find('[data-test="mode-exact"]').trigger('click');
    await flushPromises();
    expect(searchApi).toHaveBeenLastCalledWith(
      expect.objectContaining({ mode: 'exact', page: 1 }),
      expect.any(Object)
    );
  });

  it('keeps latest result when an older slow request resolves after a newer fast request', async () => {
    const firstReq = createDeferred();
    const secondReq = createDeferred();
    let callIdx = 0;

    // Deliberately ignore AbortSignal to verify monotonic requestSeq guard directly
    const searchApi = vi.fn(() => {
      callIdx += 1;
      return callIdx === 1 ? firstReq.promise : secondReq.promise;
    });

    const wrapper = mount(SearchView, { props: { searchApi } });

    await wrapper.find('#ps-search-q').setValue('旧查询');
    await wrapper.find('form').trigger('submit');

    await wrapper.find('#ps-search-q').setValue('新查询');
    await wrapper.find('form').trigger('submit');

    // Newer request resolves first
    secondReq.resolve({
      items: [
        {
          ...SEARCH_FIXTURE_ITEMS_FULL[0],
          paper_id: 200,
          title: '新查询命中的最新文献',
          snippet: '这是最新查询的命中片段。'
        }
      ],
      total: 1,
      page: 1,
      page_size: 20
    });
    await flushPromises();
    expect(wrapper.text()).toContain('新查询命中的最新文献');

    // Older slow request resolves afterwards -> MUST NOT overwrite newer result
    firstReq.resolve({
      items: [
        {
          ...SEARCH_FIXTURE_ITEMS_FULL[0],
          paper_id: 100,
          title: '旧查询过时文献',
          snippet: '这是过时的旧结果。'
        }
      ],
      total: 1,
      page: 1,
      page_size: 20
    });
    await flushPromises();

    expect(wrapper.text()).toContain('新查询命中的最新文献');
    expect(wrapper.text()).not.toContain('旧查询过时文献');
  });

  it('exports full matching results across pages using applied filters', async () => {
    const searchApi = vi.fn(createSearchFixtureAdapter('success', { delayMs: 0 }));
    const exportApi = vi.fn().mockResolvedValue({ filename: 'all-matches.csv', size: 1200 });

    const wrapper = mount(SearchView, {
      props: {
        searchApi,
        exportApi,
        initialFilters: { q: '倒排索引', year_from: '2021' },
        autoSearch: true
      }
    });
    await flushPromises();

    // Navigate to page 2, then edit draft without submitting -> export must use applied filters without page restriction
    await wrapper.find('[data-test="page-next"]').trigger('click');
    await flushPromises();
    await wrapper.find('#ps-search-q').setValue('未提交的草稿词');

    await wrapper.find('[data-test="export-csv-btn"]').trigger('click');
    await flushPromises();

    expect(exportApi).toHaveBeenCalledTimes(1);
    expect(exportApi).toHaveBeenCalledWith({
      q: '倒排索引',
      mode: 'fuzzy',
      keyword: '',
      author: '',
      year_from: '2021',
      year_to: ''
    });
    expect(wrapper.find('[data-test="export-notice"]').text()).toContain('all-matches.csv');
  });

  it('renders empty state when backend returns 200 with zero matches', async () => {
    const searchApi = vi.fn().mockResolvedValue(SEARCH_FIXTURE_EMPTY);
    const wrapper = mount(SearchView, {
      props: { searchApi, autoSearch: true }
    });
    await flushPromises();

    expect(wrapper.find('[data-test="search-empty"]').exists()).toBe(true);
    expect(wrapper.text()).toContain('未找到匹配的文献');
  });

  it('renders 422 validation error and supports retry action', async () => {
    const searchApi = vi
      .fn()
      .mockRejectedValueOnce(new ApiError(SEARCH_FIXTURE_422_ERROR))
      .mockResolvedValueOnce(SEARCH_FIXTURE_SUCCESS);

    const wrapper = mount(SearchView, { props: { searchApi } });
    await wrapper.find('#ps-filter-year-from').setValue('2025');
    await wrapper.find('#ps-filter-year-to').setValue('2020');
    expect(wrapper.find('[data-test="year-range-hint"]').exists()).toBe(true);

    await wrapper.find('form').trigger('submit');
    await flushPromises();

    expect(wrapper.find('[data-test="search-error"]').exists()).toBe(true);
    expect(wrapper.find('[data-test="search-error"]').text()).toContain('起始年份不能大于结束年份');

    await wrapper.find('[data-test="search-retry"]').trigger('click');
    await flushPromises();

    expect(searchApi).toHaveBeenCalledTimes(2);
    expect(wrapper.find('[data-test="search-results"]').exists()).toBe(true);
  });

  it('renders snippet cleanly even when page and location are null', async () => {
    const searchApi = vi.fn().mockResolvedValue(SEARCH_FIXTURE_NO_PAGE);
    const wrapper = mount(SearchView, {
      props: { searchApi, autoSearch: true }
    });
    await flushPromises();

    expect(wrapper.find('[data-test="search-results"]').exists()).toBe(true);
    const noPageCard = wrapper.find('[data-paper-id="2"]');
    expect(noPageCard.find('[data-test="result-location"]').exists()).toBe(false);
    expect(noPageCard.find('[data-test="result-snippet"]').text()).toContain('按词反查包含该词项的文档');
  });

  it('handles out-of-range page and keeps results visible when CSV export fails', async () => {
    const searchApi = vi
      .fn()
      .mockResolvedValueOnce({ items: [], total: 25, page: 3, page_size: 20 })
      .mockResolvedValueOnce(SEARCH_FIXTURE_SUCCESS);
    const exportApi = vi.fn().mockRejectedValue(
      new ApiError({ status: 500, code: 'export_error', message: '导出服务暂不可用' })
    );

    const wrapper = mount(SearchView, {
      props: { searchApi, exportApi, autoSearch: true }
    });
    await flushPromises();

    expect(wrapper.find('[data-test="search-page-out-of-range"]').exists()).toBe(true);
    await wrapper.find('[data-test="search-page-out-of-range"] button').trigger('click');
    await flushPromises();

    expect(searchApi).toHaveBeenLastCalledWith(
      expect.objectContaining({ page: 1 }),
      expect.any(Object)
    );
    expect(wrapper.find('[data-paper-id="17"]').exists()).toBe(true);

    // Export fails -> shows inline export error without wiping results
    await wrapper.find('[data-test="export-csv-btn"]').trigger('click');
    await flushPromises();
    expect(wrapper.find('[data-test="export-error"]').text()).toContain('导出服务暂不可用');
    expect(wrapper.find('[data-paper-id="17"]').exists()).toBe(true);
  });

  it('renders filter-only results cleanly when snippet is empty and score is 0', async () => {
    const searchApi = vi.fn().mockResolvedValue({
      items: [
        {
          paper_id: 5,
          title: '仅按作者筛选命中的文献',
          authors: ['陈老师'],
          year: 2024,
          score: 0,
          matched_terms: [],
          snippet: '',
          version: 1,
          page: null,
          location: null,
          preview_url: null
        }
      ],
      total: 1,
      page: 1,
      page_size: 20
    });

    const wrapper = mount(SearchView, {
      props: { searchApi, initialFilters: { author: '陈老师' }, autoSearch: true }
    });
    await flushPromises();

    const card = wrapper.find('[data-paper-id="5"]');
    expect(card.find('[data-test="result-snippet"]').exists()).toBe(false);
    expect(card.find('[data-test="result-score"]').text()).toBe('筛选匹配');
  });

  it('submits explainable via click and Enter in exact/fuzzy modes, alerts pending draft, and exports current query', async () => {
    const searchApi = vi.fn(async (params) => {
      if (!params.q) {
        return {
          items: [
            {
              paper_id: 5,
              title: 'Understanding Explainable AI',
              authors: [],
              year: null,
              score: 0,
              matched_terms: [],
              snippet: '',
              version: 1,
              page: null,
              location: null,
              preview_url: null
            }
          ],
          total: 1,
          page: 1,
          page_size: 20
        };
      }
      if (params.q === '不存在的词') {
        return { items: [], total: 0, page: 1, page_size: 20 };
      }
      return {
        items: [
          {
            paper_id: 5,
            title: 'Understanding Explainable AI',
            authors: [],
            year: null,
            score: 4.73,
            matched_terms: ['Explainable'],
            snippet: 'Understanding Explainable AI in safety-critical contexts.',
            version: 1,
            page: 1,
            location: { kind: 'pdf_page', number: 1 },
            preview_url: '/api/v1/papers/5/versions/1/preview?page=1'
          }
        ],
        total: 1,
        page: 1,
        page_size: 20
      };
    });
    const exportApi = vi.fn().mockResolvedValue({ filename: 'search-results.csv', size: 128 });

    const wrapper = mount(SearchView, {
      props: { searchApi, exportApi, autoSearch: true },
      attachTo: document.body
    });
    await flushPromises();

    // 1. Initial auto-search with empty q -> browse mode
    expect(searchApi).toHaveBeenLastCalledWith(
      expect.objectContaining({ q: '', mode: 'fuzzy' }),
      expect.any(Object)
    );
    expect(wrapper.find('[data-test="search-total"]').text()).toContain('筛选浏览模式（未输入检索词）');
    expect(wrapper.find('[data-test="search-draft-pending"]').exists()).toBe(false);

    // 2. Typing without submitting shows pending-draft notice; clicking already-active fuzzy button submits it
    await wrapper.find('#ps-search-q').setValue('explainable');
    expect(wrapper.find('[data-test="search-draft-pending"]').exists()).toBe(true);
    await wrapper.find('[data-test="mode-fuzzy"]').trigger('click');
    await flushPromises();
    expect(searchApi).toHaveBeenLastCalledWith(
      expect.objectContaining({ q: 'explainable', mode: 'fuzzy' }),
      expect.any(Object)
    );
    expect(wrapper.find('[data-test="search-draft-pending"]').exists()).toBe(false);
    expect(wrapper.find('[data-test="search-total"]').text()).toContain('查询：“explainable”');
    expect(wrapper.find('[data-test="search-total"]').text()).toContain('模糊检索');

    // 3. Switch to exact mode and submit via clicking submit button
    await wrapper.find('[data-test="mode-exact"]').trigger('click');
    await flushPromises();
    await wrapper.find('[data-test="search-submit"]').trigger('click');
    await flushPromises();
    expect(searchApi).toHaveBeenLastCalledWith(
      expect.objectContaining({ q: 'explainable', mode: 'exact' }),
      expect.any(Object)
    );
    expect(wrapper.find('[data-test="search-total"]').text()).toContain('查询：“explainable”');
    expect(wrapper.find('[data-test="search-total"]').text()).toContain('精确匹配');

    // Export CSV uses current applied q and mode
    await wrapper.find('[data-test="export-csv-btn"]').trigger('click');
    await flushPromises();
    expect(exportApi).toHaveBeenLastCalledWith(
      expect.objectContaining({ q: 'explainable', mode: 'exact' })
    );

    // 4. Form submit (Enter key path) with non-matching query -> empty state clearly states query & mode
    await wrapper.find('#ps-search-q').setValue('不存在的词');
    await wrapper.find('form').trigger('submit');
    await flushPromises();
    expect(wrapper.find('[data-test="search-empty"]').exists()).toBe(true);
    expect(wrapper.find('[data-test="search-empty-summary"]').text()).toContain('查询：“不存在的词”');
    expect(wrapper.find('[data-test="search-empty-summary"]').text()).toContain('精确匹配');
    expect(wrapper.find('[data-test="search-empty-summary"]').text()).toContain('命中 0 篇');

    // 5. Whitespace-only query normalizes cleanly to empty browse mode
    await wrapper.find('#ps-search-q').setValue('   ');
    await wrapper.find('form').trigger('submit');
    await flushPromises();
    expect(wrapper.find('[data-test="search-total"]').text()).toContain('筛选浏览模式（未输入检索词）');

    wrapper.unmount();
  });
});
