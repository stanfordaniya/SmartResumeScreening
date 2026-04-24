# ranking/ranker_fair.py

# -----------------------------------------------------
# Candidate Ranking Logic
# Owners: Terrence Wesh, Ada Guo, James Sharman, Neal Valdez, Aniya Stanford
# -----------------------------------------------------
# Aniya Stanford:
# - Fairness and transparency ranking logic
# - Renormalize weights across available sections
# - Batch embedding for speed
# - Integrated fallback scoring consistency
# - Integrated top_n filtering into main ranking flow
# - Updated lazy embedding model integration for better system performance
# -----------------------------------------------------

from typing import Dict, List, Any, Optional, Tuple
import numpy as np
import re

# Terrence Wesh:
# - Ranking criteria weights (single source of truth)
from .criteria import CANDIDATE_RANKING_CRITERIA, get_ranking_weights

# Neal Valdez / Ada Guo:
# - Shared helpers from matching layer
from matching.scoring import convert_cell1_results_to_parsed
from matching.tfidf import compute_similarity_score

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# James Sharman:
# - SentenceTransformer model object (embeddings)
# Aniya Stanford PERFORMANCE UPDATE:
# - Use lazy getter instead of directly importing a model instance.
from matching.embeddings import get_embedding_model


RANK_SECTIONS_DEFAULT = [
    "work_experience",
    "skills",
    "projects",
    "education",
    "relevant_coursework",
]

# Simple stopword set for TF-IDF preprocessing
stopwords = set([
    "a", "an", "the", "and", "or", "but", "if", "while", "of", "at", "by", "for",
    "with", "about", "against", "between", "into", "through", "during", "before",
    "after", "to", "from", "in", "on", "off", "over", "under", "then", "once",
    "here", "there", "when", "where", "why", "how", "all", "any", "both", "each",
    "few", "more", "most", "other", "some", "such", "no", "nor", "not", "only",
    "own", "same", "so", "than", "too", "very", "can", "will", "just"
])


def preprocess_text(text: str) -> str:
    """Lowercase, remove punctuation, remove stopwords."""
    text = str(text or "").lower()
    text = re.sub(r"[^\w\s]", " ", text)
    tokens = text.split()
    tokens = [t for t in tokens if t not in stopwords]
    return " ".join(tokens)


def _safe_text(val: Any) -> str:
    """
    Normalize section values into a safe string format for scoring.
    """
    if val is None:
        return ""
    if isinstance(val, list):
        return " ".join([str(x) for x in val if str(x).strip()]).strip()
    return str(val).strip()


def _cosine_sim_np(a: np.ndarray, b: np.ndarray) -> float:
    """
    Numpy cosine similarity helper for embedding similarity scoring.
    """
    if a.size == 0 or b.size == 0:
        return 0.0
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0.0:
        return 0.0
    return float(np.dot(a, b) / denom)


def _normalize_weights_for_available_sections(
    weights: Dict[str, float],
    available_sections: List[str]
) -> Dict[str, float]:
    """
    Fairness fix: renormalize weights over available sections only.
    Missing sections do not automatically zero out the candidate.
    """
    if not available_sections:
        return {k: 0.0 for k in weights.keys()}

    total = sum(float(weights.get(s, 0.0)) for s in available_sections)
    if total <= 0.0:
        eq = 1.0 / float(len(available_sections))
        return {s: eq for s in available_sections}

    return {s: float(weights.get(s, 0.0)) / total for s in available_sections}


def _batch_embed_texts(texts: List[str]) -> np.ndarray:
    """
    Batch-encode texts once instead of calling encode() inside loops.

    Aniya Stanford PERFORMANCE UPDATE:
    - Use lazy model loading through get_embedding_model() so startup cost
      only happens when embeddings are actually needed.
    """
    model = get_embedding_model()
    if model is None:
        return np.zeros((len(texts), 0), dtype=float)

    dim = model.get_sentence_embedding_dimension()
    if not texts:
        return np.zeros((0, dim), dtype=float)

    cleaned = [t if (t and str(t).strip()) else "" for t in texts]
    vecs = model.encode(cleaned, convert_to_numpy=True, normalize_embeddings=True)

    if isinstance(vecs, np.ndarray) and vecs.ndim == 1:
        vecs = vecs.reshape(1, -1)

    # Ensure empty texts become true zero vectors
    for i, t in enumerate(cleaned):
        if not t.strip():
            vecs[i] = np.zeros(dim, dtype=float)

    return vecs.astype(float)


def _prepare_inputs(
    parsed_resumes: List[Dict[str, Any]],
    sections: List[str]
) -> Tuple[List[Tuple[int, str]], List[str]]:
    """
    Flatten resume section texts into a list for batch embedding.

    Returns:
      - index_map: (resume_index, section_key) for each text row
      - texts: section text for embedding
    """
    index_map: List[Tuple[int, str]] = []
    texts: List[str] = []

    for i, p in enumerate(parsed_resumes):
        for s in sections:
            index_map.append((i, s))
            texts.append(_safe_text(p.get(s, "")))

    return index_map, texts


