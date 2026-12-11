import { describe, expect, it } from 'vitest';
import {
  buildYearSeries,
  coverageRate,
  formatPercent,
  rankWithTies
} from '../utils/stats.js';

describe('stats helpers', () => {
  it('uses the collection size as the coverage denominator and handles an empty collection', () => {
    expect(coverageRate(3, 29)).toBeCloseTo(3 / 29);
    expect(formatPercent(3, 29)).toBe('10.3%');
    expect(coverageRate(3, 0)).toBe(0);
    expect(formatPercent(3, 0, 0)).toBe('0%');
  });

  it('keeps equal counts on the same competition rank', () => {
    const rows = [{ count: 5 }, { count: 5 }, { count: 3 }, { count: 3 }, { count: 1 }];
    expect(rankWithTies(rows)).toEqual([1, 1, 3, 3, 5]);
  });

  it('fills missing publication years with zero while keeping unknown years separate', () => {
    const result = buildYearSeries([
      { year: 2023, count: 2 },
      { year: 2020, count: 1 }
    ], 5);
    expect(result.rows).toEqual([
      { year: 2020, count: 1 },
      { year: 2021, count: 0 },
      { year: 2022, count: 0 },
      { year: 2023, count: 2 }
    ]);
    expect(result.known).toBe(3);
    expect(result.unknown).toBe(2);
    expect(result.filled).toBe(true);
  });

  it('does not invent a long continuous axis for sparse historical data', () => {
    const result = buildYearSeries([
      { year: 1900, count: 1 },
      { year: 2025, count: 1 }
    ], 2);
    expect(result.rows).toEqual([{ year: 1900, count: 1 }, { year: 2025, count: 1 }]);
    expect(result.filled).toBe(false);
  });

  it('reports all papers as unknown when no publication year exists', () => {
    expect(buildYearSeries([], 7)).toEqual({ rows: [], known: 0, unknown: 7, filled: false });
  });
});
