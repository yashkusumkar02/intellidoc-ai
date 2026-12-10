import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.agents.agentic_rag import run_agentic_rag, stream_agentic_rag
from app.core.config import get_settings
from app.core.deps import get_current_user
from app.core.logging import get_logger
from app.core.rate_limit import limiter
from app.database.session import SessionLocal, get_db
from app.models.conversation import Conversation, Message
from app.models.document import Document
from app.models.knowledge_base import KnowledgeBase
from app.models.settings import UserSettings
from app.models.user import User
from app.rag.traditional_rag import run_traditional_rag, stream_traditional_rag
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    Citation,
    ConversationCreate,
    ConversationDetailResponse,
    ConversationResponse,
    ConversationUpdate,
    MessageResponse,
)
from app.services.activity_service import log_activity
from app.services.llm_service import OpenRouterError

logger = get_logger(__name__)
router = APIRouter(prefix="/api/chat", tags=["Chat & RAG"])


def _parse_json_field(raw: Optional[str], default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def _serialize_message(msg: Message) -> MessageResponse:
    raw_citations = _parse_json_field(msg.citations_json, [])
    citations = [Citation(**c) for c in raw_citations if isinstance(c, dict)]
    metadata = _parse_json_field(msg.metadata_json, {})
    return MessageResponse(
        id=msg.id,
        conversation_id=msg.conversation_id,
        role=msg.role,
        content=msg.content,
        citations=citations,
        metadata=metadata if isinstance(metadata, dict) else {},
        created_at=msg.created_at,
    )


def _serialize_conversation(conv: Conversation) -> ConversationResponse:
    messages = conv.messages or []
    last_preview = messages[-1].content[:100] if messages else None
    kb_name = conv.knowledge_base.name if conv.knowledge_base else None
    return ConversationResponse(
        id=conv.id,
        user_id=conv.user_id,
        knowledge_base_id=conv.knowledge_base_id,
        knowledge_base_name=kb_name,
        title=conv.title,
        message_count=len(messages),
        last_message_preview=last_preview,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


def _resolve_chat_context(
    db: Session,
    user: User,
    payload: ChatRequest,
) -> tuple[Conversation, List[Dict[str, str]], str, str, int, float, int, Optional[int], Optional[List[int]]]:
    """Validate KB/document ownership, load/create conversation, and read user RAG settings."""
    user_settings = db.query(UserSettings).filter(UserSettings.user_id == user.id).first()
    app_settings = get_settings()

    rag_mode = payload.rag_mode or (user_settings.rag_mode if user_settings else "agentic")
    model = payload.model or (user_settings.selected_model if user_settings else app_settings.OPENROUTER_MODEL)
    top_k = payload.top_k or (user_settings.top_k if user_settings else app_settings.DEFAULT_TOP_K)
    temperature = user_settings.temperature if user_settings else app_settings.DEFAULT_TEMPERATURE
    max_tokens = user_settings.max_tokens if user_settings else app_settings.DEFAULT_MAX_TOKENS

    if payload.knowledge_base_id is not None:
        kb = (
            db.query(KnowledgeBase)
            .filter(
                KnowledgeBase.id == payload.knowledge_base_id,
                KnowledgeBase.user_id == user.id,
            )
            .first()
        )
        if not kb:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Selected knowledge base not found.",
            )

    validated_doc_ids: Optional[List[int]] = None
    if payload.document_ids:
        owned_docs = (
            db.query(Document.id)
            .filter(Document.id.in_(payload.document_ids), Document.user_id == user.id)
            .all()
        )
        validated_doc_ids = [row[0] for row in owned_docs]
        if len(validated_doc_ids) != len(set(payload.document_ids)):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="One or more selected documents were not found.",
            )

    if payload.conversation_id is not None:
        conv = (
            db.query(Conversation)
            .filter(
                Conversation.id == payload.conversation_id,
                Conversation.user_id == user.id,
            )
            .first()
        )
        if not conv:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found.",
            )
        if payload.knowledge_base_id is not None and conv.knowledge_base_id != payload.knowledge_base_id:
            conv.knowledge_base_id = payload.knowledge_base_id
    else:
        title_text = payload.query.strip()[:60]
        if len(payload.query.strip()) > 60:
            title_text += "..."
        conv = Conversation(
            user_id=user.id,
            knowledge_base_id=payload.knowledge_base_id,
            title=title_text or "New Conversation",
        )
        db.add(conv)
        db.commit()
        db.refresh(conv)

    # If regenerating, drop the last assistant message if present
    if payload.regenerate and conv.messages:
        last_msg = conv.messages[-1]
        if last_msg.role == "assistant":
            db.delete(last_msg)
            db.commit()
            db.refresh(conv)

    history = [
        {"role": m.role, "content": m.content}
        for m in conv.messages
        if m.role in {"user", "assistant"}
    ]

    return (
        conv,
        history,
        rag_mode,
        model,
        top_k,
        temperature,
        max_tokens,
        payload.knowledge_base_id if payload.knowledge_base_id is not None else conv.knowledge_base_id,
        validated_doc_ids,
    )


