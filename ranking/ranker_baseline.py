# -----------------------------------------------------
# Candidate Ranking Logic
# Owners: Terrence Wesh, Ada Guo, James Sharman, Neal Valdez, Aniya Stanford
# -----------------------------------------------------
# Ada Guo:
# - Baseline TF-IDF section ranker
# -----------------------------------------------------

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .criteria import CANDIDATE_RANKING_CRITERIA, get_ranking_weights


def compute_section_similarity(section_text: str, job_text: str) -> float:
    if not section_text or not str(section_text).strip():
        return 0.0
    if not job_text or not str(job_text).strip():
        return 0.0

    corpus = [str(section_text), str(job_text)]
    vectorizer = TfidfVectorizer(stop_words="english")
    tfidf_matrix = vectorizer.fit_transform(corpus)
    similarity = cosine_similarity(tfidf_matrix[0:1], tfidf_matrix[1:2])[0][0]
    return float(similarity)


def compute_weighted_score(parsed_resume: dict, job_description: str) -> float:
    weights = get_ranking_weights(CANDIDATE_RANKING_CRITERIA)

    available_sections = []
    section_scores = {}

    for section in weights.keys():
        section_content = parsed_resume.get(section, "")
        if isinstance(section_content, list):
            section_content = " ".join([str(x) for x in section_content if str(x).strip()])

        if str(section_content).strip():
            available_sections.append(section)

        section_scores[section] = compute_section_similarity(section_content, job_description)

    active_weight_total = sum(weights[s] for s in available_sections)

    if active_weight_total <= 0:
        return 0.0

    total_score = sum(
        section_scores[s] * (weights[s] / active_weight_total)
        for s in available_sections
    )

    return round(float(total_score), 4)


def rank_resumes(resume_list: list, job_description: str):
    ranked_results = []
    for resume in resume_list:
        score = compute_weighted_score(resume, job_description)
        ranked_results.append({"candidate_name": resume.get("full_name", "Unknown"), "score": score})

    ranked_results.sort(key=lambda x: float(x["score"]), reverse=True)
    return ranked_results