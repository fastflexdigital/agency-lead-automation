import { apiRequest } from "./api";

export function fetchAISuggestions(token, leadId, { page = 1, pageSize = 10 } = {}) {
  const query = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });
  return apiRequest(`/api/leads/${leadId}/ai-suggestions?${query}`, { token });
}

export function generateAISuggestion(token, leadId) {
  return apiRequest(`/api/leads/${leadId}/ai-suggestions`, {
    method: "POST",
    token,
  });
}

export function acceptAISuggestion(token, suggestionId) {
  return apiRequest(`/api/ai-suggestions/${suggestionId}/accept`, {
    method: "POST",
    token,
  });
}

export function rejectAISuggestion(token, suggestionId) {
  return apiRequest(`/api/ai-suggestions/${suggestionId}/reject`, {
    method: "POST",
    token,
  });
}
