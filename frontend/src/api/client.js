/**
 * Lightweight API client for BankPulse FastAPI backend.
 * Uses Vite dev proxy (/api -> http://localhost:8000) or VITE_API_BASE_URL in production.
 */

const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

class ApiError extends Error {
  constructor(message, status, code = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

async function request(path, options = {}) {
  const url = `${API_BASE}${path}`;
  let response;
  try {
    response = await fetch(url, {
      headers: {
        Accept: 'application/json',
        ...(options.body ? { 'Content-Type': 'application/json' } : {}),
        ...(options.headers || {}),
      },
      ...options,
    });
  } catch {
    throw new ApiError(
      'Impossible de joindre le serveur backend local (vérifiez que FastAPI tourne sur le port 8000).',
      0,
      'NETWORK_ERROR'
    );
  }

  if (response.status === 204) {
    return null;
  }

  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }

  if (!response.ok) {
    const message =
      (data && (data.detail || data.message)) ||
      `Erreur serveur (HTTP ${response.status})`;
    throw new ApiError(message, response.status, data?.code || null);
  }

  return data;
}

export const api = {
  getBankStatus() {
    return request('/api/bank/status');
  },

  getAspsps({ country = 'FR', search = '' } = {}) {
    const params = new URLSearchParams();
    if (country) params.set('country', country);
    if (search && search.trim()) params.set('search', search.trim());
    return request(`/api/bank/aspsps?${params.toString()}`);
  },

  connectBank({ aspspName = '', aspspCountry = '' } = {}) {
    const params = new URLSearchParams();
    if (aspspName) params.set('aspsp_name', aspspName);
    if (aspspCountry) params.set('aspsp_country', aspspCountry);
    const qs = params.toString();
    return request(`/api/bank/connect${qs ? `?${qs}` : ''}`);
  },

  syncBank() {
    return request('/api/bank/sync', { method: 'POST' });
  },

  getDashboardSummary({ month, accountUid }) {
    const params = new URLSearchParams();
    if (month) params.set('month', month);
    if (accountUid) params.set('account_uid', accountUid);
    return request(`/api/dashboard/summary?${params.toString()}`);
  },

  getTransactions({ month, accountUid, categoryId, search }) {
    const params = new URLSearchParams();
    if (month) params.set('month', month);
    if (accountUid) params.set('account_uid', accountUid);
    if (categoryId) params.set('category_id', String(categoryId));
    if (search && search.trim()) params.set('search', search.trim());
    return request(`/api/transactions?${params.toString()}`);
  },

  getCategories() {
    return request('/api/categories');
  },

  updateTransactionCategory(transactionId, { categoryId, applyToSimilar = false, pattern = null }) {
    return request(`/api/transactions/${transactionId}/category`, {
      method: 'PATCH',
      body: JSON.stringify({
        category_id: categoryId,
        apply_to_similar: applyToSimilar,
        pattern: pattern || null,
      }),
    });
  },

  createWealthAsset(payload) {
    return request('/api/wealth/assets', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  updateWealthAsset(assetId, payload) {
    return request(`/api/wealth/assets/${assetId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    });
  },

  deleteWealthAsset(assetId) {
    return request(`/api/wealth/assets/${assetId}`, {
      method: 'DELETE',
    });
  },

  searchSecurities(query = '') {
    const params = new URLSearchParams();
    if (query) params.set('q', query);
    const qs = params.toString();
    return request(`/api/wealth/search${qs ? `?${qs}` : ''}`);
  },

  addWealthPosition(assetId, payload) {
    return request(`/api/wealth/assets/${assetId}/positions`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  updateWealthPosition(positionId, payload) {
    return request(`/api/wealth/positions/${positionId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    });
  },

  deleteWealthPosition(positionId) {
    return request(`/api/wealth/positions/${positionId}`, {
      method: 'DELETE',
    });
  },

  importWealthCsv(assetId, { csvBase64, replaceExisting = true }) {
    return request(`/api/wealth/assets/${assetId}/import-csv`, {
      method: 'POST',
      body: JSON.stringify({
        csv_base64: csvBase64,
        replace_existing: replaceExisting,
      }),
    });
  },

  refreshWealthQuotes() {
    return request('/api/wealth/refresh', {
      method: 'POST',
    });
  },

  // --- Woob ---
  getWoobStatus() {
    return request('/api/woob/status');
  },

  getWoobModules(search = '') {
    const params = new URLSearchParams();
    if (search && search.trim()) params.set('search', search.trim());
    const qs = params.toString();
    return request(`/api/woob/modules${qs ? `?${qs}` : ''}`);
  },

  updateWoobModules() {
    return request('/api/woob/update-modules', { method: 'POST' });
  },

  getWoobModuleFields(moduleName) {
    return request(`/api/woob/modules/${encodeURIComponent(moduleName)}/fields`);
  },

  createWoobConnection(payload) {
    return request('/api/woob/connections', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  syncWoobConnection(connId, payload = {}) {
    return request(`/api/woob/connections/${connId}/sync`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  deleteWoobConnection(connId) {
    return request(`/api/woob/connections/${connId}`, {
      method: 'DELETE',
    });
  },
};

export { ApiError };
