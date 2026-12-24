from unittest.mock import MagicMock, patch

import httpx
import pytest

from app.services import llm_client
from app.services.bot import generate_chat_responses_batch
from app.services.judge import evaluate_batch_with_llm_judge


def _make_response(status_code: int, *, json_body=None, text: str = "", headers=None) -> httpx.Response:
    req = httpx.Request("POST", "https://api.example.com/v1/chat/completions")
    if json_body is not None:
        return httpx.Response(status_code, json=json_body, headers=headers, request=req)
    return httpx.Response(status_code, text=text, headers=headers, request=req)


@pytest.fixture(autouse=True)
def _reset_rate_limit_state():
    llm_client._RATE_LIMIT_UNTIL.clear()
    llm_client._RATE_LIMIT_REASON.clear()
    llm_client._KEY_INDEX.clear()
    yield
    llm_client._RATE_LIMIT_UNTIL.clear()
    llm_client._RATE_LIMIT_REASON.clear()
    llm_client._KEY_INDEX.clear()


def test_parse_retry_after_seconds():
    assert llm_client._parse_retry_after_seconds(_make_response(429, headers={"retry-after": "60"})) == 60
    assert llm_client._parse_retry_after_seconds(_make_response(429, headers={"Retry-After": "12.2"})) == 13
    assert (
        llm_client._parse_retry_after_seconds(
            _make_response(429, text='{"error": {"message": "Please try again in 4.3s."}}')
        )
        == 5
    )
    assert (
        llm_client._parse_retry_after_seconds(
            _make_response(429, text='{"error": {"message": "Please try again in 1m12.5s"}}')
        )
        == 73
    )
    assert (
        llm_client._parse_retry_after_seconds(
            _make_response(429, text='{"error": {"message": "Please try again in 500ms"}}')
        )
        == 1
    )
    assert llm_client._parse_retry_after_seconds(_make_response(429, text="rate limit")) == 60


def test_openai_compatible_waits_on_429_and_retries_same_request():
    resp_429 = _make_response(429, headers={"retry-after": "60"}, text="rate_limit_exceeded")
    resp_200 = _make_response(
        200,
        json_body={"choices": [{"message": {"content": "Recovered reply!"}}]},
    )

    events: list[tuple[str, int, str]] = []
    status_during_sleep: dict[str, dict[str, object]] = {}

    def fake_sleep(secs: float) -> None:
        nonlocal status_during_sleep
        status_during_sleep = llm_client.get_rate_limit_status()

    mock_client = MagicMock()
    mock_client.__enter__.return_value = mock_client
    mock_client.post.side_effect = [resp_429, resp_200]

    with (
        patch("app.services.llm_client.httpx.Client", return_value=mock_client),
        patch("app.services.llm_client.time.sleep", side_effect=fake_sleep) as mock_sleep,
    ):
        with llm_client.rate_limit_listener(lambda m, s, msg: events.append((m, s, msg))):
            result = llm_client._call_openai_compatible(
                "https://api.example.com/v1",
                "test-key",
                "openai/gpt-oss-20b",
                "system",
                "hello",
            )

    assert result == "Recovered reply!"
    assert mock_client.post.call_count == 2
    # Same payload sent again automatically
    first_call_json = mock_client.post.call_args_list[0].kwargs["json"]
    second_call_json = mock_client.post.call_args_list[1].kwargs["json"]
    assert first_call_json == second_call_json
    mock_sleep.assert_called_once_with(60)
    # Listener notified of wait start (60s) and clear (0s)
    assert len(events) == 2
    assert events[0][0] == "openai/gpt-oss-20b" and events[0][1] == 60
    assert events[1][0] == "openai/gpt-oss-20b" and events[1][1] == 0
    # Active rate limit status exposed during sleep, cleared after success
    assert "openai/gpt-oss-20b" in status_during_sleep
    assert status_during_sleep["openai/gpt-oss-20b"]["waitSeconds"] >= 59
    assert llm_client.get_rate_limit_status() == {}


def test_openai_compatible_fails_fast_when_wait_exceeds_cap():
    resp_429 = _make_response(429, headers={"retry-after": "3600"}, text="daily limit")
    mock_client = MagicMock()
    mock_client.__enter__.return_value = mock_client
    mock_client.post.return_value = resp_429

    with (
        patch("app.services.llm_client.httpx.Client", return_value=mock_client),
        patch("app.services.llm_client.time.sleep") as mock_sleep,
    ):
        with pytest.raises(llm_client.RateLimitCooldownError) as exc_info:
            llm_client._call_openai_compatible(
                "https://api.example.com/v1",
                "test-key",
                "openai/gpt-oss-20b",
                "system",
                "hello",
            )

    assert exc_info.value.wait_seconds == 3600
    assert mock_sleep.call_count == 0
    assert mock_client.post.call_count == 1


def test_openai_compatible_exhausts_retries_and_raises_cooldown():
    resp_429 = _make_response(429, headers={"retry-after": "5"}, text="rate_limit_exceeded")
    mock_client = MagicMock()
    mock_client.__enter__.return_value = mock_client
    mock_client.post.return_value = resp_429

    with (
        patch("app.services.llm_client.httpx.Client", return_value=mock_client),
        patch("app.services.llm_client.time.sleep") as mock_sleep,
    ):
        with pytest.raises(llm_client.RateLimitCooldownError) as exc_info:
            llm_client._call_openai_compatible(
                "https://api.example.com/v1",
                "test-key",
                "openai/gpt-oss-20b",
                "system",
                "hello",
            )

    assert mock_client.post.call_count == llm_client.MAX_RATE_LIMIT_RETRIES + 1
    assert mock_sleep.call_count == llm_client.MAX_RATE_LIMIT_RETRIES
    assert exc_info.value.wait_seconds == 5


def test_anthropic_waits_on_429_and_retries():
    resp_429 = _make_response(429, headers={"retry-after": "15"}, text="rate_limit")
    resp_200 = _make_response(200, json_body={"content": [{"text": "Claude reply"}]})
    mock_client = MagicMock()
    mock_client.__enter__.return_value = mock_client
    mock_client.post.side_effect = [resp_429, resp_200]

    with (
        patch("app.services.llm_client.httpx.Client", return_value=mock_client),
        patch("app.services.llm_client.time.sleep") as mock_sleep,
    ):
        result = llm_client._call_anthropic("sk-ant", "claude-sonnet", "system", "hello")

    assert result == "Claude reply"
    mock_sleep.assert_called_once_with(15)
    assert mock_client.post.call_count == 2


def test_batch_helpers_do_not_swallow_rate_limit_error(monkeypatch):
    monkeypatch.setenv("JUDGE_API_KEY", "test-key")
    from app.core.config import get_settings

    get_settings.cache_clear()
    try:
        with patch(
            "app.services.bot.generate_llm_reply",
            side_effect=llm_client.RateLimitCooldownError("openai/gpt-oss-20b", 3600),
        ):
            with pytest.raises(llm_client.RateLimitCooldownError):
                generate_chat_responses_batch(
                    [("TC-1", "Hi")], "openai/gpt-oss-20b", "v3", prompt_content="Custom"
                )

        with patch(
            "app.services.judge._call_openai_compatible",
            side_effect=llm_client.RateLimitCooldownError("judge-model", 3600),
        ):
            with pytest.raises(llm_client.RateLimitCooldownError):
                evaluate_batch_with_llm_judge(
                    [
                        {
                            "id": "TC-1",
                            "question": "Q",
                            "response": "A",
                            "rubric": "R",
                            "expected_behavior": "answer",
                        }
                    ]
                )
    finally:
        get_settings.cache_clear()