@router.post("", response_model=ChatResponse)
@limiter.limit("30/minute")
async def chat_endpoint(
    request: Request,
    payload: ChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Execute Traditional or Agentic RAG query and persist conversation messages."""
    (
        conv,
        history,
        rag_mode,
        model,
        top_k,
        temperature,
        max_tokens,
        kb_id,
        doc_ids,
    ) = _resolve_chat_context(db, current_user, payload)

    # Persist user message (unless regenerating the immediately preceding user turn)
    if payload.regenerate and conv.messages and conv.messages[-1].role == "user":
        user_msg = conv.messages[-1]
        history = history[:-1]
    else:
        user_msg = Message(
            conversation_id=conv.id,
            role="user",
            content=payload.query.strip(),
        )
        db.add(user_msg)
        db.commit()
        db.refresh(user_msg)

    try:
        if rag_mode == "traditional":
            rag_result = await run_traditional_rag(
                query=payload.query.strip(),
                user_id=current_user.id,
                chat_history=history,
                knowledge_base_id=kb_id,
                document_ids=doc_ids,
                top_k=top_k,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        else:
            rag_result = await run_agentic_rag(
                query=payload.query.strip(),
                user_id=current_user.id,
                chat_history=history,
                knowledge_base_id=kb_id,
                document_ids=doc_ids,
                top_k=top_k,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
            )
    except OpenRouterError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    assistant_msg = Message(
        conversation_id=conv.id,
        role="assistant",
        content=rag_result["answer"],
        citations_json=json.dumps(rag_result.get("citations", [])),
        metadata_json=json.dumps(rag_result.get("metadata", {})),
    )
    conv.updated_at = datetime.now(timezone.utc)
    db.add(assistant_msg)
    db.commit()
    db.refresh(assistant_msg)

    log_activity(
        db,
        user_id=current_user.id,
        action="question_asked",
        resource_type="conversation",
        resource_id=conv.id,
        details=f"Asked via {rag_mode.upper()} RAG: '{payload.query.strip()[:80]}'",
    )

    return ChatResponse(
        conversation_id=conv.id,
        user_message=_serialize_message(user_msg),
        assistant_message=_serialize_message(assistant_msg),
    )


@router.post("/stream")
@limiter.limit("30/minute")
async def chat_stream_endpoint(
    request: Request,
    payload: ChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Stream RAG status updates, verified citations, and answer tokens via Server-Sent Events."""
    (
        conv,
        history,
        rag_mode,
        model,
        top_k,
        temperature,
        max_tokens,
        kb_id,
        doc_ids,
    ) = _resolve_chat_context(db, current_user, payload)

    if payload.regenerate and conv.messages and conv.messages[-1].role == "user":
        user_msg = conv.messages[-1]
        history = history[:-1]
    else:
        user_msg = Message(
            conversation_id=conv.id,
            role="user",
            content=payload.query.strip(),
        )
        db.add(user_msg)
        db.commit()
        db.refresh(user_msg)

    conv_id = conv.id
    user_id = current_user.id
    user_msg_serialized = _serialize_message(user_msg).model_dump(mode="json")
    query_text = payload.query.strip()

    async def event_generator():
        yield f"data: {json.dumps({'type': 'init', 'conversation_id': conv_id, 'user_message': user_msg_serialized})}\n\n"
        try:
            stream_fn = stream_traditional_rag if rag_mode == "traditional" else stream_agentic_rag
            final_answer = ""
            final_citations: List[Dict[str, Any]] = []
            final_metadata: Dict[str, Any] = {}

            async for event in stream_fn(
                query=query_text,
                user_id=user_id,
                chat_history=history,
                knowledge_base_id=kb_id,
                document_ids=doc_ids,
                top_k=top_k,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
            ):
                if event.get("type") == "done":
                    final_answer = event.get("answer", "")
                    final_citations = event.get("citations", [])
                    final_metadata = event.get("metadata", {})
                    # Persist assistant message in fresh session
                    persist_db = SessionLocal()
                    try:
                        conv_row = persist_db.query(Conversation).filter(Conversation.id == conv_id).first()
                        assistant_msg = Message(
                            conversation_id=conv_id,
                            role="assistant",
                            content=final_answer,
                            citations_json=json.dumps(final_citations),
                            metadata_json=json.dumps(final_metadata),
                        )
                        persist_db.add(assistant_msg)
                        if conv_row:
                            conv_row.updated_at = datetime.now(timezone.utc)
                        persist_db.commit()
                        persist_db.refresh(assistant_msg)
                        log_activity(
                            persist_db,
                            user_id=user_id,
                            action="question_asked",
                            resource_type="conversation",
                            resource_id=conv_id,
                            details=f"Asked via {rag_mode.upper()} RAG: '{query_text[:80]}'",
                        )
                        event["assistant_message"] = _serialize_message(assistant_msg).model_dump(mode="json")
                    finally:
                        persist_db.close()

                yield f"data: {json.dumps(event)}\n\n"
        except OpenRouterError as exc:
            yield f"data: {json.dumps({'type': 'error', 'detail': exc.message})}\n\n"
        except Exception as exc:
            logger.exception("Streaming error in conversation %s: %s", conv_id, exc)
            yield f"data: {json.dumps({'type': 'error', 'detail': 'An unexpected error occurred while generating the response.'})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/conversations", response_model=List[ConversationResponse])
