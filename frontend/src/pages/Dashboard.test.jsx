import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import Dashboard from "./Dashboard";
import { fetchDashboardStats, fetchLeads } from "../services/leads";

vi.mock("../context/AuthContext", () => ({
  useAuth: () => ({ token: "test-token", user: null, logout: vi.fn() }),
}));

vi.mock("../services/leads", () => ({
  fetchDashboardStats: vi.fn(),
  fetchLeads: vi.fn(),
}));

const stats = {
  total_leads: 12,
  new: 3,
  contacted: 2,
  qualified: 4,
  converted: 2,
  lost: 1,
  by_source: [{ source: "Website", count: 8 }],
  leads_over_time: [{ date: "2026-01-01", count: 2 }],
};

const recent = {
  items: [
    {
      id: 1,
      name: "Jordan Lee",
      email: "jordan@example.com",
      phone: "+15555550100",
      source: "Website",
      status: "New",
      created_at: "2026-01-01T10:00:00Z",
    },
  ],
  total: 1,
  page: 1,
  page_size: 5,
  pages: 1,
};

function renderDashboard() {
  return render(
    <MemoryRouter>
      <Dashboard />
    </MemoryRouter>,
  );
}

describe("Dashboard", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders dashboard metrics and recent leads", async () => {
    fetchDashboardStats.mockResolvedValue(stats);
    fetchLeads.mockResolvedValue(recent);

    renderDashboard();

    expect(await screen.findByText("Jordan Lee")).toBeInTheDocument();
    expect(screen.getByText("12")).toBeInTheDocument();
    expect(screen.getByTitle("Website")).toHaveTextContent("Website");
    expect(fetchLeads).toHaveBeenCalledWith("test-token", {
      page: 1,
      page_size: 5,
      sort_by: "created_at",
      sort_dir: "desc",
    });
  });

  it("shows a dashboard error", async () => {
    fetchDashboardStats.mockRejectedValue(new Error("Stats unavailable"));
    fetchLeads.mockResolvedValue(recent);

    renderDashboard();

    expect(await screen.findByText("Stats unavailable")).toBeInTheDocument();
  });
});
