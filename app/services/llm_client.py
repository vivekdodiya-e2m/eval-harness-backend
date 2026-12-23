import threading
import time
import httpx

from app.core.config import get_settings

_USAGE_LOCK = threading.Lock()
_API_CALL_TIMESTAMPS: dict[str, list[float]] = {}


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
) -> str:
    url = f"{base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    messages = [{"role": "system", "content": system_prompt}]
    if history:
        messages.extend(history)
    messages.append({"role": "user", "content": user_message})
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.2,
    }
    with httpx.Client(timeout=30.0) as client:
        for attempt in range(4):
            response = client.post(url, headers=headers, json=payload)
            if response.status_code == 429 and attempt < 3:
                retry_after = float(response.headers.get("retry-after", 5 * (attempt + 1)))
                time.sleep(min(retry_after, 20.0))
                continue
            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"]
    raise RuntimeError("Rate limit exceeded after retries")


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
    settings = get_settings()

    if model.startswith("claude-"):
        if settings.anthropic_api_key:
            return _call_anthropic(settings.anthropic_api_key, model, system_prompt, user_message, history=history)
        if settings.llm_api_key:
            return _call_openai_compatible(settings.llm_base_url, settings.llm_api_key, model, system_prompt, user_message, history=history)
        return None

    if model.startswith(("qwen/", "openai/gpt-oss-", "meta-llama/")):
        api_key = settings.groq_api_key or settings.llm_api_key
        if not api_key:
            return None
        _record_api_call(model)
        return _call_openai_compatible("https://api.groq.com/openai/v1", api_key, model, system_prompt, user_message, history=history)

    api_key = settings.openai_api_key or settings.llm_api_key
    if not api_key:
        return None
    return _call_openai_compatible(settings.llm_base_url, api_key, model, system_prompt, user_message)
