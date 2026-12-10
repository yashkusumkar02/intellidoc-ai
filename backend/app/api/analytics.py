from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Dict

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database.session import get_db
from app.models.activity import ActivityLog
from app.models.conversation import Conversation, Message
from app.models.document import Document
from app.models.knowledge_base import KnowledgeBase
from app.models.user import User
from app.schemas.analytics import (
    ActivityItem,
    AnalyticsOverviewResponse,
    DailyActivityPoint,
    FileTypeStat,
    KnowledgeBaseUsage,
    StatusStat,
)

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


@router.get("/overview", response_model=AnalyticsOverviewResponse)
def get_analytics_overview(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Compute real-time document, knowledge base, chunk, and conversation statistics."""
    uid = current_user.id

    docs = db.query(Document).filter(Document.user_id == uid).all()
    total_documents = len(docs)
    indexed_documents = sum(1 for d in docs if d.status == "indexed")
    processing_documents = sum(1 for d in docs if d.status in {"pending", "processing"})
    failed_documents = sum(1 for d in docs if d.status == "failed")
    total_chunks = sum(d.total_chunks or 0 for d in docs)

    type_counts: Dict[str, int] = defaultdict(int)
    status_counts: Dict[str, int] = defaultdict(int)
    for d in docs:
        type_counts[d.file_type.upper()] += 1
        status_counts[d.status] += 1

    kbs = db.query(KnowledgeBase).filter(KnowledgeBase.user_id == uid).all()
    total_knowledge_bases = len(kbs)

    convs = db.query(Conversation).filter(Conversation.user_id == uid).all()
    total_conversations = len(convs)

    total_questions_asked = (
        db.query(func.count(Message.id))
        .join(Conversation, Message.conversation_id == Conversation.id)
        .filter(Conversation.user_id == uid, Message.role == "user")
        .scalar()
        or 0
    )

    kb_usage = []
    for kb in kbs:
        kb_docs = [d for d in docs if d.knowledge_base_id == kb.id]
        kb_convs = [c for c in convs if c.knowledge_base_id == kb.id]
        kb_usage.append(
            KnowledgeBaseUsage(
                id=kb.id,
                name=kb.name,
                document_count=len(kb_docs),
                chunk_count=sum(d.total_chunks or 0 for d in kb_docs),
                conversation_count=len(kb_convs),
            )
        )
    kb_usage.sort(key=lambda item: (item.document_count + item.conversation_count), reverse=True)

    recent_logs = (
        db.query(ActivityLog)
        .filter(ActivityLog.user_id == uid)
        .order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc())
        .limit(15)
        .all()
    )
    recent_activity = [
        ActivityItem(
            id=item.id,
            action=item.action,
            resource_type=item.resource_type,
            resource_id=item.resource_id,
            details=item.details,
            created_at=item.created_at,
        )
        for item in recent_logs
    ]

    # 7-day rolling timeline for charts
    today = datetime.now(timezone.utc).date()
    day_buckets: Dict[str, Dict[str, int]] = {}
    for offset in range(6, -1, -1):
        d_str = (today - timedelta(days=offset)).isoformat()
        day_buckets[d_str] = {"documents": 0, "questions": 0}

    for d in docs:
        if d.created_at:
            key = d.created_at.date().isoformat()
            if key in day_buckets:
                day_buckets[key]["documents"] += 1

    user_messages = (
        db.query(Message.created_at)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .filter(Conversation.user_id == uid, Message.role == "user")
        .all()
    )
    for (created_at,) in user_messages:
        if created_at:
            key = created_at.date().isoformat()
            if key in day_buckets:
                day_buckets[key]["questions"] += 1

    daily_activity = [
        DailyActivityPoint(date=dt, documents=vals["documents"], questions=vals["questions"])
        for dt, vals in day_buckets.items()
    ]

    return AnalyticsOverviewResponse(
        total_documents=total_documents,
        indexed_documents=indexed_documents,
        processing_documents=processing_documents,
        failed_documents=failed_documents,
        total_knowledge_bases=total_knowledge_bases,
        total_chunks=total_chunks,
        total_conversations=total_conversations,
        total_questions_asked=int(total_questions_asked),
        documents_by_type=[
            FileTypeStat(file_type=k, count=v) for k, v in sorted(type_counts.items())
        ],
        documents_by_status=[
            StatusStat(status=k, count=v) for k, v in sorted(status_counts.items())
        ],
        most_used_knowledge_bases=kb_usage[:6],
        recent_activity=recent_activity,
        daily_activity=daily_activity,
    )
