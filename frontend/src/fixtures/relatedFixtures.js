/**
 * Isolated offline fixtures for RelatedPapers.vue development & testing.
 */

import { ApiError } from '../api/client.js';

export const RELATED_FIXTURE_MULTI = {
  nodes: [
    { paper_id: 17, title: '信息检索课件' },
    { paper_id: 21, title: '倒排表基础与查询优化' },
    { paper_id: 3, title: '机构知识库中的同义词扩展评估' },
    { paper_id: 9, title: '课程资料库的倒排索引实践' }
  ],
  edges: [
    {
      source: 17,
      target: 21,
      weight: 2,
      shared_keywords: ['信息检索', '倒排索引']
    },
    {
      source: 17,
      target: 3,
      weight: 1,
      shared_keywords: ['信息检索']
    },
    {
      source: 17,
      target: 9,
      weight: 1,
      shared_keywords: ['倒排索引']
    }
  ]
};

export const RELATED_FIXTURE_ISOLATED = {
  nodes: [{ paper_id: 99, title: '孤立主题实验记录（无共享关键词）' }],
  edges: []
};

export const RELATED_FIXTURE_404_ERROR = {
  status: 404,
  code: 'paper_not_found',
  message: '文献不存在或已移入回收站'
};

export const RELATED_FIXTURE_SCENARIOS = [
  { id: 'multi', label: '样例 1：多权重邻居（权 2 与权 1，无自环）', paperId: 17 },
  { id: 'isolated', label: '样例 2：孤立文献（仅中心节点，无边）', paperId: 99 },
  { id: 'not_found', label: '样例 3：未知/已回收编号（404）', paperId: 9999 }
];

export function createRelatedFixtureAdapter(scenario = 'multi') {
  return async function fixtureRelatedApi(paperId, { limit = 10 } = {}) {
    if (scenario === 'not_found') {
      throw new ApiError(RELATED_FIXTURE_404_ERROR);
    }
    if (scenario === 'isolated') {
      return RELATED_FIXTURE_ISOLATED;
    }

    const cappedEdges = RELATED_FIXTURE_MULTI.edges.slice(0, Math.max(1, Number(limit) || 10));
    const allowedIds = new Set([RELATED_FIXTURE_MULTI.nodes[0].paper_id]);
    cappedEdges.forEach((edge) => allowedIds.add(edge.target));

    return {
      nodes: RELATED_FIXTURE_MULTI.nodes.filter((n) => allowedIds.has(n.paper_id)),
      edges: cappedEdges
    };
  };
}
