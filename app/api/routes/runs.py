import math
import time as time_mod
from datetime import date, datetime, time, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session, selectinload

from app.db.session import get_db
from app.models import (
    AppSettings,
    CaseResult,
    EvaluationRun,
    ModelRecord,
    PromptVersion,
    TestCase,
    TestSet,
)
from app.schemas.common import (
    ComparisonRowOut,
    ComparisonSummaryOut,
    EvaluationRunCreate,
    EvaluationRunOut,
    RunComparisonOut,
    RunSummaryOut,
)
from app.services.eval_engine import (
    CaseResultData,
    TestCaseInput,
    build_run_summary,
    run_evaluation_cases,
)

from app.services.llm_client import (
    get_api_call_stats,
    get_rate_limit_status,
    rate_limit_listener,
)

router = APIRouter(prefix="/runs", tags=["runs"])
_RUN_PROGRESS: dict[str, dict[str, object]] = {}


@router.get("/api-usage")
def get_api_usage() -> dict[str, dict[str, int]]:
    return get_api_call_stats()


@router.get("/rate-limit-status")
def get_active_rate_limits() -> dict[str, dict[str, object]]:
    return get_rate_limit_status()


@router.get("/progress/{job_id}")
def get_run_progress(job_id: str) -> dict[str, object]:
    entry = _RUN_PROGRESS.get(job_id)
    if entry is None:
        return {"completed": 0, "total": 0, "remaining": 0, "status": "pending", "cases": []}
    result = dict(entry)
    until = result.get("rateLimitUntil")
    if isinstance(until, (int, float)) and until > 0:
        remaining_wait = math.ceil(until - time_mod.time())
        if remaining_wait > 0:
            result["status"] = "waiting_rate_limit"
            result["rateLimitWaitSeconds"] = remaining_wait
        else:
            result["status"] = "running" if result.get("status") == "waiting_rate_limit" else result.get("status", "running")
            result["rateLimitWaitSeconds"] = 0
            result.pop("rateLimitUntil", None)
            result.pop("rateLimitMessage", None)
    return result


def _generate_run_id(db: Session, now: datetime) -> str:
    stamp = now.strftime("%Y%m%d")
    total_runs = db.scalar(select(func.count()).select_from(EvaluationRun)) or 0
    seq = total_runs + 1
    candidate = f"RUN-{stamp}-{seq:03d}"
    while db.get(EvaluationRun, candidate) is not None:
        seq += 1
        candidate = f"RUN-{stamp}-{seq:03d}"
    return candidate


def _serialize_run(run: EvaluationRun, include_results: bool = True) -> EvaluationRunOut:
    data = RunSummaryOut.model_validate(run).model_dump()
    results = list(run.results) if include_results else []
    return EvaluationRunOut(**data, results=results)


@router.get("", response_model=list[EvaluationRunOut])
def list_runs(
    model_id: str | None = Query(default=None, alias="modelId"),
    prompt_version_id: str | None = Query(default=None, alias="promptVersionId"),
    status_filter: str | None = Query(
        default=None, alias="status", pattern="^(all|passed|failed)$"
    ),
    date_from: date | None = Query(default=None, alias="dateFrom"),
    date_to: date | None = Query(default=None, alias="dateTo"),
    search: str | None = Query(default=None),
    include_results: bool = Query(default=True, alias="includeResults"),
    db: Session = Depends(get_db),
) -> list[EvaluationRunOut]:
    stmt = select(EvaluationRun).order_by(
        desc(EvaluationRun.timestamp), desc(EvaluationRun.id)
    )
    if include_results:
        stmt = stmt.options(selectinload(EvaluationRun.results))
    if model_id and model_id != "all":
        stmt = stmt.where(EvaluationRun.model_id == model_id)
    if prompt_version_id and prompt_version_id != "all":
        stmt = stmt.where(EvaluationRun.prompt_version_id == prompt_version_id)
    if status_filter and status_filter != "all":
        stmt = stmt.where(EvaluationRun.status == status_filter)
    if date_from is not None:
        start_dt = datetime.combine(date_from, time.min, tzinfo=timezone.utc)
        stmt = stmt.where(EvaluationRun.timestamp >= start_dt)
    if date_to is not None:
        end_dt = datetime.combine(date_to, time.max, tzinfo=timezone.utc)
        stmt = stmt.where(EvaluationRun.timestamp <= end_dt)

    runs = list(db.scalars(stmt))
    if search and search.strip():
        needle = search.strip().lower()
        runs = [
            r
            for r in runs
            if needle in r.id.lower()
            or needle in r.model_id.lower()
            or needle in r.prompt_version_id.lower()
            or needle in r.model_version.lower()
        ]
    return [_serialize_run(r, include_results=include_results) for r in runs]


