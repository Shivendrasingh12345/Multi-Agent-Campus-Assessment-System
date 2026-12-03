import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import App from "../App";
import { AuthProvider } from "../context/AuthContext";

describe("Frontend Protected Routes & Auth Pages", () => {
  it("redirects unauthenticated users from student dashboard to login", () => {
    render(
      <MemoryRouter initialEntries={["/student/dashboard"]}>
        <AuthProvider>
          <App />
        </AuthProvider>
      </MemoryRouter>
    );
    expect(screen.getByText(/Sign in to your account/i)).toBeInTheDocument();
  });

  it("redirects unauthenticated users from faculty dashboard to login", () => {
    render(
      <MemoryRouter initialEntries={["/faculty/dashboard"]}>
        <AuthProvider>
          <App />
        </AuthProvider>
      </MemoryRouter>
    );
    expect(screen.getByText(/Sign in to your account/i)).toBeInTheDocument();
  });

  it("renders unauthorized page on /unauthorized", () => {
    render(
      <MemoryRouter initialEntries={["/unauthorized"]}>
        <AuthProvider>
          <App />
        </AuthProvider>
      </MemoryRouter>
    );
    expect(screen.getByText(/Unauthorized Access/i)).toBeInTheDocument();
  });

  it("renders 404 page for unknown routes", () => {
    render(
      <MemoryRouter initialEntries={["/does-not-exist"]}>
        <AuthProvider>
          <App />
        </AuthProvider>
      </MemoryRouter>
    );
    expect(screen.getByText(/Page Not Found/i)).toBeInTheDocument();
  });
});
