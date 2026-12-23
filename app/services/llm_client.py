import os
import threading
import time
import httpx

from app.core.config import get_settings

_USAGE_LOCK = threading.Lock()
_API_CALL_TIMESTAMPS: dict[str, list[float]] = {}
_KEY_LOCK = threading.Lock()
_KEY_INDEX: dict[str, int] = {}
_RATE_LIMIT_UNTIL: dict[str, float] = {}


class RateLimitCooldownError(RuntimeError):
    def __init__(self, model: str, wait_seconds: int) -> None:
        self.model = model
        self.wait_seconds = max(1, wait_seconds)
        super().__init__(
            f"Rate limit reached for model '{model}'. Please wait {self.wait_seconds}s before trying again."
        )


def _check_cooldown(model: str) -> None:
    now = time.time()
    with _KEY_LOCK:
        until = _RATE_LIMIT_UNTIL.get(model, 0.0)
    if until > now:
        raise RateLimitCooldownError(model, int(until - now) + 1)


def _set_cooldown(model: str, wait_seconds: float) -> int:
    secs = max(5, int(wait_seconds))
    with _KEY_LOCK:
        _RATE_LIMIT_UNTIL[model] = time.time() + secs
    return secs


def get_api_key_pool(primary_key: str | None, env_prefix: str) -> list[str]:
    """Collect API keys from <PREFIX>_KEY, <PREFIX>_KEYS (comma-separated), and <PREFIX>_KEY_1..6."""
    keys: list[str] = []
    if primary_key and primary_key.strip():
        keys.append(primary_key.strip())
    multi = os.getenv(f"{env_prefix}_KEYS", "")
    for part in multi.split(","):
        k = part.strip()
        if k and k not in keys:
            keys.append(k)
    for i in range(1, 7):
        k = os.getenv(f"{env_prefix}_KEY_{i}", "").strip()
        if k and k not in keys:
            keys.append(k)
    return keys


def _get_start_index(pool_name: str, count: int) -> int:
    with _KEY_LOCK:
        return _KEY_INDEX.get(pool_name, 0) % max(1, count)


def _advance_index(pool_name: str, next_idx: int, count: int) -> None:
    with _KEY_LOCK:
        _KEY_INDEX[pool_name] = next_idx % max(1, count)


def _record_api_call(model: str) -> None:
    now = time.time()
    cutoff = now - 3600
    with _USAGE_LOCK:
        stamps = [t for t in _API_CALL_TIMESTAMPS.get(model, []) if t >= cutoff]
        stamps.append(now)
        _API_CALL_TIMESTAMPS[model] = stamps


def get_api_call_stats() -> dict[str, dict[str, int]]:
    now = time.time()
    with _USAGE_LOCK:
        stats: dict[str, dict[str, int]] = {}
        for model, stamps in list(_API_CALL_TIMESTAMPS.items()):
            valid = [t for t in stamps if t >= now - 3600]
            _API_CALL_TIMESTAMPS[model] = valid
            stats[model] = {
                "last1m": sum(1 for t in valid if t >= now - 60),
                "last10m": sum(1 for t in valid if t >= now - 600),
                "last60m": len(valid),
            }
        return stats


def _call_openai_compatible(
    base_url: str,
    api_key: str,
    model: str,
    system_prompt: str,
    user_message: str,
    history: list[dict[str, str]] | None = None,
    api_keys: list[str] | None = None,
    pool_name: str = "default",
) -> str:
    url = f"{base_url.rstrip('/')}/chat/completions"
    keys = api_keys if api_keys else [api_key]
    messages = [{"role": "system", "content": system_prompt}]
    if history:
        messages.extend(history)
    messages.append({"role": "user", "content": user_message})
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.2,
    }
    start_idx = _get_start_index(pool_name, len(keys))
    max_attempts = max(4, len(keys))
    with httpx.Client(timeout=30.0) as client:
        for attempt in range(max_attempts):
            key_idx = (start_idx + attempt) % len(keys)
            headers = {
                "Authorization": f"Bearer {keys[key_idx]}",
                "Content-Type": "application/json",
            }
            response = client.post(url, headers=headers, json=payload)
            if response.status_code == 429:
                retry_after = float(response.headers.get("retry-after", 60))
                if attempt < max_attempts - 1:
                    if len(keys) > 1:
                        _advance_index(pool_name, key_idx + 1, len(keys))
                        continue
                    time.sleep(min(retry_after, 20.0))
                    continue
                secs = _set_cooldown(model, retry_after)
                raise RateLimitCooldownError(model, secs)
            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"]
    secs = _set_cooldown(model, 60)
    raise RateLimitCooldownError(model, secs)


def _call_anthropic(
    api_key: str,
    model: str,
    system_prompt: str,
    user_message: str,
    history: list[dict[str, str]] | None = None,
) -> str:
    url = "https://api.anthropic.com/v1/messages"
    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "Content-Type": "application/json",
    }
    messages = [*(history or []), {"role": "user", "content": user_message}]
    payload = {
        "model": model,
        "max_tokens": 1024,
        "system": system_prompt,
        "messages": messages,
        "temperature": 0.2,
    }
    with httpx.Client(timeout=30.0) as client:
        response = client.post(url, headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()
    return data["content"][0]["text"]


def generate_llm_reply(
    system_prompt: str,
    user_message: str,
    model: str = "gpt-4.1-mini",
    history: list[dict[str, str]] | None = None,
) -> str | None:
    """Route chat completions to the appropriate provider based on model ID.

    - claude-* -> Anthropic Messages API (if ANTHROPIC_API_KEY is set), else OpenAI-compatible fallback
    - gpt-*    -> OpenAI Chat Completions API (OPENAI_API_KEY or LLM_API_KEY)
    Returns None when no matching API key is configured.
    """
    _check_cooldown(model)
    settings = get_settings()

    if model.startswith("claude-"):
        if settings.anthropic_api_key:
            return _call_anthropic(settings.anthropic_api_key, model, system_prompt, user_message, history=history)
        if settings.llm_api_key:
            return _call_openai_compatible(settings.llm_base_url, settings.llm_api_key, model, system_prompt, user_message, history=history)
        return None

    if model.startswith(("qwen/", "openai/gpt-oss-", "meta-llama/")):
        keys = get_api_key_pool(settings.groq_api_key or settings.llm_api_key, "GROQ_API")
        if not keys:
            return None
        _record_api_call(model)
        return _call_openai_compatible(
            "https://api.groq.com/openai/v1",
            keys[0],
            model,
            system_prompt,
            user_message,
            history=history,
            api_keys=keys,
            pool_name="groq",
        )

    api_key = settings.openai_api_key or settings.llm_api_key
    if not api_key:
        return None
    return _call_openai_compatible(settings.llm_base_url, api_key, model, system_prompt, user_message)
