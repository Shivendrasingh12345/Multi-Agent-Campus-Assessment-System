"""
Phase 3 SQLAlchemy 2.0 ORM models for LangGraph AI Multi-Agent Workflows,
Generated Questions, Validations, Evaluations, Feedback, Faculty Reviews,
Grade Revisions, Token Usage, and Prompt Versions (14 tables).
"""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class PromptVersion(Base):
    __tablename__ = "prompt_versions"
    __table_args__ = (UniqueConstraint("agent_name", "version", name="uq_prompt_agent_version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    agent_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(30), nullable=False)
    template_text: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AIWorkflow(Base):
    __tablename__ = "ai_workflows"
    __table_args__ = (Index("ix_ai_workflows_type_status", "workflow_type", "status"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    thread_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(128), unique=True, nullable=True, index=True)
    workflow_type: Mapped[str] = mapped_column(String(40), nullable=False)  # question_generation | answer_evaluation
    workflow_version: Mapped[str] = mapped_column(String(20), default="3.0.0", nullable=False)
    requested_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    course_id: Mapped[Optional[int]] = mapped_column(ForeignKey("courses.id"), nullable=True, index=True)
    assessment_id: Mapped[Optional[int]] = mapped_column(ForeignKey("assessments.id"), nullable=True, index=True)
    submission_id: Mapped[Optional[int]] = mapped_column(ForeignKey("assessment_submissions.id"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(30), default="QUEUED", nullable=False)
    current_agent: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    review_status: Mapped[str] = mapped_column(String(30), default="PENDING", nullable=False)
    provider: Mapped[str] = mapped_column(String(40), default="deterministic", nullable=False)
    model_id: Mapped[str] = mapped_column(String(80), default="deterministic-rubric-v1", nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(30), default="v1.0", nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    estimated_cost_usd: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    error_details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class AIWorkflowEvent(Base):
    __tablename__ = "ai_workflow_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    workflow_id: Mapped[str] = mapped_column(ForeignKey("ai_workflows.id", ondelete="CASCADE"), nullable=False, index=True)
    node_name: Mapped[str] = mapped_column(String(60), nullable=False)
    event_status: Mapped[str] = mapped_column(String(30), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AIAgentRun(Base):
    __tablename__ = "ai_agent_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    workflow_id: Mapped[str] = mapped_column(ForeignKey("ai_workflows.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_name: Mapped[str] = mapped_column(String(60), nullable=False)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    model_id: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    tokens_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AIGenerationRequest(Base):
    __tablename__ = "ai_generation_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    workflow_id: Mapped[str] = mapped_column(ForeignKey("ai_workflows.id", ondelete="CASCADE"), unique=True, nullable=False)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), nullable=False, index=True)
    requested_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    subject: Mapped[str] = mapped_column(String(120), nullable=False)
    topic: Mapped[str] = mapped_column(String(150), nullable=False)
    syllabus_content: Mapped[str] = mapped_column(Text, nullable=False)
    learning_objectives: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    question_type: Mapped[str] = mapped_column(String(30), nullable=False)
    difficulty: Mapped[str] = mapped_column(String(20), nullable=False)
    num_questions: Mapped[int] = mapped_column(Integer, nullable=False)
    marks_per_question: Mapped[float] = mapped_column(Float, nullable=False)
    bloom_level: Mapped[str] = mapped_column(String(30), nullable=False)
    additional_instructions: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AIGeneratedQuestion(Base):
    __tablename__ = "ai_generated_questions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    workflow_id: Mapped[str] = mapped_column(ForeignKey("ai_workflows.id", ondelete="CASCADE"), nullable=False, index=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), nullable=False, index=True)
    statement: Mapped[str] = mapped_column(Text, nullable=False)
    question_type: Mapped[str] = mapped_column(String(30), nullable=False)
    options_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    correct_answer: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    explanation: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    rubric: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    max_marks: Mapped[float] = mapped_column(Float, nullable=False)
    difficulty: Mapped[str] = mapped_column(String(20), nullable=False)
    topic: Mapped[str] = mapped_column(String(120), nullable=False)
    learning_objective: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    bloom_level: Mapped[str] = mapped_column(String(30), nullable=False)
    source_reference: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    review_status: Mapped[str] = mapped_column(String(30), default="PENDING", nullable=False)  # PENDING | APPROVED | REJECTED
    approved_question_id: Mapped[Optional[int]] = mapped_column(ForeignKey("questions.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AIQuestionValidation(Base):
    __tablename__ = "ai_question_validations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    generated_question_id: Mapped[int] = mapped_column(
        ForeignKey("ai_generated_questions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    overall_status: Mapped[str] = mapped_column(String(30), nullable=False)  # PASS | WARN | FAIL
    quality_score: Mapped[float] = mapped_column(Float, nullable=False)
    checks_json: Mapped[str] = mapped_column(Text, nullable=False)
    issues_json: Mapped[str] = mapped_column(Text, nullable=False)
    requires_human_review: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class EvaluationRubric(Base):
    __tablename__ = "evaluation_rubrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), nullable=False, index=True)
    criteria_json: Mapped[str] = mapped_column(Text, nullable=False)
    max_marks: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AIEvaluation(Base):
    __tablename__ = "ai_evaluations"
    __table_args__ = (UniqueConstraint("submission_id", "question_id", name="uq_eval_submission_question"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    workflow_id: Mapped[str] = mapped_column(ForeignKey("ai_workflows.id", ondelete="CASCADE"), nullable=False, index=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("assessment_submissions.id", ondelete="CASCADE"), nullable=False, index=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="RESTRICT"), nullable=False)
    evaluation_mode: Mapped[str] = mapped_column(String(30), nullable=False)  # DETERMINISTIC | AI_ASSISTED
    proposed_marks: Mapped[float] = mapped_column(Float, nullable=False)
    final_marks: Mapped[float] = mapped_column(Float, nullable=False)
    max_marks: Mapped[float] = mapped_column(Float, nullable=False)
    correct_concepts_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    missing_concepts_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    incorrect_statements_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    justification: Mapped[str] = mapped_column(Text, nullable=False)
    uncertainty_flag: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    requires_manual_review: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    approval_status: Mapped[str] = mapped_column(String(30), default="PROVISIONAL", nullable=False)  # PROVISIONAL | APPROVED | REJECTED
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    original_ai_snapshot_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class EvaluationCriteriaScore(Base):
    __tablename__ = "evaluation_criteria_scores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    evaluation_id: Mapped[int] = mapped_column(ForeignKey("ai_evaluations.id", ondelete="CASCADE"), nullable=False, index=True)
    criterion_name: Mapped[str] = mapped_column(String(120), nullable=False)
    awarded_marks: Mapped[float] = mapped_column(Float, nullable=False)
    max_marks: Mapped[float] = mapped_column(Float, nullable=False)
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class AIFeedback(Base):
    __tablename__ = "ai_feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    evaluation_id: Mapped[int] = mapped_column(ForeignKey("ai_evaluations.id", ondelete="CASCADE"), unique=True, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    strengths_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    improvements_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    misunderstandings_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    revision_topics_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    practice_activities_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    next_steps_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    is_approved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class FacultyReview(Base):
    __tablename__ = "faculty_reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    workflow_id: Mapped[str] = mapped_column(ForeignKey("ai_workflows.id", ondelete="CASCADE"), nullable=False, index=True)
    reviewer_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    target_type: Mapped[str] = mapped_column(String(40), nullable=False)  # generated_question | evaluation
    target_id: Mapped[int] = mapped_column(Integer, nullable=False)
    decision: Mapped[str] = mapped_column(String(30), nullable=False)  # APPROVED | REJECTED | EDITED
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class GradeRevision(Base):
    __tablename__ = "grade_revisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    evaluation_id: Mapped[int] = mapped_column(ForeignKey("ai_evaluations.id", ondelete="CASCADE"), nullable=False, index=True)
    reviewer_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    previous_marks: Mapped[float] = mapped_column(Float, nullable=False)
    updated_marks: Mapped[float] = mapped_column(Float, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AIUsageRecord(Base):
    __tablename__ = "ai_usage_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    workflow_id: Mapped[str] = mapped_column(ForeignKey("ai_workflows.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    model_id: Mapped[str] = mapped_column(String(80), nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    estimated_cost_usd: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
