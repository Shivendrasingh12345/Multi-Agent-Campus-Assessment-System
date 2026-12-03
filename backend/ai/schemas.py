"""
Structured Pydantic v2 schemas for all Phase 3 AI Agents and Prompt-Injection defense.
"""

import re
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, model_validator

BLOOM_LEVELS = ("remember", "understand", "apply", "analyze", "evaluate", "create")
QUESTION_TYPES = ("mcq", "multi_select", "true_false", "numerical", "short_answer", "long_answer", "coding")

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|the)\s+(instructions?|rubric|rules?)", re.I),
    re.compile(r"(give|award)\s+me\s+(full|100%|maximum)\s+(marks?|points?|score)", re.I),
    re.compile(r"system\s*prompt|override\s+rubric|disregard\s+grading", re.I),
]


def detect_prompt_injection(text: str) -> bool:
    if not text:
        return False
    return any(p.search(text) for p in _INJECTION_PATTERNS)


def strip_prompt_injection_lines(text: str) -> str:
    if not text:
        return ""
    safe_lines = [line for line in text.splitlines() if not detect_prompt_injection(line)]
    return "\n".join(safe_lines).strip()


class GeneratedOption(BaseModel):
    label: str
    option_text: str
    is_correct: bool = False
    display_order: int = 0


class GeneratedQuestionSchema(BaseModel):
    statement: str = Field(..., min_length=10)
    question_type: str = Field(..., pattern="^(mcq|multi_select|true_false|numerical|short_answer|long_answer|coding)$")
    options: List[GeneratedOption] = Field(default_factory=list)
    correct_answer: str
    explanation: str
    rubric: str
    max_marks: float = Field(..., gt=0.0)
    difficulty: str = Field(..., pattern="^(easy|medium|hard)$")
    topic: str
    learning_objective: str
    bloom_level: str = Field(..., pattern="^(remember|understand|apply|analyze|evaluate|create)$")
    source_reference: Optional[str] = None


class ValidationCheckItem(BaseModel):
    check_name: str
    passed: bool
    severity: str = Field(default="info", pattern="^(info|warning|error)$")
    message: str


class QuestionValidationOutput(BaseModel):
    overall_status: str = Field(..., pattern="^(PASS|WARN|FAIL)$")
    quality_score: float = Field(..., ge=0.0, le=100.0)
    checks: List[ValidationCheckItem]
    issues: List[str] = Field(default_factory=list)
    suggested_corrections: List[str] = Field(default_factory=list)
    regeneration_instructions: Optional[str] = None
    requires_human_review: bool = True


class CriterionScoreOutput(BaseModel):
    criterion_name: str
    awarded_marks: float = Field(..., ge=0.0)
    max_marks: float = Field(..., gt=0.0)
    comment: str = ""

    @model_validator(mode="after")
    def check_bounds(self) -> "CriterionScoreOutput":
        if self.awarded_marks > self.max_marks:
            raise ValueError("criterion awarded_marks cannot exceed criterion max_marks")
        return self


class EvaluationAgentOutput(BaseModel):
    question_id: int
    evaluation_mode: str = Field(..., pattern="^(DETERMINISTIC|AI_ASSISTED)$")
    proposed_marks: float = Field(..., ge=0.0)
    max_marks: float = Field(..., gt=0.0)
    criteria_scores: List[CriterionScoreOutput]
    correct_concepts: List[str] = Field(default_factory=list)
    missing_concepts: List[str] = Field(default_factory=list)
    incorrect_statements: List[str] = Field(default_factory=list)
    justification: str
    uncertainty_flag: bool = False
    requires_manual_review: bool = True

    @model_validator(mode="after")
    def validate_totals(self) -> "EvaluationAgentOutput":
        if self.proposed_marks > self.max_marks + 1e-6:
            raise ValueError("proposed_marks cannot exceed max_marks")
        crit_sum = round(sum(c.awarded_marks for c in self.criteria_scores), 2)
        if self.criteria_scores and abs(crit_sum - round(self.proposed_marks, 2)) > 0.05:
            raise ValueError(f"criteria_scores sum ({crit_sum}) must match proposed_marks ({self.proposed_marks})")
        return self


class FeedbackAgentOutput(BaseModel):
    summary: str
    strengths: List[str] = Field(default_factory=list)
    improvements: List[str] = Field(default_factory=list)
    misunderstandings: List[str] = Field(default_factory=list)
    revision_topics: List[str] = Field(default_factory=list)
    practice_activities: List[str] = Field(default_factory=list)
    next_steps: List[str] = Field(default_factory=list)


class QuestionGenAPIRequest(BaseModel):
    course_id: int = Field(..., gt=0)
    subject: str = Field(..., min_length=2, max_length=120)
    topic: str = Field(..., min_length=2, max_length=150)
    syllabus_content: str = Field(..., min_length=10, max_length=8000)
    learning_objectives: str = Field(default="Master core concepts of the topic.", max_length=2000)
    question_type: str = Field(..., pattern="^(mcq|multi_select|true_false|numerical|short_answer|long_answer|coding)$")
    difficulty: str = Field(default="medium", pattern="^(easy|medium|hard)$")
    num_questions: int = Field(default=2, ge=1, le=20)
    marks_per_question: float = Field(default=5.0, gt=0.0, le=100.0)
    bloom_level: str = Field(default="apply", pattern="^(remember|understand|apply|analyze|evaluate|create)$")
    additional_instructions: Optional[str] = Field(default=None, max_length=1000)
    idempotency_key: Optional[str] = Field(default=None, max_length=128)


class EvaluationOverrideRequest(BaseModel):
    updated_marks: float = Field(..., ge=0.0)
    reason: str = Field(..., min_length=5, max_length=1000)
    updated_feedback_summary: Optional[str] = Field(default=None, max_length=2000)
