import type {
  AnalyticsOverview,
  ChatMessage,
  Citation,
  Conversation,
  ConversationDetail,
  DocumentItem,
  DocumentPreview,
  KnowledgeBase,
  TokenResponse,
  User,
  UserSettings,
} from "@/types";

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/+$/, "");
const TOKEN_KEY = "intellidoc_token";

export function getAuthToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setAuthToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getAuthToken();
  const headers = new Headers(options.headers || {});
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (response.status === 401) {
    setAuthToken(null);
  }

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const data = await response.json();
      if (typeof data?.detail === "string") {
        detail = data.detail;
      } else if (Array.isArray(data?.detail)) {
        detail = data.detail.map((d: { msg?: string }) => d.msg).filter(Boolean).join(", ");
      }
    } catch {
      // ignore non-json error body
    }
    throw new ApiError(detail, response.status);
  }

  return response.json() as Promise<T>;
}

export const authApi = {
  register: (payload: { name: string; email: string; password: string }) =>
    request<TokenResponse>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  login: (payload: { email: string; password: string }) =>
    request<TokenResponse>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  me: () => request<User>("/api/auth/me"),
  updateMe: (payload: { name?: string; email?: string }) =>
    request<User>("/api/auth/me", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
};

export const documentsApi = {
  list: (params?: {
    search?: string;
    file_type?: string;
    status?: string;
    knowledge_base_id?: number;
  }) => {
    const sp = new URLSearchParams();
    if (params?.search) sp.set("search", params.search);
    if (params?.file_type && params.file_type !== "all") sp.set("file_type", params.file_type);
    if (params?.status && params.status !== "all") sp.set("status", params.status);
    if (params?.knowledge_base_id !== undefined) {
      sp.set("knowledge_base_id", String(params.knowledge_base_id));
    }
    const qs = sp.toString();
    return request<DocumentItem[]>(`/api/documents${qs ? `?${qs}` : ""}`);
  },
  upload: (
    files: File[],
    knowledgeBaseId?: number | null,
    onProgress?: (percent: number) => void
  ): Promise<{ documents: DocumentItem[]; message: string }> => {
    return new Promise((resolve, reject) => {
      const formData = new FormData();
      files.forEach((f) => formData.append("files", f));
      if (knowledgeBaseId !== null && knowledgeBaseId !== undefined) {
        formData.append("knowledge_base_id", String(knowledgeBaseId));
      }

      const xhr = new XMLHttpRequest();
      xhr.open("POST", `${API_BASE}/api/documents/upload`);
      const token = getAuthToken();
      if (token) {
        xhr.setRequestHeader("Authorization", `Bearer ${token}`);
      }

      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable && onProgress) {
          onProgress(Math.round((event.loaded / event.total) * 100));
        }
      };

      xhr.onload = () => {
        try {
          const data = JSON.parse(xhr.responseText || "{}");
          if (xhr.status >= 200 && xhr.status < 300) {
            resolve(data);
          } else {
            reject(new ApiError(data?.detail || `Upload failed (${xhr.status})`, xhr.status));
          }
        } catch {
          reject(new ApiError(`Upload failed (${xhr.status})`, xhr.status));
        }
      };
      xhr.onerror = () => reject(new ApiError("Network error during upload.", 0));
      xhr.send(formData);
    });
  },
  preview: (id: number) => request<DocumentPreview>(`/api/documents/${id}/preview`),
  reindex: (id: number) => request<DocumentItem>(`/api/documents/${id}/reindex`, { method: "POST" }),
  delete: (id: number) => request<{ message: string }>(`/api/documents/${id}`, { method: "DELETE" }),
};

