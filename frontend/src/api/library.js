import { parseResponseError, requestJson, resolveApiUrl } from './client.js';
import { parseContentDispositionFilename } from './search.js';

export function getPaper(paperId, options) {
  return requestJson(`/papers/${encodeURIComponent(paperId)}`, options);
}

export function getVersions(paperId, options) {
  return requestJson(`/papers/${encodeURIComponent(paperId)}/versions`, options);
}

export function getStats(options) {
  return requestJson('/stats', options);
}

export function selectFolder() {
  return requestJson('/folders/select', { method: 'POST' });
}

export function getSelectedFolder() {
  return requestJson('/folders/selected');
}

export function listPapers(query, options) {
  return requestJson('/papers', { ...options, query });
}

export function listImports(page) {
  return requestJson('/imports', { query: { page, page_size: 10 } });
}

export function listFolderFiles(folderId) {
  return requestJson(`/folders/${folderId}/files`);
}

export function importFiles(folderId, paths) {
  return requestJson('/papers/import', {
    method: 'POST', body: { folder_id: folderId, relative_paths: paths }
  });
}

export async function importWithProgress(folderId, files, dropped, onProgress) {
  const body = dropped ? new FormData() : JSON.stringify({ folder_id: folderId, relative_paths: files });
  if (dropped) {
    body.set('folder_id', folderId);
    for (const file of files) body.append('files', file);
  }
  const response = await fetch(resolveApiUrl('/imports/progress'), {
    method: 'POST', body, headers: dropped ? {} : { 'Content-Type': 'application/json' }
  });
  if (!response.ok) throw await parseResponseError(response);
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let pending = '';
  let result;
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      const lines = (pending + value).split('\n');
      pending = lines.pop();
      for (const line of lines) {
        if (!line) continue;
        const event = JSON.parse(line);
        if (event.result) result = event.result;
        else onProgress(event);
      }
    }
  } finally {
    reader.releaseLock();
  }
  if (!result) throw new Error('导入连接中断，已完成的文件可在导入历史中查看。');
  return result;
}

export function syncFolder(folderId) {
  return requestJson(`/folders/${folderId}/sync`, { method: 'POST' });
}

export function updatePaper(paperId, patch) {
  return requestJson(`/papers/${encodeURIComponent(paperId)}`, { method: 'PATCH', body: patch });
}

export function completePdfMetadata(external) {
  return requestJson('/papers/metadata/backfill', { method: 'POST', body: { external } });
}

export function batchAppendKeywords(paperIds, keywords) {
  return requestJson('/papers/batch/keywords', { method: 'POST', body: { paper_ids: paperIds, keywords } });
}

export function batchTrashPapers(items) {
  return requestJson('/papers/batch/trash', { method: 'POST', body: { items } });
}

export function deletePaper(paperId, version) {
  return requestJson(`/papers/${encodeURIComponent(paperId)}`, {
    method: 'DELETE', query: { expected_version: version }
  });
}

export function listTrash(page, options) {
  return requestJson('/trash', { ...options, query: { page } });
}

export function restorePaper(paperId) {
  return requestJson(`/trash/${paperId}/restore`, { method: 'POST' });
}

export function resolveLibraryLink(path) {
  if (typeof path !== 'string' || !path.startsWith('/api/v1/')) return null;
  return resolveApiUrl(path.slice('/api/v1'.length));
}

export async function downloadStats() {
  const response = await fetch(resolveApiUrl('/stats/export'), { headers: { Accept: 'text/csv' } });
  if (!response.ok) throw await parseResponseError(response);

  const filename = parseContentDispositionFilename(response.headers.get('content-disposition'), 'stats.csv');
  await saveDownload(response, filename);
  return filename;
}

export async function downloadStatsReport() {
  const response = await fetch(resolveApiUrl('/stats/report.xlsx'), {
    headers: { Accept: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' }
  });
  if (!response.ok) throw await parseResponseError(response);

  const filename = parseContentDispositionFilename(
    response.headers.get('content-disposition'),
    '馆藏分析报告.xlsx'
  );
  await saveDownload(response, filename);
  return filename;
}

export async function downloadArxivPdf(identifier) {
  const response = await fetch(resolveApiUrl('/arxiv/download'), {
    method: 'POST', headers: { Accept: 'application/pdf', 'Content-Type': 'application/json' },
    body: JSON.stringify({ identifier })
  });
  if (!response.ok) throw await parseResponseError(response);
  const filename = parseContentDispositionFilename(response.headers.get('content-disposition'), 'arxiv.pdf');
  await saveDownload(response, filename);
  return filename;
}

async function saveDownload(response, filename) {
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
