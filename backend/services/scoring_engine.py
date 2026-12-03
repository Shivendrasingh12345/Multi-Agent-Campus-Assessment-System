"""
Transparent weighted scoring engine for the Multi-Agent Campus Assessment System.
"""

from typing import Dict, Tuple

DOMAIN_WEIGHTS: Dict[str, float] = {
    "academic": 0.25,
    "faculty": 0.20,
    "infrastructure": 0.20,
    "student_satisfaction": 0.15,
    "placement": 0.20,
}


def classify_score(score: float) -> str:
    if score >= 90.0:
        return "Excellent"
    if score >= 75.0:
        return "Very Good"
    if score >= 60.0:
        return "Good"
    if score >= 40.0:
        return "Needs Improvement"
    return "Critical"


def compute_overall_score(domain_scores: Dict[str, float]) -> Tuple[float, str, Dict[str, float]]:
    """
    Overall Score = (Academic * 0.25) + (Faculty * 0.20) + (Infrastructure * 0.20)
                  + (Student Satisfaction * 0.15) + (Placement * 0.20)
    """
    contributions: Dict[str, float] = {}
    total = 0.0
    for domain, weight in DOMAIN_WEIGHTS.items():
        s = max(0.0, min(100.0, float(domain_scores.get(domain, 0.0))))
        contrib = round(s * weight, 2)
        contributions[domain] = contrib
        total += s * weight

    overall = round(total, 2)
    return overall, classify_score(overall), contributions
