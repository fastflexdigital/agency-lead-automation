import { apiRequest } from "./api";

const TOKEN_KEY = "leadflow_token";

export function getStoredToken() {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token) {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearStoredToken() {
  localStorage.removeItem(TOKEN_KEY);
}

export async function login(email, password) {
  const data = await apiRequest("/api/auth/login", {
    method: "POST",
    body: { email, password },
  });
  setStoredToken(data.access_token);
  return data;
}

export function fetchCurrentUser(token) {
  return apiRequest("/api/auth/me", { token });
}
