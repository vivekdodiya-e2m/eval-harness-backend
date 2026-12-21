from fastapi import APIRouter, Depends
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import (
    AppSettings,
    Conversation,
    EvaluationRun,
    PromptComparison,
    PromptVersion,
)
from app.schemas.common import OverviewOut, RunSummaryOut, StorageStatsOut

router = APIRouter(prefix="/overview", tags=["overview"])


@router.get("", response_model=OverviewOut)
def get_overview(db: Session = Depends(get_db)) -> OverviewOut:
    runs = list(
        db.scalars(
            select(EvaluationRun).order_by(
                desc(EvaluationRun.timestamp), desc(EvaluationRun.id)
            )
        )
    )
    total_runs = len(runs)
    total_cases = sum(r.total_cases for r in runs)
    avg_score = (
        0
        if total_runs == 0
        else round(sum(r.overall_score for r in runs) / total_runs)
    )
    passed_runs = sum(1 for r in runs if r.status == "passed")
    failed_runs = sum(1 for r in runs if r.status == "failed")
    total_regressions = sum(r.regressions for r in runs)
    latest_run = RunSummaryOut.model_validate(runs[0]) if runs else None

    settings_row = db.get(AppSettings, 1)
    prompt_count = db.scalar(select(func.count()).select_from(PromptVersion)) or 0
    conversation_count = db.scalar(select(func.count()).select_from(Conversation)) or 0
    comparison_count = db.scalar(select(func.count()).select_from(PromptComparison)) or 0

    return OverviewOut(
        total_runs=total_runs,
        total_cases_executed=total_cases,
        latest_run=latest_run,
        avg_score=avg_score,
        total_regressions=total_regressions,
        passed_runs=passed_runs,
        failed_runs=failed_runs,
        selected_model_id=settings_row.selected_model_id if settings_row else None,
        selected_prompt_version_id=(
            settings_row.selected_prompt_version_id if settings_row else None
        ),
        pass_threshold=settings_row.pass_threshold if settings_row else 80,
        storage_stats=StorageStatsOut(
            evaluation_runs=total_runs,
            prompt_versions=prompt_count,
            conversations=conversation_count,
            comparisons=comparison_count,
        ),
    )
