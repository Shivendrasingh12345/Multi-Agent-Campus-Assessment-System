"""
Agent 2: Faculty Assessment Agent.
Evaluates PhD ratio, teaching experience, student feedback, SFR, and FDP participation.
"""

from typing import Any, Dict, List
from ..models.campus import AgentAssessmentResult


class FacultyAssessmentAgent:
    agent_id = "faculty_agent"
    agent_name = "Faculty Assessment Agent"
    domain = "faculty"
    weight = 0.20
    responsibilities = [
        "Analyze faculty qualifications (PhD percentage) and experience",
        "Evaluate student teaching feedback scores",
        "Assess student-to-faculty ratio (SFR)",
        "Identify faculty development program (FDP) needs",
    ]

    def evaluate(self, faculty_data: Dict[str, Any]) -> AgentAssessmentResult:
        phd_pct = float(faculty_data["phd_percentage"])
        exp_score = min(100.0, (float(faculty_data["avg_experience_years"]) / 12.0) * 100.0)
        feedback_score = min(100.0, (float(faculty_data["student_feedback_score"]) / 5.0) * 100.0)
        sfr = float(faculty_data["student_faculty_ratio"])
        # Ideal SFR <= 15 => 100; degrades linearly above 15
        sfr_score = 100.0 if sfr <= 15.0 else max(0.0, 100.0 - (sfr - 15.0) * 3.0)
        fdp_rate = float(faculty_data.get("fdp_participation_rate", 50.0))

        score = round(
            0.25 * phd_pct
            + 0.20 * exp_score
            + 0.30 * feedback_score
            + 0.15 * sfr_score
            + 0.10 * fdp_rate,
            2,
        )

        strengths: List[str] = []
        weaknesses: List[str] = []
        problems: List[str] = []
        recommendations: List[str] = []

        if phd_pct >= 60.0:
            strengths.append(f"Well-qualified faculty with {phd_pct:.1f}% PhD holders.")
        else:
            weaknesses.append(f"PhD faculty ratio ({phd_pct:.1f}%) is below 60%.")
            recommendations.append("Sponsor PhD fellowships and recruit doctorate-qualified faculty.")

        if float(faculty_data["student_feedback_score"]) >= 4.0:
            strengths.append(f"High teaching effectiveness ({faculty_data['student_feedback_score']}/5.0 student feedback).")
        else:
            weaknesses.append(f"Student teaching feedback ({faculty_data['student_feedback_score']}/5.0) indicates room for improvement.")
            problems.append("Inconsistent classroom delivery and pedagogy ratings.")
            recommendations.append("Conduct pedagogy workshops and peer classroom observations.")

        if sfr <= 20.0:
            strengths.append(f"Balanced student-faculty ratio ({sfr:.1f}:1).")
        else:
            weaknesses.append(f"High student-faculty ratio ({sfr:.1f}:1) strains mentoring capacity.")
            problems.append("Faculty workload overload due to understaffing.")
            recommendations.append("Hire additional full-time or adjunct faculty to bring SFR below 18:1.")

        if fdp_rate < 60.0:
            weaknesses.append(f"Low FDP participation ({fdp_rate:.1f}%).")
            recommendations.append("Mandate annual Faculty Development Programs in emerging technologies.")

        if not recommendations:
            recommendations.append("Sustain faculty mentorship and incentivized research sabbaticals.")

        summary = (
            f"Faculty quality scored {score}/100 with {phd_pct:.1f}% PhDs, "
            f"{faculty_data['avg_experience_years']} yrs avg experience, and {faculty_data['student_feedback_score']}/5.0 feedback."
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
                "phd_percentage": phd_pct,
                "experience_score": round(exp_score, 2),
                "feedback_normalized": round(feedback_score, 2),
                "sfr_score": round(sfr_score, 2),
                "fdp_participation_rate": fdp_rate,
            },
        )
