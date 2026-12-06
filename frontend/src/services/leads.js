import { apiRequest } from "./api";

function toQuery(params = {}) {
  const query = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      query.append(key, value);
    }
  });
  const qs = query.toString();
  return qs ? `?${qs}` : "";
}

export function fetchLeads(token, params) {
  return apiRequest(`/api/leads${toQuery(params)}`, { token });
}

export function fetchLead(token, id) {
  return apiRequest(`/api/leads/${id}`, { token });
}

export function updateLead(token, id, payload) {
  return apiRequest(`/api/leads/${id}`, {
    method: "PATCH",
    body: payload,
    token,
  });
}

export function deleteLead(token, id) {
  return apiRequest(`/api/leads/${id}`, { method: "DELETE", token });
}

export function fetchDashboardStats(token) {
  return apiRequest("/api/dashboard/stats", { token });
}
