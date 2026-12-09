import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  acceptAIReplySuggestion,
  fetchAIReplySuggestions,
  generateAIReplySuggestion,
  rejectAIReplySuggestion,
  updateAIReplySuggestion,
} from "./aiReplies";
import { apiRequest } from "./api";

vi.mock("./api", () => ({
  apiRequest: vi.fn(),
}));

describe("AI reply services", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiRequest.mockResolvedValue({});
  });

  it("fetches paginated reply suggestions", async () => {
    await fetchAIReplySuggestions("token", 7, { page: 3, pageSize: 10 });

    expect(apiRequest).toHaveBeenCalledWith(
      "/api/leads/7/ai-reply-suggestions?page=3&page_size=10",
      { token: "token" },
    );
  });

  it("generates and edits reply suggestions", async () => {
    await generateAIReplySuggestion("token", 7);
    await updateAIReplySuggestion("token", 4, "Edited draft");

    expect(apiRequest).toHaveBeenNthCalledWith(
      1,
      "/api/leads/7/ai-reply-suggestions",
      { method: "POST", token: "token" },
    );
    expect(apiRequest).toHaveBeenNthCalledWith(
      2,
      "/api/ai-reply-suggestions/4",
      {
        method: "PATCH",
        token: "token",
        body: { draft_text: "Edited draft" },
      },
    );
  });

  it("accepts with or without an edited draft and rejects", async () => {
    await acceptAIReplySuggestion("token", 4);
    await acceptAIReplySuggestion("token", 4, "Final text");
    await rejectAIReplySuggestion("token", 5);

    expect(apiRequest).toHaveBeenNthCalledWith(
      1,
      "/api/ai-reply-suggestions/4/accept",
      { method: "POST", token: "token", body: undefined },
    );
    expect(apiRequest).toHaveBeenNthCalledWith(
      2,
      "/api/ai-reply-suggestions/4/accept",
      {
        method: "POST",
        token: "token",
        body: { draft_text: "Final text" },
      },
    );
    expect(apiRequest).toHaveBeenNthCalledWith(
      3,
      "/api/ai-reply-suggestions/5/reject",
      { method: "POST", token: "token" },
    );
  });
});
