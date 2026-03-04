# -----------------------------------------------------
# Candidate Ranking Logic
# Owners: Terrence Wesh, Ada Guo, James Sharman, Neal Valdez, Aniya Stanford
# -----------------------------------------------------
# Terrence Wesh:
# - Ranking criteria and weights (single source of truth)
# -----------------------------------------------------

from typing import Dict


CANDIDATE_RANKING_CRITERIA: Dict[str, Dict[str, float]] = {
    "work_experience": {"weight": 0.35, "description": "Work/professional experience aligned to job responsibilities"},
    "skills": {"weight": 0.30, "description": "Technical skills alignment with job requirements"},
    "education": {"weight": 0.20, "description": "Degree relevance, certifications, and academic background"},
    "projects": {"weight": 0.10, "description": "Hands-on technical or applied projects related to the role"},
    "relevant_coursework": {"weight": 0.05, "description": "Academic coursework aligned with the position"},
}


def validate_ranking_weights(criteria: Dict[str, Dict[str, float]]) -> bool:
    total = sum(float(section["weight"]) for section in criteria.values())
    return round(float(total), 5) == 1.0


def get_ranking_weights(criteria: Dict[str, Dict[str, float]]) -> Dict[str, float]:
    return {section: float(config["weight"]) for section, config in criteria.items()}