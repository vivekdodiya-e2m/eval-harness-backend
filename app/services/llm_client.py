from collections.abc import Callable
from contextlib import contextmanager
from contextvars import ContextVar
import math
import os
import re
import threading
import time
from typing import Iterator
import httpx

from app.core.config import get_settings

MAX_AUTO_WAIT_SECONDS = 180
MAX_RATE_LIMIT_RETRIES = 3

_USAGE_LOCK = threading.Lock()
_API_CALL_TIMESTAMPS: dict[str, list[float]] = {}
_KEY_LOCK = threading.Lock()
_KEY_INDEX: dict[str, int] = {}
_RATE_LIMIT_UNTIL: dict[str, float] = {}
_RATE_LIMIT_REASON: dict[str, str] = {}
_WAIT_CALLBACK: ContextVar[Callable[[str, int, str], None] | None] = ContextVar(
    "rate_limit_wait_callback", default=None
)
_TRY_AGAIN_RE = re.compile(
    r"try again in\s+(?:(\d+)\s*h)?\s*(?:(\d+)\s*m(?!s))?\s*(?:(\d+(?:\.\d+)?)\s*(ms|s))?",
    re.IGNORECASE,
)


@contextmanager
def rate_limit_listener(
    callback: Callable[[str, int, str], None] | None,
) -> Iterator[None]:
    """Register a per-context callback notified as (model, wait_seconds, message) on 429 waits."""
    token = _WAIT_CALLBACK.set(callback)
    try:
        yield
    finally:
        _WAIT_CALLBACK.reset(token)


class RateLimitCooldownError(RuntimeError):
    def __init__(self, model: str, wait_seconds: int) -> None:
        self.model = model
        self.wait_seconds = max(1, wait_seconds)
        super().__init__(
            f"Rate limit reached for model '{model}'. Please wait {self.wait_seconds}s before trying again."
        )


def _parse_retry_after_seconds(response: httpx.Response, default: float = 60.0) -> int:
    """Extract wait duration in seconds from Retry-After header or provider error body."""
    header_val = response.headers.get("retry-after")
    if header_val:
        try:
            return max(1, math.ceil(float(header_val.strip())))
        except ValueError:
            pass
    try:
        body_text = response.text or ""
    except Exception:
        body_text = ""
    match = _TRY_AGAIN_RE.search(body_text)
    if match and any(match.groups()):
        hours = int(match.group(1) or 0)
        minutes = int(match.group(2) or 0)
        num_str = match.group(3)
        unit = (match.group(4) or "").lower()
        seconds = float(num_str) if num_str else 0.0
        if unit == "ms":
            seconds /= 1000.0
        total = hours * 3600 + minutes * 60 + seconds
        if total > 0:
            return max(1, math.ceil(total))
    return max(1, math.ceil(default))


def _set_cooldown(model: str, wait_seconds: float, reason: str = "") -> int:
    secs = max(1, math.ceil(wait_seconds))
    msg = reason or f"Server is busy (rate limit reached for {model}). Waiting {secs}s before retrying automatically."
    with _KEY_LOCK:
        _RATE_LIMIT_UNTIL[model] = time.time() + secs
        _RATE_LIMIT_REASON[model] = msg
    return secs


def _clear_cooldown(model: str) -> None:
    with _KEY_LOCK:
        _RATE_LIMIT_UNTIL.pop(model, None)
        _RATE_LIMIT_REASON.pop(model, None)


def _notify_wait(model: str, wait_seconds: int, reason: str) -> None:
    cb = _WAIT_CALLBACK.get()
    if cb is not None:
        try:
            cb(model, wait_seconds, reason)
        except Exception:
            pass


def _wait_for_rate_limit(model: str, wait_seconds: int, reason: str | None = None) -> None:
    """Record active wait window, notify listener, sleep for wait_seconds, then clear wait state."""
    secs = max(1, int(wait_seconds))
    msg = reason or (
        f"Server is busy (rate limit reached for {model}). "
        f"Please wait {secs}s — your request is saved and will retry automatically."
    )
    _set_cooldown(model, secs, msg)
    _notify_wait(model, secs, msg)
    try:
        time.sleep(secs)
    finally:
        with _KEY_LOCK:
            until = _RATE_LIMIT_UNTIL.get(model, 0.0)
            if until <= time.time() + 0.5:
                _RATE_LIMIT_UNTIL.pop(model, None)
                _RATE_LIMIT_REASON.pop(model, None)
        _notify_wait(model, 0, "")


