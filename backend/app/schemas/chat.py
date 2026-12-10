from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class Citation(BaseModel):
    index: int
    document_id: int
    document_name: str
    knowledge_base_id: Optional[int] = None
    chunk_id: str
    page_number: Optional[int] = None
    snippet: str
    relevance_score: Optional[float] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=8000)
    conversation_id: Optional[int] = None
    knowledge_base_id: Optional[int] = None
    document_ids: Optional[List[int]] = None
    rag_mode: Optional[Literal["traditional", "agentic"]] = None
    top_k: Optional[int] = Field(None, ge=1, le=20)
    model: Optional[str] = None
    regenerate: bool = False


class MessageResponse(BaseModel):
    id: int
    conversation_id: int
    role: str
    content: str
    citations: List[Citation] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ConversationCreate(BaseModel):
    title: str = Field("New Conversation", min_length=1, max_length=255)
    knowledge_base_id: Optional[int] = None


class ConversationUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    knowledge_base_id: Optional[int] = None


class ConversationResponse(BaseModel):
    id: int
    user_id: int
    knowledge_base_id: Optional[int] = None
    knowledge_base_name: Optional[str] = None
    title: str
    message_count: int = 0
    last_message_preview: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ConversationDetailResponse(ConversationResponse):
    messages: List[MessageResponse] = Field(default_factory=list)


class ChatResponse(BaseModel):
    conversation_id: int
    user_message: MessageResponse
    assistant_message: MessageResponse
