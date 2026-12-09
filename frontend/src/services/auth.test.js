import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  clearStoredToken,
  fetchCurrentUser,
  getStoredToken,
  login,
  setStoredToken,
} from "./auth";
import { apiRequest } from "./api";

vi.mock("./api", () => ({
  apiRequest: vi.fn(),
}));

describe("auth services", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
  });

  it("stores, reads, and clears the token", () => {
    setStoredToken("token-123");
    expect(getStoredToken()).toBe("token-123");

    clearStoredToken();
    expect(getStoredToken()).toBeNull();
  });

  it("logs in through the API and stores the returned token", async () => {
    apiRequest.mockResolvedValue({ access_token: "token-123" });

    await expect(login("staff@example.com", "secret")).resolves.toEqual({
      access_token: "token-123",
    });
    expect(apiRequest).toHaveBeenCalledWith("/api/auth/login", {
      method: "POST",
      body: { email: "staff@example.com", password: "secret" },
    });
    expect(getStoredToken()).toBe("token-123");
  });

  it("fetches the current user with the token", async () => {
    await fetchCurrentUser("token-123");

    expect(apiRequest).toHaveBeenCalledWith("/api/auth/me", {
      token: "token-123",
    });
  });
});