export const kbApi = {
  list: () => request<KnowledgeBase[]>("/api/knowledge-bases"),
  create: (payload: { name: string; description: string }) =>
    request<KnowledgeBase>("/api/knowledge-bases", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  update: (id: number, payload: { name?: string; description?: string }) =>
    request<KnowledgeBase>(`/api/knowledge-bases/${id}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  delete: (id: number) => request<{ message: string }>(`/api/knowledge-bases/${id}`, { method: "DELETE" }),
  listDocuments: (id: number) => request<DocumentItem[]>(`/api/knowledge-bases/${id}/documents`),
  addDocuments: (id: number, documentIds: number[]) =>
    request<KnowledgeBase>(`/api/knowledge-bases/${id}/documents`, {
      method: "POST",
      body: JSON.stringify({ document_ids: documentIds }),
    }),
  removeDocument: (kbId: number, docId: number) =>
    request<KnowledgeBase>(`/api/knowledge-bases/${kbId}/documents/${docId}`, { method: "DELETE" }),
};

export interface StreamCallbacks {
  onInit?: (data: { conversation_id: number; user_message: ChatMessage }) => void;
  onStatus?: (data: { node: string; message: string }) => void;
  onCitations?: (citations: Citation[]) => void;
  onToken?: (token: string) => void;
  onDone?: (data: {
    answer: string;
    citations: Citation[];
    metadata: Record<string, unknown>;
    assistant_message?: ChatMessage;
  }) => void;
  onError?: (message: string) => void;
}

export const chatApi = {
  listConversations: (params?: { search?: string; knowledge_base_id?: number }) => {
    const sp = new URLSearchParams();
    if (params?.search) sp.set("search", params.search);
    if (params?.knowledge_base_id !== undefined) {
      sp.set("knowledge_base_id", String(params.knowledge_base_id));
    }
    const qs = sp.toString();
    return request<Conversation[]>(`/api/chat/conversations${qs ? `?${qs}` : ""}`);
  },
  getConversation: (id: number) => request<ConversationDetail>(`/api/chat/conversations/${id}`),
  createConversation: (payload: { title?: string; knowledge_base_id?: number | null }) =>
    request<Conversation>("/api/chat/conversations", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateConversation: (id: number, payload: { title?: string; knowledge_base_id?: number | null }) =>
    request<Conversation>(`/api/chat/conversations/${id}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  deleteConversation: (id: number) =>
    request<{ message: string }>(`/api/chat/conversations/${id}`, { method: "DELETE" }),

  streamChat: async (
    payload: {
      query: string;
      conversation_id?: number | null;
      knowledge_base_id?: number | null;
      document_ids?: number[];
      rag_mode?: "traditional" | "agentic";
      regenerate?: boolean;
    },
    callbacks: StreamCallbacks,
    signal?: AbortSignal
  ) => {
    const token = getAuthToken();
    const response = await fetch(`${API_BASE}/api/chat/stream`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify(payload),
      signal,
    });

    if (!response.ok) {
      let detail = `Chat request failed (${response.status})`;
      try {
        const err = await response.json();
        if (err?.detail) detail = err.detail;
      } catch {
        // ignore
      }
      throw new ApiError(detail, response.status);
    }

    const reader = response.body?.getReader();
    if (!reader) {
      throw new Error("Streaming response body is unavailable.");
    }

    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop() || "";

      for (const line of lines) {
        const trimmed = line.trim();
        if (!trimmed.startsWith("data:")) continue;
        const jsonStr = trimmed.slice(5).trim();
        if (!jsonStr) continue;
        try {
          const event = JSON.parse(jsonStr);
          if (event.type === "init") callbacks.onInit?.(event);
          else if (event.type === "status") callbacks.onStatus?.(event);
          else if (event.type === "citations") callbacks.onCitations?.(event.citations || []);
          else if (event.type === "token") callbacks.onToken?.(event.token || "");
          else if (event.type === "done") callbacks.onDone?.(event);
          else if (event.type === "error") callbacks.onError?.(event.detail || "Generation failed.");
        } catch {
          // ignore malformed SSE chunk
        }
      }
    }
  },
};

export const analyticsApi = {
  overview: () => request<AnalyticsOverview>("/api/analytics/overview"),
};

export const settingsApi = {
  get: (refreshModels = false) =>
    request<UserSettings>(`/api/settings${refreshModels ? "?refresh_models=true" : ""}`),
  update: (payload: Partial<UserSettings>) =>
    request<UserSettings>("/api/settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
};