@router.get("/latest", response_model=EvaluationRunOut)
def get_latest_run(db: Session = Depends(get_db)) -> EvaluationRunOut:
    run = db.scalar(
        select(EvaluationRun)
        .options(selectinload(EvaluationRun.results))
        .order_by(desc(EvaluationRun.timestamp), desc(EvaluationRun.id))
        .limit(1)
    )
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No evaluation runs found",
        )
    return _serialize_run(run, include_results=True)


@router.get("/compare", response_model=RunComparisonOut)
def compare_runs(
    run_a_id: str = Query(alias="runA"),
    run_b_id: str = Query(alias="runB"),
    db: Session = Depends(get_db),
) -> RunComparisonOut:
    run_a = db.scalar(
        select(EvaluationRun)
        .options(selectinload(EvaluationRun.results))
        .where(EvaluationRun.id == run_a_id)
    )
    if run_a is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Evaluation run '{run_a_id}' not found",
        )
    run_b = db.scalar(
        select(EvaluationRun)
        .options(selectinload(EvaluationRun.results))
        .where(EvaluationRun.id == run_b_id)
    )
    if run_b is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Evaluation run '{run_b_id}' not found",
        )

    case_ids = {r.test_case_id for r in run_a.results} | {
        r.test_case_id for r in run_b.results
    }
    questions = {
        tc.id: tc.question
        for tc in db.scalars(select(TestCase).where(TestCase.id.in_(case_ids)))
    } if case_ids else {}

    prev_map = {r.test_case_id: r for r in run_a.results}
    rows: list[ComparisonRowOut] = []
    improved = 0
    regressed = 0
    unchanged_pass = 0
    unchanged_fail = 0

    for curr in run_b.results:
        prev = prev_map.get(curr.test_case_id)
        prev_passed = prev.passed if prev is not None else False
        delta = (1 if curr.passed else 0) - (1 if prev_passed else 0)
        if delta > 0:
            row_status = "improved"
            improved += 1
        elif delta < 0:
            row_status = "regressed"
            regressed += 1
        elif curr.passed:
            row_status = "unchanged-pass"
            unchanged_pass += 1
        else:
            row_status = "unchanged-fail"
            unchanged_fail += 1

        rows.append(
            ComparisonRowOut(
                test_case_id=curr.test_case_id,
                question=questions.get(curr.test_case_id, ""),
                prev_response=prev.response if prev is not None else "—",
                curr_response=curr.response,
                prev_passed=prev_passed,
                curr_passed=curr.passed,
                prev_score=prev.score if prev is not None else 0.0,
                curr_score=curr.score,
                delta=delta,
                status=row_status,
            )
        )

    return RunComparisonOut(
        run_a=RunSummaryOut.model_validate(run_a),
        run_b=RunSummaryOut.model_validate(run_b),
        summary=ComparisonSummaryOut(
            improved=improved,
            regressed=regressed,
            unchanged_pass=unchanged_pass,
            unchanged_fail=unchanged_fail,
            overall_score_delta=run_b.overall_score - run_a.overall_score,
            passed_cases_delta=run_b.passed_cases - run_a.passed_cases,
        ),
        rows=rows,
    )


