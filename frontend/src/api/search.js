/**
 * Search & CSV Export API client.
 * Endpoints:
 *   - GET /api/v1/search
 *   - GET /api/v1/search/export
 * Contract reference: docs/api.md
 */

import {
  ApiError,
  DEFAULT_API_BASE_URL,
  isAbortError,
  parseResponseError,
  requestJson,
  resolveApiUrl
} from './client.js';

export const DEFAULT_SEARCH_MODE = 'fuzzy';
export const DEFAULT_PAGE = 1;
export const DEFAULT_PAGE_SIZE = 20;

function trimString(value) {
  if (value === null || value === undefined) return '';
  return String(value).trim();
}

function normalizeOptionalParam(value) {
  if (value === null || value === undefined) return null;
  const trimmed = String(value).trim();
  return trimmed === '' ? null : trimmed;
}

/**
 * Build URLSearchParams for /search (and /search/export when includePagination=false).
 * Preserves numeric/year inputs without silently swallowing invalid ranges so backend 422
 * validation messages can be surfaced cleanly.
 */
export function buildSearchParams(filters = {}, { includePagination = true } = {}) {
  const params = new URLSearchParams();

  const q = trimString(filters.q);
  if (q !== '') {
    params.set('q', q);
  }

  const mode = trimString(filters.mode) || DEFAULT_SEARCH_MODE;
  params.set('mode', mode);

  const keyword = trimString(filters.keyword);
  if (keyword !== '') {
    params.set('keyword', keyword);
  }

  const author = trimString(filters.author);
  if (author !== '') {
    params.set('author', author);
  }

  const yearFrom = normalizeOptionalParam(filters.year_from);
  if (yearFrom !== null) {
    params.set('year_from', yearFrom);
  }

  const yearTo = normalizeOptionalParam(filters.year_to);
  if (yearTo !== null) {
    params.set('year_to', yearTo);
  }

  if (includePagination) {
    const page = filters.page ?? DEFAULT_PAGE;
    const pageSize = filters.page_size ?? DEFAULT_PAGE_SIZE;
    params.set('page', String(page));
    params.set('page_size', String(pageSize));
  }

  return params;
}

/**
 * Call GET /api/v1/search
 */
export async function searchPapers(
  filters = {},
  { signal, baseUrl = DEFAULT_API_BASE_URL, fetchImpl } = {}
) {
  const query = buildSearchParams(filters, { includePagination: true });
  return requestJson('/search', {
    method: 'GET',
    query,
    signal,
    baseUrl,
    fetchImpl
  });
}

/**
 * Build GET /api/v1/search/export URL using current search & filter conditions (all pages).
 */
export function buildSearchExportUrl(filters = {}, { baseUrl = DEFAULT_API_BASE_URL } = {}) {
  const query = buildSearchParams(filters, { includePagination: false });
  return resolveApiUrl('/search/export', { baseUrl, query });
}

/**
 * Extract download filename from Content-Disposition header.
 */
export function parseContentDispositionFilename(headerValue, fallback = 'search-results.csv') {
  if (!headerValue || typeof headerValue !== 'string') {
    return fallback;
  }

  const utf8Match = headerValue.match(/filename\*\s*=\s*UTF-8''([^;]+)/i);
  if (utf8Match && utf8Match[1]) {
    try {
      return decodeURIComponent(utf8Match[1].trim().replace(/^["']|["']$/g, ''));
    } catch {
      // fall through
    }
  }

  const plainMatch = headerValue.match(/filename\s*=\s*"?([^";]+)"?/i);
  if (plainMatch && plainMatch[1]) {
    return plainMatch[1].trim();
  }

  return fallback;
}

function defaultTriggerBrowserDownload(blob, filename) {
  if (typeof document === 'undefined' || typeof URL === 'undefined' || !URL.createObjectURL) {
    return;
  }
  const objectUrl = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = objectUrl;
  anchor.download = filename;
  anchor.style.display = 'none';
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => {
    URL.revokeObjectURL(objectUrl);
  }, 1000);
}

/**
 * Download full matching search results as UTF-8 CSV via GET /api/v1/search/export.
 * Uses fetch + Blob so JSON errors (422/500) are handled cleanly in-page.
 */
export async function downloadSearchExport(
  filters = {},
  {
    signal,
    baseUrl = DEFAULT_API_BASE_URL,
    fetchImpl = globalThis.fetch,
    triggerDownload = defaultTriggerBrowserDownload
  } = {}
) {
  if (typeof fetchImpl !== 'function') {
    throw new ApiError({
      status: 0,
      code: 'fetch_unavailable',
      message: '当前运行环境不支持文件下载请求'
    });
  }

  const url = buildSearchExportUrl(filters, { baseUrl });
  let response;
  try {
    response = await fetchImpl(url, {
      method: 'GET',
      headers: { Accept: 'text/csv, application/json' },
      signal
    });
  } catch (err) {
    if (isAbortError(err)) {
      throw err;
    }
    throw new ApiError({
      status: 0,
      code: 'network_error',
      message: '导出请求失败，请确认本地后端服务已启动后重试',
      details: err
    });
  }

  if (!response.ok) {
    throw await parseResponseError(response);
  }

  const blob = await response.blob();
  const disposition = response.headers?.get?.('content-disposition') || '';
  const filename = parseContentDispositionFilename(disposition, 'search-results.csv');
  triggerDownload(blob, filename);

  return {
    filename,
    size: blob.size ?? 0,
    url
  };
}