def _quality_text(parsed: Dict[str, Any]) -> str:
    """
    Quality check text source.
    Prefer raw_text if present; otherwise combine key sections.
    """
    raw = _safe_text(parsed.get("raw_text", ""))
    if raw:
        return raw

    return " ".join([
        _safe_text(parsed.get("skills", "")),
        _safe_text(parsed.get("work_experience", "")),
        _safe_text(parsed.get("projects", "")),
        _safe_text(parsed.get("education", "")),
        _safe_text(parsed.get("relevant_coursework", "")),
    ]).strip()


def _basic_quality_flags(parsed: Dict[str, Any], min_chars: int = 80) -> Dict[str, Any]:
    """
    Flag low-evidence extraction without hard-dropping the candidate.
    """
    text_for_quality = _quality_text(parsed)
    mode = (parsed.get("extraction_mode", "") or "").lower()

    char_count = len(text_for_quality)
    looks_empty = char_count < min_chars
    extraction_fail = (mode == "fail") or looks_empty

    return {
        "char_count": char_count,
        "looks_empty": looks_empty,
        "extraction_mode": mode,
        "extraction_fail": extraction_fail,
    }


def rank_candidates(
    job_description: str,
    parsed_resumes: Optional[List[Dict[str, Any]]] = None,
    cell1_results: Optional[List[Dict[str, Any]]] = None,
    weights: Optional[Dict[str, float]] = None,
    sections: Optional[List[str]] = None,
    top_n: int = 10,
    min_chars_for_quality: int = 80,
    quality_penalty: float = 0.15,
) -> List[Dict[str, Any]]:
    """
    Main entry point for fairness-aware ranking.

    Inputs:
    - job_description: required
    - parsed_resumes: list of parsed resume dicts (preferred)
    - cell1_results: optional Cell 1-style summary list; converted if parsed_resumes is empty
    - weights: optional override; defaults to criteria weights
    - sections: optional override; defaults to RANK_SECTIONS_DEFAULT

    Output:
    - ranked list with per-section scores, weights used, missing sections, and explanations
    """
    job_description = (job_description or "").strip()
    if not job_description:
        raise ValueError("job_description is required for ranking.")

    if sections is None:
        sections = list(RANK_SECTIONS_DEFAULT)

    if weights is None:
        weights = get_ranking_weights(CANDIDATE_RANKING_CRITERIA)

    if parsed_resumes is None:
        parsed_resumes = []

    if not parsed_resumes and cell1_results is not None:
        parsed_resumes = convert_cell1_results_to_parsed(cell1_results)

    if not parsed_resumes:
        return []

    # -----------------------------------------------------
    # Aniya Stanford PERFORMANCE UPDATE:
    # - Determine model readiness through lazy getter.
    # -----------------------------------------------------
    model = None
    try:
        model = get_embedding_model()
    except Exception:
        model = None

    model_ready = (model is not None)

    # Precompute job description embedding once
    jd_vec = None
    if model_ready:
        jd_vec = _batch_embed_texts([job_description])[0]

    # Batch embed all resume section texts
    index_map, section_texts = _prepare_inputs(parsed_resumes, sections)
    section_vecs = _batch_embed_texts(section_texts) if model_ready else None

    processed_resumes = [
    {sec: preprocess_text(_safe_text(p.get(sec, ""))) for sec in sections}
    for p in parsed_resumes
]

    # -------------------------------
    # NEW: Batch TF-IDF computation
    # -------------------------------
    job_text_preprocessed = preprocess_text(job_description)

    all_texts = [job_text_preprocessed]
    section_pairs = []

    for i in range(len(parsed_resumes)):
        for sec in sections:
            all_texts.append(processed_resumes[i][sec])
            section_pairs.append((i, sec))

    vectorizer = TfidfVectorizer()
    tfidf_matrix = vectorizer.fit_transform(all_texts)

    job_vec_tfidf = tfidf_matrix[0]
    section_vecs_tfidf = tfidf_matrix[1:]

    tfidf_section_scores = [
        {s: 0.0 for s in sections} for _ in parsed_resumes
    ]

    for idx, (resume_idx, sec) in enumerate(section_pairs):
        sim = cosine_similarity(section_vecs_tfidf[idx], job_vec_tfidf)[0][0]
        tfidf_section_scores[resume_idx][sec] = float(sim)

    # Initialize per-resume section scores
    per_resume_section_scores: List[Dict[str, float]] = [
        {s: 0.0 for s in sections} for _ in parsed_resumes
    ]

    # Embedding-based scoring if model is available
    if model_ready and jd_vec is not None and section_vecs is not None:
        for row_idx, (resume_idx, sec_key) in enumerate(index_map):
            sim = _cosine_sim_np(section_vecs[row_idx], jd_vec)
            per_resume_section_scores[resume_idx][sec_key] = round(float(sim), 4)

    ranked: List[Dict[str, Any]] = []

    for i, p in enumerate(parsed_resumes):
        q = _basic_quality_flags(p, min_chars=min_chars_for_quality)

        available = [s for s in sections if _safe_text(p.get(s, ""))]
        missing = [s for s in sections if s not in available]
        weight_used = _normalize_weights_for_available_sections(weights, available)

        sec_scores: Dict[str, float] = {}

        if not model_ready:
            # Integrated fallback scoring logic:
            # weighted section similarity + coverage + extraction penalty

            # NEW: use precomputed batch TF-IDF scores
            sec_scores = tfidf_section_scores[i]
            
            weighted_match = sum(
                sec_scores[s] * weight_used.get(s, 0.0) for s in sections
            )

            coverage_score = sum(weight_used.get(s, 0.0) for s in available)
            overall = round(0.85 * weighted_match + 0.15 * coverage_score, 4)

            penalty_applied = 0.0
            if q["extraction_fail"]:
                penalty_applied = quality_penalty
                overall = round(max(0.0, overall * (1 - quality_penalty)), 4)

            used_tfidf_fallback = True
            fallback_note = "TF-IDF fallback scoring used"

        else:
            # Start from embedding-based section scores
            sec_scores = per_resume_section_scores[i]

            # Hybrid scoring: embeddings + section-aware TF-IDF
            penalty_applied = 0.0
            used_tfidf_fallback = False
            fallback_note = "Embedding + TF-IDF hybrid used"

            try:
                combined_section_scores = {
                    sec: round(
                        0.85 * sec_scores.get(sec, 0.0) +
                        0.15 * tfidf_section_scores[i].get(sec, 0.0),
                        4
                    )
                    for sec in sections
}

                sec_scores = combined_section_scores

                overall = sum(
                    sec_scores.get(s, 0.0) * weight_used.get(s, 0.0)
                    for s in sections
                )

                weighted_match = sum(
                    sec_scores.get(s, 0.0) * weight_used.get(s, 0.0)
                    for s in sections
                )

                coverage_score = sum(weight_used.get(s, 0.0) for s in available)

                overall = round(
                    0.85 * weighted_match + 0.15 * coverage_score,
                    4
                )

            except Exception:
                # If hybrid TF-IDF fails, stay with embedding-only weighted score
                overall = sum(sec_scores.get(s, 0.0) * weight_used.get(s, 0.0) for s in sections)
                overall = round(overall, 4)

            if q["extraction_fail"]:
                penalty_applied = quality_penalty
                overall = round(max(0.0, overall * (1 - penalty_applied)), 4)

        # Explainability
        top_sections = sorted(sec_scores.items(), key=lambda kv: kv[1], reverse=True)[:3]
        if top_sections:
            top_sections_str = ", ".join(
                [f"{k}={v}" for k, v in top_sections if v > 0.0]
            ) or fallback_note
        else:
            top_sections_str = fallback_note

        ranked.append({
            "rank": None,
            "overall_score": overall,
            "section_scores": sec_scores,
            "weights_used": weight_used,
            "missing_sections": missing,
            "top_sections": top_sections,
            "reason_summary": top_sections_str,
            "full_name": p.get("full_name", ""),
            "email": p.get("email", ""),
            "phone_number": p.get("phone_number", ""),
            "extraction_mode": q["extraction_mode"],
            "char_count": q["char_count"],
            "used_tfidf_fallback": used_tfidf_fallback,
            "quality_penalty_applied": penalty_applied,
        })

    # Sort: score desc, fewer missing sections preferred, higher evidence preferred
    ranked.sort(
        key=lambda x: (
            float(x.get("overall_score", 0.0)),
            -len(x.get("missing_sections", [])),
            float(x.get("char_count", 0)),
        ),
        reverse=True
    )

    # Integrated top_n filtering
    if isinstance(top_n, int) and top_n > 0:
        ranked = ranked[:top_n]

    for idx, r in enumerate(ranked, start=1):
        r["rank"] = idx

    # Console output summary
    print("\n" + "=" * 90)
    print("Candidate Ranking Results")
    print("=" * 90)
    print(f"Candidates ranked: {len(ranked)}")
    print(f"Top shown: {len(ranked)}")
    print(f"Model: {'embeddings' if model_ready else 'TF-IDF fallback'}")
    print("-" * 90)

    for r in ranked:
        print(f"[{r['rank']}] Overall: {r['overall_score']} | Mode: {r['extraction_mode']} | Chars: {r['char_count']}")
        print(f"Name:  {r.get('full_name', '')}")
        print(f"Email: {r.get('email', '')}")
        print(f"Phone: {r.get('phone_number', '')}")
        print(f"Why:   {r.get('reason_summary', '')}")
        if r.get("missing_sections"):
            print(f"Missing: {', '.join(r['missing_sections'])}")
        if r.get("quality_penalty_applied", 0.0) > 0.0:
            print(f"Note: quality penalty applied (-{r['quality_penalty_applied']})")
        print("-" * 90)

    return ranked


def rank_from_cell1_results(
    job_description: str,
    results: List[Dict[str, Any]],
    top_n: int = 10
) -> List[Dict[str, Any]]:
    """
    Convenience wrapper for ranking using Cell 1-style results.
    """
    return rank_candidates(
        job_description=job_description,
        cell1_results=results,
        top_n=top_n
    )