def _await_existing_cooldown(model: str) -> None:
    """If model is currently in a cooldown window, wait automatically up to MAX_AUTO_WAIT_SECONDS."""
    now = time.time()
    with _KEY_LOCK:
        until = _RATE_LIMIT_UNTIL.get(model, 0.0)
        reason = _RATE_LIMIT_REASON.get(model, "")
    if until <= now:
        return
    remaining = max(1, math.ceil(until - now))
    if remaining > MAX_AUTO_WAIT_SECONDS:
        raise RateLimitCooldownError(model, remaining)
    wait_msg = reason or (
        f"Server is busy (rate limit reached for {model}). "
        f"Please wait {remaining}s — your request is saved and will retry automatically."
    )
    _notify_wait(model, remaining, wait_msg)
    try:
        time.sleep(remaining)
    finally:
        with _KEY_LOCK:
            if _RATE_LIMIT_UNTIL.get(model, 0.0) <= time.time() + 0.5:
                _RATE_LIMIT_UNTIL.pop(model, None)
                _RATE_LIMIT_REASON.pop(model, None)
        _notify_wait(model, 0, "")


def get_rate_limit_status() -> dict[str, dict[str, object]]:
    """Return active rate-limit wait windows with live remaining seconds per model."""
    now = time.time()
    status: dict[str, dict[str, object]] = {}
    with _KEY_LOCK:
        for model, until in list(_RATE_LIMIT_UNTIL.items()):
            if until > now:
                remaining = max(1, math.ceil(until - now))
                status[model] = {
                    "waitSeconds": remaining,
                    "until": until,
                    "message": _RATE_LIMIT_REASON.get(
                        model,
                        f"Server is busy (rate limit reached for {model}). Waiting {remaining}s before retrying automatically.",
                    ),
                }
            else:
                _RATE_LIMIT_UNTIL.pop(model, None)
                _RATE_LIMIT_REASON.pop(model, None)
    return status


def _check_cooldown(model: str) -> None:
    _await_existing_cooldown(model)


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
    _await_existing_cooldown(model)
    start_idx = _get_start_index(pool_name, len(keys))
    max_attempts = MAX_RATE_LIMIT_RETRIES + 1
    with httpx.Client(timeout=30.0) as client:
        for attempt in range(max_attempts):
            key_idx = (start_idx + attempt) % len(keys)
            headers = {
                "Authorization": f"Bearer {keys[key_idx]}",
                "Content-Type": "application/json",
            }
            response = client.post(url, headers=headers, json=payload)
            if response.status_code == 429:
                wait_secs = _parse_retry_after_seconds(response, default=60.0)
                if attempt < MAX_RATE_LIMIT_RETRIES and wait_secs <= MAX_AUTO_WAIT_SECONDS:
                    if len(keys) > 1:
                        _advance_index(pool_name, key_idx + 1, len(keys))
                    _wait_for_rate_limit(model, wait_secs)
                    continue
                _set_cooldown(model, wait_secs)
                raise RateLimitCooldownError(model, wait_secs)
            response.raise_for_status()
            _clear_cooldown(model)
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
    _await_existing_cooldown(model)
    with httpx.Client(timeout=30.0) as client:
        for attempt in range(MAX_RATE_LIMIT_RETRIES + 1):
            response = client.post(url, headers=headers, json=payload)
            if response.status_code == 429:
                wait_secs = _parse_retry_after_seconds(response, default=60.0)
                if attempt < MAX_RATE_LIMIT_RETRIES and wait_secs <= MAX_AUTO_WAIT_SECONDS:
                    _wait_for_rate_limit(model, wait_secs)
                    continue
                _set_cooldown(model, wait_secs)
                raise RateLimitCooldownError(model, wait_secs)
            response.raise_for_status()
            _clear_cooldown(model)
            data = response.json()
            return data["content"][0]["text"]
    secs = _set_cooldown(model, 60)
    raise RateLimitCooldownError(model, secs)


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
