import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider, useAuth } from "./AuthContext";
import {
  clearStoredToken,
  fetchCurrentUser,
  getStoredToken,
  login as loginRequest,
} from "../services/auth";

vi.mock("../services/auth", () => ({
  clearStoredToken: vi.fn(),
  fetchCurrentUser: vi.fn(),
  getStoredToken: vi.fn(),
  login: vi.fn(),
  setStoredToken: vi.fn(),
}));

function Probe() {
  const { user, loading, isAuthenticated, login, logout } = useAuth();

  return (
    <div>
      <span data-testid="loading">{String(loading)}</span>
      <span data-testid="authenticated">{String(isAuthenticated)}</span>
      <span data-testid="user">{user?.email || "none"}</span>
      <button type="button" onClick={() => login("staff@example.com", "pw")}>
        Login
      </button>
      <button type="button" onClick={logout}>
        Logout
      </button>
    </div>
  );
}

function renderProvider() {
  return render(
    <AuthProvider>
      <Probe />
    </AuthProvider>,
  );
}

describe("AuthProvider", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    getStoredToken.mockReturnValue(null);
  });

  it("finishes loading when no token is stored", async () => {
    renderProvider();

    await waitFor(() =>
      expect(screen.getByTestId("loading")).toHaveTextContent("false"),
    );
    expect(screen.getByTestId("authenticated")).toHaveTextContent("false");
    expect(fetchCurrentUser).not.toHaveBeenCalled();
  });

  it("restores a session from a stored token", async () => {
    getStoredToken.mockReturnValue("stored-token");
    fetchCurrentUser.mockResolvedValue({ email: "staff@example.com" });

    renderProvider();

    await waitFor(() =>
      expect(screen.getByTestId("authenticated")).toHaveTextContent("true"),
    );
    expect(fetchCurrentUser).toHaveBeenCalledWith("stored-token");
    expect(screen.getByTestId("user")).toHaveTextContent(
      "staff@example.com",
    );
  });

  it("clears an invalid stored session", async () => {
    getStoredToken.mockReturnValue("expired-token");
    fetchCurrentUser.mockRejectedValue(new Error("expired"));

    renderProvider();

    await waitFor(() =>
      expect(screen.getByTestId("loading")).toHaveTextContent("false"),
    );
    expect(clearStoredToken).toHaveBeenCalled();
    expect(screen.getByTestId("authenticated")).toHaveTextContent("false");
  });

  it("logs in and loads the current user", async () => {
    loginRequest.mockResolvedValue({ access_token: "new-token" });
    fetchCurrentUser.mockResolvedValue({ email: "staff@example.com" });

    renderProvider();

    await waitFor(() =>
      expect(screen.getByTestId("loading")).toHaveTextContent("false"),
    );
    fireEvent.click(screen.getByRole("button", { name: "Login" }));

    await waitFor(() =>
      expect(screen.getByTestId("authenticated")).toHaveTextContent("true"),
    );
    expect(loginRequest).toHaveBeenCalledWith("staff@example.com", "pw");
    expect(fetchCurrentUser).toHaveBeenCalledWith("new-token");
  });

  it("logs out and clears the stored token", async () => {
    getStoredToken.mockReturnValue("stored-token");
    fetchCurrentUser.mockResolvedValue({ email: "staff@example.com" });

    renderProvider();

    await waitFor(() =>
      expect(screen.getByTestId("authenticated")).toHaveTextContent("true"),
    );
    fireEvent.click(screen.getByRole("button", { name: "Logout" }));

    await waitFor(() =>
      expect(screen.getByTestId("authenticated")).toHaveTextContent("false"),
    );
    expect(clearStoredToken).toHaveBeenCalled();
  });
});
