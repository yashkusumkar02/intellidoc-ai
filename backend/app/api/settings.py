from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database.session import get_db
from app.models.settings import UserSettings
from app.models.user import User
from app.schemas.settings import SettingsResponse, SettingsUpdate
from app.services.llm_service import llm_service

router = APIRouter(prefix="/api/settings", tags=["Settings"])


def _get_or_create_settings(db: Session, user_id: int) -> UserSettings:
    record = db.query(UserSettings).filter(UserSettings.user_id == user_id).first()
    if not record:
        record = UserSettings(user_id=user_id)
        db.add(record)
        db.commit()
        db.refresh(record)
    return record


def _build_settings_response(record: UserSettings, refresh_models: bool = False) -> SettingsResponse:
    provider = llm_service.get_provider_status()
    models = llm_service.fetch_available_models(force_refresh=refresh_models)
    return SettingsResponse(
        id=record.id,
        user_id=record.user_id,
        selected_model=record.selected_model,
        rag_mode=record.rag_mode,  # type: ignore[arg-type]
        chunk_size=record.chunk_size,
        chunk_overlap=record.chunk_overlap,
        top_k=record.top_k,
        temperature=record.temperature,
        max_tokens=record.max_tokens,
        retrieval_strategy=record.retrieval_strategy,  # type: ignore[arg-type]
        theme=record.theme,  # type: ignore[arg-type]
        provider_configured=provider["configured"],
        provider_status=provider["status"],
        available_models=models,
    )


@router.get("", response_model=SettingsResponse)
def get_settings_endpoint(
    refresh_models: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Fetch user AI, retrieval, appearance, and OpenRouter provider status settings."""
    record = _get_or_create_settings(db, current_user.id)
    return _build_settings_response(record, refresh_models=refresh_models)


@router.put("", response_model=SettingsResponse)
def update_settings_endpoint(
    payload: SettingsUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Update user AI model, RAG mode, chunking, retrieval, and theme preferences."""
    record = _get_or_create_settings(db, current_user.id)

    if payload.selected_model is not None:
        if not llm_service.validate_model_name(payload.selected_model):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Model '{payload.selected_model}' is not a valid or available OpenRouter model.",
            )
        record.selected_model = payload.selected_model.strip()

    new_chunk_size = payload.chunk_size if payload.chunk_size is not None else record.chunk_size
    new_chunk_overlap = payload.chunk_overlap if payload.chunk_overlap is not None else record.chunk_overlap
    if new_chunk_overlap >= new_chunk_size:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Chunk overlap must be smaller than chunk size.",
        )

    if payload.rag_mode is not None:
        record.rag_mode = payload.rag_mode
    if payload.chunk_size is not None:
        record.chunk_size = payload.chunk_size
    if payload.chunk_overlap is not None:
        record.chunk_overlap = payload.chunk_overlap
    if payload.top_k is not None:
        record.top_k = payload.top_k
    if payload.temperature is not None:
        record.temperature = payload.temperature
    if payload.max_tokens is not None:
        record.max_tokens = payload.max_tokens
    if payload.retrieval_strategy is not None:
        record.retrieval_strategy = payload.retrieval_strategy
    if payload.theme is not None:
        record.theme = payload.theme

    db.commit()
    db.refresh(record)
    return _build_settings_response(record)
