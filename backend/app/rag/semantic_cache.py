import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.document import Document
from app.rag.embeddings import get_embedding_service
from app.rag.vector_store import vector_store_service

logger = get_logger(__name__)

CACHE_COLLECTION_NAME = "intellidoc_semantic_cache"

_FILLER_PREFIX_RE = re.compile(
    r"^(?:please|kindly|can you|could you|would you|will you|tell me|give me|give|show me|provide)\s+",
    re.IGNORECASE,
)


def normalize_query_for_cache(query: str) -> str:
    """
    Normalize conversational prefixes and whitespace so semantically identical requests
    like 'give summary' and 'please give a summary' map cleanly while preserving entities.
    """
    cleaned = re.sub(r"\s+", " ", (query or "").strip().lower())
    cleaned = re.sub(r"[?!.]+$", "", cleaned).strip()
    for _ in range(3):
        updated = _FILLER_PREFIX_RE.sub("", cleaned).strip()
        if updated == cleaned:
            break
        cleaned = updated
    # Canonicalize common summary synonyms when standalone
    if cleaned in {"summary", "summarize", "summarise", "summarize document", "summarize the document", "summarize my document", "summarize my documents", "document summary", "summary of document", "summary of the document", "summary of this document"}:
        return "summarize the document"
    return cleaned or (query or "").strip().lower()


def compute_corpus_version(
    db: Session,
    user_id: int,
    knowledge_base_id: Optional[int] = None,
    document_ids: Optional[List[int]] = None,
) -> str:
    """Compute a deterministic fingerprint of indexed documents in the query scope."""
    query = db.query(Document.id, Document.total_chunks, Document.status).filter(
        Document.user_id == user_id,
        Document.status == "indexed",
    )
    if knowledge_base_id is not None:
        query = query.filter(Document.knowledge_base_id == knowledge_base_id)
    if document_ids:
        query = query.filter(Document.id.in_(document_ids))

    rows = sorted(query.all(), key=lambda r: r[0])
    raw = "|".join(f"{doc_id}:{chunks}:{status}" for doc_id, chunks, status in rows)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def build_scope_key(
    knowledge_base_id: Optional[int],
    document_ids: Optional[List[int]],
    rag_mode: str,
) -> str:
    kb_part = str(knowledge_base_id) if knowledge_base_id is not None else "all"
    docs_part = ",".join(str(d) for d in sorted(set(document_ids))) if document_ids else "all"
    return f"kb:{kb_part}|docs:{docs_part}|mode:{rag_mode}"


class SemanticCacheService:
    """Per-user, scope-aware semantic query cache backed by ChromaDB and local embeddings."""

    def get_collection(self):
        return vector_store_service.client.get_or_create_collection(
            name=CACHE_COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )

    def lookup(
        self,
        query: str,
        user_id: int,
        scope_key: str,
        corpus_version: str,
        model: str,
        threshold: Optional[float] = None,
    ) -> Optional[Dict[str, Any]]:
        """Return a cached response if a semantically similar query exists for the exact user & scope."""
        settings = get_settings()
        if not settings.SEMANTIC_CACHE_ENABLED:
            return None

        collection = self.get_collection()
        if collection.count() == 0:
            return None

        norm_query = normalize_query_for_cache(query)
        query_embedding = get_embedding_service().embed_query(norm_query)
        min_sim = threshold if threshold is not None else settings.SEMANTIC_CACHE_THRESHOLD

        where_filter = {
            "$and": [
                {"user_id": int(user_id)},
                {"scope_key": scope_key},
                {"corpus_version": corpus_version},
                {"model": model},
            ]
        }

        try:
            results = collection.query(
                query_embeddings=[query_embedding],
                n_results=1,
                where=where_filter,
                include=["documents", "metadatas", "distances"],
            )
        except Exception as exc:
            logger.debug("Semantic cache lookup skipped: %s", exc)
            return None

        docs = (results.get("documents") or [[]])[0]
        metas = (results.get("metadatas") or [[]])[0]
        dists = (results.get("distances") or [[]])[0]
        if not docs or not metas or not dists:
            return None

        meta = metas[0] or {}
        if int(meta.get("user_id", -1)) != int(user_id):
            return None

        similarity = round(max(0.0, min(1.0, 1.0 - float(dists[0]))), 4)
        if similarity < min_sim:
            return None

        try:
            citations = json.loads(meta.get("citations_json", "[]"))
            base_meta = json.loads(meta.get("metadata_json", "{}"))
        except Exception:
            citations = []
            base_meta = {}

        base_meta["cache_hit"] = True
        base_meta["cache_similarity"] = similarity
        base_meta["cached_query"] = meta.get("original_query", docs[0])
        base_meta["node_trace"] = ["semantic_cache_hit"]

        return {
            "answer": meta.get("answer", ""),
            "citations": citations,
            "metadata": base_meta,
            "similarity": similarity,
            "cached_query": meta.get("original_query", docs[0]),
        }

    def store(
        self,
        query: str,
        user_id: int,
        scope_key: str,
        corpus_version: str,
        model: str,
        answer: str,
        citations: List[Dict[str, Any]],
        metadata: Dict[str, Any],
    ) -> None:
        """Persist a verified RAG answer into the semantic cache."""
        settings = get_settings()
        if not settings.SEMANTIC_CACHE_ENABLED or not answer.strip():
            return

        # Never cache fallback or unverified uncertainty responses
        if not citations and metadata.get("retrieved_chunks", 0) == 0:
            return
        if metadata.get("hallucination_status") == "unsupported":
            return

        norm_query = normalize_query_for_cache(query)
        embedding = get_embedding_service().embed_query(norm_query)
        cache_id = f"cache_{user_id}_{uuid.uuid4().hex}"

        collection = self.get_collection()
        collection.upsert(
            ids=[cache_id],
            documents=[norm_query],
            embeddings=[embedding],
            metadatas=[
                {
                    "user_id": int(user_id),
                    "scope_key": scope_key,
                    "corpus_version": corpus_version,
                    "model": model,
                    "original_query": query[:500],
                    "answer": answer,
                    "citations_json": json.dumps(citations),
                    "metadata_json": json.dumps(metadata),
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }
            ],
        )

    def invalidate_user(self, user_id: int) -> None:
        """Clear all semantic cache entries for a user when their documents change."""
        try:
            collection = self.get_collection()
            if collection.count() == 0:
                return
            collection.delete(where={"user_id": int(user_id)})
        except Exception as exc:
            logger.debug("Semantic cache invalidation skipped: %s", exc)


semantic_cache_service = SemanticCacheService()
