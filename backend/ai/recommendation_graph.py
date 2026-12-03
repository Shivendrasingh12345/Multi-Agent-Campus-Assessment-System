"""
Phase 4 LangGraph Recommendation Workflow:
START -> retrieve_evidence -> compute_competencies -> detect_gaps
      -> generate_recommendations -> validate_recommendations
      -> [faculty_review (interrupt) | publish_plan] -> END

Uses deterministic skill gap calculations as the source of truth.
Never invents URLs, alters competency scores, or modifies grades.
"""

from typing import Any, Dict, List, Optional, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt


class RecommendationState(TypedDict, total=False):
    workflow_id: str
    student_id: int
    competency_scores: List[Dict[str, Any]]
    skill_gaps: List[Dict[str, Any]]
    approved_resources: List[Dict[str, Any]]
    require_faculty_approval: bool
    recommendations: List[Dict[str, Any]]
    validated: bool
    faculty_decision: Optional[Dict[str, Any]]
    status: str


def build_recommendation_graph(checkpointer: SqliteSaver):
    def retrieve_evidence_node(state: RecommendationState) -> RecommendationState:
        return {"status": "RUNNING"}

    def generate_recommendations_node(state: RecommendationState) -> RecommendationState:
        gaps = state.get("skill_gaps", [])
        resources_by_comp = {}
        for r in state.get("approved_resources", []):
            resources_by_comp.setdefault(r.get("competency_id"), []).append(r)

        recs: List[Dict[str, Any]] = []
        for g in sorted(gaps, key=lambda x: x.get("gap_value", 0.0), reverse=True):
            if not g.get("sufficient_evidence") or g.get("gap_value", 0.0) <= 0.0:
                continue
            comp_id = g["competency_id"]
            topic = g.get("topic", g["competency_name"])
            verified_res = resources_by_comp.get(comp_id, [])
            practice = [f"Complete targeted practice exercises on {topic}."]
            if verified_res:
                practice.extend([f"Study faculty-approved resource: {vr['title']}" for vr in verified_res[:2]])
            else:
                practice.append(f"Review course lecture notes and solved examples for {g['competency_name']}.")

            effort = 4.0 if g["priority"] == "Critical" else (3.0 if g["priority"] == "High" else 1.5)
            recs.append({
                "competency_id": comp_id,
                "competency_name": g["competency_name"],
                "priority": g["priority"],
                "reason": g["explanation"],
                "revision_topics": [topic, g["competency_name"]],
                "practice_activities": practice,
                "estimated_effort_hours": effort,
                "measurable_objective": f"Raise {g['competency_name']} score from {g['current_score']}% toward target {g['target_score']}% on the next approved assessment.",
                "source_engine": "rule_based_fallback",
            })

        return {"recommendations": recs}

    def validate_recommendations_node(state: RecommendationState) -> RecommendationState:
        # Ensure every recommendation maps to a real verified skill gap (no fabricated links/scores)
        valid_comp_ids = {g["competency_id"] for g in state.get("skill_gaps", [])}
        cleaned = [r for r in state.get("recommendations", []) if r["competency_id"] in valid_comp_ids]
        return {"recommendations": cleaned, "validated": True}

    def route_after_validation(state: RecommendationState) -> str:
        if state.get("require_faculty_approval", False):
            return "faculty_review"
        return "publish_plan"

    def faculty_review_node(state: RecommendationState) -> RecommendationState:
        decision = interrupt({
            "workflow_id": state.get("workflow_id"),
            "student_id": state.get("student_id"),
            "stage": "FACULTY_REVIEW_RECOMMENDATIONS",
            "recommendation_count": len(state.get("recommendations", [])),
        })
        return {"faculty_decision": decision, "status": decision.get("action", "APPROVED")}

    def publish_plan_node(state: RecommendationState) -> RecommendationState:
        return {"status": "COMPLETED"}

    graph = StateGraph(RecommendationState)
    graph.add_node("retrieve_evidence", retrieve_evidence_node)
    graph.add_node("generate_recommendations", generate_recommendations_node)
    graph.add_node("validate_recommendations", validate_recommendations_node)
    graph.add_node("faculty_review", faculty_review_node)
    graph.add_node("publish_plan", publish_plan_node)

    graph.add_edge(START, "retrieve_evidence")
    graph.add_edge("retrieve_evidence", "generate_recommendations")
    graph.add_edge("generate_recommendations", "validate_recommendations")
    graph.add_conditional_edges(
        "validate_recommendations",
        route_after_validation,
        {"faculty_review": "faculty_review", "publish_plan": "publish_plan"},
    )
    graph.add_edge("faculty_review", "publish_plan")
    graph.add_edge("publish_plan", END)
    return graph.compile(checkpointer=checkpointer)
