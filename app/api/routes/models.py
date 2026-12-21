from collections import defaultdict

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import EvaluationRun, ModelRecord
from app.schemas.common import ModelHistoryOut, ModelOut

router = APIRouter(prefix="/models", tags=["models"])


@router.get("", response_model=list[ModelOut])
def list_models(db: Session = Depends(get_db)) -> list[ModelRecord]:
    return list(db.scalars(select(ModelRecord).order_by(ModelRecord.id)))


@router.get("/history", response_model=list[ModelHistoryOut])
def get_model_history(db: Session = Depends(get_db)) -> list[ModelHistoryOut]:
    models = list(db.scalars(select(ModelRecord).order_by(ModelRecord.id)))
    runs = list(db.scalars(select(EvaluationRun)))

    runs_by_model: dict[str, list[EvaluationRun]] = defaultdict(list)
    for run in runs:
        runs_by_model[run.model_id].append(run)

    history: list[ModelHistoryOut] = []
    for model in models:
        model_runs = runs_by_model.get(model.id, [])
        avg_score = (
            None
            if not model_runs
            else round(sum(r.overall_score for r in model_runs) / len(model_runs))
        )

        prompt_totals: dict[str, list[int]] = defaultdict(list)
        for run in model_runs:
            prompt_totals[run.prompt_version_id].append(run.overall_score)

        best_prompt_id: str | None = None
        best_prompt_avg: float | None = None
        for prompt_id, scores in prompt_totals.items():
            avg = sum(scores) / len(scores)
            if best_prompt_avg is None or avg > best_prompt_avg:
                best_prompt_id = prompt_id
                best_prompt_avg = avg

        latest = max(model_runs, key=lambda r: r.timestamp) if model_runs else None

        history.append(
            ModelHistoryOut(
                id=model.id,
                name=model.name,
                provider=model.provider,
                version=model.version,
                description=model.description,
                run_count=len(model_runs),
                avg_score=avg_score,
                best_prompt_version_id=best_prompt_id,
                best_prompt_score=(
                    round(best_prompt_avg) if best_prompt_avg is not None else None
                ),
                latest_usage_date=latest.timestamp if latest else None,
            )
        )
    return history
