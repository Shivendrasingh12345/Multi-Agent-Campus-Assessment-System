"""
Agent 5: Feedback Agent.
Generates constructive, respectful, rubric-consistent feedback from evaluation results.
NEVER modifies awarded marks and NEVER fabricates external citations.
"""

from .schemas import EvaluationAgentOutput, FeedbackAgentOutput


class FeedbackAgent:
    agent_name = "feedback_agent"

    def generate_feedback(self, evaluation: EvaluationAgentOutput, topic: str) -> FeedbackAgentOutput:
        ratio = (evaluation.proposed_marks / evaluation.max_marks) if evaluation.max_marks > 0 else 0.0

        if ratio >= 0.85:
            summary = f"Strong work on {topic} ({evaluation.proposed_marks}/{evaluation.max_marks}). Your response demonstrates clear understanding of the required concepts."
        elif ratio >= 0.5:
            summary = f"Good progress on {topic} ({evaluation.proposed_marks}/{evaluation.max_marks}). Core ideas are present, with room to strengthen specific rubric details."
        else:
            summary = f"This response on {topic} ({evaluation.proposed_marks}/{evaluation.max_marks}) needs further review of the foundational concepts."

        strengths = (
            [f"Demonstrated understanding of: {', '.join(evaluation.correct_concepts)}."]
            if evaluation.correct_concepts
            else ["Attempted the question within the assessment structure."]
        )
        improvements = (
            [f"Address missing concepts: {', '.join(evaluation.missing_concepts)}."]
            if evaluation.missing_concepts
            else ["Continue refining precision and conciseness in explanations."]
        )
        misunderstandings = list(evaluation.incorrect_statements)
        revision_topics = [topic] if ratio < 0.85 else []
        practice = [f"Review course notes and practice rubric-aligned problems on {topic}."]
        next_steps = ["Compare your approach against the faculty-approved rubric after results are published."]

        return FeedbackAgentOutput(
            summary=summary,
            strengths=strengths,
            improvements=improvements,
            misunderstandings=misunderstandings,
            revision_topics=revision_topics,
            practice_activities=practice,
            next_steps=next_steps,
        )
