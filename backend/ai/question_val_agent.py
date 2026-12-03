"""
Agent 3: Question Validation Agent.
Combines deterministic rule checks, duplicate detection against the existing
course question bank, MCQ option validation, rubric completeness, and safety checks.
"""

from difflib import SequenceMatcher
from typing import List

from .schemas import GeneratedQuestionSchema, QuestionValidationOutput, ValidationCheckItem


class QuestionValidationAgent:
    agent_name = "question_validation_agent"

    def validate(
        self,
        question: GeneratedQuestionSchema,
        existing_statements: List[str],
        syllabus_content: str,
    ) -> QuestionValidationOutput:
        checks: List[ValidationCheckItem] = []
        issues: List[str] = []
        corrections: List[str] = []

        # 1. Completeness & readability
        complete = len(question.statement.strip()) >= 15 and bool(question.correct_answer.strip())
        checks.append(ValidationCheckItem(
            check_name="completeness",
            passed=complete,
            severity="error" if not complete else "info",
            message="Question statement and reference answer are present." if complete else "Question or reference answer is too short.",
        ))
        if not complete:
            issues.append("Incomplete question statement or missing reference answer.")
            corrections.append("Provide a clear, complete question prompt and explicit reference answer.")

        # 2. Rubric completeness
        rubric_ok = len(question.rubric.strip()) >= 10
        checks.append(ValidationCheckItem(
            check_name="rubric_completeness",
            passed=rubric_ok,
            severity="error" if not rubric_ok else "info",
            message="Evaluation rubric is defined." if rubric_ok else "Evaluation rubric is missing or insufficient.",
        ))
        if not rubric_ok:
            issues.append("Rubric lacks grading criteria.")
            corrections.append("Add explicit criterion weights summing to max_marks.")

        # 3. MCQ / Multi-select option validity
        if question.question_type in ("mcq", "multi_select"):
            correct_opts = [o for o in question.options if o.is_correct]
            opt_ok = len(question.options) >= 2 and (
                len(correct_opts) == 1 if question.question_type == "mcq" else len(correct_opts) >= 1
            )
            checks.append(ValidationCheckItem(
                check_name="option_validity",
                passed=opt_ok,
                severity="error" if not opt_ok else "info",
                message="Option count and correct option flags are valid." if opt_ok else "Invalid MCQ/multi-select option configuration.",
            ))
            if not opt_ok:
                issues.append("MCQ must have >=2 options and exactly 1 correct option.")
                corrections.append("Ensure valid distractors and exact correct option count.")

        # 4. Numerical validity
        if question.question_type == "numerical":
            try:
                float(question.correct_answer.strip())
                num_ok = True
            except ValueError:
                num_ok = False
            checks.append(ValidationCheckItem(
                check_name="numerical_consistency",
                passed=num_ok,
                severity="error" if not num_ok else "info",
                message="Numerical answer parses cleanly." if num_ok else "Numerical answer is not a valid number.",
            ))
            if not num_ok:
                issues.append("Numerical correct_answer must be numeric.")
                corrections.append("Provide a numeric value for correct_answer.")

        # 5. Duplicate / near-duplicate detection against existing question bank
        max_sim = 0.0
        for stmt in existing_statements:
            sim = SequenceMatcher(None, question.statement.lower(), stmt.lower()).ratio()
            if sim > max_sim:
                max_sim = sim
        not_dup = max_sim < 0.85
        checks.append(ValidationCheckItem(
            check_name="duplicate_detection",
            passed=not_dup,
            severity="error" if not not_dup else "info",
            message=f"Max similarity to existing bank: {max_sim:.2f}" if not_dup else f"Near-duplicate detected (similarity={max_sim:.2f}).",
        ))
        if not not_dup:
            issues.append("Question duplicates an existing course question.")
            corrections.append("Regenerate with a distinct syllabus concept or scenario.")

        # 6. Syllabus alignment check (token overlap)
        syl_tokens = {w.lower() for w in syllabus_content.split() if len(w) > 3}
        q_tokens = {w.lower() for w in (question.statement + " " + question.topic).split() if len(w) > 3}
        aligned = len(syl_tokens & q_tokens) >= 1
        checks.append(ValidationCheckItem(
            check_name="syllabus_alignment",
            passed=aligned,
            severity="warning" if not aligned else "info",
            message="Aligned with syllabus terminology." if aligned else "Weak lexical overlap with provided syllabus.",
        ))
        if not aligned:
            issues.append("Weak syllabus alignment; verify curriculum relevance.")

        passed_count = sum(1 for c in checks if c.passed)
        quality_score = round((passed_count / max(1, len(checks))) * 100.0, 2)
        has_errors = any(not c.passed and c.severity == "error" for c in checks)
        has_warnings = any(not c.passed and c.severity == "warning" for c in checks)

        overall = "FAIL" if has_errors else ("WARN" if has_warnings else "PASS")
        return QuestionValidationOutput(
            overall_status=overall,
            quality_score=quality_score,
            checks=checks,
            issues=issues,
            suggested_corrections=corrections,
            regeneration_instructions="; ".join(corrections) if has_errors else None,
            requires_human_review=True,
        )
