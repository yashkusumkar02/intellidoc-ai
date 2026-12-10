from sqlalchemy import Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.config import get_settings
from app.database.session import Base


class UserSettings(Base):
    __tablename__ = "settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    selected_model: Mapped[str] = mapped_column(
        String(150),
        default=lambda: get_settings().OPENROUTER_MODEL,
        nullable=False,
    )
    rag_mode: Mapped[str] = mapped_column(String(30), default="agentic", nullable=False)
    chunk_size: Mapped[int] = mapped_column(
        Integer, default=lambda: get_settings().DEFAULT_CHUNK_SIZE, nullable=False
    )
    chunk_overlap: Mapped[int] = mapped_column(
        Integer, default=lambda: get_settings().DEFAULT_CHUNK_OVERLAP, nullable=False
    )
    top_k: Mapped[int] = mapped_column(
        Integer, default=lambda: get_settings().DEFAULT_TOP_K, nullable=False
    )
    temperature: Mapped[float] = mapped_column(
        Float, default=lambda: get_settings().DEFAULT_TEMPERATURE, nullable=False
    )
    max_tokens: Mapped[int] = mapped_column(
        Integer, default=lambda: get_settings().DEFAULT_MAX_TOKENS, nullable=False
    )
    retrieval_strategy: Mapped[str] = mapped_column(
        String(30), default="similarity", nullable=False
    )
    theme: Mapped[str] = mapped_column(String(20), default="system", nullable=False)

    user = relationship("User", back_populates="settings")
