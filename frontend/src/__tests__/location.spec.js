import { describe, expect, it } from 'vitest';
import { formatLocationLabel, resolveResultNavigation } from '../utils/location.js';

describe('utils/location', () => {
  it('formats all four API location.kind values plus null fallback', () => {
    expect(formatLocationLabel({ kind: 'pdf_page', number: 8 }, 8)).toBe('第 8 页 (PDF)');
    expect(formatLocationLabel({ kind: 'slide', number: 3 }, 3)).toBe('第 3 张幻灯片');
    expect(formatLocationLabel({ kind: 'preview_page', number: 4 }, 4)).toBe('预览第 4 页');
    expect(formatLocationLabel({ kind: 'record', number: 2 }, null)).toBe('第 2 条记录');
    expect(formatLocationLabel(null, null)).toBeNull();
  });

  it('preserves versioned preview_url verbatim for V2 hit', () => {
    const nav = resolveResultNavigation({
      paper_id: 17,
      title: '信息检索课件',
      version: 2,
      page: 8,
      location: { kind: 'pdf_page', number: 8 },
      preview_url: '/api/v1/papers/17/versions/2/preview?page=8'
    });

    expect(nav.action).toBe('preview');
    expect(nav.previewUrl).toBe('/api/v1/papers/17/versions/2/preview?page=8');
    expect(nav.previewPayload).toEqual({
      paper_id: 17,
      title: '信息检索课件',
      version: 2,
      page: 8,
      location: { kind: 'pdf_page', number: 8 },
      preview_url: '/api/v1/papers/17/versions/2/preview?page=8'
    });
  });

  it('routes record hits without preview_url to record_detail', () => {
    const nav = resolveResultNavigation({
      paper_id: 31,
      title: '批量记录',
      version: 1,
      page: null,
      location: { kind: 'record', number: 2 },
      preview_url: null
    });

    expect(nav.action).toBe('record_detail');
    expect(nav.previewUrl).toBeNull();
    expect(nav.detailPayload).toEqual({
      paper_id: 31,
      version: 1,
      location: { kind: 'record', number: 2 }
    });
  });
});
