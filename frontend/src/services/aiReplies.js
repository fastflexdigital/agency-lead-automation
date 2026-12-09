import { apiRequest } from "./api";

export function fetchAIReplySuggestions(
  token,
  leadId,
  { page = 1, pageSize = 10 } = {},
) {
  const query = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });
  return apiRequest(
    `/api/leads/${leadId}/ai-reply-suggestions?${query}`,
    { token },
  );
}

export function generateAIReplySuggestion(token, leadId) {
  return apiRequest(`/api/leads/${leadId}/ai-reply-suggestions`, {
    method: "POST",
    token,
  });
}

export function updateAIReplySuggestion(token, suggestionId, draftText) {
  return apiRequest(`/api/ai-reply-suggestions/${suggestionId}`, {
    method: "PATCH",
    token,
    body: { draft_text: draftText },
  });
}

export function acceptAIReplySuggestion(token, suggestionId, draftText) {
  return apiRequest(`/api/ai-reply-suggestions/${suggestionId}/accept`, {
    method: "POST",
    token,
    body: draftText === undefined ? undefined : { draft_text: draftText },
  });
}

export function rejectAIReplySuggestion(token, suggestionId) {
  return apiRequest(`/api/ai-reply-suggestions/${suggestionId}/reject`, {
    method: "POST",
    token,
  });
}
