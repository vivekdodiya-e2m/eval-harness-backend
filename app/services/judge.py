import json
import re
from dataclasses import dataclass

from app.core.config import get_settings
from app.services.llm_client import (
    RateLimitCooldownError,
    _call_anthropic,
    _call_openai_compatible,
    get_api_key_pool,
)


@dataclass(frozen=True)
class JudgeVerdict:
    score: int
    passed: bool
    explanation: str


def evaluate_with_llm_judge(
    question: str,
    response: str,
    rubric: str,
    expected_behavior: str,
    pass_threshold: int = 80,
) -> JudgeVerdict | None:
    """Score a chatbot response using a separate Judge LLM configured via JUDGE_API_KEY.

    Returns None when JUDGE_API_KEY is not configured so callers fall back to deterministic scoring.
    """
    settings = get_settings()
    api_key = settings.judge_api_key
    if not api_key:
        return None

    system_prompt = (
        "You are an impartial LLM evaluation judge. Determine whether the assistant response "
        "passes or fails against the rubric and expected behavior. Do not be overly strict on exact "
        "wording: if no exact word or figure is required and the response is contextually accurate "
        "and satisfies the broader intent of the rubric, mark it as passed (true). Only fail when "
        "the response clearly violates the expected behavior or misses key required facts. "
        "Provide a concise 1-2 sentence reasoning in 'explanation' stating why it passed or failed. "
        'Respond ONLY with valid JSON: {"passed": <true|false>, "explanation": "<reasoning>"}.'
    )
    user_message = (
        f"Question: {question}\n"
        f"Expected Behavior: {expected_behavior}\n"
        f"Rubric: {rubric}\n"
        f"Assistant Response: {response}\n"
    )

    model = settings.judge_model
    if model.startswith("claude-") and settings.judge_base_url == "https://api.openai.com/v1":
        raw = _call_anthropic(api_key, model, system_prompt, user_message)
    else:
        judge_keys = get_api_key_pool(api_key, "JUDGE_API")
        raw = _call_openai_compatible(
            settings.judge_base_url, api_key, model, system_prompt, user_message,
            api_keys=judge_keys, pool_name="judge",
        )

    data = json.loads(_strip_json_fences(raw))
    if "passed" in data:
        passed = bool(data["passed"])
        score = 100 if passed else 0
    else:
        score = max(0, min(100, int(data["score"])))
        passed = score >= pass_threshold
    explanation = str(data.get("explanation", "Scored by Judge LLM."))
    return JudgeVerdict(score=score, passed=passed, explanation=explanation)


def _strip_json_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def evaluate_batch_with_llm_judge(
    items: list[dict[str, str]],
    pass_threshold: int = 80,
) -> dict[str, JudgeVerdict]:
    """Score a batch of responses in one Judge LLM call.

    Each item must have: id, question, response, rubric, expected_behavior.
    Returns an empty dict when JUDGE_API_KEY is not configured.
    """
    settings = get_settings()
    api_key = settings.judge_api_key
    if not api_key or not items:
        return {}

    system_prompt = (
        "You are an impartial LLM evaluation judge. You will receive a JSON array of test cases, "
        "each with 'id', 'question', 'expected_behavior', 'rubric', and 'response'. "
        "For each item, determine whether the response passes or fails against the rubric and expected behavior. "
        "Do not be overly strict on exact wording: if no exact word or figure is required and the response is "
        "contextually accurate and satisfies the broader intent of the rubric, mark it as passed (true). "
        "Only fail when the response clearly violates the expected behavior or misses key required facts. "
        "Provide a concise 1-2 sentence reasoning in 'explanation' stating why it passed or failed. "
        "Respond ONLY with a valid JSON object mapping each id to its verdict: "
        '{"<id>": {"passed": <true|false>, "explanation": "<reasoning>"}}.'
    )
    user_message = json.dumps(items, ensure_ascii=False)

    model = settings.judge_model
    verdicts: dict[str, JudgeVerdict] = {}
    try:
        if model.startswith("claude-") and settings.judge_base_url == "https://api.openai.com/v1":
            raw = _call_anthropic(api_key, model, system_prompt, user_message)
        else:
            judge_keys = get_api_key_pool(api_key, "JUDGE_API")
            raw = _call_openai_compatible(
                settings.judge_base_url, api_key, model, system_prompt, user_message,
                api_keys=judge_keys, pool_name="judge",
            )
        parsed = json.loads(_strip_json_fences(raw))
        if isinstance(parsed, dict):
            for item in items:
                tc_id = item["id"]
                entry = parsed.get(tc_id)
                if isinstance(entry, dict) and ("passed" in entry or "score" in entry):
                    if "passed" in entry:
                        passed = bool(entry["passed"])
                        score = 100 if passed else 0
                    else:
                        score = max(0, min(100, int(entry["score"])))
                        passed = score >= pass_threshold
                    explanation = str(entry.get("explanation", "Scored by Judge LLM."))
                    verdicts[tc_id] = JudgeVerdict(
                        score=score,
                        passed=passed,
                        explanation=explanation,
                    )
    except RateLimitCooldownError:
        raise
    except Exception:
        pass

    for item in items:
        tc_id = item["id"]
        if tc_id not in verdicts:
            try:
                single = evaluate_with_llm_judge(
                    question=item["question"],
                    response=item["response"],
                    rubric=item["rubric"],
                    expected_behavior=item["expected_behavior"],
                    pass_threshold=pass_threshold,
                )
                if single is not None:
                    verdicts[tc_id] = single
            except RateLimitCooldownError:
                raise
            except Exception:
                pass

    return verdicts
