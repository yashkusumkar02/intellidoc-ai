import React, { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { FileText, Layers, Loader2 } from "lucide-react";
import { Badge, Modal } from "@/components/ui";
import { documentsApi } from "@/services/api";
import { cn, formatBytes } from "@/utils/cn";

interface DocumentPreviewModalProps {
  documentId: number | null;
  highlightChunkId?: string | null;
  highlightPage?: number | null;
  onClose: () => void;
}

export const DocumentPreviewModal: React.FC<DocumentPreviewModalProps> = ({
  documentId,
  highlightChunkId,
  highlightPage,
  onClose,
}) => {
  const [tab, setTab] = useState<"chunks" | "full">("chunks");
  const chunkRefs = useRef<Record<string, HTMLDivElement | null>>({});

  const { data, isLoading, error } = useQuery({
    queryKey: ["document-preview", documentId],
    queryFn: () => documentsApi.preview(documentId!),
    enabled: documentId !== null,
  });

  useEffect(() => {
    if (highlightChunkId || highlightPage) {
      setTab("chunks");
    }
  }, [highlightChunkId, highlightPage, documentId]);

  useEffect(() => {
    if (!data || tab !== "chunks") return;
    const targetId =
      highlightChunkId ||
      data.chunks.find((c) => highlightPage && c.page_number === highlightPage)?.chunk_id;
    if (targetId && chunkRefs.current[targetId]) {
      setTimeout(() => {
        chunkRefs.current[targetId]?.scrollIntoView({ behavior: "smooth", block: "center" });
      }, 100);
    }
  }, [data, tab, highlightChunkId, highlightPage]);

  return (
    <Modal
      open={documentId !== null}
      onClose={onClose}
      title={data ? data.filename : "Document Preview"}
      description={
        data
          ? `${data.file_type.toUpperCase()} • ${formatBytes(data.file_size)} • ${data.total_chunks} indexed chunks${
              data.page_count ? ` • ${data.page_count} page(s)` : ""
            }`
          : "Loading extracted document content..."
      }
      maxWidthClass="max-w-4xl"
    >
      {isLoading ? (
        <div className="flex h-64 items-center justify-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="h-5 w-5 animate-spin text-indigo-500" />
          <span>Loading document preview...</span>
        </div>
      ) : error ? (
        <div className="rounded-xl border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-500">
          Failed to load document preview.
        </div>
      ) : data ? (
        <div className="space-y-4">
          <div className="flex items-center justify-between gap-3">
            <div className="inline-flex rounded-xl bg-muted p-1">
              <button
                type="button"
                onClick={() => setTab("chunks")}
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors",
                  tab === "chunks"
                    ? "bg-card text-foreground shadow-sm"
                    : "text-muted-foreground hover:text-foreground"
                )}
              >
                <Layers className="h-3.5 w-3.5" />
                Indexed Chunks ({data.chunks.length})
              </button>
              <button
                type="button"
                onClick={() => setTab("full")}
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors",
                  tab === "full"
                    ? "bg-card text-foreground shadow-sm"
                    : "text-muted-foreground hover:text-foreground"
                )}
              >
                <FileText className="h-3.5 w-3.5" />
                Extracted Text
              </button>
            </div>
            {(highlightChunkId || highlightPage) && (
              <Badge variant="indigo">
                Highlighted:{" "}
                {highlightPage ? `Page ${highlightPage}` : highlightChunkId}
              </Badge>
            )}
          </div>

          <div className="max-h-[60vh] overflow-y-auto pr-1 space-y-3">
            {tab === "chunks" ? (
              data.chunks.length === 0 ? (
                <p className="py-10 text-center text-sm text-muted-foreground">
                  No indexed chunks found for this document yet.
                </p>
              ) : (
                data.chunks.map((chunk) => {
                  const isHighlighted =
                    (highlightChunkId && chunk.chunk_id === highlightChunkId) ||
                    (!highlightChunkId && highlightPage && chunk.page_number === highlightPage);
                  return (
                    <div
                      key={chunk.chunk_id}
                      ref={(el) => {
                        chunkRefs.current[chunk.chunk_id] = el;
                      }}
                      className={cn(
                        "rounded-xl border p-4 text-sm transition-all",
                        isHighlighted
                          ? "border-indigo-500 bg-indigo-500/10 ring-2 ring-indigo-500/30"
                          : "border-border bg-background/60"
                      )}
                    >
                      <div className="mb-2 flex items-center justify-between text-xs text-muted-foreground">
                        <span className="font-mono font-medium">
                          Chunk #{chunk.chunk_index + 1}
                        </span>
                        {chunk.page_number !== null && (
                          <Badge variant={isHighlighted ? "indigo" : "default"}>
                            Page {chunk.page_number}
                          </Badge>
                        )}
                      </div>
                      <p className="whitespace-pre-wrap leading-relaxed text-foreground/90">
                        {chunk.content}
                      </p>
                    </div>
                  );
                })
              )
            ) : (
              <pre className="whitespace-pre-wrap rounded-xl border border-border bg-background/60 p-4 font-sans text-sm leading-relaxed text-foreground/90">
                {data.extracted_text || "No extracted text available."}
              </pre>
            )}
          </div>
        </div>
      ) : null}
    </Modal>
  );
};
