"""
Agent 3: Infrastructure Assessment Agent.
Evaluates classrooms, laboratories, libraries, Wi-Fi reliability, and maintenance.
"""

from typing import Any, Dict, List
from ..models.campus import AgentAssessmentResult


class InfrastructureAssessmentAgent:
    agent_id = "infrastructure_agent"
    agent_name = "Infrastructure Assessment Agent"
    domain = "infrastructure"
    weight = 0.20
    responsibilities = [
        "Evaluate classrooms, laboratories, and library resources",
        "Assess campus-wide Wi-Fi reliability and digital readiness",
        "Analyze preventive maintenance and facility upkeep",
        "Identify missing or inadequate physical infrastructure",
    ]

    def evaluate(self, infra_data: Dict[str, Any]) -> AgentAssessmentResult:
        classrooms = float(infra_data["classroom_quality"])
        labs = float(infra_data["lab_modernization"])
        library = float(infra_data["library_resources"])
        wifi = float(infra_data["wifi_reliability"])
        maintenance = float(infra_data["maintenance_score"])

        score = round(
            0.22 * classrooms
            + 0.25 * labs
            + 0.18 * library
            + 0.20 * wifi
            + 0.15 * maintenance,
            2,
        )

        strengths: List[str] = []
        weaknesses: List[str] = []
        problems: List[str] = []
        recommendations: List[str] = []

        metrics = [
            ("Classrooms", classrooms, "Upgrade smart boards, acoustics, and seating ergonomics."),
            ("Laboratories", labs, "Modernize lab hardware/software and expand evening lab hours."),
            ("Library resources", library, "Expand digital journal subscriptions and quiet study zones."),
            ("Campus Wi-Fi", wifi, "Deploy Wi-Fi 6 access points and increase backbone bandwidth."),
            ("Facility maintenance", maintenance, "Implement a ticketed preventive maintenance schedule."),
        ]

        for label, val, rec in metrics:
            if val >= 80.0:
                strengths.append(f"{label} rated strong ({val:.1f}/100).")
            elif val < 70.0:
                weaknesses.append(f"{label} underperforming ({val:.1f}/100).")
                problems.append(f"Inadequate {label.lower()} impacting daily campus operations.")
                recommendations.append(rec)

        if not recommendations:
            recommendations.append("Continue scheduled lifecycle upgrades for labs and campus IT.")

        summary = (
            f"Campus infrastructure scored {score}/100 (Classrooms: {classrooms}, Labs: {labs}, "
            f"Library: {library}, Wi-Fi: {wifi}, Maintenance: {maintenance})."
        )

        return AgentAssessmentResult(
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            domain=self.domain,
            score=score,
            weight=self.weight,
            strengths=strengths,
            weaknesses=weaknesses,
            identified_problems=problems,
            recommendations=recommendations,
            summary=summary,
            score_breakdown={
                "classroom_quality": classrooms,
                "lab_modernization": labs,
                "library_resources": library,
                "wifi_reliability": wifi,
                "maintenance_score": maintenance,
            },
        )
