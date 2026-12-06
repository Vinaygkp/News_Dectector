import { useState, useCallback } from 'react';
import axios from 'axios';
import { API_ENDPOINTS } from '../config/api';

const apiClient = axios.create({
  timeout: 60000,
  headers: {
    'Content-Type': 'application/json',
  },
});

export const useApi = () => {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const execute = useCallback(async (requestFn) => {
    setLoading(true);
    setError(null);
    try {
      const response = await requestFn();
      return { data: response.data, error: null, loading: false };
    } catch (err) {
      const detail = err.response?.data?.detail;
      let errMsg = 'An unexpected error occurred';
      if (Array.isArray(detail) && detail.length > 0) {
        errMsg = detail.map((d) => d.msg || String(d)).join(', ');
      } else if (typeof detail === 'string' && detail) {
        errMsg = detail;
      } else if (err.code === 'ECONNABORTED') {
        errMsg = 'Request timed out. The server may be waking up—please try again.';
      } else if (err.message) {
        errMsg = err.message;
      }
      setError(errMsg);
      return { data: null, error: errMsg, loading: false };
    } finally {
      setLoading(false);
    }
  }, []);

  const fetchHealth = useCallback(() => {
    return execute(() => apiClient.get(API_ENDPOINTS.health));
  }, [execute]);

  const fetchDashboard = useCallback(() => {
    return execute(() => apiClient.get(API_ENDPOINTS.dashboard));
  }, [execute]);

  const fetchHistory = useCallback((params) => {
    return execute(() => apiClient.get(API_ENDPOINTS.history, { params }));
  }, [execute]);

  const submitAnalysis = useCallback((data) => {
    return execute(() => apiClient.post(API_ENDPOINTS.predict, data));
  }, [execute]);

  const fetchModelMetrics = useCallback(() => {
    return execute(() => apiClient.get(API_ENDPOINTS.modelMetrics));
  }, [execute]);

  const fetchDatasetStats = useCallback(() => {
    return execute(() => apiClient.get(API_ENDPOINTS.datasetStats));
  }, [execute]);

  const fetchLiveNews = useCallback((params) => {
    return execute(() => apiClient.get(API_ENDPOINTS.liveNews, { params }));
  }, [execute]);

  const refreshLiveNews = useCallback(() => {
    return execute(() => apiClient.post(API_ENDPOINTS.refreshLiveNews));
  }, [execute]);

  const fetchAdminOverview = useCallback((adminKey) => {
    return execute(() => apiClient.get(API_ENDPOINTS.adminOverview, { headers: { 'x-admin-key': adminKey } }));
  }, [execute]);

  const triggerAdminRefresh = useCallback((adminKey) => {
    return execute(() => apiClient.post(API_ENDPOINTS.adminRefreshNews, {}, { headers: { 'x-admin-key': adminKey } }));
  }, [execute]);

  const addAdminSample = useCallback((adminKey, payload) => {
    return execute(() => apiClient.post(API_ENDPOINTS.adminAddSample, payload, { headers: { 'x-admin-key': adminKey } }));
  }, [execute]);

  const rollbackAdminModel = useCallback((adminKey) => {
    return execute(() => apiClient.post(API_ENDPOINTS.adminRollback, {}, { headers: { 'x-admin-key': adminKey } }));
  }, [execute]);

  return {
    loading,
    error,
    fetchHealth,
    fetchDashboard,
    fetchHistory,
    submitAnalysis,
    fetchModelMetrics,
    fetchDatasetStats,
    fetchLiveNews,
    refreshLiveNews,
    fetchAdminOverview,
    triggerAdminRefresh,
    addAdminSample,
    rollbackAdminModel,
  };
};
