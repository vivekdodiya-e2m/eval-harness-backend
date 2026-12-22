import json
from dataclasses import dataclass

from app.core.config import get_settings
from app.services.llm_client import _call_anthropic, _call_openai_compatible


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
        "You are an impartial LLM evaluation judge. Score the assistant response from 0 to 100 "
        "against the rubric and expected behavior. Respond ONLY with valid JSON: "
        '{"score": <int 0-100>, "explanation": "<concise reason>"}.'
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
        raw = _call_openai_compatible(settings.judge_base_url, api_key, model, system_prompt, user_message)

    data = json.loads(raw.strip())
    score = max(0, min(100, int(data["score"])))
    explanation = str(data.get("explanation", "Scored by Judge LLM."))
    return JudgeVerdict(score=score, passed=score >= pass_threshold, explanation=explanation)
