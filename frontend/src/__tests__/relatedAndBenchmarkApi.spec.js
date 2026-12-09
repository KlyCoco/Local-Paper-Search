import { describe, expect, it, vi } from 'vitest';
import { getRelatedPapers } from '../api/related.js';
import { runSearchBenchmark } from '../api/benchmarks.js';

describe('api/related & api/benchmarks', () => {
  it('calls GET /api/v1/papers/{paper_id}/related with limit query', async () => {
    const mockFetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      headers: { get: () => 'application/json' },
      json: async () => ({ nodes: [{ paper_id: 17, title: '信息检索课件' }], edges: [] })
    });

    const data = await getRelatedPapers(17, { limit: 15, fetchImpl: mockFetch });
    expect(data.nodes).toHaveLength(1);
    const [url, init] = mockFetch.mock.calls[0];
    expect(url).toBe('/api/v1/papers/17/related?limit=15');
    expect(init.method).toBe('GET');
  });

  it('calls POST /api/v1/benchmarks/search and surfaces 500 error cleanly', async () => {
    const okFetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      headers: { get: () => 'application/json' },
      json: async () => ({ document_count: 10000, index_build_ms: 180.0, items: [] })
    });

    const report = await runSearchBenchmark({ fetchImpl: okFetch });
    expect(report.document_count).toBe(10000);
    const [url, init] = okFetch.mock.calls[0];
    expect(url).toBe('/api/v1/benchmarks/search');
    expect(init.method).toBe('POST');

    const failFetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 500,
      headers: { get: () => 'application/json' },
      json: async () => ({ error: { code: 'benchmark_failed', message: '实验失败' } })
    });
    await expect(runSearchBenchmark({ fetchImpl: failFetch })).rejects.toMatchObject({
      status: 500,
      code: 'benchmark_failed',
      message: '实验失败'
    });
  });
});
