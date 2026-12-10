import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { vi, describe, it, expect, beforeEach } from "vitest";
import { ThemeProvider } from "@/context/ThemeContext";
import { AuthProvider } from "@/context/AuthContext";
import { AppRoutes } from "@/App";

function renderAtRoute(initialRoute: string) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <AuthProvider>
          <MemoryRouter initialEntries={[initialRoute]}>
            <AppRoutes />
          </MemoryRouter>
        </AuthProvider>
      </ThemeProvider>
    </QueryClientProvider>
  );
}

describe("IntelliDoc AI Frontend Flows", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("renders public landing page hero and CTA buttons", () => {
    renderAtRoute("/");
    expect(screen.getByText(/Your Documents\./i)).toBeInTheDocument();
    expect(screen.getByText(/One Intelligent Conversation\./i)).toBeInTheDocument();
    expect(screen.getAllByText(/Get Started/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/Explore Features/i)).toBeInTheDocument();
  });

  it("redirects unauthenticated dashboard access to auth page", async () => {
    renderAtRoute("/dashboard");
    await waitFor(() => {
      expect(screen.getByText(/Welcome back/i)).toBeInTheDocument();
    });
    expect(screen.getAllByRole("button", { name: /Sign In/i }).length).toBeGreaterThan(0);
  });

  it("switches between Sign In and Create Account tabs and validates password length", async () => {
    renderAtRoute("/auth");
    const createTab = screen.getByRole("button", { name: /Create Account/i });
    fireEvent.click(createTab);

    const nameInput = screen.getByPlaceholderText(/Alex Rivera/i);
    const emailInput = screen.getByPlaceholderText(/you@company\.com/i);
    const passInput = screen.getByPlaceholderText(/At least 8 characters/i);

    fireEvent.change(nameInput, { target: { value: "Test User" } });
    fireEvent.change(emailInput, { target: { value: "test@example.com" } });
    fireEvent.change(passInput, { target: { value: "short" } });

    const submitBtn = screen.getAllByRole("button", { name: /Create Account/i })[1];
    fireEvent.click(submitBtn);

    await waitFor(() => {
      expect(screen.getByText(/Password must be at least 8 characters/i)).toBeInTheDocument();
    });
  });

  it("authenticates user and renders Overview dashboard with real API data", async () => {
    localStorage.setItem("intellidoc_token", "fake-jwt-token");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/api/auth/me")) {
        return new Response(
          JSON.stringify({
            id: 1,
            name: "Dr. Ada Lovelace",
            email: "ada@intellidoc.ai",
            created_at: new Date().toISOString(),
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.includes("/api/analytics/overview")) {
        return new Response(
          JSON.stringify({
            total_documents: 4,
            indexed_documents: 3,
            processing_documents: 1,
            failed_documents: 0,
            total_knowledge_bases: 2,
            total_chunks: 42,
            total_conversations: 1,
            total_questions_asked: 7,
            documents_by_type: [{ file_type: "PDF", count: 3 }],
            documents_by_status: [{ status: "indexed", count: 3 }],
            most_used_knowledge_bases: [],
            recent_activity: [],
            daily_activity: [],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.includes("/api/chat/conversations")) {
        return new Response(JSON.stringify([]), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response("{}", { status: 200 });
    });

    renderAtRoute("/dashboard");

    await waitFor(() => {
      expect(screen.getByText(/Welcome back, Dr\. Ada Lovelace/i)).toBeInTheDocument();
      expect(screen.getByText("42")).toBeInTheDocument();
      expect(screen.getByText("7")).toBeInTheDocument();
    });
  });
});
