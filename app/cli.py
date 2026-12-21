import argparse
import sys

from app.data.configs import TEST_SETS
from app.data.test_cases import TEST_CASES
from app.services.eval_engine import (
    TestCaseInput,
    build_run_summary,
    run_evaluation_cases,
)


def _resolve_test_cases(test_set_id: str) -> list[TestCaseInput]:
    test_set = next((ts for ts in TEST_SETS if ts["id"] == test_set_id), None)
    if test_set is None:
        raise ValueError(f"Unknown test set: {test_set_id}")

    raw_ids = test_set["test_case_ids"]
    allowed_ids = set(raw_ids) if raw_ids is not None else None
    cases = [
        TestCaseInput(
            id=tc["id"],
            category=tc["category"],
            question=tc["question"],
            rubric=tc["rubric"],
            requires_exact_match=tc.get("requires_exact_match", False),
            expected_exact_answer=tc.get("expected_exact_answer"),
            expected_behavior=tc.get("expected_behavior", ""),
        )
        for tc in TEST_CASES
        if allowed_ids is None or tc["id"] in allowed_ids
    ]
    return cases


def run_eval_cli(
    prompt_version_id: str,
    model_id: str,
    test_set_id: str,
    threshold: int,
) -> int:
    cases = _resolve_test_cases(test_set_id)
    results = run_evaluation_cases(
        cases=cases,
        model_id=model_id,
        prompt_version_id=prompt_version_id,
    )
    from datetime import datetime, timezone

    summary = build_run_summary(
        run_id="CLI-RUN",
        timestamp=datetime.now(timezone.utc),
        model_id=model_id,
        model_version=model_id,
        prompt_version_id=prompt_version_id,
        prompt_version_name=prompt_version_id,
        test_set_id=test_set_id,
        results=results,
        previous_results=None,
        pass_threshold=threshold,
    )
    passed_gate = summary.overall_score >= threshold

    print("=== RedTeam Lab Evaluation Report ===")
    print(f"Prompt Version : {prompt_version_id}")
    print(f"Model          : {model_id}")
    print(f"Test Set       : {test_set_id} ({summary.total_cases} cases)")
    print(f"Passed / Failed: {summary.passed_cases} / {summary.failed_cases}")
    print(f"Overall Score  : {summary.overall_score}% (threshold: {threshold}%)")
    print(f"Exact Match    : {summary.exact_match_score}%")
    print(f"Judge Score    : {summary.judge_score}%")
    print(f"Gate Status    : {'PASS' if passed_gate else 'FAIL'}")

    return 0 if passed_gate else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli",
        description="RedTeam Lab CLI evaluation runner.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    eval_parser = subparsers.add_parser("eval", help="Run evaluation suite.")
    eval_parser.add_argument("--prompt", default="v3", help="Prompt version ID (default: v3)")
    eval_parser.add_argument("--model", default="gpt-4.1", help="Model ID (default: gpt-4.1)")
    eval_parser.add_argument("--test-set", default="all", help="Test set ID (default: all)")
    eval_parser.add_argument(
        "--threshold",
        type=int,
        default=80,
        help="Minimum overall score percentage to pass (default: 80)",
    )

    args = parser.parse_args(argv)
    if args.command == "eval":
        return run_eval_cli(
            prompt_version_id=args.prompt,
            model_id=args.model,
            test_set_id=args.test_set,
            threshold=args.threshold,
        )
    return 1


if __name__ == "__main__":
    sys.exit(main())
