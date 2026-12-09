import { describe, expect, it, vi } from 'vitest';
import { ApiError, parseErrorPayload, resolveApiUrl } from '../api/client.js';
import {
  buildSearchExportUrl,
  buildSearchParams,
  downloadSearchExport,
  parseContentDispositionFilename,
  searchPapers
} from '../api/search.js';

describe('api/client & api/search', () => {
  it('encodes query, filters, and pagination into URLSearchParams', () => {
    const params = buildSearchParams({
      q: '  好像是按词反查文章的课件  ',
      mode: 'fuzzy',
      keyword: ' 倒排索引 ',
      author: ' 陈老师 ',
      year_from: 2020,
      year_to: 2025,
      page: 2,
      page_size: 50
    });

    expect(params.get('q')).toBe('好像是按词反查文章的课件');
    expect(params.get('mode')).toBe('fuzzy');
    expect(params.get('keyword')).toBe('倒排索引');
    expect(params.get('author')).toBe('陈老师');
    expect(params.get('year_from')).toBe('2020');
    expect(params.get('year_to')).toBe('2025');
    expect(params.get('page')).toBe('2');
    expect(params.get('page_size')).toBe('50');
  });

  it('omits blank q/keyword/author/year fields and keeps default mode & pagination', () => {
    const params = buildSearchParams({
      q: '   ',
      keyword: '',
      author: '',
      year_from: '',
      year_to: ''
    });

    expect(params.has('q')).toBe(false);
    expect(params.has('keyword')).toBe(false);
    expect(params.has('author')).toBe(false);
    expect(params.has('year_from')).toBe(false);
    expect(params.has('year_to')).toBe(false);
    expect(params.get('mode')).toBe('fuzzy');
    expect(params.get('page')).toBe('1');
    expect(params.get('page_size')).toBe('20');
  });

  it('calls GET /api/v1/search with encoded parameters and parses JSON response', async () => {
    const mockFetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      headers: { get: () => 'application/json' },
      json: async () => ({ items: [], total: 0, page: 1, page_size: 20 })
    });

    const data = await searchPapers(
      { q: '倒排索引', mode: 'exact', year_from: 2024 },
      { fetchImpl: mockFetch }
    );

    expect(data).toEqual({ items: [], total: 0, page: 1, page_size: 20 });
    expect(mockFetch).toHaveBeenCalledTimes(1);
    const [url, init] = mockFetch.mock.calls[0];
    expect(url).toContain('/api/v1/search?');
    expect(url).toContain('mode=exact');
    expect(url).toContain('year_from=2024');
    expect(init.method).toBe('GET');
  });

  it('parses backend 422 error payload into ApiError', async () => {
    const mockFetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 422,
      headers: { get: () => 'application/json' },
      json: async () => ({
        error: {
          code: 'invalid_year_range',
          message: '起始年份不能大于结束年份'
        }
      })
    });

    await expect(
      searchPapers({ year_from: 2025, year_to: 2020 }, { fetchImpl: mockFetch })
    ).rejects.toMatchObject({
      name: 'ApiError',
      status: 422,
      code: 'invalid_year_range',
      message: '起始年份不能大于结束年份'
    });
  });

  it('normalizes network failures into ApiError with network_error code', async () => {
    const mockFetch = vi.fn().mockRejectedValue(new TypeError('Failed to fetch'));
    await expect(searchPapers({ q: '队列' }, { fetchImpl: mockFetch })).rejects.toMatchObject({
      status: 0,
      code: 'network_error'
    });
  });

  it('resolves relative API paths without duplicating base prefix', () => {
    expect(resolveApiUrl('/search')).toBe('/api/v1/search');
    expect(resolveApiUrl('/api/v1/papers/17/versions/2/preview?page=8')).toBe(
      '/api/v1/papers/17/versions/2/preview?page=8'
    );
    expect(parseErrorPayload({ error: { code: 'paper_not_found', message: '文献不存在' } }, 404))
      .toBeInstanceOf(ApiError);
  });

  it('builds full-result CSV export URL without pagination params', () => {
    const url = buildSearchExportUrl({
      q: '倒排索引',
      mode: 'fuzzy',
      author: '陈老师',
      year_from: 2024,
      page: 2,
      page_size: 20
    });

    expect(url).toContain('/api/v1/search/export?');
    expect(url).toContain('mode=fuzzy');
    expect(url).toContain('year_from=2024');
    expect(url).not.toContain('page=');
    expect(url).not.toContain('page_size=');
  });

  it('parses UTF-8 and quoted filenames from Content-Disposition header', () => {
    expect(
      parseContentDispositionFilename("attachment; filename*=UTF-8''%E6%A3%80%E7%B4%A2%E7%BB%93%E6%9E%9C.csv")
    ).toBe('检索结果.csv');
    expect(parseContentDispositionFilename('attachment; filename="papers_export.csv"')).toBe(
      'papers_export.csv'
    );
    expect(parseContentDispositionFilename('')).toBe('search-results.csv');
  });

  it('downloads CSV blob and triggers download callback; surfaces JSON errors cleanly', async () => {
    const csvBlob = new Blob(['paper_id,title,authors,year,keywords,abstract,score\n17,信息检索课件,陈老师,2025,倒排索引,,2.8\n'], {
      type: 'text/csv; charset=utf-8'
    });
    const triggerDownload = vi.fn();
    const mockFetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      headers: { get: (name) => (name.toLowerCase() === 'content-disposition' ? 'attachment; filename="export.csv"' : 'text/csv') },
      blob: async () => csvBlob
    });

    const result = await downloadSearchExport(
      { q: '倒排索引', year_from: 2024 },
      { fetchImpl: mockFetch, triggerDownload }
    );

    expect(result.filename).toBe('export.csv');
    expect(triggerDownload).toHaveBeenCalledWith(csvBlob, 'export.csv');

    const failFetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 422,
      headers: { get: () => 'application/json' },
      json: async () => ({ error: { code: 'invalid_year_range', message: '起始年份不能大于结束年份' } })
    });

    await expect(
      downloadSearchExport({ year_from: 2025, year_to: 2020 }, { fetchImpl: failFetch, triggerDownload })
    ).rejects.toMatchObject({ status: 422, message: '起始年份不能大于结束年份' });
  });
});
