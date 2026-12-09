/**
 * Unified HTTP client for Local-Paper-Search frontend API modules.
 * Strictly handles real HTTP requests; dev fixtures remain isolated in src/fixtures/.
 */

export const DEFAULT_API_BASE_URL =
  (typeof import.meta !== 'undefined' && import.meta.env && import.meta.env.VITE_API_BASE_URL) ||
  '/api/v1';

export class ApiError extends Error {
  /**
   * @param {object} options
   * @param {number} options.status HTTP status code (0 for network failures)
   * @param {string} options.code Machine-readable error code
   * @param {string} options.message User-facing error message
   * @param {unknown} [options.details] Optional raw payload
   */
  constructor({ status = 0, code = 'unknown_error', message = '请求失败，请稍后重试', details = null } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export function isAbortError(error) {
  return Boolean(error && (error.name === 'AbortError' || error.code === 'ABORT_ERR'));
}

/**
 * Normalize backend error JSON into ApiError.
 * Expected API contract: {"error": {"code": "...", "message": "..."}}
 */
export function parseErrorPayload(payload, status) {
  if (payload && typeof payload === 'object') {
    if (payload.error && typeof payload.error === 'object') {
      return new ApiError({
        status,
        code: String(payload.error.code || `http_${status}`),
        message: String(payload.error.message || defaultStatusMessage(status)),
        details: payload
      });
    }
    if (typeof payload.detail === 'string') {
      return new ApiError({
        status,
        code: `http_${status}`,
        message: payload.detail,
        details: payload
      });
    }
  }
  return new ApiError({
    status,
    code: `http_${status}`,
    message: defaultStatusMessage(status),
    details: payload
  });
}

function defaultStatusMessage(status) {
  if (status === 404) return '未找到对应资源';
  if (status === 409) return '资源状态发生冲突，请刷新后重试';
  if (status === 422) return '请求参数不正确，请检查输入条件';
  if (status >= 500) return '本地检索服务内部异常，请稍后重试';
  return '请求失败，请稍后重试';
}

/**
 * Join relative API path with baseUrl and optional URLSearchParams.
 */
export function resolveApiUrl(path, { baseUrl = DEFAULT_API_BASE_URL, query = null } = {}) {
  let url;
  if (/^https?:\/\//i.test(path)) {
    url = path;
  } else {
    const cleanBase = String(baseUrl || '/api/v1').replace(/\/+$/, '');
    const cleanPath = String(path || '').startsWith('/') ? path : `/${path}`;
    url = cleanPath.startsWith(`${cleanBase}/`) || cleanPath === cleanBase
      ? cleanPath
      : `${cleanBase}${cleanPath}`;
  }

  if (query) {
    const qs = query instanceof URLSearchParams ? query.toString() : new URLSearchParams(query).toString();
    if (qs) {
      url += (url.includes('?') ? '&' : '?') + qs;
    }
  }
  return url;
}

/**
 * Parse error response safely whether JSON or plain text.
 */
export async function parseResponseError(response) {
  const status = response.status;
  const contentType = response.headers?.get?.('content-type') || '';
  if (contentType.includes('application/json')) {
    try {
      const payload = await response.json();
      return parseErrorPayload(payload, status);
    } catch {
      // fall through to generic status message
    }
  } else {
    try {
      const text = await response.text();
      if (text) {
        try {
          return parseErrorPayload(JSON.parse(text), status);
        } catch {
          return new ApiError({ status, code: `http_${status}`, message: text.slice(0, 200) });
        }
      }
    } catch {
      // ignore body read error
    }
  }
  return parseErrorPayload(null, status);
}

/**
 * Execute a JSON HTTP request against /api/v1.
 */
export async function requestJson(
  path,
  {
    method = 'GET',
    query = null,
    body = undefined,
    signal = undefined,
    headers = {},
    baseUrl = DEFAULT_API_BASE_URL,
    fetchImpl = globalThis.fetch
  } = {}
) {
  if (typeof fetchImpl !== 'function') {
    throw new ApiError({
      status: 0,
      code: 'fetch_unavailable',
      message: '当前运行环境不支持 fetch 请求'
    });
  }

  const url = resolveApiUrl(path, { baseUrl, query });
  const requestHeaders = {
    Accept: 'application/json',
    ...headers
  };

  const init = {
    method,
    headers: requestHeaders,
    signal
  };

  if (body !== undefined) {
    requestHeaders['Content-Type'] = 'application/json';
    init.body = JSON.stringify(body);
  }

  let response;
  try {
    response = await fetchImpl(url, init);
  } catch (err) {
    if (isAbortError(err)) {
      throw err;
    }
    throw new ApiError({
      status: 0,
      code: 'network_error',
      message: '无法连接到本地检索服务，请确认后端已启动后重试',
      details: err
    });
  }

  if (!response.ok) {
    throw await parseResponseError(response);
  }

  if (response.status === 204) {
    return null;
  }

  return response.json();
}
