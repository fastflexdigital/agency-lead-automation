import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import AISuggestedReplyPanel from "./AISuggestedReplyPanel";
import {
  acceptAIReplySuggestion,
  fetchAIReplySuggestions,
  generateAIReplySuggestion,
  rejectAIReplySuggestion,
  updateAIReplySuggestion,
} from "../services/aiReplies";

vi.mock("../services/aiReplies", () => ({
  acceptAIReplySuggestion: vi.fn(),
  fetchAIReplySuggestions: vi.fn(),
  generateAIReplySuggestion: vi.fn(),
  rejectAIReplySuggestion: vi.fn(),
  updateAIReplySuggestion: vi.fn(),
}));

function makeReply(overrides) {
  return {
    id: 1,
    lead_id: 1,
    generated_text: "Original AI reply",
    draft_text: "Original AI reply",
    model_name: "gemini-test",
    prompt_version: "m6-reply-v1",
    review_status: "Pending",
    reviewed_by_user_id: null,
    reviewed_at: null,
    created_at: "2026-01-01T10:00:00Z",
    updated_at: "2026-01-01T10:00:00Z",
    ...overrides,
  };
}

function renderPanel() {
  return render(<AISuggestedReplyPanel token="test-token" leadId="1" />);
}

describe("AISuggestedReplyPanel", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    fetchAIReplySuggestions.mockResolvedValue({ items: [] });
  });

  it("generates a draft without sending anything automatically", async () => {
    generateAIReplySuggestion.mockResolvedValue(
      makeReply({ id: 7, draft_text: "Generated reply" }),
    );

    renderPanel();

    expect(
      await screen.findByText(/Nothing is sent automatically/i),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Generate reply" }));

    expect(await screen.findByLabelText("Reply draft 7")).toHaveValue(
      "Generated reply",
    );
    expect(
      screen.queryByRole("button", { name: /^Send/i }),
    ).not.toBeInTheDocument();
    expect(acceptAIReplySuggestion).not.toHaveBeenCalled();
    expect(rejectAIReplySuggestion).not.toHaveBeenCalled();
  });

  it("accepts a human-edited draft", async () => {
    fetchAIReplySuggestions.mockResolvedValue({ items: [makeReply()] });
    acceptAIReplySuggestion.mockResolvedValue(
      makeReply({
        review_status: "Accepted",
        draft_text: "Edited final reply",
        reviewed_at: "2026-01-03T10:00:00Z",
      }),
    );

    renderPanel();

    const editor = await screen.findByLabelText("Reply draft 1");
    fireEvent.change(editor, { target: { value: "Edited final reply" } });
    fireEvent.click(
      screen.getByRole("button", {
        name: "Accept AI reply suggestion 1",
      }),
    );

    await waitFor(() => {
      expect(screen.getByText("Accepted")).toBeInTheDocument();
    });
    expect(acceptAIReplySuggestion).toHaveBeenCalledWith(
      "test-token",
      1,
      "Edited final reply",
    );
    expect(screen.getByText("Edited final reply")).toBeInTheDocument();
    expect(screen.queryByLabelText("Reply draft 1")).not.toBeInTheDocument();
  });

  it("saves edits without reviewing the draft", async () => {
    fetchAIReplySuggestions.mockResolvedValue({ items: [makeReply()] });
    updateAIReplySuggestion.mockResolvedValue(
      makeReply({ draft_text: "Saved draft" }),
    );

    renderPanel();

    const editor = await screen.findByLabelText("Reply draft 1");
    fireEvent.change(editor, { target: { value: "Saved draft" } });
    fireEvent.click(
      screen.getByRole("button", {
        name: "Save AI reply suggestion 1",
      }),
    );

    await waitFor(() => {
      expect(updateAIReplySuggestion).toHaveBeenCalledWith(
        "test-token",
        1,
        "Saved draft",
      );
    });
    expect(screen.getByLabelText("Reply draft 1")).toHaveValue("Saved draft");
    expect(screen.getByText("Pending")).toBeInTheDocument();
    expect(acceptAIReplySuggestion).not.toHaveBeenCalled();
  });

  it("rejects a draft without sending it", async () => {
    fetchAIReplySuggestions.mockResolvedValue({ items: [makeReply()] });
    rejectAIReplySuggestion.mockResolvedValue(
      makeReply({
        review_status: "Rejected",
        reviewed_at: "2026-01-03T10:00:00Z",
      }),
    );

    renderPanel();

    await screen.findByLabelText("Reply draft 1");
    fireEvent.click(
      screen.getByRole("button", {
        name: "Reject AI reply suggestion 1",
      }),
    );

    await waitFor(() => {
      expect(screen.getByText("Rejected")).toBeInTheDocument();
    });
    expect(rejectAIReplySuggestion).toHaveBeenCalledWith("test-token", 1);
    expect(acceptAIReplySuggestion).not.toHaveBeenCalled();
  });

  it("navigates to older reply drafts", async () => {
    fetchAIReplySuggestions.mockImplementation(
      (token, leadId, options = {}) => {
        const page = options.page || 1;
        return Promise.resolve({
          items:
            page === 2
              ? [makeReply({ id: 2, draft_text: "Older reply draft" })]
              : [makeReply({ id: 1 })],
          total: 11,
          page,
          page_size: 10,
          pages: 2,
        });
      },
    );

    renderPanel();

    await screen.findByLabelText("Reply draft 1");
    fireEvent.click(
      screen.getByRole("button", { name: "Next reply page" }),
    );

    expect(await screen.findByLabelText("Reply draft 2")).toHaveValue(
      "Older reply draft",
    );
    expect(screen.getByText("Page 2 of 2")).toBeInTheDocument();
    expect(fetchAIReplySuggestions).toHaveBeenCalledWith("test-token", "1", {
      page: 2,
      pageSize: 10,
    });
  });
});
