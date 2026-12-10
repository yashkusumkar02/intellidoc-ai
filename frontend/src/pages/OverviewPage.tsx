import React from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import {
  Activity,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Database,
  FileText,
  Layers,
  Loader2,
  MessageSquareText,
  Upload,
} from "lucide-react";
import { Badge, Button, Card } from "@/components/ui";
import { useAuth } from "@/context/AuthContext";
import { analyticsApi, chatApi } from "@/services/api";
import { formatDateTime } from "@/utils/cn";

export const OverviewPage: React.FC = () => {
  const { user } = useAuth();
  const navigate = useNavigate();

  const { data: overview, isLoading } = useQuery({
    queryKey: ["analytics-overview"],
    queryFn: analyticsApi.overview,
  });

  const { data: conversations } = useQuery({
    queryKey: ["conversations"],
    queryFn: () => chatApi.listConversations(),
  });

  const stats = [
    {
      label: "Total Documents",
      value: overview?.total_documents ?? 0,
      icon: FileText,
      color: "text-indigo-500 bg-indigo-500/10",
    },
    {
      label: "Indexed Documents",
      value: overview?.indexed_documents ?? 0,
      icon: CheckCircle2,
      color: "text-emerald-500 bg-emerald-500/10",
    },
    {
      label: "Knowledge Bases",
      value: overview?.total_knowledge_bases ?? 0,
      icon: BookOpen,
      color: "text-violet-500 bg-violet-500/10",
    },
    {
      label: "Questions Asked",
      value: overview?.total_questions_asked ?? 0,
      icon: MessageSquareText,
      color: "text-amber-500 bg-amber-500/10",
    },
    {
      label: "Total Indexed Chunks",
      value: overview?.total_chunks ?? 0,
      icon: Layers,
      color: "text-sky-500 bg-sky-500/10",
    },
  ];

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Welcome back, {user?.name}</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Monitor your document indexing pipeline, knowledge bases, and recent AI conversations.
          </p>
        </div>
        <div className="flex flex-wrap gap-2.5">
          <Button variant="outline" onClick={() => navigate("/dashboard/documents")}>
            <Upload className="h-4 w-4" />
            Upload Documents
          </Button>
          <Button onClick={() => navigate("/dashboard/chat")}>
            <MessageSquareText className="h-4 w-4" />
            Ask AI Assistant
          </Button>
        </div>
      </div>

      {isLoading ? (
        <div className="flex h-48 items-center justify-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="h-5 w-5 animate-spin text-indigo-500" />
          <span>Loading workspace metrics...</span>
        </div>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            {stats.map((s) => {
              const Icon = s.icon;
              return (
                <Card key={s.label} className="p-5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-medium text-muted-foreground">{s.label}</span>
                    <div className={`flex h-8 w-8 items-center justify-center rounded-lg ${s.color}`}>
                      <Icon className="h-4 w-4" />
                    </div>
                  </div>
                  <p className="mt-3 text-2xl font-bold tracking-tight">{s.value}</p>
                </Card>
              );
            })}
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            {/* Document Processing Status */}
            <Card className="p-6">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold">Document Processing Status</h2>
                <Database className="h-4 w-4 text-muted-foreground" />
              </div>
              <div className="mt-5 space-y-3.5">
                {[
                  {
                    label: "Indexed & Ready",
                    count: overview?.indexed_documents ?? 0,
                    variant: "success" as const,
                  },
                  {
                    label: "Pending / Processing",
                    count: overview?.processing_documents ?? 0,
                    variant: "warning" as const,
                  },
                  {
                    label: "Failed",
                    count: overview?.failed_documents ?? 0,
                    variant: "error" as const,
                  },
                ].map((row) => (
                  <div
                    key={row.label}
                    className="flex items-center justify-between rounded-xl border border-border bg-background/60 px-4 py-3"
                  >
                    <span className="text-xs font-medium">{row.label}</span>
                    <Badge variant={row.variant}>{row.count}</Badge>
                  </div>
                ))}
              </div>
              <Button
                variant="ghost"
                size="sm"
                className="mt-4 w-full justify-between"
                onClick={() => navigate("/dashboard/analytics")}
              >
                <span>View Full Analytics</span>
                <ArrowRight className="h-3.5 w-3.5" />
              </Button>
            </Card>

            {/* Recent Conversations */}
            <Card className="p-6">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold">Recent Conversations</h2>
                <MessageSquareText className="h-4 w-4 text-muted-foreground" />
              </div>
              <div className="mt-4 space-y-2.5">
                {!conversations || conversations.length === 0 ? (
                  <p className="py-8 text-center text-xs text-muted-foreground">
                    No conversations yet. Start a chat with your documents!
                  </p>
                ) : (
                  conversations.slice(0, 5).map((conv) => (
                    <button
                      key={conv.id}
                      type="button"
                      onClick={() => navigate(`/dashboard/chat?conversationId=${conv.id}`)}
                      className="flex w-full items-start justify-between rounded-xl border border-border bg-background/60 p-3 text-left hover:border-indigo-500/40 hover:bg-muted/50 transition-colors"
                    >
                      <div className="min-w-0 pr-2">
                        <p className="truncate text-xs font-medium">{conv.title}</p>
                        <p className="mt-0.5 truncate text-[11px] text-muted-foreground">
                          {conv.knowledge_base_name || "All Documents"} • {conv.message_count} msgs
                        </p>
                      </div>
                      <ArrowRight className="h-3.5 w-3.5 shrink-0 text-muted-foreground mt-0.5" />
                    </button>
                  ))
                )}
              </div>
            </Card>

            {/* Recent Activity */}
            <Card className="p-6">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold">Recent Activity</h2>
                <Activity className="h-4 w-4 text-muted-foreground" />
              </div>
              <div className="mt-4 space-y-2.5 max-h-72 overflow-y-auto pr-1">
                {!overview?.recent_activity.length ? (
                  <p className="py-8 text-center text-xs text-muted-foreground">
                    Activity will appear here as you upload files and query documents.
                  </p>
                ) : (
                  overview.recent_activity.slice(0, 8).map((act) => (
                    <div
                      key={act.id}
                      className="rounded-xl border border-border bg-background/60 px-3.5 py-2.5"
                    >
                      <p className="text-xs font-medium text-foreground">{act.details}</p>
                      <p className="mt-0.5 text-[11px] text-muted-foreground">
                        {formatDateTime(act.created_at)}
                      </p>
                    </div>
                  ))
                )}
              </div>
            </Card>
          </div>
        </>
      )}
    </div>
  );
};
