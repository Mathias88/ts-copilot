from langchain.chat_models import init_chat_model
from langchain_core.rate_limiters import InMemoryRateLimiter

from config.settings import settings


def use_cache_control() -> bool:
    return (settings.model_provider or "openai") == "anthropic"


def system_content(text: str) -> list | str:
    if use_cache_control():
        return [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]
    return text


def rate_limiter() -> InMemoryRateLimiter:
    return InMemoryRateLimiter(
        requests_per_second=0.1,
        check_every_n_seconds=0.1,
        max_bucket_size=10,
    )


def model():
    return init_chat_model(
        model=settings.model_name,
        model_provider=settings.model_provider,
        temperature=0.5,
        max_tokens=settings.max_tokens_per_call,
        rate_limiter=rate_limiter(),
    )
