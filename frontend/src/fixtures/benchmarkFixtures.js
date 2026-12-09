/**
 * Isolated offline fixtures for SearchBenchmarkTable.vue development & testing.
 */

import { ApiError } from '../api/client.js';

export const BENCHMARK_FIXTURE_SUCCESS = {
  document_count: 10000,
  index_build_ms: 182.4,
  items: [
    {
      query: '队列',
      matches: 1667,
      same_ids: true,
      scan_ms: 9.42,
      index_ms: 0.48,
      speedup: 19.63
    },
    {
      query: '倒排索引 查询延迟',
      matches: 334,
      same_ids: true,
      scan_ms: 11.85,
      index_ms: 0.31,
      speedup: 38.23
    },
    {
      query: '关键词共现 [作者:江言之, 2024-2025]',
      matches: 112,
      same_ids: true,
      scan_ms: 10.64,
      index_ms: 0.19,
      speedup: 56.0
    },
    {
      query: '不存在的测试词项xyz',
      matches: 0,
      same_ids: true,
      scan_ms: 8.15,
      index_ms: 0.04,
      speedup: 203.75
    }
  ]
};

export const BENCHMARK_FIXTURE_ANOMALIES = {
  document_count: 10000,
  index_build_ms: 175.0,
  items: [
    {
      query: '编号集合差异反例',
      matches: 42,
      same_ids: false,
      scan_ms: 8.5,
      index_ms: 0.4,
      speedup: null
    },
    {
      query: '索引计时为零反例',
      matches: 0,
      same_ids: true,
      scan_ms: 7.2,
      index_ms: 0,
      speedup: null
    }
  ]
};

export const BENCHMARK_FIXTURE_ERROR = {
  status: 500,
  code: 'benchmark_failed',
  message: '性能对比实验执行失败，请稍后重试'
};

export const BENCHMARK_FIXTURE_SCENARIOS = [
  { id: 'success', label: '样例 1：万条实验成功（全集合一致）' },
  { id: 'anomalies', label: '样例 2：异常边界（same_ids=false 与 speedup=null）' },
  { id: 'error', label: '样例 3：执行失败（500 + 重试）' }
];

export function createBenchmarkFixtureAdapter(scenario = 'success', { delayMs = 260 } = {}) {
  return async function fixtureBenchmarkApi() {
    if (delayMs > 0) {
      await new Promise((resolve) => setTimeout(resolve, delayMs));
    }
    if (scenario === 'error') {
      throw new ApiError(BENCHMARK_FIXTURE_ERROR);
    }
    if (scenario === 'anomalies') {
      return BENCHMARK_FIXTURE_ANOMALIES;
    }
    return BENCHMARK_FIXTURE_SUCCESS;
  };
}
