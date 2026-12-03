"""
Agent 2: Question Generation Agent.
Generates structured assessment questions aligned with syllabus content,
Bloom's taxonomy, difficulty, and question type.
"""

import json
import re
from typing import Any, Dict, List, Optional

from .provider import AIProviderClient
from .schemas import GeneratedOption, GeneratedQuestionSchema

PROMPT_VERSION = "qgen-v1.0"
SYSTEM_PROMPT = (
    "You are a university Question Generation Agent. Generate strictly structured JSON "
    "assessment questions grounded ONLY in the provided syllabus content. "
    "Never fabricate external citations. Output exact count requested."
)


def _extract_syllabus_concepts(syllabus: str) -> List[str]:
    cleaned = re.split(r"[,.;\n]+", syllabus)
    concepts = [c.strip() for c in cleaned if len(c.strip()) >= 4]
    return concepts or ["Core syllabus principles"]


class QuestionGenerationAgent:
    agent_name = "question_generation_agent"

    def __init__(self, provider_client: Optional[AIProviderClient] = None):
        self.provider = provider_client or AIProviderClient()

    def generate(
        self,
        request_data: Dict[str, Any],
        regeneration_feedback: Optional[str] = None,
    ) -> tuple[List[GeneratedQuestionSchema], Dict[str, Any]]:
        syllabus = (request_data.get("syllabus_content") or "").strip()
        if len(syllabus) < 15:
            raise ValueError("Insufficient syllabus content to generate curriculum-aligned questions.")

        num_q = int(request_data["num_questions"])
        qtype = request_data["question_type"]
        topic = request_data["topic"]
        diff = request_data["difficulty"]
        bloom = request_data["bloom_level"]
        marks = float(request_data["marks_per_question"])
        lo = request_data.get("learning_objectives") or f"{bloom.title()} {topic}"

        # Try configured live LLM provider first; fall back cleanly to deterministic generator
        llm_res = self.provider.complete_json(
            SYSTEM_PROMPT,
            json.dumps({
                "request": request_data,
                "regeneration_feedback": regeneration_feedback,
                "required_schema": "{'questions': [GeneratedQuestionSchema]}",
            }),
        )
        if llm_res is not None:
            parsed = json.loads(llm_res.content)
            raw_list = parsed.get("questions", [])[:num_q]
            validated = [GeneratedQuestionSchema(**item) for item in raw_list]
            if len(validated) == num_q:
                return validated, {
                    "provider": llm_res.provider,
                    "model_id": llm_res.model_id,
                    "tokens_used": llm_res.total_tokens,
                    "latency_ms": llm_res.latency_ms,
                    "prompt_version": PROMPT_VERSION,
                    "is_deterministic_fallback": False,
                }

        # Deterministic syllabus-grounded generator (used when no API key is configured or in CI)
        concepts = _extract_syllabus_concepts(syllabus)
        questions: List[GeneratedQuestionSchema] = []
        bloom_verbs = {
            "remember": "Define",
            "understand": "Explain",
            "apply": "Apply",
            "analyze": "Analyze",
            "evaluate": "Evaluate",
            "create": "Design",
        }
        verb = bloom_verbs.get(bloom, "Explain")
        revision_note = " (Revised for clarity)" if regeneration_feedback else ""

        for i in range(num_q):
            concept = concepts[i % len(concepts)]
            idx_label = i + 1
            if qtype == "mcq":
                stmt = f"{verb} the primary role of '{concept}' in {topic} (Item {idx_label}){revision_note}?"
                opts = [
                    GeneratedOption(label="A", option_text=f"Directly supports {concept} within {topic}", is_correct=True, display_order=0),
                    GeneratedOption(label="B", option_text=f"Unrelated hardware interrupt unrelated to {topic}", is_correct=False, display_order=1),
                    GeneratedOption(label="C", option_text="Eliminates the need for any validation or constraints", is_correct=False, display_order=2),
                    GeneratedOption(label="D", option_text="Applies only to deprecated single-user batch systems", is_correct=False, display_order=3),
                ]
                correct = "A"
                rubric = f"Award {marks} marks for selecting option A; 0 otherwise."
            elif qtype == "multi_select":
                stmt = f"Select all statements that accurately describe '{concept}' in {topic} (Item {idx_label}){revision_note}."
                opts = [
                    GeneratedOption(label="A", option_text=f"Core principle of {concept}", is_correct=True, display_order=0),
                    GeneratedOption(label="B", option_text=f"Directly aligned with {topic} learning outcomes", is_correct=True, display_order=1),
                    GeneratedOption(label="C", option_text="Contradicts fundamental syllabus definitions", is_correct=False, display_order=2),
                ]
                correct = json.dumps(["A", "B"])
                rubric = f"Award {marks} marks for selecting both A and B."
            elif qtype == "true_false":
                stmt = f"True or False: '{concept}' is a foundational component covered under {topic} (Item {idx_label}){revision_note}."
                opts = [
                    GeneratedOption(label="True", option_text="True", is_correct=True, display_order=0),
                    GeneratedOption(label="False", option_text="False", is_correct=False, display_order=1),
                ]
                correct = "True"
                rubric = f"Award {marks} marks for True."
            elif qtype == "numerical":
                val = 10 * idx_label
                stmt = f"Compute the baseline metric for '{concept}' in {topic} given base factor {idx_label} scaled by 10{revision_note}."
                opts = []
                correct = str(val)
                rubric = f"Award {marks} marks for exact numerical answer {val} (+/- 0.01 tolerance)."
            elif qtype == "coding":
                stmt = f"{verb} a clean pseudocode or Python function demonstrating '{concept}' for {topic} (Item {idx_label}){revision_note}."
                opts = []
                correct = f"Function implementing {concept} with input validation and clear return value."
                rubric = f"Correctness of logic (50%), edge-case handling (25%), code clarity (25%) totaling {marks} marks."
            else:
                stmt = f"{verb} how '{concept}' operates in {topic} and illustrate with a concrete example (Item {idx_label}){revision_note}."
                opts = []
                correct = f"A complete answer defines {concept}, links it to {topic}, and provides a relevant example."
                rubric = f"Concept accuracy (50%), syllabus alignment to {concept} (30%), example clarity (20%) totaling {marks} marks."

            questions.append(
                GeneratedQuestionSchema(
                    statement=stmt,
                    question_type=qtype,
                    options=opts,
                    correct_answer=correct,
                    explanation=f"Grounded in provided syllabus segment: '{concept}'.",
                    rubric=rubric,
                    max_marks=marks,
                    difficulty=diff,
                    topic=topic,
                    learning_objective=lo,
                    bloom_level=bloom,
                    source_reference=f"Course Syllabus: {topic}",
                )
            )

        return questions, {
            "provider": "deterministic",
            "model_id": "deterministic-qgen-v1",
            "tokens_used": 0,
            "latency_ms": 2.0,
            "prompt_version": PROMPT_VERSION,
            "is_deterministic_fallback": True,
        }
