/**
 * Related papers graph API client.
 * Endpoint: GET /api/v1/papers/{paper_id}/related
 * Contract reference: docs/api.md
 */

import { DEFAULT_API_BASE_URL, requestJson } from './client.js';

export const DEFAULT_RELATED_LIMIT = 10;

export async function getRelatedPapers(
  paperId,
  { limit = DEFAULT_RELATED_LIMIT, signal, baseUrl = DEFAULT_API_BASE_URL, fetchImpl } = {}
) {
  const query = new URLSearchParams();
  if (limit !== undefined && limit !== null && limit !== '') {
    query.set('limit', String(limit));
  }

  return requestJson(`/papers/${encodeURIComponent(String(paperId))}/related`, {
    method: 'GET',
    query,
    signal,
    baseUrl,
    fetchImpl
  });
}
