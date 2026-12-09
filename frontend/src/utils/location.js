/**
 * Hit location formatting and versioned preview/detail navigation resolver.
 * Contract reference: docs/api.md ("解析与索引的正文交接" & "搜索与结果导出")
 */

import { DEFAULT_API_BASE_URL, resolveApiUrl } from '../api/client.js';

/**
 * Format location object into human-readable Chinese badge text.
 * Returns null when neither location nor page is available.
 */
export function formatLocationLabel(location, page = null) {
  if (location && typeof location === 'object' && location.kind && location.number != null) {
    const num = location.number;
    switch (location.kind) {
      case 'pdf_page':
        return `第 ${num} 页 (PDF)`;
      case 'slide':
        return `第 ${num} 张幻灯片`;
      case 'preview_page':
        return `预览第 ${num} 页`;
      case 'record':
        return `第 ${num} 条记录`;
      default:
        return `位置 #${num}`;
    }
  }

  if (page !== null && page !== undefined && page !== '') {
    return `第 ${page} 页`;
  }

  return null;
}

/**
 * Determine navigation target for a search result item.
 * Always preserves backend's versioned `preview_url` verbatim so V2 results never jump to V3.
 */
export function resolveResultNavigation(item, { baseUrl = DEFAULT_API_BASE_URL } = {}) {
  const detailPayload = {
    paper_id: item.paper_id,
    version: item.version ?? null,
    location: item.location ?? null
  };

  const locationLabel = formatLocationLabel(item.location, item.page);
  const rawPreviewUrl = typeof item.preview_url === 'string' ? item.preview_url.trim() : '';

  if (rawPreviewUrl !== '') {
    const resolvedPreviewUrl = resolveApiUrl(rawPreviewUrl, { baseUrl });
    const versionPart = item.version != null ? `V${item.version}` : '';
    const suffixParts = [versionPart, locationLabel].filter(Boolean).join(' · ');

    return {
      action: 'preview',
      label: suffixParts ? `打开原文定位（${suffixParts}）` : '打开原文定位',
      locationLabel,
      previewUrl: resolvedPreviewUrl,
      rawPreviewUrl,
      detailPayload,
      previewPayload: {
        paper_id: item.paper_id,
        title: item.title,
        version: item.version ?? null,
        page: item.page ?? null,
        location: item.location ?? null,
        preview_url: rawPreviewUrl
      }
    };
  }

  if (item.location?.kind === 'record') {
    return {
      action: 'record_detail',
      label: locationLabel ? `查看记录详情（${locationLabel}）` : '查看记录详情',
      locationLabel,
      previewUrl: null,
      rawPreviewUrl: null,
      detailPayload,
      previewPayload: null
    };
  }

  return {
    action: 'detail',
    label: '查看文献详情',
    locationLabel,
    previewUrl: null,
    rawPreviewUrl: null,
    detailPayload,
    previewPayload: null
  };
}
