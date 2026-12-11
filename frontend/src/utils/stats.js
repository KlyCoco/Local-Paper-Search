const MAX_YEAR_GAP = 50;

export function coverageRate(count, total) {
  return total > 0 ? count / total : 0;
}

export function formatPercent(count, total, digits = 1) {
  return `${(coverageRate(count, total) * 100).toFixed(digits)}%`;
}

export function rankWithTies(rows, field = 'count') {
  let previous;
  let rank = 0;
  return rows.map((row, index) => {
    if (row[field] !== previous) {
      rank = index + 1;
      previous = row[field];
    }
    return rank;
  });
}

export function buildYearSeries(rows, total = 0) {
  const counts = new Map();
  for (const row of rows) {
    const year = Number(row.year);
    const count = Number(row.count);
    if (Number.isFinite(year) && Number.isFinite(count)) {
      counts.set(year, (counts.get(year) ?? 0) + count);
    }
  }
  const known = [...counts.values()].reduce((sum, count) => sum + count, 0);
  const unknown = Math.max(0, total - known);
  if (!counts.size) return { rows: [], known, unknown, filled: false };
  const first = Math.min(...counts.keys());
  const last = Math.max(...counts.keys());
  if (last - first > MAX_YEAR_GAP) {
    const actual = [...counts.entries()]
      .sort(([left], [right]) => left - right)
      .map(([year, count]) => ({ year, count }));
    return { rows: actual, known, unknown, filled: false };
  }
  const series = [];
  for (let year = first; year <= last; year += 1) {
    series.push({ year, count: counts.get(year) ?? 0 });
  }
  return { rows: series, known, unknown, filled: true };
}
