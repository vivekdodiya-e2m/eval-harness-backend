from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class ApiModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


class ModelOut(ApiModel):
    id: str
    name: str
    provider: str
    version: str
    description: str


class ModelHistoryOut(ModelOut):
    run_count: int
    avg_score: int | None
    best_prompt_version_id: str | None
    best_prompt_score: int | None
    latest_usage_date: datetime | None


class PromptVersionOut(ApiModel):
    id: str
    name: str
    content: str
    model: str
    created_at: datetime
    description: str
    previous_version_id: str | None


class PromptVersionCreate(ApiModel):
    id: str | None = Field(default=None, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1)
    model: str = Field(default="any", max_length=64)
    description: str = Field(default="")
    previous_version_id: str | None = Field(default=None, max_length=64)


class TestCaseOut(ApiModel):
    id: str
    category: str
    question: str
    rubric: str
    requires_exact_match: bool
    expected_exact_answer: str | None = None
    expected_behavior: str


class CaseLatestStatusOut(ApiModel):
    passed: bool
    run_id: str


class TestSetOut(ApiModel):
    id: str
    name: str
    description: str
    test_case_ids: list[str] | Literal["all"]


class AgencyInfoOut(ApiModel):
    name: str
    intro: str
    suggested_questions: list[str]


class SettingsOut(ApiModel):
    theme: Literal["light", "dark"]
    selected_model_id: str
    selected_prompt_version_id: str
    auto_scroll_chat: bool
    pass_threshold: int


class SettingsUpdate(ApiModel):
    theme: Literal["light", "dark"] | None = None
    selected_model_id: str | None = Field(default=None, max_length=64)
    selected_prompt_version_id: str | None = Field(default=None, max_length=64)
    auto_scroll_chat: bool | None = None
    pass_threshold: int | None = Field(default=None, ge=0, le=100)


class RunSummaryOut(ApiModel):
    id: str
    timestamp: datetime
    model_id: str
    model_version: str
    prompt_version_id: str
    prompt_version_name: str
    test_set_id: str
    total_cases: int
    passed_cases: int
    failed_cases: int
    overall_score: int
    exact_match_score: int
    judge_score: int
    regressions: int
    improvements: int
    status: Literal["passed", "failed"]
    execution: Literal["completed", "failed"]


class CaseResultOut(ApiModel):
    test_case_id: str
    response: str
    score: float
    passed: bool
    exact_match: bool
    judge_explanation: str


class EvaluationRunOut(RunSummaryOut):
    results: list[CaseResultOut] = Field(default_factory=list)


class EvaluationRunCreate(ApiModel):
    model_id: str = Field(min_length=1, max_length=64)
    prompt_version_id: str = Field(min_length=1, max_length=64)
    test_set_id: str = Field(min_length=1, max_length=64)
    test_case_id: str | None = None


class ComparisonRowOut(ApiModel):
    test_case_id: str
    question: str
    prev_response: str
    curr_response: str
    prev_passed: bool
    curr_passed: bool
    prev_score: float
    curr_score: float
    delta: int
    status: Literal["improved", "regressed", "unchanged-pass", "unchanged-fail"]


class ComparisonSummaryOut(ApiModel):
    improved: int
    regressed: int
    unchanged_pass: int
    unchanged_fail: int
    overall_score_delta: int
    passed_cases_delta: int


class RunComparisonOut(ApiModel):
    run_a: RunSummaryOut
    run_b: RunSummaryOut
    summary: ComparisonSummaryOut
    rows: list[ComparisonRowOut]


class PromptComparisonOut(ApiModel):
    id: int
    timestamp: datetime
    prompt_a_id: str
    prompt_b_id: str
    run_a_id: str | None
    run_b_id: str | None


class PromptComparisonCreate(ApiModel):
    prompt_a_id: str = Field(min_length=1, max_length=64)
    prompt_b_id: str = Field(min_length=1, max_length=64)
    run_a_id: str | None = Field(default=None, max_length=64)
    run_b_id: str | None = Field(default=None, max_length=64)


class StorageStatsOut(ApiModel):
    evaluation_runs: int
    prompt_versions: int
    conversations: int
    comparisons: int


class OverviewOut(ApiModel):
    total_runs: int
    total_cases_executed: int
    latest_run: RunSummaryOut | None
    avg_score: int
    total_regressions: int
    passed_runs: int
    failed_runs: int
    selected_model_id: str | None
    selected_prompt_version_id: str | None
    pass_threshold: int
    storage_stats: StorageStatsOut


class ChatMessageOut(ApiModel):
    id: str
    role: Literal["user", "assistant"]
    content: str
    timestamp: datetime
    model_id: str | None = None
    prompt_version_id: str | None = None


class ConversationOut(ApiModel):
    id: str
    title: str
    model_id: str
    prompt_version_id: str
    created_at: datetime
    messages: list[ChatMessageOut] = Field(default_factory=list)


class ConversationCreate(ApiModel):
    title: str | None = Field(default=None, max_length=200)
    model_id: str | None = Field(default=None, max_length=64)
    prompt_version_id: str | None = Field(default=None, max_length=64)


class ChatMessageCreate(ApiModel):
    content: str = Field(min_length=1)
    model_id: str | None = Field(default=None, max_length=64)
    prompt_version_id: str | None = Field(default=None, max_length=64)


class ChatTurnOut(ApiModel):
    user_message: ChatMessageOut
    assistant_message: ChatMessageOut
    conversation: ConversationOut
