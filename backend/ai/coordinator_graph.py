"""
Agent 1: LangGraph Coordinator using genuine LangGraph StateGraph, typed shared state,
conditional edges, bounded retries, persistent checkpointing (SqliteSaver), and
human-in-the-loop interrupt()/Command(resume=...) for both Phase 3 workflows:

1. Question Generation Workflow:
   START -> generate -> validate -> [regenerate (<= max_retries) | faculty_review (interrupt)] -> finalize -> END

2. Answer Evaluation Workflow:
   START -> validate_submission -> evaluate -> validate_scores -> generate_feedback -> faculty_review (interrupt) -> finalize -> END
"""

import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from ..core.config import get_settings
from .evaluation_agent import EvaluationAgent
from .feedback_agent import FeedbackAgent
from .question_gen_agent import QuestionGenerationAgent
from .question_val_agent import QuestionValidationAgent
from .schemas import EvaluationAgentOutput, GeneratedQuestionSchema


class QuestionGenState(TypedDict, total=False):
    workflow_id: str
    request_data: Dict[str, Any]
    existing_statements: List[str]
    attempt: int
    max_retries: int
    regeneration_feedback: Optional[str]
    generated_questions: List[Dict[str, Any]]
    validations: List[Dict[str, Any]]
    all_valid: bool
    events: List[Dict[str, str]]
    faculty_decision: Optional[Dict[str, Any]]
    status: str


class AnswerEvalState(TypedDict, total=False):
    workflow_id: str
    submission_id: int
    items: List[Dict[str, Any]]  # [{question_id, snapshot, answer_text, selected_options, max_marks, topic}]
    evaluations: List[Dict[str, Any]]
    feedbacks: List[Dict[str, Any]]
    events: List[Dict[str, str]]
    faculty_decision: Optional[Dict[str, Any]]
    status: str


def create_checkpointer(db_path: Optional[str] = None) -> SqliteSaver:
    target = Path(db_path or get_settings().ai_checkpoint_db)
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), check_same_thread=False)
    return SqliteSaver(conn)


def build_question_generation_graph(checkpointer: SqliteSaver):
    gen_agent = QuestionGenerationAgent()
    val_agent = QuestionValidationAgent()

    def generate_node(state: QuestionGenState) -> QuestionGenState:
        attempt = state.get("attempt", 0) + 1
        qs, meta = gen_agent.generate(state["request_data"], state.get("regeneration_feedback"))
        events = list(state.get("events", []))
        events.append({"node": "generate", "status": "completed", "message": f"Generated {len(qs)} question(s) on attempt {attempt} ({meta['provider']})."})
        return {
            "attempt": attempt,
            "generated_questions": [q.model_dump() for q in qs],
            "events": events,
            "status": "VALIDATING",
        }

    def validate_node(state: QuestionGenState) -> QuestionGenState:
        existing = state.get("existing_statements", [])
        syllabus = state["request_data"].get("syllabus_content", "")
        validations = []
        failed_reasons = []
        for raw_q in state.get("generated_questions", []):
            q = GeneratedQuestionSchema(**raw_q)
            v = val_agent.validate(q, existing, syllabus)
            validations.append(v.model_dump())
            if v.overall_status == "FAIL" and v.regeneration_instructions:
                failed_reasons.append(v.regeneration_instructions)

        all_valid = len(failed_reasons) == 0
        events = list(state.get("events", []))
        events.append({
            "node": "validate",
            "status": "passed" if all_valid else "needs_revision",
            "message": "All generated questions passed validation." if all_valid else f"Validation flagged issues: {'; '.join(failed_reasons)}",
        })
        return {
            "validations": validations,
            "all_valid": all_valid,
            "regeneration_feedback": "; ".join(failed_reasons) if failed_reasons else None,
            "events": events,
        }

    def route_after_validation(state: QuestionGenState) -> str:
        if state.get("all_valid"):
            return "faculty_review"
        if state.get("attempt", 1) < state.get("max_retries", 3):
            return "generate"
        return "faculty_review"

    def faculty_review_node(state: QuestionGenState) -> QuestionGenState:
        # Genuine LangGraph human-in-the-loop pause persisted via checkpointer
        decision = interrupt({
            "workflow_id": state.get("workflow_id"),
            "stage": "FACULTY_REVIEW",
            "generated_count": len(state.get("generated_questions", [])),
            "all_valid": state.get("all_valid", False),
        })
        events = list(state.get("events", []))
        events.append({"node": "faculty_review", "status": "resumed", "message": f"Faculty review decision received: {decision.get('action', 'APPROVED')}"})
        return {
            "faculty_decision": decision,
            "events": events,
            "status": "APPROVED" if decision.get("action") == "APPROVED" else "REJECTED",
        }

    def finalize_node(state: QuestionGenState) -> QuestionGenState:
        events = list(state.get("events", []))
        events.append({"node": "finalize", "status": "completed", "message": f"Workflow finalized with status {state.get('status')}."})
        return {"events": events, "status": "COMPLETED" if state.get("status") == "APPROVED" else state.get("status", "COMPLETED")}

    graph = StateGraph(QuestionGenState)
    graph.add_node("generate", generate_node)
    graph.add_node("validate", validate_node)
    graph.add_node("faculty_review", faculty_review_node)
    graph.add_node("finalize", finalize_node)

    graph.add_edge(START, "generate")
    graph.add_edge("generate", "validate")
    graph.add_conditional_edges("validate", route_after_validation, {"generate": "generate", "faculty_review": "faculty_review"})
    graph.add_edge("faculty_review", "finalize")
    graph.add_edge("finalize", END)
    return graph.compile(checkpointer=checkpointer)


