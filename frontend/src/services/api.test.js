import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, apiRequest } from "./api";

function response({ status = 200, body = "" } = {}) {
  return {
    ok: status >= 200 && status < 300,
    status,
    text: vi.fn().mockResolvedValue(body),
  };
}

describe("apiRequest", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("sends JSON, authorization, and returns parsed data", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(response({ body: '{"ok":true}' }));

    const result = await apiRequest("/api/leads", {
      method: "POST",
      body: { name: "Jordan" },
      token: "test-token",
    });

    expect(fetchMock).toHaveBeenCalledWith(
      "http://127.0.0.1:8000/api/leads",
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: "Bearer test-token",
        },
        body: '{"name":"Jordan"}',
      },
    );
    expect(result).toEqual({ ok: true });
  });

  it("returns null for 204 responses", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      response({ status: 204 }),
    );

    await expect(
      apiRequest("/api/leads/1", { method: "DELETE", token: "token" }),
    ).resolves.toBeNull();
  });

  it("uses the first validation detail when the API returns an error", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      response({
        status: 422,
        body: '{"detail":[{"msg":"Email is invalid"}]}',
      }),
    );

    await expect(apiRequest("/api/public/leads")).rejects.toMatchObject({
      name: "ApiError",
      message: "Email is invalid",
      status: 422,
    });
  });

  it("falls back to a generic HTTP error message", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      response({ status: 500, body: "server failure" }),
    );

    await expect(apiRequest("/api/test")).rejects.toEqual(
      new ApiError("Request failed (500).", 500, "server failure"),
    );
  });

  it("reports network failures without leaking the underlying error", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(
      new Error("socket closed"),
    );

    await expect(apiRequest("/api/test")).rejects.toMatchObject({
      name: "ApiError",
      message: "Unable to reach the server.",
      status: 0,
    });
  });
});
