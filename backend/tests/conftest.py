import os
from pathlib import Path
from typing import List
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Configure isolated test environment before importing app modules
TEST_ROOT = Path(__file__).resolve().parent / ".test_runtime"
TEST_ROOT.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("DATABASE_URL", f"sqlite:///{TEST_ROOT / 'test.db'}")
os.environ.setdefault("SECRET_KEY", "test-secret-key-do-not-use-in-prod")
os.environ.setdefault("OPENROUTER_API_KEY", "")

from app.core.config import get_settings
from app.database.session import Base, get_db
from app.main import app
from app.rag.vector_store import vector_store_service


class DeterministicFakeEmbeddingService:
    """Fast deterministic 8-dim embedding generator for unit & integration tests."""

    def _encode_one(self, text: str) -> List[float]:
        lowered = text.lower()
        # Semantic-ish buckets so relevant queries match relevant documents in ChromaDB tests
        vec = [
            float(lowered.count("revenue") + lowered.count("financial") + lowered.count("q4") + 0.1),
            float(lowered.count("policy") + lowered.count("security") + lowered.count("compliance") + 0.1),
            float(lowered.count("python") + lowered.count("fastapi") + lowered.count("architecture") + 0.1),
            float(lowered.count("contract") + lowered.count("clause") + lowered.count("legal") + 0.1),
            float(lowered.count("alice") + lowered.count("employee") + lowered.count("salary") + 0.1),
            float(lowered.count("machine") + lowered.count("learning") + lowered.count("rag") + 0.1),
            float(len(text) % 13 + 1) / 13.0,
            0.5,
        ]
        norm = sum(x * x for x in vec) ** 0.5
        return [x / norm for x in vec]

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return [self._encode_one(t) for t in texts]

    def embed_query(self, query: str) -> List[float]:
        return self._encode_one(query)


@pytest.fixture()
def isolated_env(tmp_path: Path):
    """Provide an isolated SQLite DB, upload dir, ChromaDB dir, and deterministic embeddings."""
    db_file = tmp_path / "test_app.db"
    upload_dir = tmp_path / "uploads"
    chroma_dir = tmp_path / "chroma_db"
    upload_dir.mkdir(parents=True, exist_ok=True)
    chroma_dir.mkdir(parents=True, exist_ok=True)

    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    # Reset Chroma client to isolated tmp directory
    vector_store_service._client = None
    vector_store_service.persist_directory = str(chroma_dir)

    fake_embedder = DeterministicFakeEmbeddingService()

    settings = get_settings()
    old_upload_dir = settings.UPLOAD_DIR
    old_chroma_dir = settings.CHROMA_PERSIST_DIR
    old_api_key = settings.OPENROUTER_API_KEY
    settings.UPLOAD_DIR = str(upload_dir)
    settings.CHROMA_PERSIST_DIR = str(chroma_dir)

    with patch("app.rag.vector_store.get_embedding_service", return_value=fake_embedder), \
         patch("app.rag.semantic_cache.get_embedding_service", return_value=fake_embedder), \
         patch("app.services.document_service.SessionLocal", TestingSessionLocal), \
         patch("app.api.chat.SessionLocal", TestingSessionLocal):
        yield {
            "client": TestClient(app),
            "SessionLocal": TestingSessionLocal,
            "upload_dir": upload_dir,
            "chroma_dir": chroma_dir,
            "settings": settings,
            "fake_embedder": fake_embedder,
        }

    settings.UPLOAD_DIR = old_upload_dir
    settings.CHROMA_PERSIST_DIR = old_chroma_dir
    settings.OPENROUTER_API_KEY = old_api_key
    vector_store_service._client = None
    app.dependency_overrides.clear()
