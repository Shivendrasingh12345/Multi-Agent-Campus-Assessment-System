"""
Agent 4: Student Satisfaction Agent.
Evaluates student feedback, extracurriculars, support services, grievance resolution, and complaints.
"""

from typing import Any, Dict, List
from ..models.campus import AgentAssessmentResult


class StudentSatisfactionAgent:
    agent_id = "student_agent"
    agent_name = "Student Satisfaction Agent"
    domain = "student_satisfaction"
    weight = 0.15
    responsibilities = [
        "Analyze student satisfaction survey ratings",
        "Evaluate extracurricular clubs and campus life",
        "Assess student support and counseling services",
        "Track grievance resolution rates and recurring complaints",
    ]

    def evaluate(self, student_data: Dict[str, Any]) -> AgentAssessmentResult:
        sat_norm = min(100.0, (float(student_data["overall_satisfaction"]) / 5.0) * 100.0)
        extra = float(student_data["extracurricular_score"])
        support = float(student_data["support_services_score"])
        grievance = float(student_data["grievance_resolution_rate"])
        complaints = list(student_data.get("common_complaints", []))

        score = round(
            0.40 * sat_norm
            + 0.20 * extra
            + 0.20 * support
            + 0.20 * grievance,
            2,
        )

        strengths: List[str] = []
        weaknesses: List[str] = []
        problems: List[str] = []
        recommendations: List[str] = []

        if float(student_data["overall_satisfaction"]) >= 4.0:
            strengths.append(f"High student satisfaction rating ({student_data['overall_satisfaction']}/5.0).")
        else:
            weaknesses.append(f"Student satisfaction ({student_data['overall_satisfaction']}/5.0) is below the 4.0 benchmark.")
            recommendations.append("Hold monthly student-administration town halls to close feedback loops.")

        if extra >= 75.0:
            strengths.append(f"Vibrant extracurricular ecosystem ({extra:.1f}/100).")
        else:
            weaknesses.append(f"Extracurricular engagement ({extra:.1f}/100) needs expansion.")
            recommendations.append("Increase funding for technical clubs, sports, and hackathons.")

        if grievance < 75.0:
            weaknesses.append(f"Grievance resolution rate ({grievance:.1f}%) is slow.")
            problems.append("Delayed student grievance redressal lowering campus trust.")
            recommendations.append("Introduce a 7-day SLA digital grievance tracking portal.")

        for c in complaints:
            if c.strip():
                problems.append(f"Student complaint: {c.strip()}")

        if not recommendations:
            recommendations.append("Continue proactive student wellness and engagement initiatives.")

        summary = (
            f"Student satisfaction scored {score}/100 ({student_data['overall_satisfaction']}/5.0 overall, "
            f"{grievance:.1f}% grievance resolution, {len(complaints)} recurring complaint theme(s))."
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
                "satisfaction_normalized": round(sat_norm, 2),
                "extracurricular_score": extra,
                "support_services_score": support,
                "grievance_resolution_rate": grievance,
            },
        )
