from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class KnowledgeBaseCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    description: str = Field("", max_length=1000)


class KnowledgeBaseUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=150)
    description: Optional[str] = Field(None, max_length=1000)


class KnowledgeBaseResponse(BaseModel):
    id: int
    user_id: int
    name: str
    description: str
    document_count: int = 0
    total_chunks: int = 0
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class KnowledgeBaseDocumentAction(BaseModel):
    document_ids: List[int] = Field(..., min_length=1)
