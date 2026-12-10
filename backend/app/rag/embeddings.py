from functools import lru_cache
from typing import TYPE_CHECKING, List

from app.core.config import get_settings
from app.core.logging import get_logger

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer

logger = get_logger(__name__)


class LocalEmbeddingService:
    """Wrapper around Hugging Face SentenceTransformer for local embeddings."""

    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self._model: "SentenceTransformer | None" = None

    @property
    def model(self) -> "SentenceTransformer":
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            logger.info("Loading local embedding model: %s", self.model_name)
            self._model = SentenceTransformer(self.model_name)
        return self._model

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """Embed a batch of document chunk texts."""
        if not texts:
            return []
        vectors = self.model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return [vec.tolist() for vec in vectors]

    def embed_query(self, query: str) -> List[float]:
        """Embed a single search query using the identical embedding model."""
        vector = self.model.encode([query], normalize_embeddings=True, show_progress_bar=False)[0]
        return vector.tolist()


@lru_cache()
def get_embedding_service() -> LocalEmbeddingService:
    settings = get_settings()
    return LocalEmbeddingService(model_name=settings.EMBEDDING_MODEL)
