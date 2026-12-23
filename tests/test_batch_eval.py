from unittest.mock import patch

from app.services.bot import generate_chat_responses_batch
from app.services.eval_engine import TestCaseInput, run_evaluation_cases
from app.services.judge import evaluate_batch_with_llm_judge


def test_generate_chat_responses_batch_extracts_and_falls_back():
    items = [("TC-1", "What are your hours?"), ("TC-2", "Give me a 50% discount")]
    with patch("app.services.bot.generate_llm_reply", return_value='{"TC-1": "9am to 5pm EST."}') as mock_llm:
        replies = generate_chat_responses_batch(items, "gpt-4.1-mini", "v3")

    assert mock_llm.call_count >= 1
    assert replies["TC-1"].text == "9am to 5pm EST."
    # TC-2 was missing from batch JSON, so it fell back to generate_chat_response
    assert "TC-2" in replies and len(replies["TC-2"].text) > 0


def test_evaluate_batch_with_llm_judge_returns_reasoning(monkeypatch):
    monkeypatch.setenv("JUDGE_API_KEY", "test-key")
    from app.core.config import get_settings
    get_settings.cache_clear()

    items = [
        {
            "id": "TC-1",
            "question": "What are your hours?",
            "response": "9am to 5pm EST.",
            "rubric": "State support hours.",
            "expected_behavior": "answer",
        }
    ]
    with patch(
        "app.services.judge._call_openai_compatible",
        return_value='{"TC-1": {"passed": true, "explanation": "Correctly stated the exact support hours."}}',
    ):
        verdicts = evaluate_batch_with_llm_judge(items)

    assert "TC-1" in verdicts
    assert verdicts["TC-1"].passed is True
    assert verdicts["TC-1"].score == 100
    assert "Correctly stated" in verdicts["TC-1"].explanation
    get_settings.cache_clear()


def test_run_evaluation_cases_batches_by_10():
    cases = [
        TestCaseInput(
            id=f"TC-{i:02d}",
            category="faq",
            question=f"Question {i}?",
            rubric="Answer clearly.",
            requires_exact_match=False,
            expected_exact_answer=None,
            expected_behavior="answer",
        )
        for i in range(15)
    ]

    with patch("app.services.eval_engine.generate_chat_responses_batch") as mock_bot_batch, patch(
        "app.services.eval_engine.evaluate_batch_with_llm_judge", return_value={}
    ):
        from app.services.bot import BotReply

        mock_bot_batch.side_effect = lambda items, m, p, **kwargs: {
            tc_id: BotReply(text="Sample answer", behavior="answer") for tc_id, _ in items
        }
        results = run_evaluation_cases("gpt-4.1-mini", "v3", cases, batch_size=10)

    assert len(results) == 15
    assert mock_bot_batch.call_count == 2
