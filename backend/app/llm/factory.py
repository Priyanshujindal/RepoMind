"""
Returns the configured LLMProvider. Callers (summarizer_service.py, and
later the chat/review services) should only ever import `get_llm_provider`
from here — never a concrete provider class directly.

To add Claude Haiku 4.5 later:
  1. Write `claude_provider.py` implementing `LLMProvider.summarize()`
     (and `.chat()` etc. once those exist).
  2. Add an `elif provider == "claude": return ClaudeProvider()` branch below.
  3. Set `LLM_PROVIDER=claude` in `.env`.
No changes needed in summarizer_service.py or any router.
"""
import logging

from .base import LLMProvider
from ..config import settings

logger = logging.getLogger(__name__)

_provider_instance: LLMProvider | None = None


def get_llm_provider() -> LLMProvider:
    global _provider_instance
    if _provider_instance is not None:
        return _provider_instance

    provider = (settings.LLM_PROVIDER or "gemini").lower()

    if provider == "gemini":
        from .gemini_provider import GeminiProvider
        _provider_instance = GeminiProvider()
    elif provider == "claude":
        from .claude_provider import ClaudeProvider
        _provider_instance = ClaudeProvider()
    elif provider == "groq":
        from .groq_provider import GroqProvider
        _provider_instance = GroqProvider()
    else:
        raise ValueError(f"Unknown LLM_PROVIDER: {provider!r}")

    logger.info("LLM provider initialized: %s", provider)
    return _provider_instance
