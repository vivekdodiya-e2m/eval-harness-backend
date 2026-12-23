from datetime import datetime, timezone
import re

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import EvaluationRun, ModelRecord, PromptVersion
from app.schemas.common import PromptVersionCreate, PromptVersionOut, RunSummaryOut

router = APIRouter(prefix="/prompts", tags=["prompts"])

VERSION_ID_RE = re.compile(r"^v(\d+)$")


def _next_prompt_id(existing_ids: list[str]) -> str:
    numbers = [
        int(m.group(1)) for pid in existing_ids if (m := VERSION_ID_RE.match(pid))
    ]
    next_num = max(numbers, default=0) + 1
    candidate = f"v{next_num}"
    existing_set = set(existing_ids)
    while candidate in existing_set:
        next_num += 1
        candidate = f"v{next_num}"
    return candidate


@router.get("", response_model=list[PromptVersionOut])
def list_prompts(db: Session = Depends(get_db)) -> list[PromptVersion]:
    return list(
        db.scalars(
            select(PromptVersion).order_by(PromptVersion.created_at, PromptVersion.id)
        )
    )


@router.get("/{prompt_id}", response_model=PromptVersionOut)
def get_prompt(prompt_id: str, db: Session = Depends(get_db)) -> PromptVersion:
    prompt = db.get(PromptVersion, prompt_id)
    if prompt is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Prompt version '{prompt_id}' not found",
        )
    return prompt


@router.post("", response_model=PromptVersionOut, status_code=status.HTTP_201_CREATED)
def create_prompt(
    payload: PromptVersionCreate, db: Session = Depends(get_db)
) -> PromptVersion:
    """Append-only prompt creation: existing prompt versions are never overwritten."""
    if payload.model != "any" and db.get(ModelRecord, payload.model) is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Model '{payload.model}' does not exist",
        )

    if (
        payload.previous_version_id is not None
        and db.get(PromptVersion, payload.previous_version_id) is None
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Previous prompt version '{payload.previous_version_id}' does not exist",
        )

    existing_ids = list(db.scalars(select(PromptVersion.id)))
    prompt_id = payload.id.strip() if payload.id else _next_prompt_id(existing_ids)
    if not prompt_id:
        prompt_id = _next_prompt_id(existing_ids)

    if db.get(PromptVersion, prompt_id) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Prompt version '{prompt_id}' already exists (prompts are append-only)",
        )

    prompt = PromptVersion(
        id=prompt_id,
        name=payload.name.strip(),
        content=payload.content,
        model=payload.model,
        created_at=datetime.now(timezone.utc),
        description=payload.description,
        previous_version_id=payload.previous_version_id,
    )
    db.add(prompt)
    db.commit()
    db.refresh(prompt)
    return prompt


@router.get("/{prompt_id}/runs", response_model=list[RunSummaryOut])
def list_prompt_runs(prompt_id: str, db: Session = Depends(get_db)) -> list[EvaluationRun]:
    if db.get(PromptVersion, prompt_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Prompt version '{prompt_id}' not found",
        )
    return list(
        db.scalars(
            select(EvaluationRun)
            .where(EvaluationRun.prompt_version_id == prompt_id)
            .order_by(desc(EvaluationRun.timestamp), desc(EvaluationRun.id))
        )
    )


@router.delete("/{prompt_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_prompt(prompt_id: str, db: Session = Depends(get_db)) -> None:
    prompt = db.get(PromptVersion, prompt_id)
    if prompt is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Prompt version '{prompt_id}' not found",
        )
    used_in_run = db.scalar(
        select(EvaluationRun.id).where(EvaluationRun.prompt_version_id == prompt_id).limit(1)
    )
    if used_in_run is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot delete prompt version '{prompt_id}' because it is used by existing evaluation runs.",
        )
    db.delete(prompt)
    db.commit()
