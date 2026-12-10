from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict


class DocumentResponse(BaseModel):
    id: int
    user_id: int
    knowledge_base_id: Optional[int] = None
    knowledge_base_name: Optional[str] = None
    filename: str
    file_type: str
    file_size: int
    status: str
    error_message: Optional[str] = None
    total_chunks: int
    page_count: Optional[int] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DocumentPreviewChunk(BaseModel):
    chunk_id: str
    chunk_index: int
    page_number: Optional[int] = None
    content: str


class DocumentPreviewResponse(BaseModel):
    id: int
    filename: str
    file_type: str
    file_size: int
    status: str
    total_chunks: int
    page_count: Optional[int] = None
    extracted_text: str
    chunks: List[DocumentPreviewChunk] = []


class DocumentUploadResponse(BaseModel):
    documents: List[DocumentResponse]
    message: str
