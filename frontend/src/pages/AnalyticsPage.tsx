import React from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Activity,
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  FileText,
  Layers,
  Loader2,
  MessageSquareText,
} from "lucide-react";
import { Badge, Card } from "@/components/ui";
import { analyticsApi } from "@/services/api";
import { formatDateTime } from "@/utils/cn";

const PIE_COLORS = ["#6366f1", "#8b5cf6", "#10b981", "#f59e0b", "#0ea5e9"];

export const AnalyticsPage: React.FC = () => {
  const { data, isLoading } = useQuery({
    queryKey: ["analytics-overview"],
    queryFn: analyticsApi.overview,
  });

  if (isLoading) {
    return (
      <div className="flex h-64 items-center justify-center gap-2 text-sm text-muted-foreground">
        <Loader2 className="h-5 w-5 animate-spin text-indigo-500" />
        <span>Calculating real-time analytics...</span>
      </div>
    );
  }

  if (!data) return null;

  const summaryCards = [
    { label: "Uploaded Documents", value: data.total_documents, icon: FileText },
    { label: "Indexed Documents", value: data.indexed_documents, icon: CheckCircle2 },
    { label: "Failed Documents", value: data.failed_documents, icon: AlertTriangle },
    { label: "Total Chunks", value: data.total_chunks, icon: Layers },
    { label: "Conversations", value: data.total_conversations, icon: MessageSquareText },
    { label: "Questions Asked", value: data.total_questions_asked, icon: Activity },
  ];

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Analytics</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Real-time metrics computed from your uploaded documents, ChromaDB chunks, and AI conversations.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-6">
        {summaryCards.map((c) => {
          const Icon = c.icon;
          return (
            <Card key={c.label} className="p-4">
              <div className="flex items-center justify-between text-xs text-muted-foreground">
                <span>{c.label}</span>
                <Icon className="h-4 w-4 text-indigo-500" />
              </div>
              <p className="mt-2.5 text-2xl font-bold tracking-tight">{c.value}</p>
            </Card>
          );
        })}
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        {/* 7-Day Activity Bar Chart */}
        <Card className="p-6 lg:col-span-2">
          <h2 className="text-sm font-semibold">7-Day Activity (Uploads vs Questions)</h2>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Daily documents uploaded and questions answered
          </p>
          <div className="mt-5 h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.daily_activity}>
                <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.15} />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip
                  contentStyle={{
                    borderRadius: "0.75rem",
                    border: "1px solid hsl(var(--border))",
                    backgroundColor: "hsl(var(--card))",
                    fontSize: "12px",
                  }}
                />
                <Bar dataKey="documents" name="Documents" fill="#6366f1" radius={[6, 6, 0, 0]} />
                <Bar dataKey="questions" name="Questions" fill="#8b5cf6" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        {/* File Types Pie Chart */}
        <Card className="p-6">
          <h2 className="text-sm font-semibold">Documents by File Type</h2>
          <p className="mt-0.5 text-xs text-muted-foreground">Distribution across formats</p>
          {data.documents_by_type.length === 0 ? (
            <div className="flex h-64 items-center justify-center text-xs text-muted-foreground">
              Upload documents to view file type breakdown.
            </div>
          ) : (
            <div className="mt-4 h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={data.documents_by_type}
                    dataKey="count"
                    nameKey="file_type"
                    cx="50%"
                    cy="50%"
                    innerRadius={52}
                    outerRadius={84}
                    paddingAngle={4}
                  >
                    {data.documents_by_type.map((entry, idx) => (
                      <Cell key={entry.file_type} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
              <div className="flex flex-wrap justify-center gap-3 -mt-6">
                {data.documents_by_type.map((item, idx) => (
                  <div key={item.file_type} className="flex items-center gap-1.5 text-xs">
                    <span
                      className="h-2.5 w-2.5 rounded-full"
                      style={{ backgroundColor: PIE_COLORS[idx % PIE_COLORS.length] }}
                    />
                    <span>
                      {item.file_type} ({item.count})
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Most-Used Knowledge Bases */}
        <Card className="p-6">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold">Most-Used Knowledge Bases</h2>
            <BookOpen className="h-4 w-4 text-muted-foreground" />
          </div>
          {data.most_used_knowledge_bases.length === 0 ? (
            <p className="py-8 text-center text-xs text-muted-foreground">
              No knowledge bases created yet.
            </p>
          ) : (
            <div className="space-y-3">
              {data.most_used_knowledge_bases.map((kb) => (
                <div
                  key={kb.id}
                  className="flex items-center justify-between rounded-xl border border-border bg-background/60 px-4 py-3"
                >
                  <div>
                    <p className="text-xs font-semibold">{kb.name}</p>
                    <p className="text-[11px] text-muted-foreground">
                      {kb.document_count} documents • {kb.chunk_count} chunks
                    </p>
                  </div>
                  <Badge variant="indigo">{kb.conversation_count} chats</Badge>
                </div>
              ))}
            </div>
          )}
        </Card>

        {/* Recent Activity Log */}
        <Card className="p-6">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold">Recent Activity</h2>
            <Activity className="h-4 w-4 text-muted-foreground" />
          </div>
          {data.recent_activity.length === 0 ? (
            <p className="py-8 text-center text-xs text-muted-foreground">
              No activity recorded yet.
            </p>
          ) : (
            <div className="space-y-2.5 max-h-72 overflow-y-auto pr-1">
              {data.recent_activity.map((act) => (
                <div
                  key={act.id}
                  className="flex items-start justify-between gap-3 rounded-xl border border-border bg-background/60 px-3.5 py-2.5"
                >
                  <div>
                    <p className="text-xs font-medium">{act.details}</p>
                    <p className="text-[11px] text-muted-foreground">
                      {formatDateTime(act.created_at)}
                    </p>
                  </div>
                  <Badge>{act.resource_type}</Badge>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
};
