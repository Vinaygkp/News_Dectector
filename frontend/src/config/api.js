const PRODUCTION_API_BASE_URL = 'https://news-detector.onrender.com/api';

function resolveBaseUrl() {
  const raw = (import.meta.env.VITE_API_BASE_URL || '').trim();
  if (!raw) {
    return import.meta.env.PROD ? PRODUCTION_API_BASE_URL : '/api';
  }
  const normalized = raw.replace(/\/+$/, '');
  return normalized.endsWith('/api') ? normalized : `${normalized}/api`;
}

const BASE_URL = resolveBaseUrl();

export const API_ENDPOINTS = {
  health: `${BASE_URL}/health`,
  predict: `${BASE_URL}/predict`,
  history: `${BASE_URL}/history`,
  historyById: (id) => `${BASE_URL}/history/${id}`,
  dashboard: `${BASE_URL}/dashboard`,
  modelMetrics: `${BASE_URL}/model/metrics`,
  modelInfo: `${BASE_URL}/model/info`,
  datasetStats: `${BASE_URL}/dataset/stats`,
  liveNews: `${BASE_URL}/live-news`,
  refreshLiveNews: `${BASE_URL}/live-news/refresh`,
  adminOverview: `${BASE_URL}/admin/overview`,
  adminRefreshNews: `${BASE_URL}/admin/news/refresh`,
  adminAddSample: `${BASE_URL}/admin/dataset/sample`,
  adminRollback: `${BASE_URL}/admin/model/rollback`,
};

export default BASE_URL;
