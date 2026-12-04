const API_BASE = "/api/v1";

function buildQuery(params = {}) {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([key, val]) => {
    if (val !== undefined && val !== null && val !== "") {
      qs.append(key, String(val));
    }
  });
  const str = qs.toString();
  return str ? `?${str}` : "";
}

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, options);
  if (!res.ok) {
    let detail = `Request failed with status ${res.status}`;
    try {
      const body = await res.json();
      if (body?.detail) {
        detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
      }
    } catch {
      // ignore non-json body
    }
    throw new Error(detail);
  }
  return res.json();
}

export const api = {
  getHealth: () => request("/health"),
  getAnalyticsSummary: (filters = {}) => request(`/analytics/summary${buildQuery(filters)}`),
  getConversations: (params = {}) => request(`/conversations${buildQuery(params)}`),
  getConversationDetail: (id) => request(`/conversations/${encodeURIComponent(id)}`),
  ingestConversation: (payload) =>
    request("/conversations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  ingestBatch: (conversations, asyncMode = false) =>
    request("/conversations/batch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ conversations, async_mode: asyncMode }),
    }),
  uploadCsv: (file) => {
    const form = new FormData();
    form.append("file", file);
    return request("/conversations/upload-csv", {
      method: "POST",
      body: form,
    });
  },
  retryConversation: (id) =>
    request(`/conversations/${encodeURIComponent(id)}/retry`, {
      method: "POST",
    }),
  getViolations: (params = {}) => request(`/violations${buildQuery(params)}`),
  getPolicies: () => request("/policies"),
  updatePolicy: (ruleId, payload) =>
    request(`/policies/${encodeURIComponent(ruleId)}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  getSettings: () => request("/settings"),
  getCsvDownloadUrl: (filters = {}) => `${API_BASE}/reports/audits.csv${buildQuery(filters)}`,
};
