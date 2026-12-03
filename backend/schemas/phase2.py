"""
Phase 2 Pydantic v2 schemas with strict separation between Faculty/Admin
and Student responses (preventing answer-key and rubric leakage).
"""

from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field, model_validator


# --- Course Management ---

class CourseCreateRequest(BaseModel):
    code: str = Field(..., min_length=2, max_length=20)
    title: str = Field(..., min_length=3, max_length=150)
    description: Optional[str] = Field(default=None, max_length=1000)
    credits: int = Field(default=3, ge=1, le=10)
    semester: str = Field(..., min_length=2, max_length=30)
    department_id: int = Field(..., gt=0)
    faculty_id: Optional[int] = Field(default=None, gt=0)


class CourseUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=150)
    description: Optional[str] = Field(default=None, max_length=1000)
    semester: Optional[str] = Field(default=None, min_length=2, max_length=30)
    faculty_id: Optional[int] = Field(default=None, gt=0)
    status: Optional[str] = Field(default=None, pattern="^(active|archived)$")


class EnrollmentCreateRequest(BaseModel):
    student_id: int = Field(..., gt=0)


# --- Question Bank ---

class QuestionOptionInput(BaseModel):
    label: str = Field(..., min_length=1, max_length=10)
    option_text: str = Field(..., min_length=1, max_length=1000)
    is_correct: bool = False
    display_order: int = 0


class QuestionOptionStudentView(BaseModel):
    """Student-safe option schema: NEVER exposes is_correct."""
    label: str
    option_text: str
    display_order: int


class QuestionCreateRequest(BaseModel):
    course_id: int = Field(..., gt=0)
    statement: str = Field(..., min_length=5, max_length=4000)
    question_type: str = Field(
        ...,
        pattern="^(mcq|multi_select|true_false|short_answer|long_answer|numerical|coding)$",
    )
    options: List[QuestionOptionInput] = Field(default_factory=list)
    correct_answer: Optional[str] = None
    rubric: Optional[str] = None
    max_marks: float = Field(default=1.0, gt=0.0, le=500.0)
    difficulty: str = Field(default="medium", pattern="^(easy|medium|hard)$")
    topic: str = Field(default="General", min_length=1, max_length=120)
    tags: List[str] = Field(default_factory=list)


class QuestionUpdateRequest(BaseModel):
    statement: Optional[str] = Field(default=None, min_length=5, max_length=4000)
    options: Optional[List[QuestionOptionInput]] = None
    correct_answer: Optional[str] = None
    rubric: Optional[str] = None
    max_marks: Optional[float] = Field(default=None, gt=0.0, le=500.0)
    difficulty: Optional[str] = Field(default=None, pattern="^(easy|medium|hard)$")
    topic: Optional[str] = Field(default=None, min_length=1, max_length=120)
    tags: Optional[List[str]] = None
    is_archived: Optional[bool] = None


class QuestionFacultyView(BaseModel):
    id: int
    course_id: int
    statement: str
    question_type: str
    options: List[QuestionOptionInput]
    correct_answer: Optional[str] = None
    rubric: Optional[str] = None
    max_marks: float
    difficulty: str
    topic: str
    tags: List[str]
    version: int
    is_archived: bool
    created_at: datetime
    updated_at: datetime


# --- Phase 2 Assessment Creation & Lifecycle ---

class AssessmentQuestionInput(BaseModel):
    question_id: int = Field(..., gt=0)
    marks: Optional[float] = Field(default=None, gt=0.0)
    display_order: int = 0


class Phase2AssessmentCreateRequest(BaseModel):
    course_id: int = Field(..., gt=0)
    title: str = Field(..., min_length=3, max_length=160)
    description: Optional[str] = Field(default=None, max_length=2000)
    instructions: Optional[str] = Field(default=None, max_length=4000)
    assessment_type: str = Field(
        default="quiz",
        pattern="^(quiz|assignment|practice|midterm|final|exam|lab|project)$",
    )
    passing_marks: float = Field(default=0.0, ge=0.0)
    duration_minutes: int = Field(default=60, ge=1, le=600)
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    due_date: Optional[datetime] = None
    max_attempts: int = Field(default=1, ge=1, le=20)
    randomize_questions: bool = False
    randomize_options: bool = False
    submission_rules: Optional[str] = None
    max_score: Optional[float] = Field(default=None, gt=0.0, le=1000.0)
    questions: List[AssessmentQuestionInput] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_schedule(self) -> "Phase2AssessmentCreateRequest":
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValueError("end_time must be strictly after start_time")
        return self


class Phase2AssessmentUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=160)
    description: Optional[str] = None
    instructions: Optional[str] = None
    passing_marks: Optional[float] = Field(default=None, ge=0.0)
    duration_minutes: Optional[int] = Field(default=None, ge=1, le=600)
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    max_attempts: Optional[int] = Field(default=None, ge=1, le=20)
    randomize_questions: Optional[bool] = None
    randomize_options: Optional[bool] = None
    questions: Optional[List[AssessmentQuestionInput]] = None


# --- Student Attempts & Autosave ---

class AnswerSaveRequest(BaseModel):
    answer_text: Optional[str] = None
    selected_options: Optional[List[str]] = None
    is_marked_for_review: bool = False
    revision: int = Field(..., ge=1)


class StudentQuestionView(BaseModel):
    """Student-facing question payload during an attempt (NO correct answers or rubrics)."""
    assessment_question_id: int
    question_id: int
    version: int
    display_order: int
    marks: float
    statement: str
    question_type: str
    options: List[QuestionOptionStudentView]
    topic: str
    difficulty: str
    saved_answer_text: Optional[str] = None
    saved_selected_options: List[str] = Field(default_factory=list)
    is_marked_for_review: bool = False
    revision: int = 0


class AttemptStateResponse(BaseModel):
    attempt_id: int
    assessment_id: int
    assessment_title: str
    attempt_number: int
    status: str
    started_at: datetime
    deadline_at: datetime
    server_now: datetime
    remaining_seconds: int
    total_questions: int
    answered_questions: int


class SubmissionReceiptResponse(BaseModel):
    submission_id: int
    receipt_code: str
    attempt_id: int
    assessment_id: int
    assessment_title: str
    student_id: int
    started_at: datetime
    submitted_at: datetime
    duration_used_seconds: int
    total_questions: int
    answered_questions: int
    unanswered_questions: int
    submission_method: str
    submission_reason: str
    submission_status: str
