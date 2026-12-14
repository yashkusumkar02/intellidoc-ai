import time
from typing import Any, AsyncGenerator, Dict, List, Optional

import httpx
from langchain_core.messages import BaseMessage
from langchain_openai import ChatOpenAI
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.core.config import get_settings
from app.core.logging import get_logger
from app.schemas.settings import OpenRouterModelInfo

logger = get_logger(__name__)


class OpenRouterError(Exception):
    """Base error for OpenRouter API issues."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class OpenRouterConfigError(OpenRouterError):
    """Raised when the OpenRouter API key is missing or invalid."""

    def __init__(self, message: str):
        super().__init__(message, status_code=400)


class OpenRouterTransientError(OpenRouterError):
    """Raised on transient rate limits, timeouts, or 5xx errors eligible for retry."""

    def __init__(self, message: str, status_code: int = 503):
        super().__init__(message, status_code=status_code)


CURATED_MODELS: List[OpenRouterModelInfo] = [
    OpenRouterModelInfo(
        id="google/gemini-3.5-flash-lite",
        name="Google: Gemini 3.5 Flash Lite (Fastest)",
        context_length=1048576,
    ),
    OpenRouterModelInfo(
        id="google/gemini-2.5-flash-lite",
        name="Google: Gemini 2.5 Flash Lite (Ultra-Low Cost)",
        context_length=1048576,
    ),
    OpenRouterModelInfo(
        id="google/gemini-3.8-flash",
        name="Google: Gemini 3.8 Flash",
        context_length=1048576,
    ),
    OpenRouterModelInfo(
        id="google/gemini-4-hydrogen",
        name="Google: Gemini 4 Hydrogen",
        context_length=1048576,
    ),
    OpenRouterModelInfo(
        id="openai/gpt-6.2-astra",
        name="OpenAI: GPT-6.2 Astra",
        context_length=128000,
    ),
    OpenRouterModelInfo(
        id="anthropic/claude-fable-5.2",
        name="Anthropic: Claude Fable 5.2",
        context_length=200000,
    ),
    OpenRouterModelInfo(
        id="deepseek/deepseek-v4.1-flash-1017",
        name="DeepSeek: DeepSeek V4.1 Flash",
        context_length=65536,
    ),
]


class LLMService:
    """Centralized LLM configuration and OpenRouter invocation service."""

    def __init__(self) -> None:
        self._models_cache: Optional[List[OpenRouterModelInfo]] = None
        self._models_cache_ts: float = 0.0
        self._cache_ttl_seconds: float = 300.0

    def ensure_configured(self) -> str:
        """Verify OpenRouter API key is present and not a placeholder."""
        settings = get_settings()
        if not settings.is_openrouter_configured:
            raise OpenRouterConfigError(
                "OpenRouter API key is missing. Set OPENROUTER_API_KEY in backend/.env to enable AI responses."
            )
        return settings.OPENROUTER_API_KEY

    def get_chat_model(
        self,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        streaming: bool = False,
    ) -> ChatOpenAI:
        """Instantiate a LangChain ChatOpenAI client pointing at OpenRouter."""
        settings = get_settings()
        api_key = self.ensure_configured()

        selected_model = (model or settings.OPENROUTER_MODEL).strip()
        if not selected_model:
            selected_model = settings.OPENROUTER_MODEL

        return ChatOpenAI(
            model=selected_model,
            api_key=api_key,
            base_url=settings.OPENROUTER_BASE_URL,
            temperature=temperature if temperature is not None else settings.DEFAULT_TEMPERATURE,
            max_tokens=max_tokens if max_tokens is not None else settings.DEFAULT_MAX_TOKENS,
            timeout=settings.OPENROUTER_TIMEOUT_SECONDS,
            max_retries=0,
            streaming=streaming,
            default_headers={
                "HTTP-Referer": "https://intellidoc.ai",
                "X-Title": settings.APP_NAME,
            },
        )

    def fetch_available_models(self, force_refresh: bool = False) -> List[OpenRouterModelInfo]:
        """Fetch available models from OpenRouter API, falling back to curated defaults."""
        now = time.time()
        if (
            not force_refresh
            and self._models_cache is not None
            and (now - self._models_cache_ts) < self._cache_ttl_seconds
        ):
            return self._models_cache

        settings = get_settings()
        headers: Dict[str, str] = {}
        if settings.is_openrouter_configured:
            headers["Authorization"] = f"Bearer {settings.OPENROUTER_API_KEY}"

        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.get(f"{settings.OPENROUTER_BASE_URL}/models", headers=headers)
                if resp.status_code == 200:
                    payload = resp.json()
                    raw_models = payload.get("data", [])
                    parsed: List[OpenRouterModelInfo] = []
                    curated_ids = {m.id for m in CURATED_MODELS}
                    curated_first: List[OpenRouterModelInfo] = []
                    others: List[OpenRouterModelInfo] = []
                    for item in raw_models:
                        mid = item.get("id")
                        if not mid or mid.startswith("~") or ":batch" in mid:
                            continue
                        pricing = item.get("pricing") or {}
                        info = OpenRouterModelInfo(
                            id=mid,
                            name=item.get("name") or mid,
                            context_length=item.get("context_length"),
                            pricing_prompt=str(pricing.get("prompt")) if pricing.get("prompt") is not None else None,
                            pricing_completion=str(pricing.get("completion")) if pricing.get("completion") is not None else None,
                        )
                        if mid in curated_ids:
                            curated_first.append(info)
                        else:
                            others.append(info)
                    parsed = curated_first + others[:50]
                    if parsed:
                        self._models_cache = parsed
                        self._models_cache_ts = now
                        return parsed
        except Exception as exc:
            logger.warning("Could not fetch live OpenRouter model catalog: %s", exc)

        self._models_cache = CURATED_MODELS
        self._models_cache_ts = now
        return CURATED_MODELS

    def validate_model_name(self, model_id: str) -> bool:
        """Check whether a model identifier exists in OpenRouter catalog or curated list."""
        cleaned = (model_id or "").strip()
        if not cleaned or "/" not in cleaned:
            return False
        models = self.fetch_available_models()
        known_ids = {m.id for m in models} | {m.id for m in CURATED_MODELS}
        if cleaned in known_ids:
            return True
        # If live fetch succeeded with > curated models, enforce strict check; otherwise allow valid org/model slug
        if len(models) > len(CURATED_MODELS):
            return False
        return True

    def get_provider_status(self) -> Dict[str, Any]:
        """Return non-sensitive OpenRouter configuration & availability status."""
        settings = get_settings()
        if not settings.is_openrouter_configured:
            return {
                "configured": False,
                "status": "missing_key",
                "message": "OPENROUTER_API_KEY is not configured in backend/.env.",
            }
        try:
            with httpx.Client(timeout=8.0) as client:
                resp = client.get(
                    f"{settings.OPENROUTER_BASE_URL}/auth/key",
                    headers={"Authorization": f"Bearer {settings.OPENROUTER_API_KEY}"},
                )
            if resp.status_code == 200:
                return {
                    "configured": True,
                    "status": "connected",
                    "message": "OpenRouter API key verified and connected.",
                }
            if resp.status_code in (401, 403):
                return {
                    "configured": True,
                    "status": "invalid_key",
                    "message": "OpenRouter API key was rejected (401/403). Please verify your key.",
                }
            return {
                "configured": True,
                "status": "degraded",
                "message": f"OpenRouter returned HTTP {resp.status_code}.",
            }
        except Exception as exc:
            logger.warning("OpenRouter health probe failed: %s", exc)
            return {
                "configured": True,
                "status": "unreachable",
                "message": "OpenRouter API key is set, but network check could not reach OpenRouter.",
            }

    @staticmethod
    def _classify_exception(exc: Exception) -> OpenRouterError:
        msg = str(exc)
        lowered = msg.lower()
        if "401" in msg or "403" in msg or "invalid api key" in lowered or "unauthorized" in lowered:
            return OpenRouterConfigError(
                "OpenRouter authentication failed. Please check OPENROUTER_API_KEY in backend/.env."
            )
        if "404" in msg or "no endpoints found" in lowered or "not a valid model" in lowered:
            return OpenRouterError(
                f"Selected OpenRouter model is unavailable: {msg}",
                status_code=400,
            )
        if (
            "429" in msg
            or "rate limit" in lowered
            or "timeout" in lowered
            or "timed out" in lowered
            or "502" in msg
            or "503" in msg
            or "504" in msg
            or "connection" in lowered
        ):
            return OpenRouterTransientError(
                f"OpenRouter temporary error (rate limit or network): {msg}",
                status_code=503,
            )
        return OpenRouterError(f"OpenRouter request failed: {msg}", status_code=502)

    @retry(
        retry=retry_if_exception_type(OpenRouterTransientError),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        reraise=True,
    )
    def invoke_messages(
        self,
        messages: List[BaseMessage],
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> str:
        """Invoke OpenRouter chat model synchronously with exponential backoff retries."""
        llm = self.get_chat_model(
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            streaming=False,
        )
        try:
            response = llm.invoke(messages)
            content = response.content
            if isinstance(content, list):
                return "".join(
                    part.get("text", "") if isinstance(part, dict) else str(part)
                    for part in content
                )
            return str(content)
        except OpenRouterError:
            raise
        except Exception as exc:
            raise self._classify_exception(exc) from exc

    async def ainvoke_messages(
        self,
        messages: List[BaseMessage],
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> str:
        """Invoke OpenRouter chat model asynchronously with exponential backoff retries."""
        @retry(
            retry=retry_if_exception_type(OpenRouterTransientError),
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=1, min=1, max=8),
            reraise=True,
        )
        async def _run() -> str:
            llm = self.get_chat_model(
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                streaming=False,
            )
            try:
                response = await llm.ainvoke(messages)
                content = response.content
                if isinstance(content, list):
                    return "".join(
                        part.get("text", "") if isinstance(part, dict) else str(part)
                        for part in content
                    )
                return str(content)
            except OpenRouterError:
                raise
            except Exception as exc:
                raise self._classify_exception(exc) from exc

        return await _run()

    async def astream_messages(
        self,
        messages: List[BaseMessage],
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> AsyncGenerator[str, None]:
        """Stream tokens from OpenRouter asynchronously."""
        llm = self.get_chat_model(
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            streaming=True,
        )
        try:
            async for chunk in llm.astream(messages):
                text = chunk.content
                if isinstance(text, list):
                    text = "".join(
                        part.get("text", "") if isinstance(part, dict) else str(part)
                        for part in text
                    )
                if text:
                    yield str(text)
        except OpenRouterError:
            raise
        except Exception as exc:
            raise self._classify_exception(exc) from exc


llm_service = LLMService()
