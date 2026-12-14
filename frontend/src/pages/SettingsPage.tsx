import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  CheckCircle2,
  Cpu,
  Database,
  KeyRound,
  Loader2,
  Palette,
  RefreshCw,
  Save,
  User as UserIcon,
} from "lucide-react";
import { Badge, Button, Card, Input } from "@/components/ui";
import { useAuth } from "@/context/AuthContext";
import { useTheme } from "@/context/ThemeContext";
import { authApi, settingsApi } from "@/services/api";

export const SettingsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { user, refreshUser } = useAuth();
  const { theme, setTheme } = useTheme();

  const { data: settings, isLoading } = useQuery({
    queryKey: ["settings"],
    queryFn: () => settingsApi.get(false),
  });

  // Profile form state
  const [profileName, setProfileName] = useState(user?.name || "");
  const [profileEmail, setProfileEmail] = useState(user?.email || "");
  const [profileMsg, setProfileMsg] = useState<string | null>(null);

  // AI & Retrieval state
  const [selectedModel, setSelectedModel] = useState("google/gemini-3.5-flash-lite");
  const [ragMode, setRagMode] = useState<"agentic" | "traditional">("agentic");
  const [temperature, setTemperature] = useState(0.2);
  const [maxTokens, setMaxTokens] = useState(2048);
  const [chunkSize, setChunkSize] = useState(1000);
  const [chunkOverlap, setChunkOverlap] = useState(200);
  const [topK, setTopK] = useState(5);
  const [retrievalStrategy, setRetrievalStrategy] = useState<"similarity" | "mmr">("similarity");
  const [settingsMsg, setSettingsMsg] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  useEffect(() => {
    if (user) {
      setProfileName(user.name);
      setProfileEmail(user.email);
    }
  }, [user]);

  useEffect(() => {
    if (settings) {
      setSelectedModel(settings.selected_model);
      setRagMode(settings.rag_mode);
      setTemperature(settings.temperature);
      setMaxTokens(settings.max_tokens);
      setChunkSize(settings.chunk_size);
      setChunkOverlap(settings.chunk_overlap);
      setTopK(settings.top_k);
      setRetrievalStrategy(settings.retrieval_strategy);
    }
  }, [settings]);

  const profileMutation = useMutation({
    mutationFn: () => authApi.updateMe({ name: profileName.trim(), email: profileEmail.trim() }),
    onSuccess: async () => {
      await refreshUser();
      setProfileMsg("Profile updated successfully.");
    },
    onError: (err) => {
      setProfileMsg(err instanceof Error ? err.message : "Failed to update profile.");
    },
  });

  const saveSettingsMutation = useMutation({
    mutationFn: () =>
      settingsApi.update({
        selected_model: selectedModel,
        rag_mode: ragMode,
        temperature,
        max_tokens: maxTokens,
        chunk_size: chunkSize,
        chunk_overlap: chunkOverlap,
        top_k: topK,
        retrieval_strategy: retrievalStrategy,
        theme,
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(["settings"], updated);
      setSettingsMsg({ type: "ok", text: "AI & retrieval configuration saved." });
    },
    onError: (err) => {
      setSettingsMsg({
        type: "err",
        text: err instanceof Error ? err.message : "Failed to save settings.",
      });
    },
  });

  const refreshModelsMutation = useMutation({
    mutationFn: () => settingsApi.get(true),
    onSuccess: (updated) => {
      queryClient.setQueryData(["settings"], updated);
    },
  });

  if (isLoading) {
    return (
      <div className="flex h-64 items-center justify-center gap-2 text-sm text-muted-foreground">
        <Loader2 className="h-5 w-5 animate-spin text-indigo-500" />
        <span>Loading settings...</span>
      </div>
    );
  }

  const renderProviderBadge = () => {
    const status = settings?.provider_status || "missing_key";
    if (status === "connected") return <Badge variant="success">Connected</Badge>;
    if (status === "invalid_key") return <Badge variant="error">Invalid API Key</Badge>;
    if (status === "missing_key") return <Badge variant="warning">API Key Missing</Badge>;
    return <Badge variant="warning">{status}</Badge>;
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6 p-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Settings</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Manage your profile, OpenRouter LLM selection, chunking parameters, and appearance.
        </p>
      </div>

      {/* Profile Section */}
      <Card className="p-6 space-y-4">
        <div className="flex items-center gap-2.5 border-b border-border pb-3">
          <UserIcon className="h-4 w-4 text-indigo-500" />
          <h2 className="text-sm font-semibold">Profile Information</h2>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            setProfileMsg(null);
            profileMutation.mutate();
          }}
          className="grid gap-4 sm:grid-cols-2"
        >
          <div>
            <label className="mb-1.5 block text-xs font-medium">Full Name</label>
            <Input value={profileName} onChange={(e) => setProfileName(e.target.value)} required />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium">Email Address</label>
            <Input
              type="email"
              value={profileEmail}
              onChange={(e) => setProfileEmail(e.target.value)}
              required
            />
          </div>
          <div className="sm:col-span-2 flex items-center justify-between">
            <span className="text-xs text-muted-foreground">{profileMsg || ""}</span>
            <Button type="submit" size="sm" loading={profileMutation.isPending}>
              <Save className="h-3.5 w-3.5" />
              Save Profile
            </Button>
          </div>
        </form>
      </Card>

      {/* AI Configuration */}
      <Card className="p-6 space-y-5">
        <div className="flex items-center justify-between border-b border-border pb-3">
          <div className="flex items-center gap-2.5">
            <Cpu className="h-4 w-4 text-indigo-500" />
            <h2 className="text-sm font-semibold">AI Configuration (OpenRouter)</h2>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            loading={refreshModelsMutation.isPending}
            onClick={() => refreshModelsMutation.mutate()}
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh Models
          </Button>
        </div>

        <div className="grid gap-5 sm:grid-cols-2">
          <div>
            <label className="mb-1.5 block text-xs font-medium">OpenRouter Model</label>
            <select
              value={selectedModel}
              onChange={(e) => setSelectedModel(e.target.value)}
              className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
            >
              {(settings?.available_models || []).map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name} ({m.id})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium">Default RAG Mode</label>
            <select
              value={ragMode}
              onChange={(e) => setRagMode(e.target.value as "agentic" | "traditional")}
              className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
            >
              <option value="agentic">Agentic RAG (LangGraph 8-Node Workflow)</option>
              <option value="traditional">Traditional RAG (Single-Pass Retrieval)</option>
            </select>
          </div>

          <div>
            <div className="mb-1.5 flex justify-between text-xs font-medium">
              <span>Temperature</span>
              <span className="font-mono text-indigo-500">{temperature}</span>
            </div>
            <input
              type="range"
              min="0"
              max="1.2"
              step="0.1"
              value={temperature}
              onChange={(e) => setTemperature(parseFloat(e.target.value))}
              className="w-full accent-indigo-600"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium">Max Output Tokens</label>
            <Input
              type="number"
              min={128}
              max={16384}
              value={maxTokens}
              onChange={(e) => setMaxTokens(Number(e.target.value))}
            />
          </div>
        </div>
      </Card>

      {/* Retrieval & Chunking Configuration */}
      <Card className="p-6 space-y-5">
        <div className="flex items-center gap-2.5 border-b border-border pb-3">
          <Database className="h-4 w-4 text-indigo-500" />
          <h2 className="text-sm font-semibold">Retrieval &amp; Chunking</h2>
        </div>

        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <label className="mb-1.5 block text-xs font-medium">Chunk Size (chars)</label>
            <Input
              type="number"
              min={200}
              max={4000}
              value={chunkSize}
              onChange={(e) => setChunkSize(Number(e.target.value))}
            />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium">Chunk Overlap (chars)</label>
            <Input
              type="number"
              min={0}
              max={1000}
              value={chunkOverlap}
              onChange={(e) => setChunkOverlap(Number(e.target.value))}
            />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium">Top-K Chunks</label>
            <Input
              type="number"
              min={1}
              max={20}
              value={topK}
              onChange={(e) => setTopK(Number(e.target.value))}
            />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium">Retrieval Strategy</label>
            <select
              value={retrievalStrategy}
              onChange={(e) => setRetrievalStrategy(e.target.value as "similarity" | "mmr")}
              className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
            >
              <option value="similarity">Cosine Similarity</option>
              <option value="mmr">MMR (Diverse)</option>
            </select>
          </div>
        </div>
      </Card>

      {/* Appearance & API Status */}
      <div className="grid gap-6 md:grid-cols-2">
        <Card className="p-6 space-y-4">
          <div className="flex items-center gap-2.5 border-b border-border pb-3">
            <Palette className="h-4 w-4 text-indigo-500" />
            <h2 className="text-sm font-semibold">Appearance</h2>
          </div>
          <div className="grid grid-cols-3 gap-2">
            {(["light", "dark", "system"] as const).map((mode) => (
              <button
                key={mode}
                type="button"
                onClick={() => setTheme(mode)}
                className={`rounded-xl border py-2.5 text-xs font-medium capitalize transition-colors ${
                  theme === mode
                    ? "border-indigo-500 bg-indigo-500/10 text-indigo-500"
                    : "border-border hover:bg-muted"
                }`}
              >
                {mode}
              </button>
            ))}
          </div>
        </Card>

        <Card className="p-6 space-y-4">
          <div className="flex items-center justify-between border-b border-border pb-3">
            <div className="flex items-center gap-2.5">
              <KeyRound className="h-4 w-4 text-indigo-500" />
              <h2 className="text-sm font-semibold">API Provider Status</h2>
            </div>
            {renderProviderBadge()}
          </div>
          <div className="space-y-2 text-xs text-muted-foreground">
            <p>
              Provider: <span className="font-medium text-foreground">OpenRouter API</span>
            </p>
            <p>
              Embeddings:{" "}
              <span className="font-medium text-foreground">
                Local Hugging Face Sentence Transformers
              </span>
            </p>
            {!settings?.provider_configured && (
              <p className="text-amber-500">
                Set <code>OPENROUTER_API_KEY</code> in <code>backend/.env</code> and restart the
                backend server to enable live LLM responses.
              </p>
            )}
          </div>
        </Card>
      </div>

      {/* Save Settings Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          {settingsMsg && (
            <div
              className={`flex items-center gap-2 text-xs ${
                settingsMsg.type === "ok" ? "text-emerald-500" : "text-red-500"
              }`}
            >
              {settingsMsg.type === "ok" ? (
                <CheckCircle2 className="h-4 w-4" />
              ) : (
                <AlertCircle className="h-4 w-4" />
              )}
              <span>{settingsMsg.text}</span>
            </div>
          )}
        </div>
        <Button
          onClick={() => {
            setSettingsMsg(null);
            saveSettingsMutation.mutate();
          }}
          loading={saveSettingsMutation.isPending}
        >
          <Save className="h-4 w-4" />
          Save Configuration
        </Button>
      </div>
    </div>
  );
};
