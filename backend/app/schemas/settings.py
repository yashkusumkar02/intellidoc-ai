from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class OpenRouterModelInfo(BaseModel):
    id: str
    name: str
    context_length: Optional[int] = None
    pricing_prompt: Optional[str] = None
    pricing_completion: Optional[str] = None


class SettingsResponse(BaseModel):
    id: int
    user_id: int
    selected_model: str
    rag_mode: Literal["traditional", "agentic"]
    chunk_size: int
    chunk_overlap: int
    top_k: int
    temperature: float
    max_tokens: int
    retrieval_strategy: Literal["similarity", "mmr"]
    theme: Literal["light", "dark", "system"]
    provider_configured: bool = False
    provider_status: str = "missing_key"
    available_models: List[OpenRouterModelInfo] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class SettingsUpdate(BaseModel):
    selected_model: Optional[str] = Field(None, min_length=2, max_length=150)
    rag_mode: Optional[Literal["traditional", "agentic"]] = None
    chunk_size: Optional[int] = Field(None, ge=200, le=4000)
    chunk_overlap: Optional[int] = Field(None, ge=0, le=1000)
    top_k: Optional[int] = Field(None, ge=1, le=20)
    temperature: Optional[float] = Field(None, ge=0.0, le=1.5)
    max_tokens: Optional[int] = Field(None, ge=128, le=16384)
    retrieval_strategy: Optional[Literal["similarity", "mmr"]] = None
    theme: Optional[Literal["light", "dark", "system"]] = None
