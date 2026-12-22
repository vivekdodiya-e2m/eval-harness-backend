from types import SimpleNamespace

from app.services import judge, llm_client


def test_model_router_routes_claude_to_anthropic(monkeypatch):
    called = {}

    def fake_anthropic(api_key, model, system_prompt, user_message):
        called["provider"] = "anthropic"
        called["model"] = model
        return "Anthropic reply"

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: SimpleNamespace(
            anthropic_api_key="sk-ant-test",
            openai_api_key="",
            llm_api_key="",
            llm_base_url="https://api.openai.com/v1",
        ),
    )
    monkeypatch.setattr(llm_client, "_call_anthropic", fake_anthropic)

    res = llm_client.generate_llm_reply("sys", "hello", model="claude-sonnet")
    assert res == "Anthropic reply"
    assert called == {"provider": "anthropic", "model": "claude-sonnet"}


def test_model_router_routes_gpt_to_openai(monkeypatch):
    called = {}

    def fake_openai(base_url, api_key, model, system_prompt, user_message):
        called["provider"] = "openai"
        called["model"] = model
        return "OpenAI reply"

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: SimpleNamespace(
            anthropic_api_key="",
            openai_api_key="sk-oai-test",
            llm_api_key="",
            llm_base_url="https://api.openai.com/v1",
        ),
    )
    monkeypatch.setattr(llm_client, "_call_openai_compatible", fake_openai)

    res = llm_client.generate_llm_reply("sys", "hello", model="gpt-4.1")
    assert res == "OpenAI reply"
    assert called == {"provider": "openai", "model": "gpt-4.1"}


def test_separate_judge_llm_scores_response(monkeypatch):
    monkeypatch.setattr(
        judge,
        "get_settings",
        lambda: SimpleNamespace(
            judge_api_key="sk-judge-test",
            judge_model="claude-sonnet",
            judge_base_url="https://api.openai.com/v1",
        ),
    )
    monkeypatch.setattr(
        judge,
        "_call_anthropic",
        lambda *args: '{"score": 92, "explanation": "Follows policy."}',
    )

    verdict = judge.evaluate_with_llm_judge("q", "resp", "rubric", "answer", pass_threshold=80)
    assert verdict is not None
    assert verdict.score == 92
    assert verdict.passed is True
    assert verdict.explanation == "Follows policy."
