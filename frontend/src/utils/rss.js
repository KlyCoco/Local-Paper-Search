const SHORT_DATE = new Intl.DateTimeFormat('zh-CN', { month: 'short', day: 'numeric' });
const YEAR_DATE = new Intl.DateTimeFormat('zh-CN', { year: 'numeric', month: 'short', day: 'numeric' });

export function isWebLink(url) {
  return typeof url === 'string' && /^https?:\/\//i.test(url);
}

export function hostOf(url) {
  try {
    return new URL(url).hostname.replace(/^www\./, '');
  } catch {
    return '';
  }
}

export function arxivId(url) {
  if (!isWebLink(url)) return '';
  try {
    const link = new URL(url);
    if (!['arxiv.org', 'www.arxiv.org', 'export.arxiv.org'].includes(link.hostname)) return '';
    const match = link.pathname.match(/^\/(?:abs|pdf)\/(.+?)(?:\.pdf)?$/);
    return match?.[1]?.replace(/v\d+$/, '') ?? '';
  } catch {
    return '';
  }
}

export function isArxiv(url) {
  return Boolean(arxivId(url));
}

export function percent(value) {
  return Number.isFinite(value) ? `${(value * 100).toFixed(1)}%` : '—';
}

export function shortDate(value) {
  if (!value) return '日期未知';
  const date = new Date(value);
  return Number.isFinite(date.getTime()) ? SHORT_DATE.format(date) : '日期未知';
}

export function fullDate(value) {
  if (!value) return '发布日期未知';
  const date = new Date(value);
  return Number.isFinite(date.getTime()) ? YEAR_DATE.format(date) : '发布日期未知';
}

export function feedPlatform(feed) {
  return feed?.platform || feed?.name || hostOf(feed?.url) || '订阅源';
}

export function feedChannel(feed) {
  return feed?.channel || feed?.name || hostOf(feed?.url) || '综合';
}

export function channelParts(feed) {
  const channel = feedChannel(feed);
  const [code, ...rest] = channel.split(/\s+/);
  return rest.length ? { code, label: rest.join(' ') } : { code: '', label: channel };
}

export function itemDateOrder(left, right) {
  return (right.published_at || '').localeCompare(left.published_at || '') || left.url.localeCompare(right.url);
}
