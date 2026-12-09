/**
 * Search performance benchmark API client.
 * Endpoint: POST /api/v1/benchmarks/search
 * Contract reference: docs/api.md
 */

import { DEFAULT_API_BASE_URL, requestJson } from './client.js';

export async function runSearchBenchmark({
  signal,
  baseUrl = DEFAULT_API_BASE_URL,
  fetchImpl
} = {}) {
  return requestJson('/benchmarks/search', {
    method: 'POST',
    signal,
    baseUrl,
    fetchImpl
  });
}
