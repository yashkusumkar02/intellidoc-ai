from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.database.session import SessionLocal
from app.models.document import Document
from app.models.settings import UserSettings
from app.rag.document_processor import chunk_sections, extract_sections
from app.rag.semantic_cache import semantic_cache_service
from app.rag.vector_store import vector_store_service
from app.services.activity_service import log_activity

logger = get_logger(__name__)


def get_user_chunk_config(db: Session, user_id: int) -> tuple[int, int]:
    """Read the user's configured chunk_size and chunk_overlap."""
    user_settings = db.query(UserSettings).filter(UserSettings.user_id == user_id).first()
    if user_settings:
        return user_settings.chunk_size, user_settings.chunk_overlap
    return 1000, 200


def process_document_sync(
    db: Session,
    document_id: int,
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
    action_label: str = "document_indexed",
) -> Document:
    """
    Extract text, split into chunks, generate Hugging Face embeddings,
    store vectors in ChromaDB, and update document SQL metadata.
    """
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise ValueError(f"Document {document_id} not found")

    doc.status = "processing"
    doc.error_message = None
    db.commit()

    try:
        file_path = Path(doc.file_path)
        if not file_path.exists():
            raise FileNotFoundError(f"Uploaded file is missing on disk: {doc.filename}")

        sections, page_count = extract_sections(file_path, doc.file_type)
        if not sections:
            raise ValueError("No readable text could be extracted from this file.")

        full_text = "\n\n".join(
            f"[Page {s.page_number}]\n{s.text}" if s.page_number else s.text
            for s in sections
        )

        # Clean existing vectors in case of re-indexing
        vector_store_service.delete_document_chunks(user_id=doc.user_id, document_id=doc.id)

        chunks = chunk_sections(
            sections=sections,
            user_id=doc.user_id,
            document_id=doc.id,
            document_name=doc.filename,
            file_type=doc.file_type,
            knowledge_base_id=doc.knowledge_base_id,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
        if not chunks:
            raise ValueError("Document produced 0 text chunks after splitting.")

        stored_count = vector_store_service.add_chunks(chunks)

        doc.extracted_text = full_text
        doc.page_count = page_count
        doc.total_chunks = stored_count
        doc.status = "indexed"
        doc.error_message = None
        db.commit()
        db.refresh(doc)
        semantic_cache_service.invalidate_user(doc.user_id)

        log_activity(
            db,
            user_id=doc.user_id,
            action=action_label,
            resource_type="document",
            resource_id=doc.id,
            details=f"Indexed '{doc.filename}' ({stored_count} chunks)",
        )
        return doc

    except Exception as exc:
        logger.exception("Document indexing failed for document_id=%s: %s", document_id, exc)
        doc.status = "failed"
        doc.error_message = str(exc)
        doc.total_chunks = 0
        db.commit()
        db.refresh(doc)

        log_activity(
            db,
            user_id=doc.user_id,
            action="document_failed",
            resource_type="document",
            resource_id=doc.id,
            details=f"Failed indexing '{doc.filename}': {exc}",
        )
        return doc


def process_document_background(
    document_id: int,
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
    action_label: str = "document_indexed",
) -> None:
    """BackgroundTask wrapper that opens and closes an isolated SQLAlchemy session."""
    db: Optional[Session] = None
    try:
        db = SessionLocal()
        process_document_sync(
            db=db,
            document_id=document_id,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            action_label=action_label,
        )
    finally:
        if db is not None:
            db.close()
