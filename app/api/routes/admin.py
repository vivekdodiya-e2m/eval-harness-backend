from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.seed import seed_database
from app.db.session import get_db
from app.models import (
    AppSettings,
    CaseResult,
    ChatMessage,
    Conversation,
    EvaluationRun,
    ModelRecord,
    PromptComparison,
    PromptVersion,
    TestCase,
    TestSet,
)

router = APIRouter(prefix="/admin", tags=["admin"])


@router.post("/reset")
def reset_demo_data(db: Session = Depends(get_db)) -> dict[str, str]:
    """Reset the database to the initial seeded demo state when ENABLE_DEMO_RESET=true."""
    if not get_settings().enable_demo_reset:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo reset is disabled. Set ENABLE_DEMO_RESET=true to enable.",
        )

    for model_cls in (
        ChatMessage,
        Conversation,
        PromptComparison,
        CaseResult,
        EvaluationRun,
        AppSettings,
        TestSet,
        TestCase,
        PromptVersion,
        ModelRecord,
    ):
        db.execute(delete(model_cls))
    db.flush()

    seed_database(db)
    db.commit()
    return {"status": "reset", "message": "Demo data reset to seeded baseline."}
