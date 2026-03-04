# -----------------------------------------------------
# Semantic Matching Implementation
# Owners: James Sharman, Terrence Wesh, Ada Guo, Neal Valdez, Aniya Stanford
# -----------------------------------------------------
# Ada Guo:
# - TF-IDF similarity fallback
# -----------------------------------------------------

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def compute_similarity_score(resume_text: str, job_description: str) -> float:
    """
    Computes lexical similarity score using TF-IDF + cosine similarity.
    Returns a float between 0 and 1.
    """
    resume_text = (resume_text or "").strip()
    job_description = (job_description or "").strip()
    if not resume_text or not job_description:
        return 0.0

    corpus = [resume_text, job_description]
    vectorizer = TfidfVectorizer(stop_words="english")
    tfidf_matrix = vectorizer.fit_transform(corpus)
    sim = cosine_similarity(tfidf_matrix[0:1], tfidf_matrix[1:2])[0][0]
    return round(float(sim), 4)