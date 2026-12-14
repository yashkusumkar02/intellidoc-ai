from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database.session import get_db
from app.models.document import Document
from app.models.knowledge_base import KnowledgeBase
from app.models.user import User
from app.rag.semantic_cache import semantic_cache_service
from app.rag.vector_store import vector_store_service
from app.schemas.document import DocumentResponse
from app.schemas.knowledge_base import (
    KnowledgeBaseCreate,
    KnowledgeBaseDocumentAction,
    KnowledgeBaseResponse,
    KnowledgeBaseUpdate,
)
from app.services.activity_service import log_activity

router = APIRouter(prefix="/api/knowledge-bases", tags=["Knowledge Bases"])


def _serialize_kb(db: Session, kb: KnowledgeBase) -> KnowledgeBaseResponse:
    stats = (
        db.query(
            func.count(Document.id),
            func.coalesce(func.sum(Document.total_chunks), 0),
        )
        .filter(Document.knowledge_base_id == kb.id, Document.user_id == kb.user_id)
        .first()
    )
    doc_count = int(stats[0] or 0) if stats else 0
    total_chunks = int(stats[1] or 0) if stats else 0
    return KnowledgeBaseResponse(
        id=kb.id,
        user_id=kb.user_id,
        name=kb.name,
        description=kb.description,
        document_count=doc_count,
        total_chunks=total_chunks,
        created_at=kb.created_at,
    )


@router.post("", response_model=KnowledgeBaseResponse, status_code=status.HTTP_201_CREATED)
def create_knowledge_base(
    payload: KnowledgeBaseCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a new knowledge base owned by the current user."""
    kb = KnowledgeBase(
        user_id=current_user.id,
        name=payload.name.strip(),
        description=payload.description.strip(),
    )
    db.add(kb)
    db.commit()
    db.refresh(kb)

    log_activity(
        db,
        user_id=current_user.id,
        action="kb_created",
        resource_type="knowledge_base",
        resource_id=kb.id,
        details=f"Created knowledge base '{kb.name}'",
    )
    return _serialize_kb(db, kb)


@router.get("", response_model=List[KnowledgeBaseResponse])
def list_knowledge_bases(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List all knowledge bases belonging to the authenticated user."""
    kbs = (
        db.query(KnowledgeBase)
        .filter(KnowledgeBase.user_id == current_user.id)
        .order_by(KnowledgeBase.created_at.desc(), KnowledgeBase.id.desc())
        .all()
    )
    return [_serialize_kb(db, kb) for kb in kbs]


@router.get("/{kb_id}", response_model=KnowledgeBaseResponse)
def get_knowledge_base(
    kb_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Fetch a single knowledge base owned by the current user."""
    kb = (
        db.query(KnowledgeBase)
        .filter(KnowledgeBase.id == kb_id, KnowledgeBase.user_id == current_user.id)
        .first()
    )
    if not kb:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge base not found.")
    return _serialize_kb(db, kb)


@router.put("/{kb_id}", response_model=KnowledgeBaseResponse)
def update_knowledge_base(
    kb_id: int,
    payload: KnowledgeBaseUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Rename or update description of a user-owned knowledge base."""
    kb = (
        db.query(KnowledgeBase)
        .filter(KnowledgeBase.id == kb_id, KnowledgeBase.user_id == current_user.id)
        .first()
    )
    if not kb:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge base not found.")

    if payload.name is not None:
        kb.name = payload.name.strip()
    if payload.description is not None:
        kb.description = payload.description.strip()

    db.commit()
    db.refresh(kb)
    return _serialize_kb(db, kb)


@router.delete("/{kb_id}", status_code=status.HTTP_200_OK)
def delete_knowledge_base(
    kb_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete a knowledge base (unlinks its documents cleanly and updates vector metadata)."""
    kb = (
        db.query(KnowledgeBase)
        .filter(KnowledgeBase.id == kb_id, KnowledgeBase.user_id == current_user.id)
        .first()
    )
    if not kb:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge base not found.")

    docs = (
        db.query(Document)
        .filter(Document.knowledge_base_id == kb_id, Document.user_id == current_user.id)
        .all()
    )
    for doc in docs:
        doc.knowledge_base_id = None
        vector_store_service.update_document_knowledge_base(
            user_id=current_user.id,
            document_id=doc.id,
            knowledge_base_id=None,
        )

    kb_name = kb.name
    db.delete(kb)
    db.commit()

    log_activity(
        db,
        user_id=current_user.id,
        action="kb_deleted",
        resource_type="knowledge_base",
        resource_id=kb_id,
        details=f"Deleted knowledge base '{kb_name}'",
    )
    return {"message": f"Knowledge base '{kb_name}' deleted."}


@router.get("/{kb_id}/documents", response_model=List[DocumentResponse])
def list_kb_documents(
    kb_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List documents assigned to a specific user-owned knowledge base."""
    kb = (
        db.query(KnowledgeBase)
        .filter(KnowledgeBase.id == kb_id, KnowledgeBase.user_id == current_user.id)
        .first()
    )
    if not kb:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge base not found.")

    docs = (
        db.query(Document)
        .filter(Document.knowledge_base_id == kb_id, Document.user_id == current_user.id)
        .order_by(Document.created_at.desc())
        .all()
    )
    return [
        DocumentResponse(
            id=d.id,
            user_id=d.user_id,
            knowledge_base_id=d.knowledge_base_id,
            knowledge_base_name=kb.name,
            filename=d.filename,
            file_type=d.file_type,
            file_size=d.file_size,
            status=d.status,
            error_message=d.error_message,
            total_chunks=d.total_chunks,
            page_count=d.page_count,
            created_at=d.created_at,
        )
        for d in docs
    ]


@router.post("/{kb_id}/documents", response_model=KnowledgeBaseResponse)
def add_documents_to_kb(
    kb_id: int,
    payload: KnowledgeBaseDocumentAction,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Assign existing user-owned documents to this knowledge base and sync vector metadata."""
    kb = (
        db.query(KnowledgeBase)
        .filter(KnowledgeBase.id == kb_id, KnowledgeBase.user_id == current_user.id)
        .first()
    )
    if not kb:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge base not found.")

    docs = (
        db.query(Document)
        .filter(Document.id.in_(payload.document_ids), Document.user_id == current_user.id)
        .all()
    )
    for doc in docs:
        doc.knowledge_base_id = kb.id
        vector_store_service.update_document_knowledge_base(
            user_id=current_user.id,
            document_id=doc.id,
            knowledge_base_id=kb.id,
        )
    db.commit()
    semantic_cache_service.invalidate_user(current_user.id)
    return _serialize_kb(db, kb)


@router.delete("/{kb_id}/documents/{document_id}", response_model=KnowledgeBaseResponse)
def remove_document_from_kb(
    kb_id: int,
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Unassign a document from a knowledge base and sync vector metadata."""
    kb = (
        db.query(KnowledgeBase)
        .filter(KnowledgeBase.id == kb_id, KnowledgeBase.user_id == current_user.id)
        .first()
    )
    if not kb:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge base not found.")

    doc = (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.user_id == current_user.id,
            Document.knowledge_base_id == kb_id,
        )
        .first()
    )
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found in this knowledge base.",
        )

    doc.knowledge_base_id = None
    vector_store_service.update_document_knowledge_base(
        user_id=current_user.id,
        document_id=doc.id,
        knowledge_base_id=None,
    )
    db.commit()
    semantic_cache_service.invalidate_user(current_user.id)
    return _serialize_kb(db, kb)
