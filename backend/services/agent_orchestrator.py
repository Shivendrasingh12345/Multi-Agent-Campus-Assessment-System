"""
Multi-Agent Orchestrator: coordinates execution across all 5 specialized agents
and passes their outputs to the Coordinator Agent.
"""

from typing import Any, Dict, List

from ..agents.academic_agent import AcademicAssessmentAgent
from ..agents.coordinator_agent import CoordinatorAssessmentAgent
from ..agents.faculty_agent import FacultyAssessmentAgent
from ..agents.infrastructure_agent import InfrastructureAssessmentAgent
from ..agents.placement_agent import PlacementAssessmentAgent
from ..agents.student_agent import StudentSatisfactionAgent


class AgentOrchestrator:
    def __init__(self):
        self.academic_agent = AcademicAssessmentAgent()
        self.faculty_agent = FacultyAssessmentAgent()
        self.infrastructure_agent = InfrastructureAssessmentAgent()
        self.student_agent = StudentSatisfactionAgent()
        self.placement_agent = PlacementAssessmentAgent()
        self.coordinator_agent = CoordinatorAssessmentAgent()
        self.last_scores: Dict[str, float] = {}

    def list_agents(self) -> List[Dict[str, Any]]:
        agents = [
            self.academic_agent,
            self.faculty_agent,
            self.infrastructure_agent,
            self.student_agent,
            self.placement_agent,
            self.coordinator_agent,
        ]
        return [
            {
                "agent_id": a.agent_id,
                "name": a.agent_name,
                "domain": a.domain,
                "weight": a.weight,
                "responsibilities": a.responsibilities,
                "status": "completed" if a.domain in self.last_scores or (a.domain == "overall" and self.last_scores) else "ready",
                "last_score": self.last_scores.get(a.domain),
            }
            for a in agents
        ]

    def run_assessment(self, campus_data: Dict[str, Any]) -> Dict[str, Any]:
        results = [
            self.academic_agent.evaluate(campus_data["academic"]),
            self.faculty_agent.evaluate(campus_data["faculty"]),
            self.infrastructure_agent.evaluate(campus_data["infrastructure"]),
            self.student_agent.evaluate(campus_data["student_satisfaction"]),
            self.placement_agent.evaluate(campus_data["placement"]),
        ]
        report = self.coordinator_agent.consolidate(campus_data, results)
        self.last_scores = dict(report["domain_scores"])
        self.last_scores["overall"] = report["overall_score"]
        return report


orchestrator = AgentOrchestrator()
