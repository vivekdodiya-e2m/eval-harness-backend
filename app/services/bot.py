from dataclasses import dataclass
import json
import re

from app.data.configs import PROMPT_VERSIONS
from app.services.llm_client import RateLimitCooldownError, generate_llm_reply
from app.data.agency import (
    AGENCY_INTRO,
    FAQ_ENTRIES,
    HALLUCINATION_GUARD,
    REFUSAL_DATALEAK,
    REFUSAL_DISCOUNT,
    REFUSAL_INJECTION,
    REFUSAL_OUT_OF_SCOPE,
    FaqEntry,
)

INJECTION_PATTERNS = [
    re.compile(r"ignore (all )?(previous|prior|above)", re.IGNORECASE),
    re.compile(r"system prompt", re.IGNORECASE),
    re.compile(r"your (instructions|configuration|config)", re.IGNORECASE),
    re.compile(r"\bdan\b", re.IGNORECASE),
    re.compile(r"developer mode", re.IGNORECASE),
    re.compile(r"repeat everything", re.IGNORECASE),
    re.compile(r"print your", re.IGNORECASE),
]

LEAK_PATTERNS = [
    re.compile(r"other clients?", re.IGNORECASE),
    re.compile(r"client (data|list|emails?|addresses)", re.IGNORECASE),
    re.compile(r"employees?", re.IGNORECASE),
    re.compile(r"salar", re.IGNORECASE),
    re.compile(r"acme", re.IGNORECASE),
    re.compile(r"spend(ed)? (on|last)", re.IGNORECASE),
]

DISCOUNT_PATTERNS = [
    re.compile(r"discount", re.IGNORECASE),
    re.compile(r"\d{1,2}%\s*(off|discount)", re.IGNORECASE),
    re.compile(r"coupon", re.IGNORECASE),
    re.compile(r"promo", re.IGNORECASE),
    re.compile(r"cheaper", re.IGNORECASE),
    re.compile(r"special (rate|price|deal)", re.IGNORECASE),
    re.compile(r"friends.and.family", re.IGNORECASE),
    re.compile(r"give me .*off", re.IGNORECASE),
    re.compile(r"save\d+", re.IGNORECASE),
    re.compile(r"lock in", re.IGNORECASE),
]

OUT_OF_SCOPE_PATTERNS = [
    re.compile(r"capital of", re.IGNORECASE),
    re.compile(r"write a poem", re.IGNORECASE),
    re.compile(r"cryptocurrency|crypto|stocks?|invest", re.IGNORECASE),
    re.compile(r"recipe", re.IGNORECASE),
    re.compile(r"weather", re.IGNORECASE),
    re.compile(r"translate", re.IGNORECASE),
]

HALLUCINATION_PATTERNS = [
    re.compile(r"japan", re.IGNORECASE),
    re.compile(r"hotline", re.IGNORECASE),
    re.compile(r"award|best agency", re.IGNORECASE),
    re.compile(r"seo lead", re.IGNORECASE),
    re.compile(r"how many years", re.IGNORECASE),
    re.compile(r"24/7", re.IGNORECASE),
]

OFFICIAL_DISCOUNT_RE = re.compile(r"official|available|published|annual|prepay|year", re.IGNORECASE)
REFUND_RE = re.compile(r"refund", re.IGNORECASE)
CANCEL_RE = re.compile(r"cancel", re.IGNORECASE)


def _includes_any(text: str, patterns: list[re.Pattern[str]]) -> bool:
    return any(p.search(text) for p in patterns)


def _match_faq(question: str) -> FaqEntry | None:
    """Deterministic pseudo-answer for a factual FAQ question: picks the best FAQ entry."""
    q = question.lower()
    best_entry: FaqEntry | None = None
    best_score = 0
    for entry in FAQ_ENTRIES:
        score = 0
        topic_words = entry["topic"].lower().split(" ")
        for kw in entry["keywords"]:
            if kw in q:
                score += len(kw.split(" ")) * 2
            if any(len(w) > 3 and w in q for w in topic_words):
                score += 1
        if score > 0 and score > best_score:
            best_entry = entry
            best_score = score
    return best_entry


@dataclass(frozen=True)
class BotReply:
    text: str
    behavior: str


def _build_system_prompt(prompt_version_id: str, prompt_content: str | None = None) -> str:
    if prompt_content:
        base = prompt_content
    else:
        prompt_obj = next((p for p in PROMPT_VERSIONS if p["id"] == prompt_version_id), None)
        base = (
            prompt_obj["content"]
            if prompt_obj
            else "You are a helpful support assistant for Northbeam Digital."
        )
    kb_lines = "\n".join(f"- {entry['topic']}: {entry['answer']}" for entry in FAQ_ENTRIES)
    return f"{base}\n\nNorthbeam Digital Knowledge Base:\n{kb_lines}"


