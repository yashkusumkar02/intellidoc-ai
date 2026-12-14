import React, { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Prism as SyntaxHighlighter } from "react-syntax-highlighter";
import { oneDark } from "react-syntax-highlighter/dist/esm/styles/prism";
import {
  AlertCircle,
  BookOpen,
  Bot,
  Check,
  Copy,
  Edit3,
  FileText,
  Layers,
  Loader2,
  Paperclip,
  Plus,
  RefreshCw,
  Search,
  Send,
  Sparkles,
  Square,
  Trash2,
  User as UserIcon,
  Workflow,
} from "lucide-react";
import { DocumentPreviewModal } from "@/components/DocumentPreviewModal";
import { Badge, Button, Card, Input, Modal } from "@/components/ui";
import { chatApi, documentsApi, kbApi, settingsApi } from "@/services/api";
import type { ChatMessage, Citation, Conversation } from "@/types";
import { cn, formatDateTime } from "@/utils/cn";

const SUGGESTED_PROMPTS = [
  "Summarize my documents.",
  "What are the key findings?",
  "Explain this topic in simple language.",
  "Compare two uploaded documents.",
  "Find important dates and numbers.",
  "Generate questions from these documents.",
];

export const ChatPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const initialConvId = searchParams.get("conversationId")
    ? Number(searchParams.get("conversationId"))
    : null;
  const initialKbId = searchParams.get("kbId") ? Number(searchParams.get("kbId")) : null;

  const [activeConvId, setActiveConvId] = useState<number | null>(initialConvId);
  const [selectedKbId, setSelectedKbId] = useState<number | null>(initialKbId);
  const [selectedDocIds, setSelectedDocIds] = useState<number[]>([]);
  const [ragMode, setRagMode] = useState<"agentic" | "traditional">("agentic");
  const [convSearch, setConvSearch] = useState("");
  const [inputText, setInputText] = useState("");
  const [docSelectorOpen, setDocSelectorOpen] = useState(false);

  const [localMessages, setLocalMessages] = useState<ChatMessage[]>([]);
  const [streamingContent, setStreamingContent] = useState("");
  const [streamingCitations, setStreamingCitations] = useState<Citation[]>([]);
  const [streamingStatus, setStreamingStatus] = useState<string | null>(null);
  const [isStreaming, setIsStreaming] = useState(false);
  const [streamError, setStreamError] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<number | null>(null);

  const [renamingConv, setRenamingConv] = useState<Conversation | null>(null);
  const [renameTitle, setRenameTitle] = useState("");
  const [previewTarget, setPreviewTarget] = useState<{
    documentId: number;
    chunkId?: string | null;
    pageNumber?: number | null;
  } | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const attachInputRef = useRef<HTMLInputElement | null>(null);

  const { data: userSettings } = useQuery({
    queryKey: ["settings"],
    queryFn: () => settingsApi.get(false),
  });

  useEffect(() => {
    if (userSettings?.rag_mode) {
      setRagMode(userSettings.rag_mode);
    }
  }, [userSettings?.rag_mode]);

  const { data: knowledgeBases = [] } = useQuery({
    queryKey: ["knowledge-bases"],
    queryFn: kbApi.list,
  });

  const { data: documents = [] } = useQuery({
    queryKey: ["documents"],
    queryFn: () => documentsApi.list(),
  });

  const { data: conversations = [] } = useQuery({
    queryKey: ["conversations", convSearch],
    queryFn: () => chatApi.listConversations({ search: convSearch || undefined }),
  });

  const { data: activeConversationDetail } = useQuery({
    queryKey: ["conversation", activeConvId],
    queryFn: () => chatApi.getConversation(activeConvId!),
    enabled: activeConvId !== null && !isStreaming,
  });

  useEffect(() => {
    if (activeConversationDetail && !isStreaming) {
      setLocalMessages(activeConversationDetail.messages);
      if (activeConversationDetail.knowledge_base_id !== undefined) {
        setSelectedKbId(activeConversationDetail.knowledge_base_id);
      }
    }
  }, [activeConversationDetail, isStreaming]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [localMessages, streamingContent, streamingStatus]);

  const renameMutation = useMutation({
    mutationFn: () =>
      chatApi.updateConversation(renamingConv!.id, { title: renameTitle.trim() }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["conversations"] });
      setRenamingConv(null);
      setRenameTitle("");
    },
  });

  const deleteConvMutation = useMutation({
    mutationFn: (id: number) => chatApi.deleteConversation(id),
    onSuccess: (_res, id) => {
      queryClient.invalidateQueries({ queryKey: ["conversations"] });
      if (activeConvId === id) {
        handleNewChat();
      }
    },
  });

  const handleNewChat = () => {
    abortRef.current?.abort();
    setActiveConvId(null);
    setLocalMessages([]);
    setStreamingContent("");
    setStreamingCitations([]);
    setStreamingStatus(null);
    setStreamError(null);
    setSearchParams({});
  };

  const handleSelectConversation = (conv: Conversation) => {
    abortRef.current?.abort();
    setActiveConvId(conv.id);
    setStreamError(null);
    setStreamingContent("");
    setStreamingCitations([]);
    setStreamingStatus(null);
    setSearchParams({ conversationId: String(conv.id) });
  };

  const handleStopGeneration = () => {
    abortRef.current?.abort();
    setIsStreaming(false);
    setStreamingStatus(null);
  };

  const sendMessage = async (textOverride?: string, regenerate = false) => {
    const queryText = (textOverride ?? inputText).trim();
    if (!queryText || isStreaming) return;

    setStreamError(null);
    if (!textOverride && !regenerate) {
      setInputText("");
    }
    setIsStreaming(true);
    setStreamingContent("");
    setStreamingCitations([]);
    setStreamingStatus("Starting RAG pipeline...");

    const controller = new AbortController();
    abortRef.current = controller;

    if (!regenerate) {
      const optimisticUser: ChatMessage = {
        id: Date.now(),
        conversation_id: activeConvId || 0,
        role: "user",
        content: queryText,
        citations: [],
        metadata: {},
        created_at: new Date().toISOString(),
      };
      setLocalMessages((prev) => [...prev, optimisticUser]);
    } else {
      setLocalMessages((prev) => {
        const copy = [...prev];
        if (copy.length > 0 && copy[copy.length - 1].role === "assistant") {
          copy.pop();
        }
        return copy;
      });
    }

    try {
      await chatApi.streamChat(
        {
          query: queryText,
          conversation_id: activeConvId,
          knowledge_base_id: selectedKbId,
          document_ids: selectedDocIds.length > 0 ? selectedDocIds : undefined,
          rag_mode: ragMode,
          regenerate,
        },
        {
          onInit: (data) => {
            setActiveConvId(data.conversation_id);
            setSearchParams({ conversationId: String(data.conversation_id) });
            queryClient.invalidateQueries({ queryKey: ["conversations"] });
          },
          onStatus: (data) => {
            setStreamingStatus(data.message);
          },
          onCitations: (cits) => {
            setStreamingCitations(cits);
          },
          onToken: (token) => {
            setStreamingStatus(null);
            setStreamingContent((prev) => prev + token);
          },
          onDone: (data) => {
            setStreamingStatus(null);
            setStreamingContent("");
            setStreamingCitations([]);
            if (data.assistant_message) {
              setLocalMessages((prev) => [...prev, data.assistant_message!]);
            } else {
              const fallbackMsg: ChatMessage = {
                id: Date.now() + 1,
                conversation_id: activeConvId || 0,
                role: "assistant",
                content: data.answer,
                citations: data.citations || [],
                metadata: data.metadata || {},
                created_at: new Date().toISOString(),
              };
              setLocalMessages((prev) => [...prev, fallbackMsg]);
            }
            queryClient.invalidateQueries({ queryKey: ["conversations"] });
            queryClient.invalidateQueries({ queryKey: ["analytics-overview"] });
          },
          onError: (msg) => {
            setStreamError(msg);
          },
        },
        controller.signal
      );
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        setStreamError(err instanceof Error ? err.message : "Failed to generate response.");
      }
    } finally {
      setIsStreaming(false);
      setStreamingStatus(null);
      abortRef.current = null;
    }
  };

  const handleRegenerate = () => {
    const lastUserMsg = [...localMessages].reverse().find((m) => m.role === "user");
    if (lastUserMsg) {
      sendMessage(lastUserMsg.content, true);
    }
  };

  const handleCopy = (msg: ChatMessage) => {
    navigator.clipboard.writeText(msg.content);
    setCopiedId(msg.id);
    setTimeout(() => setCopiedId(null), 1500);
  };

  const handleQuickUpload = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setStreamError(null);
    try {
      const res = await documentsApi.upload(Array.from(files), selectedKbId);
      queryClient.invalidateQueries({ queryKey: ["documents"] });
      queryClient.invalidateQueries({ queryKey: ["knowledge-bases"] });
      const newIds = res.documents.map((d) => d.id);
      setSelectedDocIds((prev) => Array.from(new Set([...prev, ...newIds])));
    } catch (err) {
      setStreamError(err instanceof Error ? err.message : "Quick upload failed.");
    }
  };

  const indexedDocuments = documents.filter(
    (d) =>
      d.status === "indexed" &&
      (selectedKbId === null || d.knowledge_base_id === selectedKbId)
  );

  return (
    <div className="flex h-[calc(100vh-3.5rem)] lg:h-screen overflow-hidden">
      {/* Left Conversation Sidebar */}
      <aside className="hidden md:flex w-72 shrink-0 flex-col border-r border-border bg-card/50">
        <div className="p-3.5 border-b border-border space-y-3">
          <Button className="w-full justify-start" onClick={handleNewChat}>
            <Plus className="h-4 w-4" />
            New Chat
          </Button>
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-muted-foreground" />
            <Input
              placeholder="Search conversations..."
              value={convSearch}
              onChange={(e) => setConvSearch(e.target.value)}
              className="h-9 pl-8 text-xs"
            />
          </div>
          <div>
            <label className="mb-1 block text-[11px] font-medium text-muted-foreground">
              Knowledge Base Scope
            </label>
            <select
              value={selectedKbId ?? ""}
              onChange={(e) => {
                const val = e.target.value ? Number(e.target.value) : null;
                setSelectedKbId(val);
                setSelectedDocIds([]);
              }}
              className="h-9 w-full rounded-xl border border-input bg-background px-2.5 text-xs focus:outline-none focus:ring-2 focus:ring-ring"
            >
              <option value="">All Indexed Documents</option>
              {knowledgeBases.map((kb) => (
                <option key={kb.id} value={kb.id}>
                  {kb.name} ({kb.document_count})
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-2.5 space-y-1">
          <p className="px-2 py-1 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
            Recent Chats
          </p>
          {conversations.length === 0 ? (
            <p className="px-2 py-6 text-center text-xs text-muted-foreground">
              No saved chats yet.
            </p>
          ) : (
            conversations.map((conv) => (
              <div
                key={conv.id}
                className={cn(
                  "group flex items-center justify-between rounded-xl px-2.5 py-2 text-xs transition-colors cursor-pointer",
                  activeConvId === conv.id
                    ? "bg-indigo-600/10 text-indigo-600 dark:bg-indigo-500/15 dark:text-indigo-300"
                    : "hover:bg-muted text-foreground"
                )}
                onClick={() => handleSelectConversation(conv)}
              >
                <div className="min-w-0 flex-1 pr-1">
                  <p className="truncate font-medium">{conv.title}</p>
                  <p className="truncate text-[10px] text-muted-foreground">
                    {conv.message_count} msgs
                  </p>
                </div>
                <div
                  className="hidden group-hover:flex items-center gap-0.5"
                  onClick={(e) => e.stopPropagation()}
                >
                  <button
                    type="button"
                    title="Rename"
                    onClick={() => {
                      setRenamingConv(conv);
                      setRenameTitle(conv.title);
                    }}
                    className="rounded p-1 hover:bg-background"
                  >
                    <Edit3 className="h-3 w-3" />
                  </button>
                  <button
                    type="button"
                    title="Delete"
                    onClick={() => deleteConvMutation.mutate(conv.id)}
                    className="rounded p-1 hover:bg-background text-red-500"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      </aside>

      {/* Main Chat Pane */}
      <div className="flex flex-1 flex-col min-w-0 bg-background">
        {/* Top Bar */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-2.5 bg-card/40">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-indigo-500" />
            <span className="text-sm font-semibold">
              {activeConversationDetail?.title || "IntelliDoc AI Assistant"}
            </span>
            {selectedKbId && (
              <Badge variant="indigo">
                <BookOpen className="h-3 w-3" />
                {knowledgeBases.find((k) => k.id === selectedKbId)?.name || "KB"}
              </Badge>
            )}
          </div>

          <div className="flex items-center gap-2">
            <div className="inline-flex rounded-xl bg-muted p-0.5 text-xs">
              <button
                type="button"
                onClick={() => setRagMode("agentic")}
                className={cn(
                  "inline-flex items-center gap-1 rounded-lg px-2.5 py-1 font-medium transition-colors",
                  ragMode === "agentic"
                    ? "bg-card text-indigo-500 shadow-sm"
                    : "text-muted-foreground hover:text-foreground"
                )}
              >
                <Workflow className="h-3.5 w-3.5" />
                Agentic RAG
              </button>
              <button
                type="button"
                onClick={() => setRagMode("traditional")}
                className={cn(
                  "inline-flex items-center gap-1 rounded-lg px-2.5 py-1 font-medium transition-colors",
                  ragMode === "traditional"
                    ? "bg-card text-foreground shadow-sm"
                    : "text-muted-foreground hover:text-foreground"
                )}
              >
                <Layers className="h-3.5 w-3.5" />
                Traditional RAG
              </button>
            </div>
            {activeConvId && (
              <Button variant="ghost" size="sm" onClick={handleNewChat}>
                Clear
              </Button>
            )}
          </div>
        </div>

        {/* Messages Feed */}
        <div className="flex-1 overflow-y-auto px-4 py-6 sm:px-8">
          <div className="mx-auto max-w-3xl space-y-6">
            {localMessages.length === 0 && !isStreaming ? (
              <div className="py-10 text-center space-y-6">
                <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-600 to-violet-600 text-white shadow-md">
                  <Bot className="h-7 w-7" />
                </div>
                <div>
                  <h2 className="text-xl font-bold tracking-tight">
                    Ask anything across your documents
                  </h2>
                  <p className="mx-auto mt-2 max-w-lg text-sm text-muted-foreground">
                    Powered by LangGraph Agentic RAG and OpenRouter. Every answer includes
                    verifiable source citations you can click to inspect.
                  </p>
                </div>

                <div className="grid gap-2.5 sm:grid-cols-2 text-left">
                  {SUGGESTED_PROMPTS.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => sendMessage(prompt)}
                      className="rounded-xl border border-border bg-card p-3.5 text-xs font-medium text-foreground hover:border-indigo-500/50 hover:bg-muted/40 transition-colors"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              localMessages.map((msg, idx) => {
                const isUser = msg.role === "user";
                const isLastAssistant =
                  !isUser && idx === localMessages.length - 1 && !isStreaming;
                return (
                  <div
                    key={msg.id}
                    className={cn("flex gap-3.5", isUser ? "justify-end" : "justify-start")}
                  >
                    {!isUser && (
                      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-indigo-600 text-white mt-0.5">
                        <Bot className="h-4 w-4" />
                      </div>
                    )}

                    <div
                      className={cn(
                        "max-w-[85%] space-y-2.5",
                        isUser
                          ? "rounded-2xl bg-indigo-600 px-4 py-3 text-white shadow-sm"
                          : "flex-1 rounded-2xl border border-border bg-card px-5 py-4 shadow-sm"
                      )}
                    >
                      {isUser ? (
                        <p className="whitespace-pre-wrap text-sm leading-relaxed">{msg.content}</p>
                      ) : (
                        <>
                          <div className="prose prose-sm dark:prose-invert max-w-none leading-relaxed">
                            <ReactMarkdown
                              remarkPlugins={[remarkGfm]}
                              components={{
                                code({ className, children, ...props }) {
                                  const match = /language-(\w+)/.exec(className || "");
                                  const codeStr = String(children).replace(/\n$/, "");
                                  if (match) {
                                    return (
                                      <SyntaxHighlighter
                                        style={oneDark}
                                        language={match[1]}
                                        PreTag="div"
                                        customStyle={{ borderRadius: "0.75rem", fontSize: "0.8rem" }}
                                      >
                                        {codeStr}
                                      </SyntaxHighlighter>
                                    );
                                  }
                                  return (
                                    <code
                                      className="rounded bg-muted px-1.5 py-0.5 font-mono text-xs"
                                      {...props}
                                    >
                                      {children}
                                    </code>
                                  );
                                },
                              }}
                            >
                              {msg.content}
                            </ReactMarkdown>
                          </div>

                          {/* Verified Citations */}
                          {msg.citations && msg.citations.length > 0 && (
                            <div className="pt-3 border-t border-border/70 space-y-2">
                              <p className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                                Sources ({msg.citations.length})
                              </p>
                              <div className="grid gap-2 sm:grid-cols-2">
                                {msg.citations.map((cit) => (
                                  <button
                                    key={`${cit.index}-${cit.chunk_id}`}
                                    type="button"
                                    onClick={() =>
                                      setPreviewTarget({
                                        documentId: cit.document_id,
                                        chunkId: cit.chunk_id,
                                        pageNumber: cit.page_number,
                                      })
                                    }
                                    className="rounded-xl border border-border bg-background/70 p-2.5 text-left hover:border-indigo-500/60 hover:bg-indigo-500/5 transition-colors"
                                  >
                                    <div className="flex items-center justify-between gap-2">
                                      <span className="inline-flex items-center gap-1.5 text-xs font-medium truncate">
                                        <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded bg-indigo-500/15 text-[10px] font-bold text-indigo-500">
                                          {cit.index}
                                        </span>
                                        <span className="truncate">{cit.document_name}</span>
                                      </span>
                                      <div className="flex items-center gap-1 shrink-0 text-[10px] text-muted-foreground">
                                        {cit.page_number !== null && (
                                          <span>p.{cit.page_number}</span>
                                        )}
                                        {typeof cit.relevance_score === "number" && (
                                          <Badge variant="indigo">
                                            {Math.round(cit.relevance_score * 100)}%
                                          </Badge>
                                        )}
                                      </div>
                                    </div>
                                    <p className="mt-1 line-clamp-2 text-[11px] text-muted-foreground">
                                      {cit.snippet}
                                    </p>
                                  </button>
                                ))}
                              </div>
                            </div>
                          )}

                          {/* Footer Actions & Metadata */}
                          <div className="flex flex-wrap items-center justify-between gap-2 pt-2 text-[11px] text-muted-foreground">
                            <div className="flex flex-wrap items-center gap-2">
                              <span>{formatDateTime(msg.created_at)}</span>
                              {Boolean(msg.metadata?.mode) && (
                                <Badge>
                                  {String(msg.metadata.mode) === "agentic"
                                    ? "Agentic LangGraph"
                                    : "Traditional RAG"}
                                </Badge>
                              )}
                              {Boolean(msg.metadata?.cache_hit) && (
                                <Badge variant="success">
                                  Semantic Cache
                                  {typeof msg.metadata?.cache_similarity === "number"
                                    ? ` (${Math.round(Number(msg.metadata.cache_similarity) * 100)}%)`
                                    : ""}
                                </Badge>
                              )}
                              {Boolean(msg.metadata?.hallucination_status) && (
                                <Badge
                                  variant={
                                    String(msg.metadata.hallucination_status) === "unsupported"
                                      ? "warning"
                                      : "success"
                                  }
                                >
                                  {String(msg.metadata.hallucination_status)}
                                </Badge>
                              )}
                            </div>

                            <div className="flex items-center gap-1">
                              <button
                                type="button"
                                onClick={() => handleCopy(msg)}
                                className="inline-flex items-center gap-1 rounded-lg px-2 py-1 hover:bg-muted hover:text-foreground transition-colors"
                              >
                                {copiedId === msg.id ? (
                                  <>
                                    <Check className="h-3 w-3 text-emerald-500" />
                                    <span>Copied</span>
                                  </>
                                ) : (
                                  <>
                                    <Copy className="h-3 w-3" />
                                    <span>Copy</span>
                                  </>
                                )}
                              </button>
                              {isLastAssistant && (
                                <button
                                  type="button"
                                  onClick={handleRegenerate}
                                  className="inline-flex items-center gap-1 rounded-lg px-2 py-1 hover:bg-muted hover:text-foreground transition-colors"
                                >
                                  <RefreshCw className="h-3 w-3" />
                                  <span>Regenerate</span>
                                </button>
                              )}
                            </div>
                          </div>
                        </>
                      )}
                    </div>

                    {isUser && (
                      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-muted text-foreground mt-0.5">
                        <UserIcon className="h-4 w-4" />
                      </div>
                    )}
                  </div>
                );
              })
            )}

            {/* Live Streaming Message */}
            {isStreaming && (
              <div className="flex gap-3.5">
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-indigo-600 text-white mt-0.5">
                  <Bot className="h-4 w-4" />
                </div>
                <Card className="flex-1 px-5 py-4 space-y-3">
                  {streamingStatus && (
                    <div className="flex items-center gap-2 text-xs text-indigo-500 font-medium">
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      <span>{streamingStatus}</span>
                    </div>
                  )}
                  {streamingContent && (
                    <div className="prose prose-sm dark:prose-invert max-w-none leading-relaxed">
                      <ReactMarkdown remarkPlugins={[remarkGfm]}>
                        {streamingContent}
                      </ReactMarkdown>
                    </div>
                  )}
                  {streamingCitations.length > 0 && (
                    <div className="pt-2 border-t border-border/70">
                      <p className="text-[11px] text-muted-foreground">
                        Retrieved {streamingCitations.length} verified source chunk(s)
                      </p>
                    </div>
                  )}
                </Card>
              </div>
            )}

            {streamError && (
              <div className="flex items-start gap-2.5 rounded-xl border border-red-500/30 bg-red-500/10 p-3.5 text-xs text-red-500">
                <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
                <span>{streamError}</span>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>
        </div>

        {/* Bottom Composer */}
        <div className="border-t border-border bg-card/60 px-4 py-3 sm:px-8">
          <div className="mx-auto max-w-3xl space-y-2.5">
            {selectedDocIds.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-[11px] text-muted-foreground">Filtering docs:</span>
                {selectedDocIds.map((id) => {
                  const doc = documents.find((d) => d.id === id);
                  return (
                    <Badge key={id} variant="indigo">
                      {doc?.filename || `Doc #${id}`}
                      <button
                        type="button"
                        onClick={() =>
                          setSelectedDocIds((prev) => prev.filter((item) => item !== id))
                        }
                        className="ml-1 hover:text-foreground"
                      >
                        ×
                      </button>
                    </Badge>
                  );
                })}
              </div>
            )}

            <div className="rounded-2xl border border-border bg-background p-2.5 shadow-sm focus-within:ring-2 focus-within:ring-ring">
              <textarea
                rows={2}
                placeholder="Ask a question about your documents..."
                value={inputText}
                onChange={(e) => setInputText(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    sendMessage();
                  }
                }}
                className="w-full resize-none bg-transparent px-2 py-1 text-sm focus:outline-none"
              />

              <div className="mt-2 flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-border/60">
                <div className="flex flex-wrap items-center gap-1.5">
                  <input
                    ref={attachInputRef}
                    type="file"
                    multiple
                    accept=".pdf,.docx,.txt,.csv"
                    className="hidden"
                    onChange={(e) => {
                      handleQuickUpload(e.target.files);
                      e.target.value = "";
                    }}
                  />
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    title="Upload and attach documents"
                    onClick={() => attachInputRef.current?.click()}
                  >
                    <Paperclip className="h-3.5 w-3.5" />
                    <span className="hidden sm:inline">Upload</span>
                  </Button>

                  <select
                    value={selectedKbId ?? ""}
                    onChange={(e) => {
                      const val = e.target.value ? Number(e.target.value) : null;
                      setSelectedKbId(val);
                      setSelectedDocIds([]);
                    }}
                    aria-label="Select knowledge base"
                    className="h-8 rounded-lg border border-input bg-card px-2 text-xs focus:outline-none"
                  >
                    <option value="">All KBs</option>
                    {knowledgeBases.map((kb) => (
                      <option key={kb.id} value={kb.id}>
                        {kb.name}
                      </option>
                    ))}
                  </select>

                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => setDocSelectorOpen(true)}
                  >
                    <FileText className="h-3.5 w-3.5" />
                    <span>
                      {selectedDocIds.length > 0
                        ? `${selectedDocIds.length} Doc(s)`
                        : "Select Docs"}
                    </span>
                  </Button>
                </div>

                {isStreaming ? (
                  <Button
                    type="button"
                    variant="destructive"
                    size="sm"
                    onClick={handleStopGeneration}
                  >
                    <Square className="h-3.5 w-3.5 fill-current" />
                    Stop
                  </Button>
                ) : (
                  <Button
                    type="button"
                    size="sm"
                    disabled={!inputText.trim()}
                    onClick={() => sendMessage()}
                  >
                    <Send className="h-3.5 w-3.5" />
                    Send
                  </Button>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Document Selector Modal */}
      <Modal
        open={docSelectorOpen}
        onClose={() => setDocSelectorOpen(false)}
        title="Filter Specific Documents"
        description="Optionally restrict retrieval to specific indexed documents."
      >
        <div className="space-y-3">
          <div className="max-h-64 overflow-y-auto space-y-2 pr-1">
            {indexedDocuments.length === 0 ? (
              <p className="py-6 text-center text-xs text-muted-foreground">
                No indexed documents available in this scope.
              </p>
            ) : (
              indexedDocuments.map((doc) => {
                const checked = selectedDocIds.includes(doc.id);
                return (
                  <label
                    key={doc.id}
                    className="flex cursor-pointer items-center justify-between rounded-xl border border-border px-3.5 py-2.5 hover:bg-muted/40"
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={(e) => {
                          if (e.target.checked) {
                            setSelectedDocIds((prev) => [...prev, doc.id]);
                          } else {
                            setSelectedDocIds((prev) => prev.filter((id) => id !== doc.id));
                          }
                        }}
                      />
                      <span className="truncate text-xs font-medium">{doc.filename}</span>
                    </div>
                    <Badge>{doc.total_chunks} chunks</Badge>
                  </label>
                );
              })
            )}
          </div>
          <div className="flex justify-between pt-2">
            <Button variant="ghost" size="sm" onClick={() => setSelectedDocIds([])}>
              Clear Filter
            </Button>
            <Button size="sm" onClick={() => setDocSelectorOpen(false)}>
              Done
            </Button>
          </div>
        </div>
      </Modal>

      {/* Rename Conversation Modal */}
      <Modal
        open={renamingConv !== null}
        onClose={() => setRenamingConv(null)}
        title="Rename Conversation"
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (renameTitle.trim()) renameMutation.mutate();
          }}
          className="space-y-4"
        >
          <Input
            required
            value={renameTitle}
            onChange={(e) => setRenameTitle(e.target.value)}
          />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setRenamingConv(null)}>
              Cancel
            </Button>
            <Button type="submit" loading={renameMutation.isPending}>
              Save
            </Button>
          </div>
        </form>
      </Modal>

      {/* Citation Document Preview Modal */}
      <DocumentPreviewModal
        documentId={previewTarget?.documentId ?? null}
        highlightChunkId={previewTarget?.chunkId}
        highlightPage={previewTarget?.pageNumber}
        onClose={() => setPreviewTarget(null)}
      />
    </div>
  );
};
