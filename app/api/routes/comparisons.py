from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import EvaluationRun, PromptComparison, PromptVersion
from app.schemas.common import PromptComparisonCreate, PromptComparisonOut

router = APIRouter(prefix="/comparisons", tags=["comparisons"])


@router.get("", response_model=list[PromptComparisonOut])
def list_comparisons(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[PromptComparison]:
    return list(
        db.scalars(
            select(PromptComparison)
            .order_by(desc(PromptComparison.timestamp), desc(PromptComparison.id))
            .limit(limit)
        )
    )


@router.post("", response_model=PromptComparisonOut, status_code=status.HTTP_201_CREATED)
def create_comparison(
    payload: PromptComparisonCreate, db: Session = Depends(get_db)
) -> PromptComparison:
    if db.get(PromptVersion, payload.prompt_a_id) is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Prompt version '{payload.prompt_a_id}' does not exist",
        )
    if db.get(PromptVersion, payload.prompt_b_id) is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Prompt version '{payload.prompt_b_id}' does not exist",
        )
    if payload.run_a_id is not None and db.get(EvaluationRun, payload.run_a_id) is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Evaluation run '{payload.run_a_id}' does not exist",
        )
    if payload.run_b_id is not None and db.get(EvaluationRun, payload.run_b_id) is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Evaluation run '{payload.run_b_id}' does not exist",
        )

    entry = PromptComparison(
        timestamp=datetime.now(timezone.utc),
        prompt_a_id=payload.prompt_a_id,
        prompt_b_id=payload.prompt_b_id,
        run_a_id=payload.run_a_id,
        run_b_id=payload.run_b_id,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
