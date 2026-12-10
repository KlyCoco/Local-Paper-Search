import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import LibraryView from '../views/LibraryView.vue';
import RecommendationsView from '../views/RecommendationsView.vue';

const mountView = (view) => mount(view, { global: { stubs: ['RouterLink'] } });
const json = (body, status = 200) => new Response(JSON.stringify(body), {
  status, headers: { 'content-type': 'application/json' }
});

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
  localStorage.clear();
});

describe('library operations', () => {
  it('keeps the selected directory and its file selection when the native picker returns 204', async () => {
    sessionStorage.setItem('paper-search-managed-folder', JSON.stringify({ folder_id: 1, display_path: 'fixtures/library' }));
    const fetch = vi.fn(async (url) => {
      if (url.endsWith('/folders/1/files')) return json({ items: [{ relative_path: 'paper.pdf', status: 'imported' }] });
      if (url.endsWith('/folders/select')) return new Response(null, { status: 204 });
      return json({ items: [], total: 0, page: 1, page_size: 20 });
    });
    vi.stubGlobal('fetch', fetch);
    const wrapper = mountView(LibraryView);
    await flushPromises();
    await wrapper.get('input[type=checkbox]').setValue(true);
    await wrapper.findAll('button').find((button) => button.text() === '更换资料目录').trigger('click');
    await flushPromises();

    expect(fetch).toHaveBeenLastCalledWith('/api/v1/folders/select', expect.objectContaining({ method: 'POST' }));
    expect(wrapper.text()).toContain('已取消目录选择');
    expect(wrapper.text()).toContain('fixtures/library');
    expect(wrapper.get('[data-test=file-state]').text()).toBe('已导入');
    expect(wrapper.get('input[type=checkbox]').element.checked).toBe(true);
    wrapper.unmount();
  });

  it('keeps successful RSS items and the original timestamp on a 503 refresh', async () => {
    const stamp = '2026-12-09T06:09:43.409Z';
    const fetch = vi.fn()
      .mockResolvedValueOnce(json({
        updated_at: stamp,
        items: [{ title: '检索方法', url: 'https://example.org/indexing', source: '研究通讯',
          published_at: null, matched_keywords: ['倒排索引'], related_papers: [] }]
      }))
      .mockResolvedValueOnce(json({ error: { code: 'feed_unavailable', message: '订阅源连接失败' } }, 503));
    vi.stubGlobal('fetch', fetch);
    const wrapper = mountView(RecommendationsView);
    await flushPromises();
    await wrapper.get('button').trigger('click');
    await flushPromises();

    expect(fetch).toHaveBeenLastCalledWith('/api/v1/recommendations/refresh', expect.objectContaining({ method: 'POST' }));
    expect(wrapper.get('[role=alert]').text()).toContain('订阅源连接失败');
    expect(wrapper.get('[data-test=rss-updated] time').attributes('datetime')).toBe(stamp);
    expect(wrapper.get('article').text()).toContain('倒排索引');
    wrapper.unmount();
  });
});
