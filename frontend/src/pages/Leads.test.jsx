import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import Leads from "./Leads";
import { fetchLeads } from "../services/leads";

vi.mock("../context/AuthContext", () => ({
  useAuth: () => ({ token: "test-token", user: null, logout: vi.fn() }),
}));

vi.mock("../services/leads", () => ({
  fetchLeads: vi.fn(),
}));

const lead = {
  id: 1,
  name: "Jordan Lee",
  email: "jordan@example.com",
  phone: "+15555550100",
  source: "Website",
  status: "New",
  created_at: "2026-01-01T10:00:00Z",
};

function result(overrides = {}) {
  return {
    items: [lead],
    total: 1,
    page: 1,
    page_size: 10,
    pages: 1,
    ...overrides,
  };
}

function renderLeads() {
  return render(
    <MemoryRouter>
      <Leads />
    </MemoryRouter>,
  );
}

describe("Leads", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("loads and renders the lead table", async () => {
    fetchLeads.mockResolvedValue(result());

    renderLeads();

    expect(await screen.findByText("Jordan Lee")).toBeInTheDocument();
    expect(screen.getByText(/1 lead/)).toBeInTheDocument();
    expect(fetchLeads).toHaveBeenCalledWith("test-token", {
      page: 1,
      page_size: 10,
      search: undefined,
      status: undefined,
      source: undefined,
      sort_by: "created_at",
      sort_dir: "desc",
    });
  });

  it("shows empty and error states", async () => {
    fetchLeads.mockResolvedValueOnce(
      result({ items: [], total: 0, pages: 0 }),
    );

    const { unmount } = renderLeads();

    expect(await screen.findByText("No leads found.")).toBeInTheDocument();
    unmount();

    fetchLeads.mockRejectedValue(new Error("Lead service unavailable"));
    renderLeads();

    expect(
      await screen.findByText("Lead service unavailable"),
    ).toBeInTheDocument();
  });

  it("moves to the next page", async () => {
    fetchLeads
      .mockResolvedValueOnce(result({ total: 12, pages: 2 }))
      .mockResolvedValueOnce(
        result({
          items: [{ ...lead, id: 2, name: "Morgan Chen" }],
          total: 12,
          page: 2,
          pages: 2,
        }),
      );

    renderLeads();

    expect(await screen.findByText("Jordan Lee")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));

    expect(await screen.findByText("Morgan Chen")).toBeInTheDocument();
    await waitFor(() =>
      expect(fetchLeads).toHaveBeenLastCalledWith(
        "test-token",
        expect.objectContaining({ page: 2 }),
      ),
    );
  });
});