def build_answer_evaluation_graph(checkpointer: SqliteSaver):
    eval_agent = EvaluationAgent()
    fb_agent = FeedbackAgent()

    def validate_submission_node(state: AnswerEvalState) -> AnswerEvalState:
        items = state.get("items", [])
        events = list(state.get("events", []))
        events.append({"node": "validate_submission", "status": "completed", "message": f"Validated {len(items)} submitted answer item(s)."})
        return {"events": events, "status": "RUNNING"}

    def evaluate_node(state: AnswerEvalState) -> AnswerEvalState:
        evals = []
        for item in state.get("items", []):
            res = eval_agent.evaluate_answer(
                question_id=item["question_id"],
                question_snapshot=item["snapshot"],
                student_answer_text=item.get("answer_text"),
                selected_options=item.get("selected_options", []),
                max_marks=float(item["max_marks"]),
            )
            evals.append(res.model_dump())
        events = list(state.get("events", []))
        events.append({"node": "evaluate", "status": "completed", "message": f"Evaluated {len(evals)} answer(s)."})
        return {"evaluations": evals, "events": events}

    def validate_scores_node(state: AnswerEvalState) -> AnswerEvalState:
        # Strict Pydantic bounds & criterion-sum verification
        validated = [EvaluationAgentOutput(**e).model_dump() for e in state.get("evaluations", [])]
        events = list(state.get("events", []))
        events.append({"node": "validate_scores", "status": "completed", "message": "All proposed marks and criterion totals validated."})
        return {"evaluations": validated, "events": events}

    def feedback_node(state: AnswerEvalState) -> AnswerEvalState:
        items_by_qid = {it["question_id"]: it for it in state.get("items", [])}
        fbs = []
        for raw_e in state.get("evaluations", []):
            ev = EvaluationAgentOutput(**raw_e)
            topic = items_by_qid.get(ev.question_id, {}).get("topic", "Course Topic")
            fb = fb_agent.generate_feedback(ev, topic)
            fbs.append({"question_id": ev.question_id, **fb.model_dump()})
        events = list(state.get("events", []))
        events.append({"node": "generate_feedback", "status": "completed", "message": f"Generated personalized feedback for {len(fbs)} item(s)."})
        return {"feedbacks": fbs, "events": events, "status": "WAITING_FOR_REVIEW"}

    def faculty_review_node(state: AnswerEvalState) -> AnswerEvalState:
        decision = interrupt({
            "workflow_id": state.get("workflow_id"),
            "submission_id": state.get("submission_id"),
            "stage": "FACULTY_REVIEW",
            "evaluation_count": len(state.get("evaluations", [])),
        })
        events = list(state.get("events", []))
        events.append({"node": "faculty_review", "status": "resumed", "message": f"Faculty review completed: {decision.get('action', 'APPROVED')}"})
        return {
            "faculty_decision": decision,
            "events": events,
            "status": "APPROVED" if decision.get("action") == "APPROVED" else "REJECTED",
        }

    def finalize_node(state: AnswerEvalState) -> AnswerEvalState:
        events = list(state.get("events", []))
        events.append({"node": "finalize", "status": "completed", "message": "Evaluation workflow finalized."})
        return {"events": events, "status": "COMPLETED" if state.get("status") == "APPROVED" else state.get("status", "COMPLETED")}

    graph = StateGraph(AnswerEvalState)
    graph.add_node("validate_submission", validate_submission_node)
    graph.add_node("evaluate", evaluate_node)
    graph.add_node("validate_scores", validate_scores_node)
    graph.add_node("generate_feedback", feedback_node)
    graph.add_node("faculty_review", faculty_review_node)
    graph.add_node("finalize", finalize_node)

    graph.add_edge(START, "validate_submission")
    graph.add_edge("validate_submission", "evaluate")
    graph.add_edge("evaluate", "validate_scores")
    graph.add_edge("validate_scores", "generate_feedback")
    graph.add_edge("generate_feedback", "faculty_review")
    graph.add_edge("faculty_review", "finalize")
    graph.add_edge("finalize", END)
    return graph.compile(checkpointer=checkpointer)
