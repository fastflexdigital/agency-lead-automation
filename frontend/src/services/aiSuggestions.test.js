import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  acceptAISuggestion,
  fetchAISuggestions,
  generateAISuggestion,
  rejectAISuggestion,
} from "./aiSuggestions";
import { apiRequest } from "./api";

vi.mock("./api", () => ({
  apiRequest: vi.fn(),
}));

describe("AI suggestion services", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiRequest.mockResolvedValue({});
  });

  it("fetches paginated suggestions", async () => {
    await fetchAISuggestions("token", 7, { page: 2, pageSize: 5 });

    expect(apiRequest).toHaveBeenCalledWith(
      "/api/leads/7/ai-suggestions?page=2&page_size=5",
      { token: "token" },
    );
  });

  it("generates and reviews suggestions", async () => {
    await generateAISuggestion("token", 7);
    await acceptAISuggestion("token", 3);
    await rejectAISuggestion("token", 4);

    expect(apiRequest).toHaveBeenNthCalledWith(
      1,
      "/api/leads/7/ai-suggestions",
      { method: "POST", token: "token" },
    );
    expect(apiRequest).toHaveBeenNthCalledWith(
      2,
      "/api/ai-suggestions/3/accept",
      { method: "POST", token: "token" },
    );
    expect(apiRequest).toHaveBeenNthCalledWith(
      3,
      "/api/ai-suggestions/4/reject",
      { method: "POST", token: "token" },
    );
  });
});
