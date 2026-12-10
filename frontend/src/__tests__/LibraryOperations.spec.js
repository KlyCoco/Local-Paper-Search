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
  it('shows retained paper counts and row details before the stream finishes and in saved history', async () => {
    const file = '清单.csv';
    const retained = { source_name: file, status: 'retained', missing_rows: [2, 3],
      retained_paper_ids: [7, 8], message: '源文件缺少原第 2～3 条，库内记录已保留' };
    const result = { imported: 0, versioned: 0, skipped: 1, failed: 0, retained: 2, items: [retained,
      { source_name: file, row: 1, status: 'skipped', message: '内容未变化，已跳过' }] };
    const old = { batch_id: 1, started_at: '2026-12-09', imported: 0, versioned: 0, skipped: 1, failed: 0,
      items: [result.items[1]] };
    sessionStorage.setItem('paper-search-managed-folder', JSON.stringify({ folder_id: 1, display_path: 'fixtures/library' }));
    let controller;
    let saved = false;
    vi.stubGlobal('fetch', vi.fn(async (url) => {
      if (url.endsWith('/folders/1/files')) return json({ items: [{ relative_path: file, status: 'partial' }] });
      if (url.endsWith('/imports/progress')) {
        return new Response(new ReadableStream({ start(stream) { controller = stream; } }));
      }
      if (url.includes('/imports?')) {
        const items = saved ? [{ ...result, batch_id: 2, started_at: '2026-12-10' }, old] : [old];
        return json({ items, total: items.length, page: 1, page_size: 10 });
      }
      return json({ items: [], total: 0, page: 1, page_size: 20 });
    }));
    const wrapper = mountView(LibraryView);
    await flushPromises();
    expect(wrapper.get('.library-summary').text()).toContain('已保留 0');
    await wrapper.get('.inventory-row input').setValue(true);
    await wrapper.findAll('button').find(button => button.text().startsWith('导入所选文件')).trigger('click');
    await flushPromises();
    const emit = event => controller.enqueue(new TextEncoder().encode(JSON.stringify(event) + '\n'));
    emit({ ...result, done: 1, total: 1, current: null });
    await flushPromises();
    expect(wrapper.get('.library-import-progress').text()).toContain('已保留 2');
    expect(wrapper.get('.library-import-progress').text()).toContain(retained.message);
    saved = true;
    emit({ result });
    controller.close();
    await flushPromises();
    expect(wrapper.get('.library-summary').text()).toContain('已保留 2');
    expect(wrapper.get('[aria-labelledby="import-results"] tbody').text()).toContain(retained.message);
    wrapper.unmount();
  });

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
