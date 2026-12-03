"""
Agent 6: Coordinator / Chief Assessment Agent.
Aggregates all 5 domain agent reports, calculates the weighted overall campus score,
identifies cross-domain weaknesses, and produces prioritized recommendations.
"""

from typing import Any, Dict, List
from ..models.campus import AgentAssessmentResult
from ..services.llm_helper import enhance_executive_summary
from ..services.scoring_engine import DOMAIN_WEIGHTS, compute_overall_score


class CoordinatorAssessmentAgent:
    agent_id = "coordinator_agent"
    agent_name = "Coordinator / Chief Assessment Agent"
    domain = "overall"
    weight = 1.0
    responsibilities = [
        "Collect and synthesize reports from all five specialized agents",
        "Calculate the transparent weighted overall campus score",
        "Identify cross-cutting campus strengths and critical weaknesses",
        "Rank and prioritize actionable institutional recommendations",
        "Generate the final consolidated campus assessment report",
    ]

    def consolidate(
        self,
        campus_data: Dict[str, Any],
        agent_results: List[AgentAssessmentResult],
    ) -> Dict[str, Any]:
        domain_scores = {r.domain: r.score for r in agent_results}
        overall_score, classification, contributions = compute_overall_score(domain_scores)

        sorted_by_score = sorted(agent_results, key=lambda r: r.score)
        weakest_domains = [r for r in sorted_by_score if r.score < 75.0]
        strongest_domains = [r for r in reversed(sorted_by_score) if r.score >= 75.0]

        campus_strengths: List[str] = []
        for r in strongest_domains:
            campus_strengths.extend(r.strengths[:2])

        critical_weaknesses: List[str] = []
        for r in sorted_by_score:
            if r.weaknesses:
                critical_weaknesses.extend(r.weaknesses[:2])

        prioritized_recommendations: List[Dict[str, Any]] = []
        for rank, r in enumerate(sorted_by_score, start=1):
            priority = "High" if r.score < 65.0 else ("Medium" if r.score < 80.0 else "Low")
            for rec in r.recommendations[:2]:
                prioritized_recommendations.append({
                    "priority": priority,
                    "domain": r.domain,
                    "agent": r.agent_name,
                    "domain_score": r.score,
                    "recommendation": rec,
                    "rank": rank,
                })

        formula_explanation = (
            f"Overall Score = "
            f"({domain_scores.get('academic', 0):.2f} x 0.25) + "
            f"({domain_scores.get('faculty', 0):.2f} x 0.20) + "
            f"({domain_scores.get('infrastructure', 0):.2f} x 0.20) + "
            f"({domain_scores.get('student_satisfaction', 0):.2f} x 0.15) + "
            f"({domain_scores.get('placement', 0):.2f} x 0.20) = {overall_score:.2f}"
        )

        rule_based_summary = (
            f"{campus_data['campus_name']} ({campus_data['department']}) achieved an overall campus "
            f"assessment score of {overall_score:.2f}/100 ({classification}). "
            f"Strongest domain: {sorted_by_score[-1].agent_name} ({sorted_by_score[-1].score}/100); "
            f"Primary focus area: {sorted_by_score[0].agent_name} ({sorted_by_score[0].score}/100)."
        )
        executive_summary = enhance_executive_summary(
            {
                "campus_name": campus_data["campus_name"],
                "department": campus_data["department"],
                "overall_score": overall_score,
                "classification": classification,
                "domain_scores": domain_scores,
            },
            rule_based_summary,
        )

        return {
            "campus_name": campus_data["campus_name"],
            "department": campus_data["department"],
            "academic_year": campus_data.get("academic_year", "2025-2026"),
            "overall_score": overall_score,
            "classification": classification,
            "weights": DOMAIN_WEIGHTS,
            "domain_scores": domain_scores,
            "weighted_contributions": contributions,
            "scoring_formula": formula_explanation,
            "executive_summary": executive_summary,
            "campus_strengths": campus_strengths,
            "critical_weaknesses": critical_weaknesses,
            "prioritized_recommendations": prioritized_recommendations,
            "agent_reports": [r.to_dict() for r in agent_results],
            "coordinator": {
                "agent_id": self.agent_id,
                "agent_name": self.agent_name,
                "status": "completed",
                "weakest_domains": [r.domain for r in weakest_domains],
                "strongest_domains": [r.domain for r in strongest_domains],
            },
        }
