import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import LeadDetails from "./LeadDetails";
import { fetchAIReplySuggestions } from "../services/aiReplies";
import {
  acceptAISuggestion,
  fetchAISuggestions,
  generateAISuggestion,
  rejectAISuggestion,
} from "../services/aiSuggestions";
import { deleteLead, fetchLead, updateLead } from "../services/leads";

vi.mock("../context/AuthContext", () => ({
  useAuth: () => ({ token: "test-token", user: null, logout: vi.fn() }),
}));

vi.mock("../services/leads", () => ({
  deleteLead: vi.fn(),
  fetchLead: vi.fn(),
  updateLead: vi.fn(),
}));

vi.mock("../services/aiSuggestions", () => ({
  acceptAISuggestion: vi.fn(),
  fetchAISuggestions: vi.fn(),
  generateAISuggestion: vi.fn(),
  rejectAISuggestion: vi.fn(),
}));

vi.mock("../services/aiReplies", () => ({
  acceptAIReplySuggestion: vi.fn(),
  fetchAIReplySuggestions: vi.fn(),
  generateAIReplySuggestion: vi.fn(),
  rejectAIReplySuggestion: vi.fn(),
  updateAIReplySuggestion: vi.fn(),
}));

const lead = {
  id: 1,
  name: "Jordan Lee",
  email: "jordan@example.com",
  phone: "+15555550100",
  status: "New",
  company: "Acme Co",
  source: "Website",
  message: "Need help with our campaign.",
  lost_reason: null,
  created_at: "2026-01-01T10:00:00Z",
  updated_at: "2026-01-01T10:00:00Z",
};

function makeSuggestion(overrides) {
  return {
    id: 1,
    lead_id: 1,
    category: "New",
    summary: "Older summary",
    model_name: "gemini-test",
    review_status: "Pending",
    reviewed_by_user_id: null,
    reviewed_at: null,
    created_at: "2026-01-01T10:00:00Z",
    ...overrides,
  };
}

