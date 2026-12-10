from typing import Any, Dict, List, Optional

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.core.config import get_settings
from app.core.logging import get_logger
from app.rag.embeddings import get_embedding_service

logger = get_logger(__name__)

COLLECTION_NAME = "intellidoc_chunks"


class VectorStoreService:
    """ChromaDB vector store service with strict per-user metadata isolation."""

    def __init__(self, persist_directory: Optional[str] = None) -> None:
        settings = get_settings()
        self.persist_directory = persist_directory or str(settings.chroma_path)
        self._client: Optional[chromadb.PersistentClient] = None

    @property
    def client(self) -> chromadb.PersistentClient:
        if self._client is None:
            self._client = chromadb.PersistentClient(
                path=self.persist_directory,
                settings=ChromaSettings(anonymized_telemetry=False),
            )
        return self._client

    def get_collection(self):
        return self.client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )

    @staticmethod
    def build_where_filter(
        user_id: int,
        knowledge_base_id: Optional[int] = None,
        document_ids: Optional[List[int]] = None,
    ) -> Dict[str, Any]:
        """Build a ChromaDB metadata filter enforcing user isolation."""
        clauses: List[Dict[str, Any]] = [{"user_id": int(user_id)}]
        if knowledge_base_id is not None:
            clauses.append({"knowledge_base_id": int(knowledge_base_id)})
        if document_ids:
            clean_ids = [int(d) for d in document_ids]
            if len(clean_ids) == 1:
                clauses.append({"document_id": clean_ids[0]})
            else:
                clauses.append({"document_id": {"$in": clean_ids}})

        if len(clauses) == 1:
            return clauses[0]
        return {"$and": clauses}

    def add_chunks(
        self,
        chunks: List[Dict[str, Any]],
    ) -> int:
        """
        Embed and store document chunks in ChromaDB.
        Each item in `chunks` must contain:
          - id: str (unique chunk_id)
          - text: str
          - metadata: dict with user_id, document_id, document_name, knowledge_base_id, chunk_id, chunk_index, page_number
        """
        if not chunks:
            return 0

        embedding_service = get_embedding_service()
        texts = [c["text"] for c in chunks]
        embeddings = embedding_service.embed_documents(texts)
        ids = [c["id"] for c in chunks]
        metadatas = []
        for c in chunks:
            meta = dict(c["metadata"])
            # Chroma metadata values must be str, int, float, or bool (no None)
            clean_meta: Dict[str, Any] = {}
            for k, v in meta.items():
                if v is not None:
                    clean_meta[k] = v
            metadatas.append(clean_meta)

        collection = self.get_collection()
        batch_size = 100
        for start in range(0, len(ids), batch_size):
            end = start + batch_size
            collection.upsert(
                ids=ids[start:end],
                documents=texts[start:end],
                embeddings=embeddings[start:end],
                metadatas=metadatas[start:end],
            )
        return len(ids)

    def query(
        self,
        query_text: str,
        user_id: int,
        top_k: int = 5,
        knowledge_base_id: Optional[int] = None,
        document_ids: Optional[List[int]] = None,
    ) -> List[Dict[str, Any]]:
        """Perform similarity search filtered strictly by user_id and optional KB/document IDs."""
        collection = self.get_collection()
        total_items = collection.count()
        if total_items == 0:
            return []

        embedding_service = get_embedding_service()
        query_embedding = embedding_service.embed_query(query_text)
        where_filter = self.build_where_filter(
            user_id=user_id,
            knowledge_base_id=knowledge_base_id,
            document_ids=document_ids,
        )

        n_results = max(1, min(top_k, total_items))
        try:
            results = collection.query(
                query_embeddings=[query_embedding],
                n_results=n_results,
                where=where_filter,
                include=["documents", "metadatas", "distances"],
            )
        except Exception as exc:
            logger.warning("ChromaDB query returned empty or failed for filter %s: %s", where_filter, exc)
            return []

        ids_list = (results.get("ids") or [[]])[0]
        docs_list = (results.get("documents") or [[]])[0]
        metas_list = (results.get("metadatas") or [[]])[0]
        dists_list = (results.get("distances") or [[]])[0]

        hits: List[Dict[str, Any]] = []
        for idx, chunk_id in enumerate(ids_list):
            meta = metas_list[idx] if idx < len(metas_list) and metas_list[idx] else {}
            # Extra defense-in-depth user isolation check
            if int(meta.get("user_id", -1)) != int(user_id):
                continue
            distance = float(dists_list[idx]) if idx < len(dists_list) else 1.0
            # Cosine distance -> similarity score clamped to [0, 1]
            score = round(max(0.0, min(1.0, 1.0 - distance)), 4)
            hits.append(
                {
                    "chunk_id": chunk_id,
                    "content": docs_list[idx] if idx < len(docs_list) else "",
                    "metadata": meta,
                    "relevance_score": score,
                }
            )
        return hits

    def get_document_chunks(self, user_id: int, document_id: int) -> List[Dict[str, Any]]:
        """Retrieve all stored chunks for a single user-owned document ordered by chunk_index."""
        collection = self.get_collection()
        if collection.count() == 0:
            return []
        where_filter = self.build_where_filter(user_id=user_id, document_ids=[document_id])
        try:
            results = collection.get(
                where=where_filter,
                include=["documents", "metadatas"],
            )
        except Exception as exc:
            logger.warning("ChromaDB get_document_chunks failed: %s", exc)
            return []

        ids_list = results.get("ids") or []
        docs_list = results.get("documents") or []
        metas_list = results.get("metadatas") or []

        chunks = []
        for idx, cid in enumerate(ids_list):
            meta = metas_list[idx] if idx < len(metas_list) and metas_list[idx] else {}
            if int(meta.get("user_id", -1)) != int(user_id):
                continue
            chunks.append(
                {
                    "chunk_id": cid,
                    "chunk_index": int(meta.get("chunk_index", idx)),
                    "page_number": meta.get("page_number"),
                    "content": docs_list[idx] if idx < len(docs_list) else "",
                }
            )
        chunks.sort(key=lambda item: item["chunk_index"])
        return chunks

    def update_document_knowledge_base(
        self, user_id: int, document_id: int, knowledge_base_id: Optional[int]
    ) -> None:
        """Update knowledge_base_id metadata for all chunks of a document."""
        collection = self.get_collection()
        if collection.count() == 0:
            return
        where_filter = self.build_where_filter(user_id=user_id, document_ids=[document_id])
        try:
            results = collection.get(where=where_filter, include=["metadatas"])
        except Exception:
            return
        ids_list = results.get("ids") or []
        metas_list = results.get("metadatas") or []
        if not ids_list:
            return
        updated_metas = []
        for meta in metas_list:
            m = dict(meta or {})
            if knowledge_base_id is not None:
                m["knowledge_base_id"] = int(knowledge_base_id)
            elif "knowledge_base_id" in m:
                del m["knowledge_base_id"]
            updated_metas.append(m)
        collection.update(ids=ids_list, metadatas=updated_metas)

    def delete_document_chunks(self, user_id: int, document_id: int) -> None:
        """Delete all vectors belonging to a specific user-owned document."""
        collection = self.get_collection()
        if collection.count() == 0:
            return
        where_filter = self.build_where_filter(user_id=user_id, document_ids=[document_id])
        try:
            collection.delete(where=where_filter)
        except Exception as exc:
            logger.warning("Failed deleting chunks for doc %s: %s", document_id, exc)


vector_store_service = VectorStoreService()
