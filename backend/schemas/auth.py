"""
Pydantic v2 schemas for Phase 1 Auth, Users, Courses, Assessments, and Dashboards.
"""

from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)


class UserSummary(BaseModel):
    id: int
    email: EmailStr
    full_name: str
    role: str
    phone: Optional[str] = None
    bio: Optional[str] = None
    is_active: bool = True


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    csrf_token: str
    user: UserSummary


class ProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=30)
    bio: Optional[str] = Field(default=None, max_length=500)


class CourseItem(BaseModel):
    id: int
    code: str
    title: str
    credits: int
    semester: str
    department: str
    faculty_name: Optional[str] = None
    enrolled_count: int = 0


class AssessmentCreateRequest(BaseModel):
    course_id: int = Field(..., gt=0)
    title: str = Field(..., min_length=3, max_length=160)
    description: Optional[str] = Field(default=None, max_length=1000)
    assessment_type: str = Field(default="assignment", pattern="^(assignment|quiz|exam|lab|project)$")
    max_score: float = Field(default=100.0, gt=0.0, le=1000.0)
    due_date: datetime
    status: str = Field(default="upcoming", pattern="^(upcoming|active|completed)$")


class AssessmentItem(BaseModel):
    id: int
    course_id: int
    course_code: str
    course_title: str
    title: str
    description: Optional[str] = None
    assessment_type: str
    max_score: float
    due_date: datetime
    status: str
    pending_evaluations: int


class ActivityItem(BaseModel):
    title: str
    detail: str
    timestamp: datetime


class StudentDashboardResponse(BaseModel):
    welcome_message: str
    student_info: dict
    enrolled_courses: List[CourseItem]
    upcoming_assessments: List[AssessmentItem]
    completed_assessments: List[AssessmentItem]
    recent_activity: List[ActivityItem]
    assessment_status: dict


class FacultyDashboardResponse(BaseModel):
    welcome_message: str
    faculty_info: dict
    assigned_courses: List[CourseItem]
    total_enrolled_students: int
    active_assessments: List[AssessmentItem]
    pending_evaluations: int
    recent_activity: List[ActivityItem]
