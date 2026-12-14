const RAW_BASE_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/$/, '');
export const API_BASE_URL = RAW_BASE_URL.endsWith('/api/v1')
  ? RAW_BASE_URL
  : `${RAW_BASE_URL}/api/v1`;

const TOKEN_KEY = 'phishguard_access_token';
const ROLE_KEY = 'phishguard_user_role';

export function getAuthToken() {
  return localStorage.getItem(TOKEN_KEY) || '';
}

export function getStoredRole() {
  return localStorage.getItem(ROLE_KEY) || '';
}

export function setAuthSession(token, role) {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  }
  if (role) {
    localStorage.setItem(ROLE_KEY, role);
  }
}

export function clearAuthSession() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(ROLE_KEY);
}

async function request(path, options = {}) {
  const token = getAuthToken();
  const headers = { ...(options.headers || {}) };

  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  if (!(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const errorData = await response.json();
      message = errorData.message || errorData.detail || message;
    } catch {
      // fallback message kept
    }
    const err = new Error(message);
    err.status = response.status;
    throw err;
  }

  if (response.status === 204) return null;
  return response.json();
}

export const apiClient = {
  login(email, password) {
    return request('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    });
  },

  createReportJson(payload) {
    return request('/reports', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  createReportEml(file) {
    const formData = new FormData();
    formData.append('eml_file', file);
    return request('/reports', {
      method: 'POST',
      body: formData,
    });
  },

  listReports(params = {}) {
    const search = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== null && value !== '') search.set(key, String(value));
    });
    const qs = search.toString();
    return request(`/reports${qs ? `?${qs}` : ''}`);
  },

  getReport(reportId) {
    return request(`/reports/${reportId}`);
  },

  listCases(params = {}) {
    const search = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== null && value !== '') {
        search.set(key, String(value));
      }
    });
    const qs = search.toString();
    return request(`/cases${qs ? `?${qs}` : ''}`);
  },

  getCase(caseId) {
    return request(`/cases/${caseId}`);
  },

  updateCase(caseId, patch) {
    return request(`/cases/${caseId}`, {
      method: 'PATCH',
      body: JSON.stringify(patch),
    });
  },

  addCaseNote(caseId, noteText) {
    return request(`/cases/${caseId}/notes`, {
      method: 'POST',
      body: JSON.stringify({ note_text: noteText }),
    });
  },

  listCaseHistory(caseId) {
    return request(`/cases/${caseId}/history`);
  },

  retryReportAnalysis(reportId) {
    return request(`/reports/${reportId}/analysis`, {
      method: 'POST',
    });
  },
};