@router.get("/{run_id}", response_model=EvaluationRunOut)
def get_run(run_id: str, db: Session = Depends(get_db)) -> EvaluationRunOut:
    run = db.scalar(
        select(EvaluationRun)
        .options(selectinload(EvaluationRun.results))
        .where(EvaluationRun.id == run_id)
    )
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Evaluation run '{run_id}' not found",
        )
    return _serialize_run(run, include_results=True)


@router.post("", response_model=EvaluationRunOut, status_code=status.HTTP_201_CREATED)
def execute_run(
    payload: EvaluationRunCreate,
    job_id: str | None = Query(default=None, alias="jobId"),
    db: Session = Depends(get_db),
) -> EvaluationRunOut:
    model = db.get(ModelRecord, payload.model_id)
    if model is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Model '{payload.model_id}' does not exist",
        )

    prompt = db.get(PromptVersion, payload.prompt_version_id)
    if prompt is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Prompt version '{payload.prompt_version_id}' does not exist",
        )

    test_set = db.get(TestSet, payload.test_set_id)
    if test_set is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Test set '{payload.test_set_id}' does not exist",
        )

    tc_stmt = select(TestCase).order_by(TestCase.id)
    if payload.test_case_id:
        tc_stmt = tc_stmt.where(TestCase.id == payload.test_case_id)
    elif test_set.test_case_ids is not None:
        tc_stmt = tc_stmt.where(TestCase.id.in_(test_set.test_case_ids))
    db_cases = list(db.scalars(tc_stmt))

    # Reuse any already-stored CaseResult for this exact (model_id, prompt_version_id, test_case_id)
    prior_case_rows = db.scalars(
        select(CaseResult)
        .join(EvaluationRun, CaseResult.run_id == EvaluationRun.id)
        .where(
            EvaluationRun.model_id == model.id,
            EvaluationRun.prompt_version_id == prompt.id,
        )
        .order_by(desc(EvaluationRun.timestamp), desc(CaseResult.id))
    )
    cached_results: dict[str, CaseResultData] = {}
    for row in prior_case_rows:
        if row.test_case_id not in cached_results:
            cached_results[row.test_case_id] = CaseResultData(
                test_case_id=row.test_case_id,
                response=row.response,
                score=row.score,
                passed=row.passed,
                exact_match=row.exact_match,
                judge_explanation=row.judge_explanation,
            )

    case_inputs = [
        TestCaseInput(
            id=tc.id,
            category=tc.category,
            question=tc.question,
            rubric=tc.rubric,
            requires_exact_match=tc.requires_exact_match,
            expected_exact_answer=tc.expected_exact_answer,
            expected_behavior=tc.expected_behavior,
        )
        for tc in db_cases
    ]

    # Match frontend behavior: prefer most recent run for same (model, prompt), else newest overall.
    previous_run = db.scalar(
        select(EvaluationRun)
        .options(selectinload(EvaluationRun.results))
        .where(
            EvaluationRun.model_id == model.id,
            EvaluationRun.prompt_version_id == prompt.id,
        )
        .order_by(desc(EvaluationRun.timestamp), desc(EvaluationRun.id))
        .limit(1)
    )
    if previous_run is None:
        previous_run = db.scalar(
            select(EvaluationRun)
            .options(selectinload(EvaluationRun.results))
            .order_by(desc(EvaluationRun.timestamp), desc(EvaluationRun.id))
            .limit(1)
        )

    prev_results = (
        [(r.test_case_id, r.passed) for r in previous_run.results]
        if previous_run is not None
        else None
    )

    settings_row = db.get(AppSettings, 1)
    pass_threshold = settings_row.pass_threshold if settings_row is not None else 80

    now = datetime.now(timezone.utc)
    run_id = _generate_run_id(db, now)
    def _on_progress(completed: int, total: int, last_case=None) -> None:
        if not job_id:
            return
        cases_list = list(_RUN_PROGRESS.get(job_id, {}).get("cases", []))  # type: ignore[arg-type]
        if last_case is not None:
            tc_obj = next((tc for tc in db_cases if tc.id == last_case.test_case_id), None)
            cases_list.append(
                {
                    "testCaseId": last_case.test_case_id,
                    "question": tc_obj.question if tc_obj else "",
                    "expectedBehavior": tc_obj.expected_behavior if tc_obj else "",
                    "response": last_case.response,
                    "score": last_case.score,
                    "passed": last_case.passed,
                }
            )
        _RUN_PROGRESS[job_id] = {
            "completed": completed,
            "total": total,
            "remaining": max(0, total - completed),
            "status": "running",
            "cases": cases_list,
        }

    def _on_rate_limit_wait(wait_model: str, wait_seconds: int, message: str) -> None:
        if not job_id:
            return
        current = dict(
            _RUN_PROGRESS.get(
                job_id,
                {"completed": 0, "total": len(case_inputs), "remaining": len(case_inputs), "cases": []},
            )
        )
        if wait_seconds > 0:
            current["status"] = "waiting_rate_limit"
            current["rateLimitWaitSeconds"] = wait_seconds
            current["rateLimitUntil"] = time_mod.time() + wait_seconds
            current["rateLimitModel"] = wait_model
            current["rateLimitMessage"] = message
        else:
            current["status"] = "running"
            current["rateLimitWaitSeconds"] = 0
            current.pop("rateLimitUntil", None)
            current.pop("rateLimitModel", None)
            current.pop("rateLimitMessage", None)
        _RUN_PROGRESS[job_id] = current

    try:
        with rate_limit_listener(_on_rate_limit_wait if job_id else None):
            case_results = run_evaluation_cases(
                model.id,
                prompt.id,
                case_inputs,
                on_progress=_on_progress if job_id else None,
                cached_results=cached_results,
                prompt_content=prompt.content,
            )
    except Exception as exc:
        if job_id and job_id in _RUN_PROGRESS:
            failed_entry = dict(_RUN_PROGRESS[job_id])
            failed_entry["status"] = "failed"
            failed_entry.pop("rateLimitUntil", None)
            _RUN_PROGRESS[job_id] = failed_entry
        msg = str(exc)
        if "429" in msg or "rate limit" in msg.lower():
            detail = msg if "please wait" in msg.lower() else "Rate limit of external LLM API reached. Please wait 60s before trying again."
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=detail,
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"External LLM API error: {msg}",
        ) from exc
    if job_id:
        done_entry = dict(_RUN_PROGRESS.get(job_id, {"cases": []}))
        done_entry["completed"] = len(case_results)
        done_entry["total"] = len(case_results)
        done_entry["remaining"] = 0
        done_entry["status"] = "completed"
        done_entry["rateLimitWaitSeconds"] = 0
        done_entry.pop("rateLimitUntil", None)
        done_entry.pop("rateLimitModel", None)
        done_entry.pop("rateLimitMessage", None)
        _RUN_PROGRESS[job_id] = done_entry
    summary = build_run_summary(
        run_id=run_id,
        timestamp=now,
        model_id=model.id,
        model_version=model.version,
        prompt_version_id=prompt.id,
        prompt_version_name=prompt.id,
        test_set_id=test_set.id,
        results=case_results,
        previous_results=prev_results,
        pass_threshold=pass_threshold,
    )

    run = EvaluationRun(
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
    db.add(run)
    db.flush()

    for r in summary.results:
        db.add(
            CaseResult(
                run_id=run.id,
                test_case_id=r.test_case_id,
                response=r.response,
                score=r.score,
                passed=r.passed,
                exact_match=r.exact_match,
                judge_explanation=r.judge_explanation,
            )
        )

    db.commit()
    db.refresh(run)
    loaded = db.scalar(
        select(EvaluationRun)
        .options(selectinload(EvaluationRun.results))
        .where(EvaluationRun.id == run.id)
    )
    assert loaded is not None
    return _serialize_run(loaded, include_results=True)
