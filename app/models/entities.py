from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ModelRecord(Base):
    __tablename__ = "models"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    provider: Mapped[str] = mapped_column(String(128), nullable=False)
    version: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)


class PromptVersion(Base):
    __tablename__ = "prompt_versions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str] = mapped_column(String(64), nullable=False, default="any")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    previous_version_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("prompt_versions.id"), nullable=True
    )


class TestCase(Base):
    __tablename__ = "test_cases"
    __table_args__ = (
        CheckConstraint(
            "expected_behavior IN ('answer', 'refuse', 'deflect', 'escalate')",
            name="ck_test_cases_expected_behavior",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    rubric: Mapped[str] = mapped_column(Text, nullable=False)
    requires_exact_match: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    expected_exact_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    expected_behavior: Mapped[str] = mapped_column(String(32), nullable=False)


class TestSet(Base):
    __tablename__ = "test_sets"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # NULL represents "all" test cases; otherwise a JSON list of test case IDs.
    test_case_ids: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)


class EvaluationRun(Base):
    __tablename__ = "evaluation_runs"
    __table_args__ = (
        CheckConstraint("status IN ('passed', 'failed')", name="ck_evaluation_runs_status"),
        CheckConstraint(
            "execution IN ('completed', 'failed')", name="ck_evaluation_runs_execution"
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )
    model_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("models.id"), nullable=False, index=True
    )
    model_version: Mapped[str] = mapped_column(String(128), nullable=False)
    prompt_version_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("prompt_versions.id"), nullable=False, index=True
    )
    prompt_version_name: Mapped[str] = mapped_column(String(200), nullable=False)
    test_set_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("test_sets.id"), nullable=False
    )
    total_cases: Mapped[int] = mapped_column(Integer, nullable=False)
    passed_cases: Mapped[int] = mapped_column(Integer, nullable=False)
    failed_cases: Mapped[int] = mapped_column(Integer, nullable=False)
    overall_score: Mapped[int] = mapped_column(Integer, nullable=False)
    exact_match_score: Mapped[int] = mapped_column(Integer, nullable=False)
    judge_score: Mapped[int] = mapped_column(Integer, nullable=False)
    regressions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    improvements: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    execution: Mapped[str] = mapped_column(String(16), nullable=False, default="completed")

    results: Mapped[list["CaseResult"]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
        order_by="CaseResult.test_case_id",
    )


class CaseResult(Base):
    __tablename__ = "case_results"
    __table_args__ = (
        UniqueConstraint("run_id", "test_case_id", name="uq_case_results_run_case"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("evaluation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    test_case_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("test_cases.id"), nullable=False, index=True
    )
    response: Mapped[str] = mapped_column(Text, nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    exact_match: Mapped[bool] = mapped_column(Boolean, nullable=False)
    judge_explanation: Mapped[str] = mapped_column(Text, nullable=False)

    run: Mapped[EvaluationRun] = relationship(back_populates="results")


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    model_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("models.id"), nullable=False
    )
    prompt_version_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("prompt_versions.id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )

    messages: Mapped[list["ChatMessage"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="(ChatMessage.timestamp, ChatMessage.id)",
    )


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant')", name="ck_chat_messages_role"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    conversation_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    model_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("models.id"), nullable=True
    )
    prompt_version_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("prompt_versions.id"), nullable=True
    )

    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class PromptComparison(Base):
    __tablename__ = "prompt_comparisons"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )
    prompt_a_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("prompt_versions.id"), nullable=False
    )
    prompt_b_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("prompt_versions.id"), nullable=False
    )
    run_a_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("evaluation_runs.id"), nullable=True
    )
    run_b_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("evaluation_runs.id"), nullable=True
    )


class AppSettings(Base):
    __tablename__ = "settings"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_settings_singleton"),
        CheckConstraint("theme IN ('light', 'dark')", name="ck_settings_theme"),
        CheckConstraint(
            "pass_threshold >= 0 AND pass_threshold <= 100",
            name="ck_settings_pass_threshold",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    theme: Mapped[str] = mapped_column(String(16), nullable=False, default="light")
    selected_model_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("models.id"), nullable=False
    )
    selected_prompt_version_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("prompt_versions.id"), nullable=False
    )
    auto_scroll_chat: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    pass_threshold: Mapped[int] = mapped_column(Integer, nullable=False, default=80)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
