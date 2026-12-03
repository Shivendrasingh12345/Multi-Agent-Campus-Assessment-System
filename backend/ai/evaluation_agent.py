"""
Agent 4: Evaluation Agent.
- 100% deterministic evaluation for mcq, multi_select, true_false, numerical.
- Rubric-based AI-assisted (or deterministic rubric fallback) evaluation for
  short_answer, long_answer, and coding (stored as text; NEVER executes student code).
- Treats student answers strictly as untrusted data and neutralizes prompt injection.
"""

import json
import re
from typing import Any, Dict, List, Optional

from .provider import AIProviderClient
from .schemas import (
    CriterionScoreOutput,
    EvaluationAgentOutput,
    detect_prompt_injection,
    strip_prompt_injection_lines,
)

OBJECTIVE_TYPES = {"mcq", "multi_select", "true_false", "numerical"}


class EvaluationAgent:
    agent_name = "evaluation_agent"

    def __init__(self, provider_client: Optional[AIProviderClient] = None):
        self.provider = provider_client or AIProviderClient()

    def evaluate_answer(
        self,
        question_id: int,
        question_snapshot: Dict[str, Any],
        student_answer_text: Optional[str],
        selected_options: List[str],
        max_marks: float,
    ) -> EvaluationAgentOutput:
        qtype = question_snapshot.get("question_type", "short_answer")
        correct_answer = (question_snapshot.get("correct_answer") or "").strip()
        rubric = question_snapshot.get("rubric") or "Conceptual accuracy and completeness."

        # 1. Deterministic Objective Grading
        if qtype in OBJECTIVE_TYPES:
            return self._evaluate_objective(
                question_id=question_id,
                qtype=qtype,
                correct_answer=correct_answer,
                student_answer_text=student_answer_text,
                selected_options=selected_options,
                max_marks=max_marks,
            )

        # 2. Subjective / Coding Text-Only Rubric Evaluation (NEVER executes student code)
        raw_text = (student_answer_text or "").strip()
        injection_detected = detect_prompt_injection(raw_text)
        sanitized_text = strip_prompt_injection_lines(raw_text)

        if not sanitized_text:
            return EvaluationAgentOutput(
                question_id=question_id,
                evaluation_mode="AI_ASSISTED",
                proposed_marks=0.0,
                max_marks=max_marks,
                criteria_scores=[
                    CriterionScoreOutput(
                        criterion_name="Conceptual Accuracy & Completeness",
                        awarded_marks=0.0,
                        max_marks=max_marks,
                        comment="No valid answer content provided." + (" Prompt injection attempt ignored." if injection_detected else ""),
                    )
                ],
                correct_concepts=[],
                missing_concepts=["Core reference concepts"],
                incorrect_statements=["Prompt injection attempt ignored."] if injection_detected else [],
                justification="Empty or non-substantive response; 0 marks proposed." + (" Untrusted override instruction ignored." if injection_detected else ""),
                uncertainty_flag=injection_detected,
                requires_manual_review=True,
            )

        # Extract key conceptual terms from reference answer + rubric (case-insensitive)
        ref_terms = {
            w.lower()
            for w in re.findall(r"[a-zA-Z0-9_]{4,}", f"{correct_answer} {rubric}")
            if w.lower() not in {"award", "marks", "answer", "complete", "with", "that", "this", "from", "totaling"}
        }
        ans_terms = {w.lower() for w in re.findall(r"[a-zA-Z0-9_]{4,}", sanitized_text)}

        matched = sorted(ref_terms & ans_terms)
        missing = sorted(ref_terms - ans_terms)
        coverage = (len(matched) / len(ref_terms)) if ref_terms else (1.0 if len(sanitized_text) >= 20 else 0.5)

        # Split rubric into 2 transparent criteria summing strictly to max_marks
        c1_max = round(max_marks * 0.7, 2)
        c2_max = round(max_marks - c1_max, 2)

        c1_award = round(min(c1_max, c1_max * min(1.0, coverage * 1.25)), 2)
        clarity_ratio = min(1.0, len(sanitized_text.split()) / 12.0)
        c2_award = round(min(c2_max, c2_max * clarity_ratio * (0.5 + 0.5 * coverage)), 2)
        total = round(min(max_marks, c1_award + c2_award), 2)

        # Ensure exact sum consistency
        c2_award = round(max(0.0, total - c1_award), 2)

        note = " Note: Coding responses are evaluated by rubric as text only without code execution." if qtype == "coding" else ""
        inj_note = " Untrusted prompt-injection text was ignored." if injection_detected else ""
        uncertain = (0.25 <= coverage <= 0.65) or injection_detected or (qtype == "coding")

        return EvaluationAgentOutput(
            question_id=question_id,
            evaluation_mode="AI_ASSISTED",
            proposed_marks=total,
            max_marks=max_marks,
            criteria_scores=[
                CriterionScoreOutput(
                    criterion_name="Concept Coverage",
                    awarded_marks=c1_award,
                    max_marks=c1_max,
                    comment=f"Matched {len(matched)} of {max(1, len(ref_terms))} reference concepts.",
                ),
                CriterionScoreOutput(
                    criterion_name="Explanation & Structure",
                    awarded_marks=c2_award,
                    max_marks=c2_max,
                    comment="Evaluated clarity and completeness against rubric.",
                ),
            ],
            correct_concepts=matched[:6],
            missing_concepts=missing[:6],
            incorrect_statements=["Ignored untrusted prompt-injection directive."] if injection_detected else [],
            justification=f"Provisional rubric score {total}/{max_marks} based on concept alignment ({coverage:.0%}).{note}{inj_note}",
            uncertainty_flag=uncertain,
            requires_manual_review=True,
        )

    def _evaluate_objective(
        self,
        question_id: int,
        qtype: str,
        correct_answer: str,
        student_answer_text: Optional[str],
        selected_options: List[str],
        max_marks: float,
    ) -> EvaluationAgentOutput:
        is_correct = False
        if qtype in ("mcq", "true_false"):
            chosen = selected_options[0].strip().lower() if selected_options else (student_answer_text or "").strip().lower()
            is_correct = chosen == correct_answer.lower()
        elif qtype == "multi_select":
            try:
                expected = {str(x).strip().lower() for x in json.loads(correct_answer)}
            except Exception:
                expected = {x.strip().lower() for x in correct_answer.split(",") if x.strip()}
            chosen_set = {str(x).strip().lower() for x in selected_options}
            is_correct = chosen_set == expected and len(expected) > 0
        elif qtype == "numerical":
            try:
                expected_num = float(correct_answer)
                given_num = float((student_answer_text or "").strip())
                is_correct = abs(given_num - expected_num) <= 0.01
            except Exception:
                is_correct = False

        awarded = round(max_marks if is_correct else 0.0, 2)
        return EvaluationAgentOutput(
            question_id=question_id,
            evaluation_mode="DETERMINISTIC",
            proposed_marks=awarded,
            max_marks=max_marks,
            criteria_scores=[
                CriterionScoreOutput(
                    criterion_name="Objective Exact Match",
                    awarded_marks=awarded,
                    max_marks=max_marks,
                    comment="Matched official answer key." if is_correct else "Did not match official answer key.",
                )
            ],
            correct_concepts=["Exact answer match"] if is_correct else [],
            missing_concepts=[] if is_correct else ["Correct objective response"],
            incorrect_statements=[],
            justification=f"Deterministically graded ({qtype}): {awarded}/{max_marks}.",
            uncertainty_flag=False,
            requires_manual_review=False,
        )
