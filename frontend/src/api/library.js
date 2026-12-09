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

export function listFolderFiles(folderId) {
  return requestJson(`/folders/${folderId}/files`);
}

export function importFiles(folderId, paths) {
  return requestJson('/papers/import', {
    method: 'POST', body: { folder_id: folderId, relative_paths: paths }
  });
}

export function syncFolder(folderId) {
  return requestJson(`/folders/${folderId}/sync`, { method: 'POST' });
}

export function updatePaper(paperId, patch) {
  return requestJson(`/papers/${encodeURIComponent(paperId)}`, { method: 'PATCH', body: patch });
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
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  return filename;
}
