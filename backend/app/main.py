from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api import analytics, auth, chat, documents, health, knowledge_bases, settings
from app.core.config import get_settings
from app.core.logging import get_logger, setup_logging
from app.core.rate_limit import limiter
from app.database.session import init_db

setup_logging()
logger = get_logger(__name__)
app_settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initializing %s database and storage directories...", app_settings.APP_NAME)
    app_settings.upload_path
    app_settings.chroma_path
    init_db()
    yield
    logger.info("Shutting down %s...", app_settings.APP_NAME)


app = FastAPI(
    title="IntelliDoc AI – Intelligent Document Assistant API",
    description="Agentic RAG platform powered by FastAPI, LangChain, LangGraph, ChromaDB, and OpenRouter.",
    version="1.0.0",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=app_settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(knowledge_bases.router)
app.include_router(chat.router)
app.include_router(analytics.router)
app.include_router(settings.router)


@app.get("/", tags=["Root"])
def root():
    return {
        "name": app_settings.APP_NAME,
        "docs": "/docs",
        "health": "/api/health",
    }