function renderLeadDetails() {
  return render(
    <MemoryRouter initialEntries={["/leads/1"]}>
      <Routes>
        <Route path="/leads/:id" element={<LeadDetails />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("LeadDetails AI suggestions", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    fetchLead.mockResolvedValue(lead);
    fetchAISuggestions.mockResolvedValue({ items: [] });
    fetchAIReplySuggestions.mockResolvedValue({ items: [] });
    updateLead.mockResolvedValue(lead);
    deleteLead.mockResolvedValue(undefined);
  });

  it("renders every suggestion in newest-first order", async () => {
    const newer = makeSuggestion({
      id: 2,
      category: "Qualified",
      summary: "Newer summary",
      created_at: "2026-01-02T10:00:00Z",
    });
    const older = makeSuggestion({ id: 1 });
    fetchAISuggestions.mockResolvedValue({ items: [newer, older] });

    renderLeadDetails();

    expect(await screen.findByText("Newer summary")).toBeInTheDocument();
    expect(screen.getByText("Older summary")).toBeInTheDocument();
    const cards = screen.getAllByTestId(/^ai-suggestion-/);
    expect(cards.map((card) => card.getAttribute("data-testid"))).toEqual([
      "ai-suggestion-2",
      "ai-suggestion-1",
    ]);
  });

  it("keeps an older pending suggestion reviewable after generating a newer one", async () => {
    const older = makeSuggestion({ id: 1 });
    const newer = makeSuggestion({
      id: 2,
      category: "Qualified",
      summary: "Newer summary",
      created_at: "2026-01-02T10:00:00Z",
    });
    fetchAISuggestions.mockResolvedValue({ items: [older] });
    generateAISuggestion.mockResolvedValue(newer);
    acceptAISuggestion.mockResolvedValue(
      makeSuggestion({
        id: 1,
        review_status: "Accepted",
        reviewed_at: "2026-01-03T10:00:00Z",
      }),
    );

    renderLeadDetails();

    const olderCard = await screen.findByTestId("ai-suggestion-1");
    fireEvent.click(screen.getByRole("button", { name: "Generate new" }));
    const newerCard = await screen.findByTestId("ai-suggestion-2");

    fireEvent.click(
      within(olderCard).getByRole("button", {
        name: "Accept AI suggestion 1",
      }),
    );

    await waitFor(() => {
      expect(olderCard).toHaveTextContent("Accepted");
    });
    expect(acceptAISuggestion).toHaveBeenCalledWith("test-token", 1);
    expect(within(newerCard).getByText("Pending")).toBeInTheDocument();
    expect(
      within(newerCard).getByRole("button", {
        name: "Accept AI suggestion 2",
      }),
    ).toBeInTheDocument();
  });

  it("navigates to and reviews a suggestion on an older page", async () => {
    const firstPageSuggestion = makeSuggestion({
      id: 11,
      summary: "Newest page suggestion",
    });
    const olderSuggestion = makeSuggestion({
      id: 1,
      summary: "Oldest pending suggestion",
      created_at: "2025-12-01T10:00:00Z",
    });
    fetchAISuggestions.mockImplementation((token, leadId, options = {}) => {
      const page = options.page || 1;
      return Promise.resolve({
        items: page === 2 ? [olderSuggestion] : [firstPageSuggestion],
        total: 11,
        page,
        page_size: 10,
        pages: 2,
      });
    });
    acceptAISuggestion.mockResolvedValue(
      makeSuggestion({
        id: 1,
        summary: "Oldest pending suggestion",
        review_status: "Accepted",
        reviewed_at: "2026-01-03T10:00:00Z",
      }),
    );

    renderLeadDetails();

    expect(
      await screen.findByText("Newest page suggestion"),
    ).toBeInTheDocument();
    expect(screen.getByText("Page 1 of 2")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Next page" }));

    const olderCard = await screen.findByTestId("ai-suggestion-1");
    expect(
      within(olderCard).getByText("Oldest pending suggestion"),
    ).toBeInTheDocument();
    expect(
      screen.queryByText("Newest page suggestion"),
    ).not.toBeInTheDocument();
    expect(screen.getByText("Page 2 of 2")).toBeInTheDocument();
    expect(fetchAISuggestions).toHaveBeenCalledWith("test-token", "1", {
      page: 2,
      pageSize: 10,
    });

    fireEvent.click(
      within(olderCard).getByRole("button", {
        name: "Accept AI suggestion 1",
      }),
    );

    await waitFor(() => {
      expect(olderCard).toHaveTextContent("Accepted");
    });
    expect(acceptAISuggestion).toHaveBeenCalledWith("test-token", 1);
    expect(screen.getByText("Page 2 of 2")).toBeInTheDocument();
  });

  it("only disables actions for the suggestion currently being reviewed", async () => {
    const older = makeSuggestion({ id: 1 });
    const newer = makeSuggestion({
      id: 2,
      category: "Qualified",
      summary: "Newer summary",
    });
    fetchAISuggestions.mockResolvedValue({ items: [newer, older] });
    let resolveAccept;
    acceptAISuggestion.mockReturnValue(
      new Promise((resolve) => {
        resolveAccept = resolve;
      }),
    );

    renderLeadDetails();

    const olderCard = await screen.findByTestId("ai-suggestion-1");
    const newerCard = screen.getByTestId("ai-suggestion-2");
    const newerAccept = within(newerCard).getByRole("button", {
      name: "Accept AI suggestion 2",
    });

    fireEvent.click(
      within(olderCard).getByRole("button", {
        name: "Accept AI suggestion 1",
      }),
    );

    await waitFor(() => {
      expect(
        within(olderCard).getByRole("button", {
          name: "Accept AI suggestion 1",
        }),
      ).toBeDisabled();
    });
    expect(newerAccept).toBeEnabled();

    resolveAccept(
      makeSuggestion({
        id: 1,
        review_status: "Accepted",
        reviewed_at: "2026-01-03T10:00:00Z",
      }),
    );

    await waitFor(() => {
      expect(olderCard).toHaveTextContent("Accepted");
    });
    expect(rejectAISuggestion).not.toHaveBeenCalled();
  });
});
