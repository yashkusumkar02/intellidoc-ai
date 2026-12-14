import uuid
from pathlib import Path
from typing import List, Optional

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import get_current_user
from app.database.session import get_db
from app.models.document import Document
from app.models.knowledge_base import KnowledgeBase
from app.models.user import User
from app.rag.semantic_cache import semantic_cache_service
from app.rag.vector_store import vector_store_service
from app.schemas.document import (
    DocumentPreviewChunk,
    DocumentPreviewResponse,
    DocumentResponse,
    DocumentUploadResponse,
)
from app.services.activity_service import log_activity
from app.services.document_service import get_user_chunk_config, process_document_background

router = APIRouter(prefix="/api/documents", tags=["Documents"])

ALLOWED_EXTENSIONS = {"pdf", "docx", "txt", "csv"}


def _to_document_response(doc: Document, kb_name: Optional[str] = None) -> DocumentResponse:
    resolved_kb_name = kb_name
    if resolved_kb_name is None and doc.knowledge_base is not None:
        resolved_kb_name = doc.knowledge_base.name
    return DocumentResponse(
        id=doc.id,
        user_id=doc.user_id,
        knowledge_base_id=doc.knowledge_base_id,
        knowledge_base_name=resolved_kb_name,
        filename=doc.filename,
        file_type=doc.file_type,
        file_size=doc.file_size,
        status=doc.status,
        error_message=doc.error_message,
        total_chunks=doc.total_chunks,
        page_count=doc.page_count,
        created_at=doc.created_at,
    )


@router.post("/upload", response_model=DocumentUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_documents(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...),
    knowledge_base_id: Optional[int] = Form(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Upload one or more PDF, DOCX, TXT, or CSV documents and queue background indexing."""
    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No files were provided.",
        )

    kb_name: Optional[str] = None
    if knowledge_base_id is not None:
        kb = (
            db.query(KnowledgeBase)
            .filter(
                KnowledgeBase.id == knowledge_base_id,
                KnowledgeBase.user_id == current_user.id,
            )
            .first()
        )
        if not kb:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target knowledge base not found.",
            )
        kb_name = kb.name

    settings = get_settings()
    user_upload_dir = settings.upload_path / f"user_{current_user.id}"
    user_upload_dir.mkdir(parents=True, exist_ok=True)

    chunk_size, chunk_overlap = get_user_chunk_config(db, current_user.id)
    created_docs: List[Document] = []

    for upload in files:
        original_name = Path(upload.filename or "untitled").name
        ext = original_name.rsplit(".", 1)[-1].lower() if "." in original_name else ""
        if ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported file type '.{ext}'. Allowed formats: PDF, DOCX, TXT, CSV.",
            )

        content = await upload.read()
        file_size = len(content)
        if file_size == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"File '{original_name}' is empty.",
            )
        if file_size > settings.max_upload_size_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File '{original_name}' exceeds maximum size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
            )

        stored_name = f"{uuid.uuid4().hex}_{original_name}"
        dest_path = user_upload_dir / stored_name
        dest_path.write_bytes(content)

        doc = Document(
            user_id=current_user.id,
            knowledge_base_id=knowledge_base_id,
            filename=original_name,
            stored_filename=stored_name,
            file_path=str(dest_path),
            file_type=ext,
            file_size=file_size,
            status="pending",
            total_chunks=0,
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)

        log_activity(
            db,
            user_id=current_user.id,
            action="document_uploaded",
            resource_type="document",
            resource_id=doc.id,
            details=f"Uploaded '{original_name}' ({ext.upper()})",
        )

        background_tasks.add_task(
            process_document_background,
            doc.id,
            chunk_size,
            chunk_overlap,
            "document_indexed",
        )
        created_docs.append(doc)

    return DocumentUploadResponse(
        documents=[_to_document_response(doc, kb_name) for doc in created_docs],
        message=f"Uploaded {len(created_docs)} document(s). Background indexing started.",
    )


@router.get("", response_model=List[DocumentResponse])
def list_documents(
    search: Optional[str] = Query(None),
    file_type: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    knowledge_base_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List documents owned by the authenticated user with optional filters."""
    query = db.query(Document).filter(Document.user_id == current_user.id)
    if search:
        query = query.filter(Document.filename.ilike(f"%{search.strip()}%"))
    if file_type and file_type.lower() != "all":
        query = query.filter(Document.file_type == file_type.lower().lstrip("."))
    if status_filter and status_filter.lower() != "all":
        query = query.filter(Document.status == status_filter.lower())
    if knowledge_base_id is not None:
        query = query.filter(Document.knowledge_base_id == knowledge_base_id)

    docs = query.order_by(Document.created_at.desc(), Document.id.desc()).all()
    return [_to_document_response(d) for d in docs]


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get metadata for a single document owned by the authenticated user."""
    doc = (
        db.query(Document)
        .filter(Document.id == document_id, Document.user_id == current_user.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return _to_document_response(doc)


@router.get("/{document_id}/preview", response_model=DocumentPreviewResponse)
def preview_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return extracted full text and indexed chunks for document inspection and citation jump."""
    doc = (
        db.query(Document)
        .filter(Document.id == document_id, Document.user_id == current_user.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    raw_chunks = vector_store_service.get_document_chunks(
        user_id=current_user.id,
        document_id=doc.id,
    )
    return DocumentPreviewResponse(
        id=doc.id,
        filename=doc.filename,
        file_type=doc.file_type,
        file_size=doc.file_size,
        status=doc.status,
        total_chunks=doc.total_chunks,
        page_count=doc.page_count,
        extracted_text=doc.extracted_text or "",
        chunks=[DocumentPreviewChunk(**c) for c in raw_chunks],
    )


@router.post("/{document_id}/reindex", response_model=DocumentResponse)
def reindex_document(
    document_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Re-process and re-index a user-owned document using current chunk settings."""
    doc = (
        db.query(Document)
        .filter(Document.id == document_id, Document.user_id == current_user.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    chunk_size, chunk_overlap = get_user_chunk_config(db, current_user.id)
    doc.status = "processing"
    doc.error_message = None
    db.commit()
    db.refresh(doc)

    background_tasks.add_task(
        process_document_background,
        doc.id,
        chunk_size,
        chunk_overlap,
        "document_reindexed",
    )
    return _to_document_response(doc)


@router.delete("/{document_id}", status_code=status.HTTP_200_OK)
def delete_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete a user-owned document, its stored file, and its ChromaDB vectors."""
    doc = (
        db.query(Document)
        .filter(Document.id == document_id, Document.user_id == current_user.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    filename = doc.filename
    file_path = Path(doc.file_path)

    vector_store_service.delete_document_chunks(user_id=current_user.id, document_id=doc.id)
    semantic_cache_service.invalidate_user(current_user.id)

    db.delete(doc)
    db.commit()

    if file_path.exists():
        try:
            file_path.unlink()
        except OSError:
            pass

    log_activity(
        db,
        user_id=current_user.id,
        action="document_deleted",
        resource_type="document",
        resource_id=document_id,
        details=f"Deleted '{filename}'",
    )
    return {"message": f"Document '{filename}' deleted successfully."}
