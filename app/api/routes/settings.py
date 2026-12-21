from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import AppSettings, ModelRecord, PromptVersion
from app.schemas.common import SettingsOut, SettingsUpdate

router = APIRouter(prefix="/settings", tags=["settings"])


def _get_settings_row(db: Session) -> AppSettings:
    row = db.get(AppSettings, 1)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Settings have not been initialized. Run the seed script first.",
        )
    return row


@router.get("", response_model=SettingsOut)
def read_settings(db: Session = Depends(get_db)) -> AppSettings:
    return _get_settings_row(db)


@router.patch("", response_model=SettingsOut)
def update_settings(
    payload: SettingsUpdate, db: Session = Depends(get_db)
) -> AppSettings:
    row = _get_settings_row(db)

    if payload.selected_model_id is not None:
        if db.get(ModelRecord, payload.selected_model_id) is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Model '{payload.selected_model_id}' does not exist",
            )
        row.selected_model_id = payload.selected_model_id

    if payload.selected_prompt_version_id is not None:
        if db.get(PromptVersion, payload.selected_prompt_version_id) is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Prompt version '{payload.selected_prompt_version_id}' does not exist",
            )
        row.selected_prompt_version_id = payload.selected_prompt_version_id

    if payload.theme is not None:
        row.theme = payload.theme
    if payload.auto_scroll_chat is not None:
        row.auto_scroll_chat = payload.auto_scroll_chat
    if payload.pass_threshold is not None:
        row.pass_threshold = payload.pass_threshold

    db.commit()
    db.refresh(row)
    return row
