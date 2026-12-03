"""
Agent 1: Academic Assessment Agent.
Evaluates pass percentage, CGPA, distinction rate, attendance, and research output.
"""

from typing import Any, Dict, List
from ..models.campus import AgentAssessmentResult


class AcademicAssessmentAgent:
    agent_id = "academic_agent"
    agent_name = "Academic Assessment Agent"
    domain = "academic"
    weight = 0.25
    responsibilities = [
        "Analyze student pass percentages and exam outcomes",
        "Evaluate average CGPA and distinction ratios",
        "Monitor student attendance consistency",
        "Assess departmental research publication output",
        "Generate targeted academic improvement recommendations",
    ]

    def evaluate(self, academic_data: Dict[str, Any]) -> AgentAssessmentResult:
        pass_pct = float(academic_data["pass_percentage"])
        cgpa_score = min(100.0, (float(academic_data["average_cgpa"]) / 10.0) * 100.0)
        distinction = float(academic_data["distinction_percentage"])
        attendance = float(academic_data["attendance_rate"])
        research_score = min(100.0, float(academic_data.get("research_publications", 0)) * 3.0)

        # Transparent weighted sub-score
        score = round(
            0.35 * pass_pct
            + 0.25 * cgpa_score
            + 0.15 * min(100.0, distinction * 2.0)
            + 0.15 * attendance
            + 0.10 * research_score,
            2,
        )

        strengths: List[str] = []
        weaknesses: List[str] = []
        problems: List[str] = []
        recommendations: List[str] = []

        if pass_pct >= 85.0:
            strengths.append(f"Strong overall pass percentage ({pass_pct:.1f}%).")
        else:
            weaknesses.append(f"Pass percentage ({pass_pct:.1f}%) is below the 85% target.")
            problems.append("High course failure / backlog risk in core subjects.")
            recommendations.append("Introduce remedial tutorials and mid-semester academic mentoring for at-risk students.")

        if float(academic_data["average_cgpa"]) >= 7.5:
            strengths.append(f"Healthy average CGPA ({academic_data['average_cgpa']}/10).")
        else:
            weaknesses.append(f"Average CGPA ({academic_data['average_cgpa']}/10) needs academic uplift.")
            recommendations.append("Adopt outcome-based continuous assessment and peer study groups.")

        if attendance >= 80.0:
            strengths.append(f"Consistent classroom attendance ({attendance:.1f}%).")
        else:
            weaknesses.append(f"Low student attendance rate ({attendance:.1f}%).")
            problems.append("Chronic absenteeism affecting academic continuity.")
            recommendations.append("Deploy early-warning attendance alerts and interactive lecture formats.")

        if int(academic_data.get("research_publications", 0)) >= 20:
            strengths.append(f"Active research culture ({academic_data['research_publications']} publications).")
        else:
            weaknesses.append("Limited student-faculty research publication volume.")
            recommendations.append("Establish undergraduate research grants and paper-writing workshops.")

        if not recommendations:
            recommendations.append("Maintain academic rigor and expand honors/research tracks.")

        summary = (
            f"Academic performance scored {score}/100 based on {pass_pct:.1f}% pass rate, "
            f"{academic_data['average_cgpa']} CGPA, and {attendance:.1f}% attendance."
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
                "pass_percentage": pass_pct,
                "cgpa_normalized": round(cgpa_score, 2),
                "distinction_score": round(min(100.0, distinction * 2.0), 2),
                "attendance_rate": attendance,
                "research_score": round(research_score, 2),
            },
        )
