import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import {
  BookOpen,
  Edit3,
  FileText,
  Layers,
  Loader2,
  MessageSquareText,
  Plus,
  Search,
  Trash2,
  X,
} from "lucide-react";
import { Badge, Button, Card, Input, Modal } from "@/components/ui";
import { documentsApi, kbApi } from "@/services/api";
import type { KnowledgeBase } from "@/types";
import { formatDate } from "@/utils/cn";

export const KnowledgeBasesPage: React.FC = () => {
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  const [createOpen, setCreateOpen] = useState(false);
  const [editingKb, setEditingKb] = useState<KnowledgeBase | null>(null);
  const [selectedKb, setSelectedKb] = useState<KnowledgeBase | null>(null);

  const [formName, setFormName] = useState("");
  const [formDesc, setFormDesc] = useState("");
  const [kbDocSearch, setKbDocSearch] = useState("");
  const [selectedDocIdsToAdd, setSelectedDocIdsToAdd] = useState<number[]>([]);

  const { data: knowledgeBases = [], isLoading } = useQuery({
    queryKey: ["knowledge-bases"],
    queryFn: kbApi.list,
  });

  const { data: allDocuments = [] } = useQuery({
    queryKey: ["documents"],
    queryFn: () => documentsApi.list(),
  });

  const { data: kbDocuments = [], isLoading: kbDocsLoading } = useQuery({
    queryKey: ["kb-documents", selectedKb?.id],
    queryFn: () => kbApi.listDocuments(selectedKb!.id),
    enabled: selectedKb !== null,
  });

  const createMutation = useMutation({
    mutationFn: () => kbApi.create({ name: formName.trim(), description: formDesc.trim() }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["knowledge-bases"] });
      queryClient.invalidateQueries({ queryKey: ["analytics-overview"] });
      setCreateOpen(false);
      setFormName("");
      setFormDesc("");
    },
  });

  const updateMutation = useMutation({
    mutationFn: () =>
      kbApi.update(editingKb!.id, { name: formName.trim(), description: formDesc.trim() }),
    onSuccess: (updated) => {
      queryClient.invalidateQueries({ queryKey: ["knowledge-bases"] });
      if (selectedKb?.id === updated.id) setSelectedKb(updated);
      setEditingKb(null);
      setFormName("");
      setFormDesc("");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => kbApi.delete(id),
    onSuccess: (_res, id) => {
      queryClient.invalidateQueries({ queryKey: ["knowledge-bases"] });
      queryClient.invalidateQueries({ queryKey: ["documents"] });
      queryClient.invalidateQueries({ queryKey: ["analytics-overview"] });
      if (selectedKb?.id === id) setSelectedKb(null);
    },
  });

  const addDocsMutation = useMutation({
    mutationFn: () => kbApi.addDocuments(selectedKb!.id, selectedDocIdsToAdd),
    onSuccess: (updatedKb) => {
      setSelectedKb(updatedKb);
      setSelectedDocIdsToAdd([]);
      queryClient.invalidateQueries({ queryKey: ["kb-documents", updatedKb.id] });
      queryClient.invalidateQueries({ queryKey: ["knowledge-bases"] });
      queryClient.invalidateQueries({ queryKey: ["documents"] });
    },
  });

  const removeDocMutation = useMutation({
    mutationFn: ({ kbId, docId }: { kbId: number; docId: number }) =>
      kbApi.removeDocument(kbId, docId),
    onSuccess: (updatedKb) => {
      setSelectedKb(updatedKb);
      queryClient.invalidateQueries({ queryKey: ["kb-documents", updatedKb.id] });
      queryClient.invalidateQueries({ queryKey: ["knowledge-bases"] });
      queryClient.invalidateQueries({ queryKey: ["documents"] });
    },
  });

  const availableToAdd = allDocuments.filter((d) => d.knowledge_base_id !== selectedKb?.id);
  const filteredKbDocs = kbDocuments.filter((d) =>
    d.filename.toLowerCase().includes(kbDocSearch.trim().toLowerCase())
  );

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Knowledge Bases</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Group related documents into isolated collections for focused semantic retrieval and AI chat.
          </p>
        </div>
        <Button
          onClick={() => {
            setFormName("");
            setFormDesc("");
            setCreateOpen(true);
          }}
        >
          <Plus className="h-4 w-4" />
          New Knowledge Base
        </Button>
      </div>

      {isLoading ? (
        <div className="flex h-48 items-center justify-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="h-5 w-5 animate-spin text-indigo-500" />
          <span>Loading knowledge bases...</span>
        </div>
      ) : knowledgeBases.length === 0 ? (
        <Card className="p-12 text-center">
          <BookOpen className="mx-auto h-10 w-10 text-muted-foreground" />
          <h3 className="mt-3 text-base font-semibold">No knowledge bases yet</h3>
          <p className="mt-1 text-sm text-muted-foreground">
            Create your first knowledge base to organize and query documents by topic.
          </p>
          <Button className="mt-4" onClick={() => setCreateOpen(true)}>
            <Plus className="h-4 w-4" />
            Create Knowledge Base
          </Button>
        </Card>
      ) : (
        <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
          {knowledgeBases.map((kb) => (
            <Card
              key={kb.id}
              className={`flex flex-col justify-between p-5 transition-all ${
                selectedKb?.id === kb.id ? "border-indigo-500 ring-2 ring-indigo-500/20" : ""
              }`}
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-500/10 text-indigo-500">
                      <BookOpen className="h-4 w-4" />
                    </div>
                    <div>
                      <h3 className="font-semibold text-sm">{kb.name}</h3>
                      <p className="text-[11px] text-muted-foreground">
                        Created {formatDate(kb.created_at)}
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-1">
                    <button
                      type="button"
                      title="Rename knowledge base"
                      onClick={() => {
                        setEditingKb(kb);
                        setFormName(kb.name);
                        setFormDesc(kb.description);
                      }}
                      className="rounded-lg p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground"
                    >
                      <Edit3 className="h-3.5 w-3.5" />
                    </button>
                    <button
                      type="button"
                      title="Delete knowledge base"
                      onClick={() => deleteMutation.mutate(kb.id)}
                      className="rounded-lg p-1.5 text-muted-foreground hover:bg-muted hover:text-red-500"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>

                <p className="mt-3 text-xs text-muted-foreground line-clamp-2 min-h-[2rem]">
                  {kb.description || "No description provided."}
                </p>

                <div className="mt-4 flex items-center gap-3 text-xs">
                  <Badge variant="indigo">
                    <FileText className="h-3 w-3" />
                    {kb.document_count} docs
                  </Badge>
                  <Badge>
                    <Layers className="h-3 w-3" />
                    {kb.total_chunks} chunks
                  </Badge>
                </div>
              </div>

              <div className="mt-5 flex items-center gap-2 pt-4 border-t border-border/70">
                <Button
                  variant="outline"
                  size="sm"
                  className="flex-1"
                  onClick={() => setSelectedKb(kb)}
                >
                  Manage Docs
                </Button>
                <Button
                  size="sm"
                  className="flex-1"
                  onClick={() => navigate(`/dashboard/chat?kbId=${kb.id}`)}
                >
                  <MessageSquareText className="h-3.5 w-3.5" />
                  Chat
                </Button>
              </div>
            </Card>
          ))}
        </div>
      )}

      {/* Selected Knowledge Base Drawer/Panel */}
      {selectedKb && (
        <Card className="p-6 space-y-5">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between border-b border-border pb-4">
            <div>
              <h2 className="text-base font-semibold">
                Documents in &ldquo;{selectedKb.name}&rdquo;
              </h2>
              <p className="text-xs text-muted-foreground">
                Search assigned documents, add existing files, or remove files from this collection.
              </p>
            </div>
            <button
              type="button"
              onClick={() => setSelectedKb(null)}
              className="self-start rounded-lg p-1.5 text-muted-foreground hover:bg-muted"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            {/* Existing KB Docs */}
            <div className="space-y-3">
              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
                <Input
                  placeholder="Search within this knowledge base..."
                  value={kbDocSearch}
                  onChange={(e) => setKbDocSearch(e.target.value)}
                  className="pl-9"
                />
              </div>

              {kbDocsLoading ? (
                <div className="py-8 text-center text-xs text-muted-foreground">
                  Loading documents...
                </div>
              ) : filteredKbDocs.length === 0 ? (
                <div className="rounded-xl border border-dashed border-border py-8 text-center text-xs text-muted-foreground">
                  No documents in this knowledge base match your search.
                </div>
              ) : (
                <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
                  {filteredKbDocs.map((doc) => (
                    <div
                      key={doc.id}
                      className="flex items-center justify-between rounded-xl border border-border bg-background/60 px-3.5 py-2.5"
                    >
                      <div className="min-w-0 pr-2">
                        <p className="truncate text-xs font-medium">{doc.filename}</p>
                        <p className="text-[11px] text-muted-foreground">
                          {doc.file_type.toUpperCase()} • {doc.total_chunks} chunks • {doc.status}
                        </p>
                      </div>
                      <Button
                        variant="ghost"
                        size="sm"
                        className="text-red-500 hover:text-red-400"
                        onClick={() =>
                          removeDocMutation.mutate({ kbId: selectedKb.id, docId: doc.id })
                        }
                      >
                        Remove
                      </Button>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Add Docs */}
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                  Add Documents to Knowledge Base
                </h3>
                <Button
                  size="sm"
                  disabled={selectedDocIdsToAdd.length === 0}
                  loading={addDocsMutation.isPending}
                  onClick={() => addDocsMutation.mutate()}
                >
                  Add Selected ({selectedDocIdsToAdd.length})
                </Button>
              </div>
              <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
                {availableToAdd.length === 0 ? (
                  <p className="rounded-xl border border-dashed border-border py-8 text-center text-xs text-muted-foreground">
                    All your uploaded documents are already in this knowledge base.
                  </p>
                ) : (
                  availableToAdd.map((doc) => {
                    const checked = selectedDocIdsToAdd.includes(doc.id);
                    return (
                      <label
                        key={doc.id}
                        className="flex cursor-pointer items-center justify-between rounded-xl border border-border bg-background/60 px-3.5 py-2.5 hover:bg-muted/40"
                      >
                        <div className="flex items-center gap-2.5 min-w-0">
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={(e) => {
                              if (e.target.checked) {
                                setSelectedDocIdsToAdd((prev) => [...prev, doc.id]);
                              } else {
                                setSelectedDocIdsToAdd((prev) =>
                                  prev.filter((id) => id !== doc.id)
                                );
                              }
                            }}
                            className="rounded border-input text-indigo-600 focus:ring-indigo-500"
                          />
                          <div className="min-w-0">
                            <p className="truncate text-xs font-medium">{doc.filename}</p>
                            <p className="text-[11px] text-muted-foreground">
                              {doc.knowledge_base_name
                                ? `Currently in: ${doc.knowledge_base_name}`
                                : "Personal Library"}
                            </p>
                          </div>
                        </div>
                        <Badge>{doc.total_chunks} chunks</Badge>
                      </label>
                    );
                  })
                )}
              </div>
            </div>
          </div>
        </Card>
      )}

      {/* Create / Edit Modal */}
      <Modal
        open={createOpen || editingKb !== null}
        onClose={() => {
          setCreateOpen(false);
          setEditingKb(null);
        }}
        title={editingKb ? "Edit Knowledge Base" : "Create Knowledge Base"}
        description="Organize your documents into a focused semantic search workspace."
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!formName.trim()) return;
            if (editingKb) updateMutation.mutate();
            else createMutation.mutate();
          }}
          className="space-y-4"
        >
          <div>
            <label className="mb-1.5 block text-xs font-medium">Name</label>
            <Input
              required
              placeholder="e.g., Q4 Financial Reports"
              value={formName}
              onChange={(e) => setFormName(e.target.value)}
            />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium">Description</label>
            <textarea
              rows={3}
              placeholder="Optional description of what documents belong here..."
              value={formDesc}
              onChange={(e) => setFormDesc(e.target.value)}
              className="w-full rounded-xl border border-input bg-background px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => {
                setCreateOpen(false);
                setEditingKb(null);
              }}
            >
              Cancel
            </Button>
            <Button
              type="submit"
              loading={createMutation.isPending || updateMutation.isPending}
            >
              {editingKb ? "Save Changes" : "Create"}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
