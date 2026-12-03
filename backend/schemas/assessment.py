"""
Pydantic v2 request and response schemas with strict range validation.
"""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, model_validator


class AcademicData(BaseModel):
    pass_percentage: float = Field(..., ge=0.0, le=100.0)
    average_cgpa: float = Field(..., ge=0.0, le=10.0)
    distinction_percentage: float = Field(..., ge=0.0, le=100.0)
    attendance_rate: float = Field(..., ge=0.0, le=100.0)
    research_publications: int = Field(default=0, ge=0)


class FacultyData(BaseModel):
    phd_percentage: float = Field(..., ge=0.0, le=100.0)
    avg_experience_years: float = Field(..., ge=0.0, le=50.0)
    student_feedback_score: float = Field(..., ge=0.0, le=5.0)
    student_faculty_ratio: float = Field(..., gt=0.0, le=200.0)
    fdp_participation_rate: float = Field(default=50.0, ge=0.0, le=100.0)


class InfrastructureData(BaseModel):
    classroom_quality: float = Field(..., ge=0.0, le=100.0)
    lab_modernization: float = Field(..., ge=0.0, le=100.0)
    library_resources: float = Field(..., ge=0.0, le=100.0)
    wifi_reliability: float = Field(..., ge=0.0, le=100.0)
    maintenance_score: float = Field(..., ge=0.0, le=100.0)


class StudentSatisfactionData(BaseModel):
    overall_satisfaction: float = Field(..., ge=0.0, le=5.0)
    extracurricular_score: float = Field(..., ge=0.0, le=100.0)
    support_services_score: float = Field(..., ge=0.0, le=100.0)
    grievance_resolution_rate: float = Field(..., ge=0.0, le=100.0)
    common_complaints: List[str] = Field(default_factory=list)


class PlacementData(BaseModel):
    placement_percentage: float = Field(..., ge=0.0, le=100.0)
    average_package_lpa: float = Field(..., ge=0.0, le=200.0)
    highest_package_lpa: float = Field(..., ge=0.0, le=500.0)
    internship_rate: float = Field(..., ge=0.0, le=100.0)
    recruiter_count: int = Field(default=10, ge=0)

    @model_validator(mode="after")
    def check_packages(self) -> "PlacementData":
        if self.highest_package_lpa < self.average_package_lpa:
            raise ValueError("highest_package_lpa cannot be lower than average_package_lpa")
        return self


class CampusDataInput(BaseModel):
    campus_name: str = Field(..., min_length=2, max_length=150)
    department: str = Field(..., min_length=2, max_length=120)
    academic_year: str = Field(default="2025-2026", min_length=4, max_length=20)
    academic: AcademicData
    faculty: FacultyData
    infrastructure: InfrastructureData
    student_satisfaction: StudentSatisfactionData
    placement: PlacementData


class AssessmentRunRequest(BaseModel):
    campus_data: Optional[CampusDataInput] = None
    use_latest_saved: bool = Field(default=True)


class AgentInfoSchema(BaseModel):
    agent_id: str
    name: str
    domain: str
    weight: float
    responsibilities: List[str]
    status: str
    last_score: Optional[float] = None
