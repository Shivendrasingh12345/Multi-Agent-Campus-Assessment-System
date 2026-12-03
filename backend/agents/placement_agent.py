"""
Agent 5: Placement Assessment Agent.
Evaluates placement percentage, salary packages, internships, and recruiter diversity.
"""

from typing import Any, Dict, List
from ..models.campus import AgentAssessmentResult


class PlacementAssessmentAgent:
    agent_id = "placement_agent"
    agent_name = "Placement Assessment Agent"
    domain = "placement"
    weight = 0.20
    responsibilities = [
        "Analyze campus placement percentages",
        "Evaluate average and highest compensation packages",
        "Assess internship conversion and industry exposure",
        "Identify employability skill gaps and recruiter outreach needs",
    ]

    def evaluate(self, placement_data: Dict[str, Any]) -> AgentAssessmentResult:
        placement_pct = float(placement_data["placement_percentage"])
        avg_pkg = float(placement_data["average_package_lpa"])
        high_pkg = float(placement_data["highest_package_lpa"])
        internship_rate = float(placement_data["internship_rate"])
        recruiters = int(placement_data.get("recruiter_count", 10))

        avg_pkg_score = min(100.0, (avg_pkg / 12.0) * 100.0)
        high_pkg_score = min(100.0, (high_pkg / 40.0) * 100.0)
        recruiter_score = min(100.0, (recruiters / 50.0) * 100.0)

        score = round(
            0.40 * placement_pct
            + 0.20 * avg_pkg_score
            + 0.10 * high_pkg_score
            + 0.20 * internship_rate
            + 0.10 * recruiter_score,
            2,
        )

        strengths: List[str] = []
        weaknesses: List[str] = []
        problems: List[str] = []
        recommendations: List[str] = []

        if placement_pct >= 80.0:
            strengths.append(f"Strong placement rate ({placement_pct:.1f}%).")
        else:
            weaknesses.append(f"Placement rate ({placement_pct:.1f}%) is below 80%.")
            problems.append("Employability gap in coding, aptitude, and interview readiness.")
            recommendations.append("Launch structured DSA, aptitude, and mock-interview bootcamps from semester 5.")

        if avg_pkg >= 7.0:
            strengths.append(f"Competitive average salary package ({avg_pkg:.1f} LPA; highest {high_pkg:.1f} LPA).")
        else:
            weaknesses.append(f"Average package ({avg_pkg:.1f} LPA) is modest.")
            recommendations.append("Target tier-1 product recruiters and industry capstone collaborations.")

        if internship_rate >= 70.0:
            strengths.append(f"Healthy internship participation ({internship_rate:.1f}%).")
        else:
            weaknesses.append(f"Low internship rate ({internship_rate:.1f}%).")
            problems.append("Limited pre-placement industry exposure.")
            recommendations.append("Partner with industry associations for mandatory summer internships.")

        if not recommendations:
            recommendations.append("Expand alumni referral networks and global recruiter partnerships.")

        summary = (
            f"Placement performance scored {score}/100 ({placement_pct:.1f}% placed, "
            f"{avg_pkg:.1f} LPA avg, {high_pkg:.1f} LPA highest, {internship_rate:.1f}% internships)."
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
                "placement_percentage": placement_pct,
                "avg_package_score": round(avg_pkg_score, 2),
                "highest_package_score": round(high_pkg_score, 2),
                "internship_rate": internship_rate,
                "recruiter_score": round(recruiter_score, 2),
            },
        )