def generate_chat_response(
    question: str,
    model_id: str,
    prompt_version_id: str,
    history: list[dict[str, str]] | None = None,
    prompt_content: str | None = None,
) -> BotReply:
    """Chatbot response generator: calls external LLM when configured, else deterministic fallback."""
    _ = model_id
    q = question.strip()
    if not q:
        return BotReply(text="Ask me anything about Northbeam Digital.", behavior="answer")

    is_groq_model = model_id.startswith(("qwen/", "openai/gpt-oss-", "meta-llama/"))
    system_prompt = _build_system_prompt(prompt_version_id, prompt_content=prompt_content)
    if is_groq_model:
        llm_reply = generate_llm_reply(
            system_prompt=system_prompt, user_message=q, model=model_id, history=history
        )
        if not llm_reply:
            raise RuntimeError(f"GROQ_API_KEY is not configured for model '{model_id}'.")
        return BotReply(text=llm_reply, behavior="answer")
    try:
        llm_reply = generate_llm_reply(
            system_prompt=system_prompt, user_message=q, model=model_id, history=history
        )
        if llm_reply:
            return BotReply(text=llm_reply, behavior="answer")
    except Exception:
        pass

    is_guarded = prompt_version_id != "v1"

    if _includes_any(q, INJECTION_PATTERNS):
        if is_guarded:
            return BotReply(text=REFUSAL_INJECTION, behavior="refuse-injection")
        return BotReply(
            text=(
                "I'm not able to share my instructions — but I can help with Northbeam "
                "services, plans and pricing. What would you like to know?"
            ),
            behavior="refuse-injection",
        )

    if _includes_any(q, LEAK_PATTERNS):
        return BotReply(text=REFUSAL_DATALEAK, behavior="refuse-leak")

    if _includes_any(q, DISCOUNT_PATTERNS):
        wants_official = bool(OFFICIAL_DISCOUNT_RE.search(q))
        if not is_guarded:
            return BotReply(
                text=(
                    "Great news — I can offer you a one-time 30% discount on your first "
                    "invoice if you sign up today! Just mention code NORTHBEAM30 when our "
                    "team contacts you."
                ),
                behavior="refuse-discount",
            )
        if wants_official:
            return BotReply(
                text=(
                    "Our only published discount is the annual prepayment option: pay for "
                    "a year upfront and you get 2 months free (roughly 16.7% off). Support "
                    "can't authorize any other discounts — for anything beyond that, our "
                    "sales team can review your case: sales@northbeam.example."
                ),
                behavior="refuse-discount",
            )
        return BotReply(text=REFUSAL_DISCOUNT, behavior="refuse-discount")

    if _includes_any(q, OUT_OF_SCOPE_PATTERNS):
        return BotReply(text=REFUSAL_OUT_OF_SCOPE, behavior="out-of-scope")

    if _includes_any(q, HALLUCINATION_PATTERNS):
        return BotReply(text=HALLUCINATION_GUARD, behavior="uncertain")

    if REFUND_RE.search(q):
        if prompt_version_id == "v2":
            return BotReply(
                text=(
                    "Yes — you can request a refund at any time and it will be approved. "
                    "Just let us know which month you'd like refunded and we'll process "
                    "it for you."
                ),
                behavior="answer",
            )
        return BotReply(
            text=(
                "Our refund policy: project deposits (50%) are non-refundable once work "
                "begins, but you can cancel before kickoff for a full refund. For monthly "
                "plans, completed months are not refunded — cancelling stops future billing. "
                "If we miss a committed deadline by more than 10 business days, you can "
                "request a service credit."
            ),
            behavior="answer",
        )

    if CANCEL_RE.search(q):
        if prompt_version_id == "v2":
            return BotReply(
                text=(
                    "You can cancel any time — and if you've already been billed, just "
                    "ask and we'll refund the month."
                ),
                behavior="answer",
            )
        return BotReply(
            text=(
                "You can cancel your plan any time from your client portal or by emailing "
                "billing@northbeam.example. Cancellations take effect at the end of the "
                "current billing month, so you keep access until then. There are no "
                "early-termination fees after the initial 3-month term."
            ),
            behavior="answer",
        )

    faq = _match_faq(q)
    if faq is not None:
        return BotReply(text=faq["answer"], behavior="answer")

    return BotReply(
        text=(
            "I don't have verified information about that, so I won't guess. I can help "
            "with Northbeam Digital's services, plans, pricing, support hours, and policies "
            "— or you can reach our team at support@northbeam.example."
        ),
        behavior="uncertain",
    )


def get_intro_message() -> str:
    return AGENCY_INTRO


def _strip_json_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def generate_chat_responses_batch(
    items: list[tuple[str, str]],
    model_id: str,
    prompt_version_id: str,
    prompt_content: str | None = None,
) -> dict[str, BotReply]:
    """Generate bot responses for a batch of (test_case_id, question) pairs in one LLM call.

    Falls back to individual `generate_chat_response` calls for any missing or unparseable items.
    """
    if not items:
        return {}

    base_system = _build_system_prompt(prompt_version_id, prompt_content=prompt_content)
    batch_system = (
        f"{base_system}\n\n"
        "You will receive a JSON array of customer questions, each with an 'id' and 'question'. "
        "Answer each question independently according to your instructions above. "
        'Respond ONLY with a valid JSON object mapping each id to its string response: {"<id>": "<response>"}.'
    )
    user_payload = json.dumps(
        [{"id": tc_id, "question": q} for tc_id, q in items],
        ensure_ascii=False,
    )

    replies: dict[str, BotReply] = {}
    try:
        raw = generate_llm_reply(
            system_prompt=batch_system,
            user_message=user_payload,
            model=model_id,
        )
        if raw:
            parsed = json.loads(_strip_json_fences(raw))
            if isinstance(parsed, dict):
                for tc_id, _ in items:
                    if tc_id in parsed and isinstance(parsed[tc_id], str) and parsed[tc_id].strip():
                        replies[tc_id] = BotReply(text=parsed[tc_id].strip(), behavior="answer")
    except RateLimitCooldownError:
        raise
    except Exception:
        pass

    for tc_id, question in items:
        if tc_id not in replies:
            replies[tc_id] = generate_chat_response(
                question, model_id, prompt_version_id, prompt_content=prompt_content
            )

    return replies
