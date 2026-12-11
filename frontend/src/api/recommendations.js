import { requestJson } from './client.js';

export function getRecommendations(options) {
  return requestJson('/recommendations', options);
}

export function fetchRecommendations() {
  return requestJson('/recommendations/fetch', { method: 'POST' });
}

export function getDiscoverySettings(options) {
  return requestJson('/recommendations/settings', options);
}

export function saveDiscoverySettings(interests, feeds) {
  return requestJson('/recommendations/settings', {
    method: 'PUT', body: { interests, feeds }
  });
}

export function checkDiscoveryFeed(payload) {
  return requestJson('/recommendations/feeds/check', { method: 'POST', body: payload });
}

export function setRecommendationFavorite(url, enabled) {
  return requestJson('/recommendations/favorite', { method: 'PUT', body: { url, enabled } });
}
