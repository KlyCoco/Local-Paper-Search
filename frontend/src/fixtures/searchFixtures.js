/**
 * Isolated offline fixtures for SearchView & SearchPlayground development/testing.
 * Strictly separated from src/api/search.js (never imported by production API layer).
 */

import { ApiError } from '../api/client.js';

export const SEARCH_FIXTURE_ITEMS_FULL = [
  {
    paper_id: 17,
    title: '信息检索课件',
    authors: ['陈老师'],
    year: 2025,
    score: 2.8,
    matched_terms: ['倒排索引'],
    snippet: '倒排索引可以根据一个词找到包含它的文献。',
    version: 2,
    page: 8,
    location: { kind: 'pdf_page', number: 8 },
    preview_url: '/api/v1/papers/17/versions/2/preview?page=8'
  },
  {
    paper_id: 21,
    title: '倒排表基础与查询优化讲义',
    authors: ['陈老师', '周助教'],
    year: 2024,
    score: 2.35,
    matched_terms: ['倒排索引', '倒排', 'TF-IDF', 'inverted index'],
    snippet: '在 inverted index 结构中，倒排索引结合 TF-IDF 与 C++ 内存布局可加速多词交集。',
    version: 1,
    page: 3,
    location: { kind: 'slide', number: 3 },
    preview_url: '/api/v1/papers/21/versions/1/preview?page=3'
  },
  {
    paper_id: 24,
    title: '课程阅读笔记：检索系统实验说明',
    authors: ['林思远'],
    year: 2024,
    score: 1.92,
    matched_terms: ['C++', '按词反查'],
    snippet: '使用 C++ 或 Python 实现按词反查时，需注意 <script> 与正则特殊字符转义。',
    version: 3,
    page: 4,
    location: { kind: 'preview_page', number: 4 },
    preview_url: '/api/v1/papers/24/versions/3/preview?page=4'
  },
  {
    paper_id: 31,
    title: '本地文献库批量导入记录示例',
    authors: ['江言之', '苏嘉禾'],
    year: 2023,
    score: 1.48,
    matched_terms: ['关键词共现'],
    snippet: '结构化 CSV 第 2 条记录：采用关键词共现依据共享词数确定关联边权。',
    version: 1,
    page: null,
    location: { kind: 'record', number: 2 },
    preview_url: null
  }
];

/** Generate deterministic second-page records for multi-page fixture testing */
function buildExtraPageItems(startId, count) {
  const list = [];
  for (let i = 0; i < count; i += 1) {
    const id = startId + i;
    list.push({
      paper_id: id,
      title: `课程资料库的教学文档中的倒排索引评估 #${id}`,
      authors: ['陈知遥', '宋书桐'],
      year: 2021 + (i % 5),
      score: Number((1.2 - i * 0.03).toFixed(2)),
      matched_terms: ['倒排索引', '按词反查'],
      snippet: `方法：采用倒排索引，按词反查包含该词项的文档（示例记录 #${id}）。`,
      version: 1,
      page: null,
      location: null,
      preview_url: null
    });
  }
  return list;
}

const ALL_SUCCESS_ITEMS = [
  ...SEARCH_FIXTURE_ITEMS_FULL,
  ...buildExtraPageItems(101, 21)
];

export const SEARCH_FIXTURE_SUCCESS = {
  items: ALL_SUCCESS_ITEMS.slice(0, 20),
  total: ALL_SUCCESS_ITEMS.length,
  page: 1,
  page_size: 20
};

export const SEARCH_FIXTURE_EMPTY = {
  items: [],
  total: 0,
  page: 1,
  page_size: 20
};

export const SEARCH_FIXTURE_NO_PAGE = {
  items: [
    {
      paper_id: 2,
      title: '课程资料库的教学文档中的倒排索引评估',
      authors: ['陈知遥', '宋书桐'],
      year: 2021,
      score: 2.15,
      matched_terms: ['倒排索引', '按词反查'],
      snippet: '方法：采用倒排索引，按词反查包含该词项的文档，合并倒排表后核对命中集合。',
      version: 1,
      page: null,
      location: null,
      preview_url: null
    },
    {
      paper_id: 8,
      title: '仅元数据命中的文献示例（无正文页码）',
      authors: ['许若岑'],
      year: null,
      score: 1.64,
      matched_terms: ['倒排索引'],
      snippet: '摘要：系统梳理倒排索引在课程资料检索中的基础数据结构与集合交并运算。',
      version: 1,
      page: null,
      location: null,
      preview_url: null
    },
    {
      paper_id: 31,
      title: '批量 CSV 导入文献记录（无页码，按记录号定位）',
      authors: ['江言之'],
      year: 2024,
      score: 1.32,
      matched_terms: ['倒排索引'],
      snippet: '在 CSV 导入的第 2 条记录中验证倒排索引查询延迟。',
      version: 1,
      page: null,
      location: { kind: 'record', number: 2 },
      preview_url: null
    }
  ],
  total: 3,
  page: 1,
  page_size: 20
};

