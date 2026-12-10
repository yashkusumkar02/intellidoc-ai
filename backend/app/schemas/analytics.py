from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


class FileTypeStat(BaseModel):
    file_type: str
    count: int


class StatusStat(BaseModel):
    status: str
    count: int


class KnowledgeBaseUsage(BaseModel):
    id: int
    name: str
    document_count: int
    chunk_count: int
    conversation_count: int


class ActivityItem(BaseModel):
    id: int
    action: str
    resource_type: str
    resource_id: Optional[int] = None
    details: str
    created_at: datetime


class DailyActivityPoint(BaseModel):
    date: str
    documents: int
    questions: int


class AnalyticsOverviewResponse(BaseModel):
    total_documents: int
    indexed_documents: int
    processing_documents: int
    failed_documents: int
    total_knowledge_bases: int
    total_chunks: int
    total_conversations: int
    total_questions_asked: int
    documents_by_type: List[FileTypeStat]
    documents_by_status: List[StatusStat]
    most_used_knowledge_bases: List[KnowledgeBaseUsage]
    recent_activity: List[ActivityItem]
    daily_activity: List[DailyActivityPoint]
