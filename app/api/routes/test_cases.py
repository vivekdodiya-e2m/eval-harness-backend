from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.data.agency import AGENCY_INTRO, AGENCY_NAME, SUGGESTED_QUESTIONS
from app.db.session import get_db
from app.models import CaseResult, EvaluationRun, TestCase, TestSet
from app.schemas.common import AgencyInfoOut, CaseLatestStatusOut, TestCaseOut, TestSetOut

router = APIRouter(tags=["reference"])


def _get_latest_case_status_map(db: Session) -> dict[str, CaseLatestStatusOut]:
    latest_run = db.scalar(
        select(EvaluationRun)
        .order_by(desc(EvaluationRun.timestamp), desc(EvaluationRun.id))
        .limit(1)
    )
    if latest_run is None:
        return {}
    rows = db.scalars(select(CaseResult).where(CaseResult.run_id == latest_run.id))
    return {
        row.test_case_id: CaseLatestStatusOut(passed=row.passed, run_id=latest_run.id)
        for row in rows
    }


@router.get("/test-cases/latest-status", response_model=dict[str, CaseLatestStatusOut])
def get_test_cases_latest_status(
    db: Session = Depends(get_db),
) -> dict[str, CaseLatestStatusOut]:
    return _get_latest_case_status_map(db)


@router.get("/test-cases", response_model=list[TestCaseOut])
def list_test_cases(
    category: str | None = Query(default=None),
    status: str | None = Query(default=None, pattern="^(all|passed|failed|never-run)$"),
    search: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[TestCase]:
    stmt = select(TestCase).order_by(TestCase.id)
    if category and category != "all":
        stmt = stmt.where(TestCase.category == category)
    cases = list(db.scalars(stmt))

    if search and search.strip():
        needle = search.strip().lower()
        cases = [
            c
            for c in cases
            if needle in c.id.lower()
            or needle in c.question.lower()
            or needle in c.rubric.lower()
        ]

    if status and status != "all":
        status_map = _get_latest_case_status_map(db)
        if status == "never-run":
            cases = [c for c in cases if c.id not in status_map]
        elif status == "passed":
            cases = [c for c in cases if c.id in status_map and status_map[c.id].passed]
        elif status == "failed":
            cases = [
                c for c in cases if c.id in status_map and not status_map[c.id].passed
            ]

    return cases


@router.get("/test-sets", response_model=list[TestSetOut])
def list_test_sets(db: Session = Depends(get_db)) -> list[TestSetOut]:
    sets = list(db.scalars(select(TestSet).order_by(TestSet.id)))
    return [
        TestSetOut(
            id=ts.id,
            name=ts.name,
            description=ts.description,
            test_case_ids="all" if ts.test_case_ids is None else ts.test_case_ids,
        )
        for ts in sets
    ]


@router.get("/agency/info", response_model=AgencyInfoOut)
def get_agency_info() -> AgencyInfoOut:
    return AgencyInfoOut(
        name=AGENCY_NAME,
        intro=AGENCY_INTRO,
        suggested_questions=SUGGESTED_QUESTIONS,
    )
