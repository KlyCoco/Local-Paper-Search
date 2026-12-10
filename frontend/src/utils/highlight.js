/**
 * Safe text-segment highlighting utility.
 * Never produces raw HTML strings; Vue components render returned segments as text nodes.
 */

const REGEXP_SPECIAL_CHARS = /[.*+?^${}()|[\]\\]/g;

export function escapeRegExp(text) {
  return String(text).replace(REGEXP_SPECIAL_CHARS, '\\$&');
}

/**
 * Clean, deduplicate (case-insensitive), and sort terms longest-first
 * so overlapping terms (e.g. "倒排索引" vs "倒排") match the longest term first.
 */
export function normalizeHighlightTerms(terms) {
  if (!Array.isArray(terms) || terms.length === 0) {
    return [];
  }

  const seen = new Set();
  const unique = [];

  for (const raw of terms) {
    if (typeof raw !== 'string') continue;
    const trimmed = raw.trim();
    if (!trimmed) continue;
    const key = trimmed.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    unique.push(trimmed);
  }

  unique.sort((a, b) => b.length - a.length);
  return unique;
}

/**
 * Split source text into plain & matched segments while preserving original casing and punctuation.
 * @param {string} text
 * @param {string[]} terms
 * @returns {Array<{ text: string, matched: boolean }>}
 */
export function splitHighlightSegments(text, terms) {
  if (text === null || text === undefined || text === '') {
    return [];
  }

  const source = String(text);
  const normalized = normalizeHighlightTerms(terms);
  if (normalized.length === 0) {
    return [{ text: source, matched: false }];
  }

  const pattern = normalized.map((term) => term.split(/\s+/).map(escapeRegExp).join('\\s+')).join('|');
  const regex = new RegExp(pattern, 'gi');

  const segments = [];
  let lastIndex = 0;
  let match;

  while ((match = regex.exec(source)) !== null) {
    const start = match.index;
    const matchedText = match[0];
    if (!matchedText) {
      regex.lastIndex += 1;
      continue;
    }

    if (start > lastIndex) {
      segments.push({ text: source.slice(lastIndex, start), matched: false });
    }
    segments.push({ text: matchedText, matched: true });
    lastIndex = start + matchedText.length;
  }

  if (lastIndex < source.length) {
    segments.push({ text: source.slice(lastIndex), matched: false });
  }

  return segments;
}
