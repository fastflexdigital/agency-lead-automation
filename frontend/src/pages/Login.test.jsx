import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import Login from "./Login";
import { useAuth } from "../context/AuthContext";

vi.mock("../context/AuthContext", () => ({
  useAuth: vi.fn(),
}));

function renderLogin() {
  return render(
    <MemoryRouter initialEntries={["/login"]}>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/" element={<div>Dashboard page</div>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("Login", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("submits normalized credentials and navigates after login", async () => {
    const login = vi.fn().mockResolvedValue({ email: "staff@example.com" });
    useAuth.mockReturnValue({
      login,
      isAuthenticated: false,
      loading: false,
    });

    renderLogin();

    fireEvent.change(screen.getByLabelText("Email"), {
      target: { value: "  staff@example.com  " },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "secret" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() =>
      expect(login).toHaveBeenCalledWith("staff@example.com", "secret"),
    );
    expect(await screen.findByText("Dashboard page")).toBeInTheDocument();
  });

  it("shows login errors and keeps the form available", async () => {
    const login = vi.fn().mockRejectedValue(new Error("Invalid credentials"));
    useAuth.mockReturnValue({
      login,
      isAuthenticated: false,
      loading: false,
    });

    renderLogin();

    fireEvent.change(screen.getByLabelText("Email"), {
      target: { value: "staff@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "wrong" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByText("Invalid credentials")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sign in" })).toBeEnabled();
  });

  it("redirects already-authenticated users", () => {
    useAuth.mockReturnValue({
      login: vi.fn(),
      isAuthenticated: true,
      loading: false,
    });

    renderLogin();

    expect(screen.getByText("Dashboard page")).toBeInTheDocument();
  });
});
