import httpx

from app.core.config import get_settings


def generate_llm_reply(
    system_prompt: str,
    user_message: str,
    model: str = "gpt-4.1-mini",
) -> str | None:
    """Call an OpenAI-compatible chat completions endpoint if LLM_API_KEY is set.

    Returns None when no API key is configured so callers fall back to deterministic mode.
    """
    settings = get_settings()
    if not settings.llm_api_key:
        return None

    url = f"{settings.llm_base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.llm_api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
        "temperature": 0.2,
    }
    with httpx.Client(timeout=30.0) as client:
        response = client.post(url, headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()
    return data["choices"][0]["message"]["content"]
