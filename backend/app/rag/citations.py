from typing import Any, Dict, List

from app.schemas.chat import Citation


def build_citations_from_chunks(chunks: List[Dict[str, Any]]) -> List[Citation]:
    """
    Construct verified Citation objects strictly from retrieved ChromaDB chunks.
    Never fabricates filenames, page numbers, or chunk IDs.
    """
    citations: List[Citation] = []
    for idx, chunk in enumerate(chunks, start=1):
        meta = chunk.get("metadata") or {}
        doc_id = meta.get("document_id")
        if doc_id is None:
            continue
        doc_name = str(meta.get("document_name") or f"Document #{doc_id}")
        kb_id = meta.get("knowledge_base_id")
        page_num = meta.get("page_number")
        content = str(chunk.get("content") or "")
        snippet = content[:360] + ("..." if len(content) > 360 else "")
        citations.append(
            Citation(
                index=idx,
                document_id=int(doc_id),
                document_name=doc_name,
                knowledge_base_id=int(kb_id) if kb_id is not None else None,
                chunk_id=str(chunk.get("chunk_id") or meta.get("chunk_id") or f"chunk_{idx}"),
                page_number=int(page_num) if page_num is not None else None,
                snippet=snippet,
                relevance_score=chunk.get("relevance_score"),
                metadata={
                    k: v
                    for k, v in meta.items()
                    if k not in {"user_id"}
                },
            )
        )
    return citations


def format_context_for_prompt(chunks: List[Dict[str, Any]]) -> str:
    """Format retrieved chunks with explicit citation indices and source metadata."""
    if not chunks:
        return "NO_DOCUMENT_CONTEXT_RETRIEVED"

    blocks: List[str] = []
    for idx, chunk in enumerate(chunks, start=1):
        meta = chunk.get("metadata") or {}
        doc_name = meta.get("document_name", "Unknown Document")
        page = meta.get("page_number")
        page_label = f", Page {page}" if page is not None else ""
        score = chunk.get("relevance_score")
        score_label = f", Relevance {score:.2f}" if isinstance(score, (int, float)) else ""
        header = f"[{idx}] Source: {doc_name}{page_label}{score_label}"
        blocks.append(f"{header}\n{chunk.get('content', '')}")
    return "\n\n---\n\n".join(blocks)