export const SEARCH_FIXTURE_422_ERROR = {
  status: 422,
  code: 'invalid_year_range',
  message: '起始年份不能大于结束年份'
};

export const SEARCH_FIXTURE_SCENARIOS = [
  { id: 'success', label: '样例 1：成功（含 V2 第 8 页 / 多格式 / 翻页）' },
  { id: 'empty', label: '样例 2：空结果（200 空列表）' },
  { id: 'error_422', label: '样例 3：参数校验失败（422 反向年份）' },
  { id: 'no_page', label: '样例 4：缺页码样本（30 条样本 / 元数据命中 / record）' },
  { id: 'out_of_order', label: '样例 5：逆序响应模拟（首次慢、二次快）' }
];

function waitWithAbort(ms, signal) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      const err = new Error('The operation was aborted.');
      err.name = 'AbortError';
      reject(err);
      return;
    }
    const timer = setTimeout(() => {
      cleanup();
      resolve();
    }, ms);

    function onAbort() {
      clearTimeout(timer);
      cleanup();
      const err = new Error('The operation was aborted.');
      err.name = 'AbortError';
      reject(err);
    }

    function cleanup() {
      signal?.removeEventListener?.('abort', onAbort);
    }

    signal?.addEventListener?.('abort', onAbort, { once: true });
  });
}

/**
 * Create an offline searchApi adapter compatible with SearchView's `searchApi` prop.
 */
export function createSearchFixtureAdapter(scenario = 'success', { delayMs = 60 } = {}) {
  let callCount = 0;

  return async function fixtureSearchApi(filters = {}, { signal } = {}) {
    callCount += 1;
    const currentCall = callCount;
    const page = Math.max(1, Number(filters.page) || 1);
    const pageSize = Math.max(1, Math.min(100, Number(filters.page_size) || 20));

    if (scenario === 'out_of_order') {
      // First call intentionally slow without aborting so UI sequence guard is visibly tested
      const waitTime = currentCall % 2 === 1 ? 350 : 40;
      await new Promise((resolve) => setTimeout(resolve, waitTime));
      return {
        items: [
          {
            ...SEARCH_FIXTURE_ITEMS_FULL[0],
            paper_id: 1700 + currentCall,
            title: `第 ${currentCall} 次查询结果：${filters.q || '全部文献'}`,
            snippet: `这是第 ${currentCall} 次查询（延迟 ${waitTime}ms）返回的倒排索引原句。`
          }
        ],
        total: 1,
        page,
        page_size: pageSize
      };
    }

    if (delayMs > 0) {
      await waitWithAbort(delayMs, signal);
    }

    // Check reversed year range explicitly in all scenarios or when error_422 selected
    const hasYearFrom = filters.year_from !== '' && filters.year_from !== null && filters.year_from !== undefined;
    const hasYearTo = filters.year_to !== '' && filters.year_to !== null && filters.year_to !== undefined;
    if (scenario === 'error_422' || (hasYearFrom && hasYearTo && Number(filters.year_from) > Number(filters.year_to))) {
      throw new ApiError(SEARCH_FIXTURE_422_ERROR);
    }

    if (scenario === 'empty') {
      return { items: [], total: 0, page, page_size: pageSize };
    }

    if (scenario === 'no_page') {
      const start = (page - 1) * pageSize;
      return {
        items: SEARCH_FIXTURE_NO_PAGE.items.slice(start, start + pageSize),
        total: SEARCH_FIXTURE_NO_PAGE.total,
        page,
        page_size: pageSize
      };
    }

    // Default 'success' scenario with basic client-side pagination simulation
    const start = (page - 1) * pageSize;
    return {
      items: ALL_SUCCESS_ITEMS.slice(start, start + pageSize),
      total: ALL_SUCCESS_ITEMS.length,
      page,
      page_size: pageSize
    };
  };
}
