import React, { useCallback, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  CheckCircle2,
  Eye,
  FileSpreadsheet,
  FileText,
  Loader2,
  RefreshCw,
  Search,
  Trash2,
  UploadCloud,
} from "lucide-react";
import { DocumentPreviewModal } from "@/components/DocumentPreviewModal";
import { Badge, Button, Card, Input } from "@/components/ui";
import { documentsApi, kbApi } from "@/services/api";
import type { DocumentItem } from "@/types";
import { cn, formatBytes, formatDateTime } from "@/utils/cn";

const ALLOWED_EXTS = new Set(["pdf", "docx", "txt", "csv"]);
const MAX_SIZE_BYTES = 25 * 1024 * 1024;

export const DocumentsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [search, setSearch] = useState("");
  const [fileType, setFileType] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [selectedKbId, setSelectedKbId] = useState<string>("");
  const [dragOver, setDragOver] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadSuccess, setUploadSuccess] = useState<string | null>(null);
  const [previewDocId, setPreviewDocId] = useState<number | null>(null);

  const { data: knowledgeBases = [] } = useQuery({
    queryKey: ["knowledge-bases"],
    queryFn: kbApi.list,
  });

  const { data: documents = [], isLoading } = useQuery({
    queryKey: ["documents", search, fileType, statusFilter],
    queryFn: () =>
      documentsApi.list({
        search: search || undefined,
        file_type: fileType,
        status: statusFilter,
      }),
    refetchInterval: (query) => {
      const list = query.state.data as DocumentItem[] | undefined;
      if (list?.some((d) => d.status === "pending" || d.status === "processing")) {
        return 2000;
      }
      return false;
    },
  });

  const reindexMutation = useMutation({
    mutationFn: (id: number) => documentsApi.reindex(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["documents"] });
      queryClient.invalidateQueries({ queryKey: ["analytics-overview"] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => documentsApi.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["documents"] });
      queryClient.invalidateQueries({ queryKey: ["knowledge-bases"] });
      queryClient.invalidateQueries({ queryKey: ["analytics-overview"] });
    },
  });

  const handleFiles = useCallback(
    async (fileList: FileList | File[]) => {
      const files = Array.from(fileList);
      if (files.length === 0) return;

      setUploadError(null);
      setUploadSuccess(null);

      for (const f of files) {
        const ext = f.name.split(".").pop()?.toLowerCase() || "";
        if (!ALLOWED_EXTS.has(ext)) {
          setUploadError(`Unsupported file '${f.name}'. Only PDF, DOCX, TXT, and CSV are allowed.`);
          return;
        }
        if (f.size === 0) {
          setUploadError(`File '${f.name}' is empty.`);
          return;
        }
        if (f.size > MAX_SIZE_BYTES) {
          setUploadError(`File '${f.name}' exceeds the 25 MB limit.`);
          return;
        }
      }

      setUploadProgress(0);
      try {
        const kbNum = selectedKbId ? Number(selectedKbId) : null;
        const res = await documentsApi.upload(files, kbNum, (pct) => setUploadProgress(pct));
        setUploadSuccess(res.message);
        queryClient.invalidateQueries({ queryKey: ["documents"] });
        queryClient.invalidateQueries({ queryKey: ["knowledge-bases"] });
        queryClient.invalidateQueries({ queryKey: ["analytics-overview"] });
      } catch (err) {
        setUploadError(err instanceof Error ? err.message : "Upload failed.");
      } finally {
        setUploadProgress(null);
      }
    },
    [selectedKbId, queryClient]
  );

  const renderStatusBadge = (doc: DocumentItem) => {
    if (doc.status === "indexed") {
      return <Badge variant="success">Indexed</Badge>;
    }
    if (doc.status === "failed") {
      return (
        <Badge variant="error" title={doc.error_message || "Indexing failed"}>
          Failed
        </Badge>
      );
    }
    return (
      <Badge variant="warning">
        <Loader2 className="h-3 w-3 animate-spin" />
        {doc.status === "processing" ? "Processing" : "Pending"}
      </Badge>
    );
  };

  const renderFileIcon = (ext: string) => {
    if (ext.toLowerCase() === "csv") return <FileSpreadsheet className="h-4 w-4 text-emerald-500" />;
    return <FileText className="h-4 w-4 text-indigo-500" />;
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">My Documents</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Upload PDF, DOCX, TXT, or CSV files. Documents are extracted, chunked, and embedded into ChromaDB automatically.
        </p>
      </div>

      {/* Upload Dropzone */}
      <Card className="p-6">
        <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-sm font-semibold">Upload Documents</h2>
            <p className="text-xs text-muted-foreground">
              Supports multiple files up to 25 MB each (PDF, DOCX, TXT, CSV)
            </p>
          </div>
          <div className="flex items-center gap-2">
            <label className="text-xs font-medium text-muted-foreground">Knowledge Base:</label>
            <select
              value={selectedKbId}
              onChange={(e) => setSelectedKbId(e.target.value)}
              className="h-9 rounded-xl border border-input bg-background px-3 text-xs focus:outline-none focus:ring-2 focus:ring-ring"
            >
              <option value="">Unassigned (Personal Library)</option>
              {knowledgeBases.map((kb) => (
                <option key={kb.id} value={kb.id}>
                  {kb.name}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragOver(true);
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragOver(false);
            handleFiles(e.dataTransfer.files);
          }}
          onClick={() => fileInputRef.current?.click()}
          className={cn(
            "flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed p-8 text-center transition-colors",
            dragOver
              ? "border-indigo-500 bg-indigo-500/10"
              : "border-border hover:border-indigo-500/50 hover:bg-muted/40"
          )}
        >
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept=".pdf,.docx,.txt,.csv"
            className="hidden"
            onChange={(e) => {
              if (e.target.files) handleFiles(e.target.files);
              e.target.value = "";
            }}
          />
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-500/10 text-indigo-500">
            <UploadCloud className="h-6 w-6" />
          </div>
          <p className="mt-3 text-sm font-medium">
            Drag &amp; drop files here, or <span className="text-indigo-500">browse computer</span>
          </p>
          <p className="mt-1 text-xs text-muted-foreground">
            PDF, DOCX, TXT, and CSV • Automatically chunked &amp; indexed
          </p>
        </div>

        {uploadProgress !== null && (
          <div className="mt-4 space-y-1.5">
            <div className="flex justify-between text-xs text-muted-foreground">
              <span>Uploading files...</span>
              <span>{uploadProgress}%</span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-muted">
              <div
                className="h-full bg-indigo-600 transition-all"
                style={{ width: `${uploadProgress}%` }}
              />
            </div>
          </div>
        )}

        {uploadError && (
          <div className="mt-4 flex items-center gap-2 rounded-xl border border-red-500/30 bg-red-500/10 px-4 py-2.5 text-xs text-red-500">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{uploadError}</span>
          </div>
        )}

        {uploadSuccess && (
          <div className="mt-4 flex items-center gap-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-500">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>{uploadSuccess}</span>
          </div>
        )}
      </Card>

      {/* Filters + Table */}
      <Card className="p-6 space-y-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="relative flex-1 max-w-sm">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              placeholder="Search documents by name..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-9"
            />
          </div>
          <div className="flex flex-wrap gap-2">
            <select
              value={fileType}
              onChange={(e) => setFileType(e.target.value)}
              className="h-10 rounded-xl border border-input bg-background px-3 text-xs focus:outline-none focus:ring-2 focus:ring-ring"
            >
              <option value="all">All Types</option>
              <option value="pdf">PDF</option>
              <option value="docx">DOCX</option>
              <option value="txt">TXT</option>
              <option value="csv">CSV</option>
            </select>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="h-10 rounded-xl border border-input bg-background px-3 text-xs focus:outline-none focus:ring-2 focus:ring-ring"
            >
              <option value="all">All Statuses</option>
              <option value="indexed">Indexed</option>
              <option value="processing">Processing</option>
              <option value="failed">Failed</option>
            </select>
          </div>
        </div>

        {isLoading ? (
          <div className="flex h-36 items-center justify-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin text-indigo-500" />
            <span>Loading documents...</span>
          </div>
        ) : documents.length === 0 ? (
          <div className="py-12 text-center text-sm text-muted-foreground">
            No documents match your filter. Upload your first file above.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-border text-xs text-muted-foreground">
                  <th className="pb-3 font-medium">Document</th>
                  <th className="pb-3 font-medium">Knowledge Base</th>
                  <th className="pb-3 font-medium">Size</th>
                  <th className="pb-3 font-medium">Chunks</th>
                  <th className="pb-3 font-medium">Status</th>
                  <th className="pb-3 font-medium">Uploaded</th>
                  <th className="pb-3 text-right font-medium">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/70">
                {documents.map((doc) => (
                  <tr key={doc.id} className="hover:bg-muted/30 transition-colors">
                    <td className="py-3.5 pr-4">
                      <div className="flex items-center gap-2.5">
                        {renderFileIcon(doc.file_type)}
                        <div>
                          <p className="font-medium text-xs sm:text-sm">{doc.filename}</p>
                          <p className="text-[11px] uppercase text-muted-foreground">
                            {doc.file_type}
                            {doc.page_count ? ` • ${doc.page_count} pg` : ""}
                          </p>
                          {doc.error_message && (
                            <p className="mt-0.5 text-[11px] text-red-500">{doc.error_message}</p>
                          )}
                        </div>
                      </div>
                    </td>
                    <td className="py-3.5 pr-4 text-xs text-muted-foreground">
                      {doc.knowledge_base_name || "Personal Library"}
                    </td>
                    <td className="py-3.5 pr-4 text-xs text-muted-foreground">
                      {formatBytes(doc.file_size)}
                    </td>
                    <td className="py-3.5 pr-4 text-xs font-mono">{doc.total_chunks}</td>
                    <td className="py-3.5 pr-4">{renderStatusBadge(doc)}</td>
                    <td className="py-3.5 pr-4 text-xs text-muted-foreground">
                      {formatDateTime(doc.created_at)}
                    </td>
                    <td className="py-3.5 text-right">
                      <div className="inline-flex items-center gap-1">
                        <Button
                          variant="ghost"
                          size="icon"
                          title="Preview extracted text & chunks"
                          onClick={() => setPreviewDocId(doc.id)}
                        >
                          <Eye className="h-4 w-4" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="icon"
                          title="Re-index document"
                          loading={reindexMutation.isPending && reindexMutation.variables === doc.id}
                          onClick={() => reindexMutation.mutate(doc.id)}
                        >
                          <RefreshCw className="h-4 w-4" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="icon"
                          title="Delete document"
                          className="text-red-500 hover:text-red-400"
                          onClick={() => deleteMutation.mutate(doc.id)}
                        >
                          <Trash2 className="h-4 w-4" />
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <DocumentPreviewModal
        documentId={previewDocId}
        onClose={() => setPreviewDocId(null)}
      />
    </div>
  );
};
