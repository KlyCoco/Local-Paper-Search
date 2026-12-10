import { requestJson } from '../../api/client.js';

const endpoint = '/knowledge-universe';

export function getUniverse({ signal, focus } = {}) {
  return requestJson(endpoint, { signal, query: focus ? { focus } : null });
}

export function findUniverseKeywords(q, signal) {
  return requestJson(endpoint + '/keywords', { signal, query: { q } });
}

export function getUniverseKeyword(keyword, page, signal) {
  return requestJson(endpoint + '/keyword', { signal, query: { keyword, page } });
}
