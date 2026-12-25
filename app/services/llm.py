import os
from typing import Any, Optional, Type

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel

from app.models.schemas import Roadmap

load_dotenv()

_llm_instance: Optional[ChatGoogleGenerativeAI] = None
_llm_cache_key: Optional[tuple[str, str]] = None


class LLMConfigurationError(RuntimeError):
    """Raised when Gemini LLM credentials or configuration are missing."""


def get_gemini_model_name() -> str:
    return os.getenv("GEMINI_MODEL", "gemini-1.5-flash").strip() or "gemini-1.5-flash"


def _resolve_api_key() -> str:
    api_key = (os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key:
        raise LLMConfigurationError(
            "Gemini API key is not configured. Set GOOGLE_API_KEY or GEMINI_API_KEY."
        )
    return api_key


def get_llm() -> ChatGoogleGenerativeAI:
    """Lazily create and cache the Gemini chat model instance."""
    global _llm_instance, _llm_cache_key

    api_key = _resolve_api_key()
    model_name = get_gemini_model_name()
    cache_key = (model_name, api_key)

    if _llm_instance is None or _llm_cache_key != cache_key:
        _llm_instance = ChatGoogleGenerativeAI(
            model=model_name,
            api_key=api_key,
        )
        _llm_cache_key = cache_key

    return _llm_instance


def reset_llm_cache() -> None:
    """Clear cached LLM client (useful in tests when env vars change)."""
    global _llm_instance, _llm_cache_key
    _llm_instance = None
    _llm_cache_key = None


def get_structured_llm(schema: Type[BaseModel]) -> Any:
    return get_llm().with_structured_output(schema)


class _LazyLLMProxy:
    """Defers ChatGoogleGenerativeAI construction until an LLM method is invoked."""

    def invoke(self, *args: Any, **kwargs: Any) -> Any:
        return get_llm().invoke(*args, **kwargs)

    def with_structured_output(self, schema: Type[BaseModel], **kwargs: Any) -> Any:
        return get_llm().with_structured_output(schema, **kwargs)

    def bind_tools(self, tools: Any, **kwargs: Any) -> Any:
        return get_llm().bind_tools(tools, **kwargs)

    def __getattr__(self, name: str) -> Any:
        return getattr(get_llm(), name)


llm = _LazyLLMProxy()


class _LazyStructuredRoadmapProxy:
    def invoke(self, *args: Any, **kwargs: Any) -> Any:
        return get_structured_llm(Roadmap).invoke(*args, **kwargs)


structured_llm = _LazyStructuredRoadmapProxy()


def extract_text(response: Any) -> str:
    """Safely extract string text from an LLM response.

    Gemini may return response.content as a list of parts rather than a plain
    string. This helper normalises both cases to a single stripped string.
    """
    raw = response.content
    if isinstance(raw, list):
        return " ".join(
            part.get("text", "") if isinstance(part, dict) else str(part)
            for part in raw
        ).strip()
    return str(raw).strip()
