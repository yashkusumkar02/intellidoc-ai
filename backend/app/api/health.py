from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db

router = APIRouter(prefix="/api", tags=["Health"])


@router.get("/health")
def health_check(db: Session = Depends(get_db)):
    """Return API, database, and OpenRouter configuration health status."""
    settings = get_settings()
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    return {
        "status": "healthy" if db_ok else "degraded",
        "app": settings.APP_NAME,
        "database": "connected" if db_ok else "error",
        "embedding_model": settings.EMBEDDING_MODEL,
        "openrouter_configured": settings.is_openrouter_configured,
        "default_model": settings.OPENROUTER_MODEL,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