def list_conversations(
    search: Optional[str] = Query(None),
    knowledge_base_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List conversations belonging to the authenticated user."""
    query = db.query(Conversation).filter(Conversation.user_id == current_user.id)
    if search:
        query = query.filter(Conversation.title.ilike(f"%{search.strip()}%"))
    if knowledge_base_id is not None:
        query = query.filter(Conversation.knowledge_base_id == knowledge_base_id)
    convs = query.order_by(Conversation.updated_at.desc(), Conversation.id.desc()).all()
    return [_serialize_conversation(c) for c in convs]


@router.post("/conversations", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
def create_conversation(
    payload: ConversationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a new empty conversation."""
    if payload.knowledge_base_id is not None:
        kb = (
            db.query(KnowledgeBase)
            .filter(
                KnowledgeBase.id == payload.knowledge_base_id,
                KnowledgeBase.user_id == current_user.id,
            )
            .first()
        )
        if not kb:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Knowledge base not found.",
            )
    conv = Conversation(
        user_id=current_user.id,
        knowledge_base_id=payload.knowledge_base_id,
        title=payload.title.strip(),
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return _serialize_conversation(conv)


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailResponse)
def get_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve full message history and citations for a user-owned conversation."""
    conv = (
        db.query(Conversation)
        .filter(
            Conversation.id == conversation_id,
            Conversation.user_id == current_user.id,
        )
        .first()
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    base = _serialize_conversation(conv)
    return ConversationDetailResponse(
        **base.model_dump(),
        messages=[_serialize_message(m) for m in conv.messages],
    )


@router.put("/conversations/{conversation_id}", response_model=ConversationResponse)
def update_conversation(
    conversation_id: int,
    payload: ConversationUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Rename a conversation or change its bound knowledge base."""
    conv = (
        db.query(Conversation)
        .filter(
            Conversation.id == conversation_id,
            Conversation.user_id == current_user.id,
        )
        .first()
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")

    if payload.title is not None:
        conv.title = payload.title.strip()
    if payload.knowledge_base_id is not None:
        kb = (
            db.query(KnowledgeBase)
            .filter(
                KnowledgeBase.id == payload.knowledge_base_id,
                KnowledgeBase.user_id == current_user.id,
            )
            .first()
        )
        if not kb:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge base not found.")
        conv.knowledge_base_id = payload.knowledge_base_id

    conv.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(conv)
    return _serialize_conversation(conv)


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_200_OK)
def delete_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete a user-owned conversation and all its messages."""
    conv = (
        db.query(Conversation)
        .filter(
            Conversation.id == conversation_id,
            Conversation.user_id == current_user.id,
        )
        .first()
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")

    title = conv.title
    db.delete(conv)
    db.commit()
    return {"message": f"Conversation '{title}' deleted."}
