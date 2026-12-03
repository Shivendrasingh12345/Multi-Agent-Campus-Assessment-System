"""
Domain dataclasses for campus data and individual agent assessment outputs.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class AgentAssessmentResult:
    agent_id: str
    agent_name: str
    domain: str
    score: float
    weight: float
    status: str = "completed"
    strengths: List[str] = field(default_factory=list)
    weaknesses: List[str] = field(default_factory=list)
    identified_problems: List[str] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)
    summary: str = ""
    score_breakdown: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "agent_name": self.agent_name,
            "domain": self.domain,
            "score": round(self.score, 2),
            "weight": self.weight,
            "weighted_contribution": round(self.score * self.weight, 2),
            "status": self.status,
            "strengths": self.strengths,
            "weaknesses": self.weaknesses,
            "identified_problems": self.identified_problems,
            "recommendations": self.recommendations,
            "summary": self.summary,
            "score_breakdown": self.score_breakdown,
        }
