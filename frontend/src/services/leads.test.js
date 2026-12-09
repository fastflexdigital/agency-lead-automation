import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  deleteLead,
  fetchDashboardStats,
  fetchLead,
  fetchLeads,
  updateLead,
} from "./leads";
import { apiRequest } from "./api";

vi.mock("./api", () => ({
  apiRequest: vi.fn(),
}));

describe("lead services", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiRequest.mockResolvedValue({});
  });

  it("builds lead list query strings and omits empty values", async () => {
    await fetchLeads("token", {
      page: 2,
      search: "",
      status: "New",
      source: null,
      sort_by: "name",
    });

    expect(apiRequest).toHaveBeenCalledWith(
      "/api/leads?page=2&status=New&sort_by=name",
      { token: "token" },
    );
  });

  it("omits the query string when no filters are provided", async () => {
    await fetchLeads("token");

    expect(apiRequest).toHaveBeenCalledWith("/api/leads", {
      token: "token",
    });
  });

  it("fetches, updates, and deletes a single lead", async () => {
    await fetchLead("token", 7);
    await updateLead("token", 7, { status: "Qualified" });
    await deleteLead("token", 7);

    expect(apiRequest).toHaveBeenNthCalledWith(1, "/api/leads/7", {
      token: "token",
    });
    expect(apiRequest).toHaveBeenNthCalledWith(2, "/api/leads/7", {
      method: "PATCH",
      body: { status: "Qualified" },
      token: "token",
    });
    expect(apiRequest).toHaveBeenNthCalledWith(3, "/api/leads/7", {
      method: "DELETE",
      token: "token",
    });
  });

  it("fetches dashboard stats", async () => {
    await fetchDashboardStats("token");

    expect(apiRequest).toHaveBeenCalledWith("/api/dashboard/stats", {
      token: "token",
    });
  });
});
