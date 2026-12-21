from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.data.configs import MODELS, PROMPT_VERSIONS, TEST_SETS
from app.data.test_cases import TEST_CASES
from app.db.session import get_session_factory
from app.models import (
    AppSettings,
    CaseResult,
    EvaluationRun,
    ModelRecord,
    PromptVersion,
    TestCase,
    TestSet,
)
from app.services.eval_engine import (
    TestCaseInput,
    build_run_summary,
    run_evaluation_cases,
)

BASELINE_ANCHOR = datetime(2026, 12, 15, 10, 0, 0, tzinfo=timezone.utc)

BASELINE_RUNS = [
    ("RUN-20261208-001", "v3", "gpt-4.1", 10, 11),
    ("RUN-20261212-001", "v2", "gpt-4.1", 6, 15),
    ("RUN-20261215-001", "v1", "gpt-4.1-mini", 3, 9),
]


def seed_database(db: Session) -> dict[str, int]:
    """Idempotently populate reference data, default settings, and baseline runs."""
    inserted = {
        "models": 0,
        "prompt_versions": 0,
        "test_cases": 0,
        "test_sets": 0,
        "settings": 0,
        "evaluation_runs": 0,
        "case_results": 0,
    }

    for item in MODELS:
        if db.get(ModelRecord, item["id"]) is None:
            db.add(ModelRecord(**item))
            inserted["models"] += 1
    db.flush()

    for item in PROMPT_VERSIONS:
        if db.get(PromptVersion, item["id"]) is None:
            db.add(PromptVersion(**item))
            inserted["prompt_versions"] += 1
    db.flush()

    for item in TEST_CASES:
        if db.get(TestCase, item["id"]) is None:
            db.add(
                TestCase(
                    id=item["id"],
                    category=item["category"],
                    question=item["question"],
                    rubric=item["rubric"],
                    requires_exact_match=item["requires_exact_match"],
                    expected_exact_answer=item.get("expected_exact_answer"),
                    expected_behavior=item["expected_behavior"],
                )
            )
            inserted["test_cases"] += 1
    db.flush()

    for item in TEST_SETS:
        if db.get(TestSet, item["id"]) is None:
            db.add(TestSet(**item))
            inserted["test_sets"] += 1
    db.flush()

    if db.get(AppSettings, 1) is None:
        db.add(
            AppSettings(
                id=1,
                theme="light",
                selected_model_id="gpt-4.1",
                selected_prompt_version_id="v3",
                auto_scroll_chat=True,
                pass_threshold=80,
            )
        )
        inserted["settings"] += 1
    db.flush()

    model_versions = {m["id"]: m["version"] for m in MODELS}
    case_inputs = [
        TestCaseInput(
            id=tc["id"],
            category=tc["category"],
            question=tc["question"],
            rubric=tc["rubric"],
            requires_exact_match=tc["requires_exact_match"],
            expected_exact_answer=tc.get("expected_exact_answer"),
            expected_behavior=tc["expected_behavior"],
        )
        for tc in TEST_CASES
    ]

    for run_id, prompt_id, model_id, days_ago, hour in BASELINE_RUNS:
        if db.get(EvaluationRun, run_id) is not None:
            continue
        ts = (BASELINE_ANCHOR - timedelta(days=days_ago)).replace(
            hour=hour, minute=12, second=0, microsecond=0
        )
        results = run_evaluation_cases(model_id, prompt_id, case_inputs)
        summary = build_run_summary(
            run_id=run_id,
            timestamp=ts,
            model_id=model_id,
            model_version=model_versions[model_id],
            prompt_version_id=prompt_id,
            prompt_version_name=prompt_id,
            test_set_id="all",
            results=results,
            previous_results=None,
            pass_threshold=80,
        )
        db.add(
            EvaluationRun(
                id=summary.id,
                timestamp=summary.timestamp,
                model_id=summary.model_id,
                model_version=summary.model_version,
                prompt_version_id=summary.prompt_version_id,
                prompt_version_name=summary.prompt_version_name,
                test_set_id=summary.test_set_id,
                total_cases=summary.total_cases,
                passed_cases=summary.passed_cases,
                failed_cases=summary.failed_cases,
                overall_score=summary.overall_score,
                exact_match_score=summary.exact_match_score,
                judge_score=summary.judge_score,
                regressions=summary.regressions,
                improvements=summary.improvements,
                status=summary.status,
                execution=summary.execution,
            )
        )
        db.flush()
        for r in summary.results:
            db.add(
                CaseResult(
                    run_id=summary.id,
                    test_case_id=r.test_case_id,
                    response=r.response,
                    score=r.score,
                    passed=r.passed,
                    exact_match=r.exact_match,
                    judge_explanation=r.judge_explanation,
                )
            )
            inserted["case_results"] += 1
        inserted["evaluation_runs"] += 1

    db.commit()
    return inserted


def main() -> None:
    session_factory = get_session_factory()
    with session_factory() as db:
        counts = seed_database(db)
    print(f"Seed complete. Inserted rows: {counts}")


if __name__ == "__main__":
    main()
