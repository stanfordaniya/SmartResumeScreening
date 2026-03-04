# -----------------------------------------------------
# Semantic Matching Implementation
# Owners: James Sharman, Terrence Wesh, Ada Guo, Neal Valdez, Aniya Stanford
# -----------------------------------------------------
# Neal Valdez:
# - Relevance validation framing
# Aniya Stanford:
# - Section-based scoring + ranking helpers
# -----------------------------------------------------

from typing import Dict, List, Optional, Any

from .embeddings import embedding_model, _embed_text, _cosine_sim_np
from .tfidf import compute_similarity_score


def _section_text(parsed: Dict[str, Any], key: str) -> str:
    val = parsed.get(key, "")
    if isinstance(val, list):
        return " ".join([str(x) for x in val if str(x).strip()]).strip()
    return str(val).strip()


def score_resume_sections(parsed: Dict[str, Any], job_description: str, weights: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
    """
    Produces section scores + weighted overall score.
    Primary: embeddings cosine similarity per section.
    Fallback: TF-IDF on raw_text only (overall_score), section scores set to 0.
    """
    if weights is None:
        weights = {
            "work_experience": 0.35,
            "skills": 0.30,
            "projects": 0.20,
            "education": 0.10,
            "relevant_coursework": 0.05,
        }

    sections = ["skills", "work_experience", "projects", "education", "relevant_coursework"]
    job_description = (job_description or "").strip()

    section_scores: Dict[str, float] = {s: 0.0 for s in sections}
    overall = 0.0

    model = embedding_model

    if model is not None and job_description:
        jd_vec = _embed_text(job_description, model)

        for s in sections:
            sec_text = _section_text(parsed, s)
            if not sec_text:
                section_scores[s] = 0.0
                continue
            sec_vec = _embed_text(sec_text, model)
            section_scores[s] = round(_cosine_sim_np(sec_vec, jd_vec), 4)

        for s, w in weights.items():
            overall += section_scores.get(s, 0.0) * float(w)

        overall = round(float(overall), 4)

    else:
        raw_text = _section_text(parsed, "raw_text")
        overall = float(compute_similarity_score(raw_text, job_description)) if (raw_text and job_description) else 0.0

    return {
        "full_name": parsed.get("full_name", ""),
        "email": parsed.get("email", ""),
        "phone_number": parsed.get("phone_number", ""),
        "extraction_mode": parsed.get("extraction_mode", ""),
        "char_count": len(_section_text(parsed, "raw_text")),
        "section_scores": section_scores,
        "overall_score": overall,
    }


def review_and_rank_resumes(parsed_resumes: List[Dict[str, Any]], job_description: str, top_n: int = 10) -> List[Dict[str, Any]]:
    scored: List[Dict[str, Any]] = []
    for p in parsed_resumes:
        if isinstance(p, dict):
            scored.append(score_resume_sections(p, job_description))

    scored.sort(key=lambda x: x.get("overall_score", 0.0), reverse=True)

    print("\n" + "=" * 90)
    print("Semantic Matching Results Review")
    print("=" * 90)
    print(f"Resumes scored: {len(scored)}")
    print(f"Top shown: {min(top_n, len(scored))}\n")

    for i, s in enumerate(scored[:top_n], start=1):
        ss = s.get("section_scores", {})
        print("-" * 90)
        print(f"[{i}] Overall: {s.get('overall_score', 0.0)} | Mode: {s.get('extraction_mode','')} | Chars: {s.get('char_count', 0)}")
        print(f"Name:  {s.get('full_name','')}")
        print(f"Email: {s.get('email','')}")
        print(f"Phone: {s.get('phone_number','')}")
        print("Section Scores:")
        print(f"  Work Experience:      {ss.get('work_experience', 0.0)}")
        print(f"  Skills:              {ss.get('skills', 0.0)}")
        print(f"  Projects:            {ss.get('projects', 0.0)}")
        print(f"  Education:           {ss.get('education', 0.0)}")
        print(f"  Relevant Coursework: {ss.get('relevant_coursework', 0.0)}")

    print("\n" + "=" * 90)
    return scored


def convert_cell1_results_to_parsed(results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    parsed_list: List[Dict[str, Any]] = []
    for r in results or []:
        education = r.get("education", []) or []
        work = r.get("work_experience", []) or []
        skills = r.get("skills", []) or []
        projects = r.get("projects", []) or []
        coursework = r.get("relevant_coursework", []) or []

        raw_text = " ".join([*education, *work, *skills, *projects, *coursework]).strip()

        parsed_list.append({
            "full_name": r.get("full_name", ""),
            "email": r.get("email", ""),
            "phone_number": r.get("phone", "") or r.get("phone_number", ""),
            "education": education,
            "work_experience": work,
            "skills": skills,
            "projects": projects,
            "relevant_coursework": coursework,
            "raw_text": raw_text,
            "extraction_mode": r.get("extraction_mode", ""),
        })

    return parsed_list