import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import {
  Edit3,
  Loader2,
  MessageSquareText,
  Plus,
  Search,
  Trash2,
} from "lucide-react";
import { Badge, Button, Card, Input, Modal } from "@/components/ui";
import { chatApi } from "@/services/api";
import type { Conversation } from "@/types";
import { formatDateTime } from "@/utils/cn";

export const ConversationsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  const [search, setSearch] = useState("");
  const [renaming, setRenaming] = useState<Conversation | null>(null);
  const [newTitle, setNewTitle] = useState("");

  const { data: conversations = [], isLoading } = useQuery({
    queryKey: ["conversations", search],
    queryFn: () => chatApi.listConversations({ search: search || undefined }),
  });

  const renameMutation = useMutation({
    mutationFn: () =>
      chatApi.updateConversation(renaming!.id, { title: newTitle.trim() }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["conversations"] });
      setRenaming(null);
      setNewTitle("");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => chatApi.deleteConversation(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["conversations"] });
      queryClient.invalidateQueries({ queryKey: ["analytics-overview"] });
    },
  });

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Conversations</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Browse, search, rename, or continue your previous AI document sessions.
          </p>
        </div>
        <Button onClick={() => navigate("/dashboard/chat")}>
          <Plus className="h-4 w-4" />
          New Chat
        </Button>
      </div>

      <Card className="p-6 space-y-4">
        <div className="relative max-w-sm">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input
            placeholder="Search conversation titles..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="pl-9"
          />
        </div>

        {isLoading ? (
          <div className="flex h-36 items-center justify-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin text-indigo-500" />
            <span>Loading conversations...</span>
          </div>
        ) : conversations.length === 0 ? (
          <div className="py-12 text-center text-sm text-muted-foreground">
            No conversations found. Start chatting with your documents in AI Assistant.
          </div>
        ) : (
          <div className="space-y-2.5">
            {conversations.map((conv) => (
              <div
                key={conv.id}
                className="flex flex-col gap-3 rounded-xl border border-border bg-background/60 p-4 sm:flex-row sm:items-center sm:justify-between hover:border-indigo-500/40 transition-colors"
              >
                <div
                  className="min-w-0 flex-1 cursor-pointer"
                  onClick={() => navigate(`/dashboard/chat?conversationId=${conv.id}`)}
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-sm font-semibold truncate">{conv.title}</h3>
                    <Badge variant="indigo">
                      {conv.knowledge_base_name || "All Documents"}
                    </Badge>
                    <Badge>{conv.message_count} messages</Badge>
                  </div>
                  {conv.last_message_preview && (
                    <p className="mt-1 truncate text-xs text-muted-foreground">
                      {conv.last_message_preview}
                    </p>
                  )}
                  <p className="mt-1 text-[11px] text-muted-foreground">
                    Updated {formatDateTime(conv.updated_at)}
                  </p>
                </div>

                <div className="flex items-center gap-1.5">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => navigate(`/dashboard/chat?conversationId=${conv.id}`)}
                  >
                    <MessageSquareText className="h-3.5 w-3.5" />
                    Open
                  </Button>
                  <Button
                    size="icon"
                    variant="ghost"
                    title="Rename conversation"
                    onClick={() => {
                      setRenaming(conv);
                      setNewTitle(conv.title);
                    }}
                  >
                    <Edit3 className="h-4 w-4" />
                  </Button>
                  <Button
                    size="icon"
                    variant="ghost"
                    title="Delete conversation"
                    className="text-red-500 hover:text-red-400"
                    onClick={() => deleteMutation.mutate(conv.id)}
                  >
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      <Modal
        open={renaming !== null}
        onClose={() => setRenaming(null)}
        title="Rename Conversation"
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (newTitle.trim()) renameMutation.mutate();
          }}
          className="space-y-4"
        >
          <Input
            required
            value={newTitle}
            onChange={(e) => setNewTitle(e.target.value)}
            placeholder="Conversation title"
          />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setRenaming(null)}>
              Cancel
            </Button>
            <Button type="submit" loading={renameMutation.isPending}>
              Save
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
