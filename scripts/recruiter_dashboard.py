# -----------------------------------------------------
# Recruiter Dashboard UI
# Owners: Aniya Stanford, James Sharman, Neal Valdez, Ada Guo, Terrence Wesh
# -----------------------------------------------------
# Might be chunky or not load on here.
#
# IMPROVEMENTS MADE:
# 1) Fixed multiple syntax/indentation/runtime issues so Cell 5 can actually run.
# 2) Reduced duplicate work by caching parsed resumes, ranked results, filtered results, and selected candidate lookup.
# 3) Reused Cell 1/2/3/4 functions instead of rebuilding logic inside the UI.
# 4) Added stable candidate keys (email first, then name) for faster selection and fewer duplicate-name issues.
# 5) Avoided reranking on every UI interaction by separating ingest, rank, filter, select.
# 6) Improved shortlist export to real JSON instead of str(list).
# 7) Fixed Streamlit table rendering issues for dict values by converting to rows/DataFrames.
# 8) Added optional interview question panel using Cell 4 pipeline.
# 9) Repaired Terrence’s usability checks and simple console summary so they work.
# 10) Aniya Stanford:
#     - Improved system performance and processing flow
#     - Removed interview question generation from initial upload flow
#     - Added on-demand interview question generation in detail view
#     - Added timing logs for parse, rank, save, total, and question generation
#     - Added question cache to avoid repeated heavy processing
# 11) Aniya Stanford:
#     - Added project-root path fix so Streamlit can resolve package imports
#       when recruiter_dashboard.py is run directly
# 12) Aniya Stanford:
#     - Added Streamlit entry point so the dashboard renders directly
#     - Hid Streamlit top chrome/header to remove the black bar
#     - Removed review notes and validation summary from candidate detail view
# -----------------------------------------------------
# This file contains dashboard logic and rendering helpers.
# Launch the app with: streamlit run scripts/run_dashboard.py

from typing import Dict, List, Any, Optional
import json
import os
import sys
import tempfile
import time
import re

# -----------------------------------------------------
# Aniya Stanford
# Streamlit import-path fix
# CHANGED:
# - Add the project root to sys.path so direct Streamlit execution can
#   import matching, parsing, ranking, and storage packages correctly.
# -----------------------------------------------------
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pandas as pd
import streamlit as st

from matching.interview_questions import (
    generate_recruiter_ready_questions,
)
from matching.scoring import convert_cell1_results_to_parsed
from parsing.pipeline import parse_resume_application
from ranking.ranker_fair import rank_candidates

# -----------------------------------------------------
# Aniya Stanford
# Storage and persistence integration
# -----------------------------------------------------
from storage.persistence import (
    get_db_connection,
    close_db_connection,
    insert_parsed_resume,
    store_ranked_candidates,
)


# -----------------------------------------------------
# Shared helpers
# CHANGED:
# - Added stable helpers reused across all UI sections.
# - Prevents repeated cleanup code and keeps behavior consistent.
# -----------------------------------------------------
def _safe_str(v: Any) -> str:
    return "" if v is None else str(v).strip()


def _safe_list(v: Any) -> List[str]:
    if v is None:
        return []
    if isinstance(v, list):
        return [str(x).strip() for x in v if str(x).strip()]
    s = str(v).strip()
    return [s] if s else []


def _candidate_key(candidate: Dict[str, Any]) -> str:
    # IMPROVED:
    # - Uses email first, then name.
    # - Helps avoid wrong selection when duplicate names exist.
    email = _safe_str(candidate.get("email", "")).lower()
    name = _safe_str(candidate.get("full_name", "")).lower()
    source_file = _safe_str(candidate.get("_source_file", "")).lower()

    if email:
        return email
    if name and source_file:
        return f"{name}::{source_file}"
    return name if name else source_file


def _question_cache_key(candidate: Dict[str, Any], job_description: str) -> str:
    # Aniya Stanford PERFORMANCE UPDATE:
    # - Stable cache key so interview questions are not regenerated
    #   every time the detail page rerenders.
    candidate_key = _candidate_key(candidate)
    jd_key = _safe_str(job_description).strip().lower()
    return f"{candidate_key}::{jd_key}"


def _log(state: Dict[str, Any], event: str, detail: Dict[str, Any]) -> None:
    state.setdefault("audit_log", [])
    state["audit_log"].append({"event": event, "detail": detail})


def _dash_defaults() -> Dict[str, Any]:
    return {
        "job_description": "",
        "ranked_candidates": [],
        "selected_candidate": None,
        "filters": {
            "min_score": 0.0,
            "require_email": False,
            "exclude_missing_sections": [],
            "show_only_top_n": 10,
        },
        "sort": {"key": "overall_score", "descending": True},
        "audit_log": [],
        "_parsed_resumes": [],
        "_parsed_lookup": {},        # NEW: fast lookup by candidate key
        "_filtered_cache": [],       # NEW: cache visible candidates after filters
        "_last_rank_count": 0,       # NEW: lightweight audit/debug
        "_current_screen": "upload", # Aniya Stanford UI UPDATE: supports upload/results/detail views
        "_question_cache": {},       # Aniya Stanford PERFORMANCE UPDATE: cache generated interview questions
    }


# -----------------------------------------------------
# Aniya Stanford
# Define recruiter dashboard workflow
# CHANGED:
# - Added parsed resume lookup cache.
# - Added filtered cache.
# - Kept ranking/filtering separate so UI does not rerun heavy work unnecessarily.
# -----------------------------------------------------
def init_recruiter_dashboard(job_description: str = "", top_n: int = 10) -> Dict[str, Any]:
    state = _dash_defaults()
    state["job_description"] = _safe_str(job_description)
    state["filters"]["show_only_top_n"] = int(top_n)
    _log(state, "init", {"top_n": int(top_n), "has_job_description": bool(state["job_description"])})
    return state


def ingest_candidates(
    state: Dict[str, Any],
    parsed_resumes: Optional[List[Dict[str, Any]]] = None,
    cell1_results: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    if parsed_resumes is None:
        parsed_resumes = []

    if (not parsed_resumes) and (cell1_results is not None):
        parsed_resumes = convert_cell1_results_to_parsed(cell1_results)

    state["_parsed_resumes"] = parsed_resumes

    # NEW:
    # - Build fast lookup once after ingest.
    # - This avoids scanning the full list every time a candidate is selected.
    parsed_lookup: Dict[str, Dict[str, Any]] = {}
    for resume in parsed_resumes:
        key = _candidate_key(resume)
        if key:
            parsed_lookup[key] = resume
    state["_parsed_lookup"] = parsed_lookup

    _log(state, "ingest_candidates", {"count": len(parsed_resumes)})
    return state


def run_ranking(state: Dict[str, Any]) -> Dict[str, Any]:
    jd = _safe_str(state.get("job_description", ""))
    if not jd:
        raise ValueError("job_description is required. Set state['job_description'] first.")

    parsed_resumes = state.get("_parsed_resumes", []) or []
    if not parsed_resumes:
        state["ranked_candidates"] = []
        state["_filtered_cache"] = []
        _log(state, "rank", {"count": 0, "note": "no candidates"})
        return state

    # CHANGED:
    # - Rank once and store.
    # - Do not rerank inside filter/list/detail view.
    ranked = rank_candidates(job_description=jd, parsed_resumes=parsed_resumes, top_n=9999)
    state["ranked_candidates"] = ranked
    state["_last_rank_count"] = len(ranked)
    state["_filtered_cache"] = []  # invalidate filter cache after rerank

    model_name = "unknown"
    if ranked:
        model_name = "tfidf" if ranked[0].get("used_tfidf_fallback") else "embeddings"

    _log(state, "rank", {"count": len(ranked), "model": model_name})
    return state


def apply_filters(state: Dict[str, Any]) -> List[Dict[str, Any]]:
    ranked = list(state.get("ranked_candidates", []) or [])
    f = state.get("filters", {}) or {}

    min_score = float(f.get("min_score", 0.0))
    require_email = bool(f.get("require_email", False))
    exclude_missing_sections = set(f.get("exclude_missing_sections", []) or [])
    top_n = int(f.get("show_only_top_n", 10))

    out: List[Dict[str, Any]] = []
    for c in ranked:
        score = float(c.get("overall_score", 0.0) or 0.0)
        if score < min_score:
            continue

        if require_email and not _safe_str(c.get("email", "")):
            continue

        missing = set(c.get("missing_sections", []) or [])
        if exclude_missing_sections and (missing & exclude_missing_sections):
            continue

        out.append(c)

    out = out[:max(0, top_n)]
    state["_filtered_cache"] = out  # NEW: cache the current visible list
    _log(
        state,
        "filter",
        {
            "min_score": min_score,
            "require_email": require_email,
            "exclude_missing_sections": list(exclude_missing_sections),
            "returned": len(out),
        },
    )
    return out


def select_candidate(state: Dict[str, Any], selector: str) -> Dict[str, Any]:
    selector = _safe_str(selector).lower()
    ranked = state.get("ranked_candidates", []) or []

    chosen = None
    for c in ranked:
        email = _safe_str(c.get("email", "")).lower()
        name = _safe_str(c.get("full_name", "")).lower()
        if selector and (selector == email or selector == name):
            chosen = c
            break

    state["selected_candidate"] = chosen
    _log(state, "select_candidate", {"selector": selector, "found": bool(chosen)})
    return state


def get_selected_candidate_parsed_resume(state: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    # NEW:
    # - Maps ranked candidate back to parsed resume from Cell 1.
    # - Needed for Cell 4 interview question generation.
    selected = state.get("selected_candidate")
    if not selected:
        return None
    key = _candidate_key(selected)
    return state.get("_parsed_lookup", {}).get(key)


def candidate_profile(candidate: Dict[str, Any]) -> Dict[str, Any]:
    ss = candidate.get("section_scores", {}) or {}
    missing = candidate.get("missing_sections", []) or []
    weights_used = candidate.get("weights_used", {}) or {}
    top_sections = candidate.get("top_sections", []) or []

    return {
        "full_name": candidate.get("full_name", ""),
        "email": candidate.get("email", ""),
        "phone_number": candidate.get("phone_number", ""),
        "overall_score": candidate.get("overall_score", 0.0),
        "reason_summary": candidate.get("reason_summary", ""),
        "extraction_mode": candidate.get("extraction_mode", ""),
        "char_count": candidate.get("char_count", 0),
        "missing_sections": missing,
        "weights_used": weights_used,
        "section_scores": ss,
        "top_sections": top_sections,
        "flags": {
            "used_tfidf_fallback": bool(candidate.get("used_tfidf_fallback", False)),
            "quality_penalty_applied": float(candidate.get("quality_penalty_applied", 0.0) or 0.0),
        },
    }


def export_shortlist(state: Dict[str, Any]) -> List[Dict[str, Any]]:
    filtered = apply_filters(state)

    shortlist: List[Dict[str, Any]] = []
    for c in filtered:
        shortlist.append({
            "rank": c.get("rank"),
            "full_name": c.get("full_name", ""),
            "email": c.get("email", ""),
            "overall_score": c.get("overall_score", 0.0),
            "reason_summary": c.get("reason_summary", ""),
            "missing_sections": c.get("missing_sections", []),
            "extraction_mode": c.get("extraction_mode", ""),
        })

    _log(state, "export_shortlist", {"count": len(shortlist)})
    return shortlist


def recruiter_dashboard_run(
    job_description: str,
    parsed_resumes: Optional[List[Dict[str, Any]]] = None,
    cell1_results: Optional[List[Dict[str, Any]]] = None,
    top_n: int = 10,
    min_score: float = 0.0,
    require_email: bool = False,
    exclude_missing_sections: Optional[List[str]] = None,
) -> Dict[str, Any]:
    state = init_recruiter_dashboard(job_description=job_description, top_n=top_n)
    state["filters"]["min_score"] = float(min_score)
    state["filters"]["require_email"] = bool(require_email)
    state["filters"]["exclude_missing_sections"] = exclude_missing_sections or []

    ingest_candidates(state, parsed_resumes=parsed_resumes, cell1_results=cell1_results)
    run_ranking(state)
    visible = apply_filters(state)

    print("\n" + "=" * 90)
    print("Recruiter Dashboard (MVP)")
    print("=" * 90)
    print(f"Candidates (ranked): {len(state.get('ranked_candidates', []))}")
    print(f"Candidates (visible): {len(visible)}")
    print(
        f"Filters: min_score={state['filters']['min_score']} | "
        f"require_email={state['filters']['require_email']} | "
        f"exclude_missing_sections={state['filters']['exclude_missing_sections']}"
    )
    print("-" * 90)

    for c in visible:
        print(
            f"[{c.get('rank')}] {c.get('full_name','')} | "
            f"score={c.get('overall_score', 0.0)} | "
            f"mode={c.get('extraction_mode','')} | "
            f"missing={len(c.get('missing_sections', []))}"
        )
        print(f"     why: {c.get('reason_summary','')}")
        if c.get("missing_sections"):
            print(f"     missing: {', '.join(c['missing_sections'])}")

    print("=" * 90 + "\n")
    return state


# -----------------------------------------------------
# James Sharman
# Implement resume upload UI
# CHANGED:
# - Fixed temp file handling.
# - Added JSON-safe preview.
# - Added fallback char count from _safe_text to avoid raw_text-only dependency.
# - Updated upload flow so file extension is preserved for PDF and DOCX parsing.
# -----------------------------------------------------
def _save_uploaded_resume(uploaded_file) -> str:
    original_name = getattr(uploaded_file, "name", "")
    ext = os.path.splitext(original_name)[1].lower()

    if ext not in [".pdf", ".docx"]:
        raise ValueError(f"Unsupported uploaded file type: {ext}")

    with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
        tmp.write(uploaded_file.getbuffer())
        return tmp.name


def _parse_uploaded_resumes(uploaded_files: List[Any]) -> List[Dict[str, Any]]:
    parsed_resumes: List[Dict[str, Any]] = []

    for f in uploaded_files:
        temp_path = _save_uploaded_resume(f)
        try:
            parsed = parse_resume_application(temp_path)

            if parsed is None:
                parsed = {
                    "full_name": "",
                    "email": "",
                    "phone_number": "",
                    "education": [],
                    "work_experience": [],
                    "skills": [],
                    "projects": [],
                    "relevant_coursework": [],
                    "raw_text": "",
                    "extraction_mode": "fail",
                }

            parsed["_source_file"] = getattr(f, "name", "uploaded_resume")
            parsed_resumes.append(parsed)

        finally:
            try:
                os.remove(temp_path)
            except Exception:
                pass

    return parsed_resumes


# -----------------------------------------------------
# Aniya Stanford UI UPDATE
# Global page styling to match wireframes
# -----------------------------------------------------
def _apply_wireframe_style() -> None:
    st.markdown(
        """
        <style>
        .stApp {
            background-color: #f5f7fb;
            color: #0f172a;
        }

        .block-container {
            padding-top: 1.75rem;
            padding-bottom: 2rem;
            max-width: 1150px;
        }

        h1, h2, h3, h4, h5, h6, p, label {
            color: #0f172a !important;
        }

        [data-testid="stHeader"],
        [data-testid="stToolbar"],
        #MainMenu,
        header {
            display: none !important;
            visibility: hidden !important;
            height: 0 !important;
        }

        .page-title {
            font-size: 3.4rem;
            font-weight: 800;
            color: #112a63 !important;
            line-height: 1.05;
            margin-bottom: 0.2rem;
        }

        .page-subtitle {
            font-size: 1.15rem;
            color: #64748b !important;
            margin-bottom: 2rem;
        }

        .step-circle {
            width: 46px;
            height: 46px;
            border-radius: 50%;
            background: #e8eefc;
            color: #2563eb !important;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: 800;
            font-size: 1.5rem;
            margin-top: 0.15rem;
        }

        .step-title {
            font-size: 1rem;
            font-weight: 800;
            color: #0f172a !important;
            margin-bottom: 0.15rem;
        }

        .step-subtitle {
            font-size: 0.95rem;
            color: #64748b !important;
            line-height: 1.25;
        }

        .step-divider {
            width: 1px;
            height: 36px;
            background: #dbe4f2;
            margin: 0 auto;
            margin-top: 0.4rem;
        }

        .section-title {
            font-size: 1.1rem;
            font-weight: 800;
            color: #112a63 !important;
            margin-bottom: 0.9rem;
        }

        .upload-dropzone {
            border: 1.8px dashed #cdd9ee;
            background: #f8fbff;
            border-radius: 18px;
            min-height: 205px;
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            text-align: center;
            padding: 1.5rem 1rem;
            margin-bottom: 1rem;
        }

        .upload-cloud {
            font-size: 2.1rem;
            color: #b9c6dd !important;
            margin-bottom: 0.75rem;
        }

        .upload-main {
            font-size: 1.08rem;
            font-weight: 700;
            color: #0f172a !important;
            margin-bottom: 0.25rem;
        }

        .upload-sub {
            font-size: 0.92rem;
            color: #64748b !important;
        }

        [data-testid="stFileUploader"] {
            width: 100%;
        }

        [data-testid="stFileUploader"] {
            width: 100%;
        }

        [data-testid="stFileUploader"] section {
            background: #f8fbff !important;
            border: 1.8px dashed #cdd9ee !important;
            border-radius: 18px !important;
            padding: 1.2rem !important;
        }

        [data-testid="stFileUploaderDropzone"] {
            background: transparent !important;
            border: none !important;
            min-height: 150px !important;
            display: flex !important;
            align-items: center !important;
            justify-content: center !important;
        }

        [data-testid="stFileUploaderDropzoneInstructions"] {
            display: block !important;
            text-align: center !important;
        }

        [data-testid="stFileUploaderDropzoneInstructions"] > div {
            color: #0f172a !important;
            font-weight: 700 !important;
            font-size: 1rem !important;
            text-align: center !important;
        }

        [data-testid="stFileUploader"] small {
            display: none !important;
        }

        [data-testid="stFileUploaderDropzone"] button {
            display: none !important;
        }

        [data-testid="stFileUploader"] > div:last-child button,
        [data-testid="stFileUploader"] button[kind] {
            background: #2563eb !important;
            color: white !important;
            border: none !important;
            border-radius: 12px !important;
            font-weight: 700 !important;
            padding: 0.65rem 1.25rem !important;
        }

        [data-testid="stFileUploaderDropzoneInstructions"] > div {
            font-size: 0 !important;
            line-height: 0 !important;
        }

        [data-testid="stFileUploaderDropzoneInstructions"] > div::after {
            content: "Browse files";
            display: block;
            font-size: 1rem;
            line-height: 1.4;
            font-weight: 700;
            color: #64748b;
            text-align: center;
            margin-top: 0.6rem;
        }

        [data-testid="stFileUploader"] button:hover {
            background: #1d4ed8 !important;
        }

        [data-testid="stFileUploader"] button span {
            color: white !important;
        }

        [data-testid="stFileUploader"] button svg {
            fill: white !important;
        }

        [data-testid="stFileUploaderFile"] * {
            color: #0f172a !important;
        }

        .stTextArea textarea {
            background-color: #ffffff !important;
            color: #0f172a !important;
            border: 1.5px solid #cbd5e1 !important;
            border-radius: 18px !important;
            padding: 1rem !important;
            font-size: 1rem !important;
            min-height: 330px !important;
            box-shadow: none !important;
        }

        .stTextArea textarea:focus {
            border-color: #93c5fd !important;
            box-shadow: 0 0 0 1px #93c5fd !important;
        }

        .stButton > button {
            background: #2563eb !important;
            color: white !important;
            border: none !important;
            border-radius: 14px !important;
            font-weight: 700 !important;
            min-height: 50px !important;
            box-shadow: 0 8px 18px rgba(37, 99, 235, 0.18) !important;
        }

        .stButton > button span,
        .stButton > button div,
        .stButton > button p {
            color: white !important;
        }

        .stButton > button:hover {
            background: #1d4ed8 !important;
            color: white !important;
        }

        .stButton > button span {
            color: white !important;
        }

        .footer-note {
            text-align: center;
            color: #64748b !important;
            font-size: 0.95rem;
            margin-top: 0.9rem;
        }

        .wireframe-rank-circle {
            width: 46px;
            height: 46px;
            border-radius: 50%;
            background: #e5e7eb;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: 800;
            color: #111827 !important;
        }

        .wireframe-score-circle {
            width: 54px;
            height: 54px;
            border-radius: 50%;
            background: #e5e7eb;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: 800;
            color: #111827 !important;
        }

        .wireframe-divider {
            border-bottom: 1px solid #d9e1ec;
            margin-top: 0.6rem;
            margin-bottom: 0.6rem;
        }

        .wireframe-small-muted {
            color: #64748b !important;
            font-size: 0.95rem;
        }

        .wireframe-detail-score-title {
            font-size: 1.6rem;
            font-weight: 800;
            color: #0f172a !important;
        }

        .stTextInput input {
            background-color: #ffffff !important;
            color: #0f172a !important;
            border: 1px solid #dbe4f0 !important;
            border-radius: 14px !important;
            box-shadow: none !important;
        }

        .stTextInput input::placeholder {
            color: #64748b !important;
            opacity: 1 !important;
        }

        .stTextInput input:focus {
            border-color: #93c5fd !important;
            box-shadow: 0 0 0 1px #93c5fd !important;
        }

        [data-testid="stDataFrame"] {
            border-radius: 14px !important;
            overflow: hidden !important;
        }

        /* Rankings page */
        .page-header-title {
            font-size: 3rem;
            font-weight: 800;
            color: #112a63 !important;
            margin-bottom: 0.15rem;
        }

        .page-header-subtitle {
            font-size: 1.05rem;
            color: #64748b !important;
            margin-bottom: 1.5rem;
        }

        .back-btn-wrap {
            margin-top: 0.3rem;
        }

        .rankings-card {
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-radius: 22px;
            padding: 1.1rem 1.2rem;
            box-shadow: 0 8px 24px rgba(15, 23, 42, 0.06);
            margin-top: 1rem;
        }

        .rankings-header {
            font-size: 0.95rem;
            font-weight: 800;
            color: #475569 !important;
            padding: 0.35rem 0.2rem 1rem 0.2rem;
        }

        .rankings-row {
            padding: 1rem 0.2rem;
            border-top: 1px solid #e5edf6;
        }

        .rank-badge {
            width: 54px;
            height: 54px;
            border-radius: 50%;
            background: #e5e7eb;
            color: #111827 !important;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: 800;
            font-size: 1.1rem;
        }

        .rank-badge.top-rank {
            background: #dbe7ff;
            color: #2563eb !important;
        }

        .candidate-name {
            font-size: 1.05rem;
            font-weight: 800;
            color: #0f172a !important;
            margin-bottom: 0.15rem;
        }

        .candidate-sub {
            font-size: 0.95rem;
            color: #64748b !important;
        }

        .score-ring {
            width: 62px;
            height: 62px;
            border-radius: 50%;
            background: #eef2f7;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: 800;
            color: #111827 !important;
            font-size: 1rem;
        }

        .fit-pill {
            display: inline-block;
            padding: 0.45rem 0.8rem;
            border-radius: 999px;
            font-size: 0.92rem;
            font-weight: 700;
        }

        .fit-pill.strong {
            background: #dcfce7;
            color: #166534 !important;
        }

        .fit-pill.moderate {
            background: #fef3c7;
            color: #92400e !important;
        }

        .fit-pill.low {
            background: #ffedd5;
            color: #c2410c !important;
        }

        .fit-pill.weak {
            background: #fee2e2;
            color: #b91c1c !important;
        }

        .search-note {
            color: #64748b !important;
            font-size: 0.95rem;
            text-align: right;
            padding-top: 0.35rem;
        }

        button[kind="secondary"] {
            color: white; !important;
            border-radius: 12px !important;
            min-height: 42px !important;
            font-weight: 700 !important;
            box-shadow: none !important;
        }

        /* Detail page */
        .detail-card {
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-radius: 22px;
            padding: 1.2rem 1.25rem;
            box-shadow: 0 8px 24px rgba(15, 23, 42, 0.06);
        }

        .detail-candidate-name {
            font-size: 1.75rem;
            font-weight: 800;
            color: #0f172a !important;
            line-height: 1.15;
        }

        .detail-muted {
            font-size: 0.95rem;
            color: #64748b !important;
            margin-top: 0.25rem;
        }

        .detail-score-circle {
            width: 92px;
            height: 92px;
            border-radius: 50%;
            background: #eef2f7;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: 800;
            font-size: 2rem;
            color: #111827 !important;
        }

        .detail-section-heading {
            font-size: 1.08rem;
            font-weight: 800;
            color: #112a63 !important;
            margin-bottom: 0.8rem;
        }

        .detail-divider {
            border-bottom: 1px solid #e5edf6;
            margin-top: 1rem;
            margin-bottom: 1rem;
        }

        .detail-chip-row {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 0.75rem;
            margin-bottom: 0.55rem;
        }

        .detail-chip {
            display: inline-block;
            background: #eef4ff;
            color: #1d4ed8 !important;
            padding: 0.45rem 0.75rem;
            border-radius: 999px;
            font-size: 0.92rem;
            font-weight: 700;
        }

        .detail-chip-score {
            color: #0f172a !important;
            font-weight: 800;
            font-size: 0.95rem;
        }

        .detail-warning-chip {
            display: inline-block;
            background: #fee2e2;
            color: #b91c1c !important;
            padding: 0.42rem 0.75rem;
            border-radius: 999px;
            font-size: 0.9rem;
            font-weight: 700;
            margin-right: 0.45rem;
            margin-bottom: 0.5rem;
        }

        .detail-tech-label {
            color: #475569 !important;
            font-size: 0.95rem;
            padding: 0.35rem 0;
        }

        .detail-tech-value {
            color: #0f172a !important;
            font-size: 0.95rem;
            font-weight: 700;
            text-align: right;
            padding: 0.35rem 0;
        }

        .detail-score-label {
            color: #0f172a !important;
            font-size: 0.95rem;
            font-weight: 700;
        }

        .detail-score-pct {
            color: #475569 !important;
            font-size: 0.92rem;
            font-weight: 700;
            text-align: right;
        }

        .detail-body-text {
            color: #0f172a !important;
            font-size: 0.98rem;
            line-height: 1.6;
        }

        .detail-highlight-box {
            background: #f8fbff;
            border: 1px solid #dbeafe;
            border-radius: 14px;
            padding: 0.85rem 1rem;
            color: #1e3a8a !important;
            margin-top: 0.8rem;
        }

        .question-item {
            color: #0f172a !important;
            font-size: 0.96rem;
            line-height: 1.5;
            margin-bottom: 0.55rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


# -----------------------------------------------------
# Aniya Stanford UI UPDATE
# Helper to convert score from 0-1 to wireframe-style whole number
# -----------------------------------------------------
def _score_to_percent(score: float) -> int:
    try:
        scaled = min(float(score) * 1.8, 1.0)
        return max(0, min(100, int(round(scaled * 100))))
    except Exception:
        return 0


# -----------------------------------------------------
# Aniya Stanford UI UPDATE
# Upload screen styled to match wireframe 1
#
# PERFORMANCE CHANGED:
# - Initial upload flow now does only parse -> rank -> save.
# - Interview question generation was removed from this first run.
# - Added timing logs for parse, rank, save, and total screening time.
# -----------------------------------------------------
def recruiter_upload_panel(state: Dict[str, Any]) -> Dict[str, Any]:
    st.markdown("<div class='page-title'>Smart Resume Screening</div>", unsafe_allow_html=True)
    st.markdown(
        "<div class='page-subtitle'>Upload resumes and compare them against a job description.</div>",
        unsafe_allow_html=True,
    )

    st.markdown("<div style='height: 0.8rem;'></div>", unsafe_allow_html=True)

    step1, step_div, step2 = st.columns([1.15, 0.08, 1.15])

    with step1:
        c1, t1 = st.columns([0.18, 0.82])
        with c1:
            st.markdown("<div class='step-circle'>1</div>", unsafe_allow_html=True)
        with t1:
            st.markdown("<div class='step-title'>1. Upload files</div>", unsafe_allow_html=True)
            st.markdown("<div class='step-subtitle'>Add multiple resumes to compare</div>", unsafe_allow_html=True)

    with step_div:
        st.markdown("<div class='step-divider'></div>", unsafe_allow_html=True)

    with step2:
        c2, t2 = st.columns([0.18, 0.82])
        with c2:
            st.markdown("<div class='step-circle'>2</div>", unsafe_allow_html=True)
        with t2:
            st.markdown("<div class='step-title'>2. Paste job description</div>", unsafe_allow_html=True)
            st.markdown("<div class='step-subtitle'>Provide the role details for screening</div>", unsafe_allow_html=True)

    st.markdown("<div style='height: 1rem;'></div>", unsafe_allow_html=True)

    left_col, right_col = st.columns(2, gap="large")

    with left_col:
        st.markdown("<div class='section-title'>Upload Resume Files</div>", unsafe_allow_html=True)

        uploaded_files = st.file_uploader(
        "Drag and drop PDF or DOCX files here",
        type=["pdf", "docx"],
        accept_multiple_files=True,
        )

    with right_col:
        st.markdown("<div class='section-title'>Job Description</div>", unsafe_allow_html=True)

        state["job_description"] = st.text_area(
            "Job Description",
            value=state.get("job_description", ""),
            height=330,
            label_visibility="collapsed",
        )

    st.markdown("<div style='height: 1rem;'></div>", unsafe_allow_html=True)

    run_col1, run_col2, run_col3 = st.columns([2.2, 1.3, 2.2])

    with run_col2:
        run_clicked = st.button("Run Screening →", use_container_width=True)

    st.markdown(
        "<div class='footer-note'>Accepted formats: PDF, DOCX &nbsp;&nbsp;•&nbsp;&nbsp; Upload multiple resumes to compare candidates.</div>",
        unsafe_allow_html=True,
    )

    if run_clicked:
        if not uploaded_files:
            st.warning("Please upload at least one PDF or DOCX resume.")
            return state

        if not _safe_str(state.get("job_description", "")):
            st.warning("Please enter a job description before running screening.")
            return state

        if run_clicked:
            if not uploaded_files:
                st.warning("Please upload at least one PDF or DOCX resume.")
                return state

            if not _safe_str(state.get("job_description", "")):
                st.warning("Please enter a job description before running screening.")
                return state

            progress_text = st.empty()
            progress_bar = st.progress(0)

            progress_text.text("Starting screening...")
            start_total = time.time()

            progress_text.text("Parsing resumes...")
            progress_bar.progress(20)
            start_parse = time.time()
            parsed_resumes = _parse_uploaded_resumes(uploaded_files)
            parse_time = time.time() - start_parse

            progress_text.text("Ranking candidates...")
            progress_bar.progress(55)
            start_rank = time.time()
            ingest_candidates(state, parsed_resumes=parsed_resumes)
            run_ranking(state)
            rank_time = time.time() - start_rank

            progress_text.text("Saving results...")
            progress_bar.progress(80)

            # -----------------------------------------------------
            # Aniya Stanford
            # Storage and persistence integration for dashboard flow
            #
            # PERFORMANCE CHANGED:
            # - Save only parsed resumes and ranked candidates here.
            # - Do not generate interview questions during initial upload.
            # -----------------------------------------------------
            start_save = time.time()
            conn = get_db_connection()

            try:
                resume_id_lookup: Dict[str, int] = {}

                for parsed_resume in parsed_resumes:
                    resume_id = insert_parsed_resume(conn, parsed_resume)

                    email_key = (parsed_resume.get("email", "") or "").strip().lower()
                    name_key = (parsed_resume.get("full_name", "") or "").strip().lower()

                    if email_key:
                        resume_id_lookup[email_key] = resume_id
                    elif name_key:
                        resume_id_lookup[name_key] = resume_id

                ranked_candidates = state.get("ranked_candidates", []) or []
                store_ranked_candidates(
                    conn=conn,
                    ranked_candidates=ranked_candidates,
                    job_description=state.get("job_description", ""),
                    resume_id_lookup=resume_id_lookup,
                )

            finally:
                close_db_connection(conn)

            save_time = time.time() - start_save
            total_time = time.time() - start_total

            progress_text.text("Finalizing...")
            progress_bar.progress(100)

            # -----------------------------------------------------
            # Aniya Stanford PERFORMANCE UPDATE
            # Lightweight timing logs for performance visibility
            # -----------------------------------------------------
            print(f"Parse time: {parse_time:.2f}s")
            print(f"Rank time: {rank_time:.2f}s")
            print(f"Save time: {save_time:.2f}s")
            print(f"Total screening time: {total_time:.2f}s")

            _log(
                state,
                "screening_timing",
                {
                    "parse_time_sec": round(parse_time, 2),
                    "rank_time_sec": round(rank_time, 2),
                    "save_time_sec": round(save_time, 2),
                    "total_time_sec": round(total_time, 2),
                    "resume_count": len(parsed_resumes),
                },
            )

            # Aniya Stanford UI UPDATE:
            # - Move directly to results wireframe when screening finishes.
            state["_current_screen"] = "results"

            progress_bar.empty()
            progress_text.empty()

            st.success(
                f"Screening complete. Parsed {len(parsed_resumes)} resume(s) and saved results to the database."
            )

            # Aniya Stanford UI UPDATE:
            # - Force immediate screen transition after upload + ranking.
            st.rerun()

    return state

# -----------------------------------------------------
# Neal Valdez
# Implement candidate ranking list view
# CHANGED:
# - Fixed export to real JSON.
# - Fixed section score display by turning dict into rows.
# - Reused cached workflow functions instead of recomputing everything in the UI.
#
# Aniya Stanford UI UPDATE:
# - Redesigned results screen to match wireframe 2
# - Added table-style ranking layout with search + circles + detail buttons
# -----------------------------------------------------
def recruiter_candidate_ranking_list_view(state: Dict[str, Any]) -> None:
    ranked = state.get("ranked_candidates", []) or []
    if not ranked:
        st.info("No ranked candidates yet. Upload resumes and run screening first.")
        return

    top_left, top_right = st.columns([1, 11], vertical_alignment="top")

    with top_left:
        st.markdown("<div class='back-btn-wrap'>", unsafe_allow_html=True)
        if st.button("←", key="back_to_upload_results"):
            state["_current_screen"] = "upload"
            st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)

    with top_right:
        st.markdown("<div class='page-header-title'>Candidate Rankings</div>", unsafe_allow_html=True)
        st.markdown(
            "<div class='page-header-subtitle'>Review ranked candidates and open individual details.</div>",
            unsafe_allow_html=True,
        )

    search_col, info_col = st.columns([4.2, 1.3], vertical_alignment="center")

    with search_col:
        q = st.text_input(
            "Search candidates...",
            value="",
            key="candidate_search",
            label_visibility="collapsed",
            placeholder="Search by name, email, or resume file",
        ).strip().lower()

    visible = list(ranked)

    def _sort_val(c: Dict[str, Any]):
        k = state["sort"]["key"]
        v = c.get(k)
        if v is None:
            return "" if k in ("full_name", "extraction_mode") else -1e9
        if k in ("full_name", "extraction_mode"):
            return str(v).lower()
        try:
            return float(v)
        except Exception:
            return str(v).lower()

    visible = sorted(visible, key=_sort_val, reverse=bool(state["sort"]["descending"]))

    if q:
        visible = [
            c for c in visible
            if q in _safe_str(c.get("full_name", "")).lower()
            or q in _safe_str(c.get("email", "")).lower()
            or q in _safe_str(c.get("_source_file", "")).lower()
        ]

    with info_col:
        st.markdown(
            f"<div class='search-note'>{len(visible)} candidate(s)</div>",
            unsafe_allow_html=True,
        )

    if not visible:
        st.warning("No candidates match current filters/search.")
        return


    header_cols = st.columns([1.0, 3.8, 1.5, 1.6, 1.7], vertical_alignment="center")
    header_cols[0].markdown("<div class='rankings-header'>Rank</div>", unsafe_allow_html=True)
    header_cols[1].markdown("<div class='rankings-header'>Candidate / Resume</div>", unsafe_allow_html=True)
    header_cols[2].markdown("<div class='rankings-header'>Score</div>", unsafe_allow_html=True)
    header_cols[3].markdown("<div class='rankings-header'>Fit</div>", unsafe_allow_html=True)
    header_cols[4].markdown("<div class='rankings-header'>Details</div>", unsafe_allow_html=True)

    for idx, c in enumerate(visible):
        row_cols = st.columns([1.0, 3.8, 1.5, 1.6, 1.7], vertical_alignment="center")

        score_percent = _score_to_percent(float(c.get("overall_score", 0.0) or 0.0))
        resume_label = _safe_str(c.get("_source_file", "")) or _safe_str(c.get("full_name", "Unknown"))
        display_name = _safe_str(c.get("full_name", ""))
        email = _safe_str(c.get("email", ""))

        if score_percent >= 70:
            fit_class, fit_text = "strong", "Strong Match"
        elif score_percent >= 40:
            fit_class, fit_text = "moderate", "Moderate Match"
        elif score_percent >= 20:
            fit_class, fit_text = "low", "Low Match"
        else:
            fit_class, fit_text = "weak", "Weak Match"

        with row_cols[0]:
            badge_class = "rank-badge top-rank" if idx == 0 else "rank-badge"
            st.markdown(
                f"<div class='rankings-row'><div class='{badge_class}'>{c.get('rank', '-')}</div></div>",
                unsafe_allow_html=True,
            )

        with row_cols[1]:
            sub_line = display_name if display_name and resume_label != display_name else email
            st.markdown(
                f"""
                <div class='rankings-row'>
                    <div class='candidate-name'>{resume_label}</div>
                    <div class='candidate-sub'>{sub_line}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        with row_cols[2]:
            st.markdown(
                f"<div class='rankings-row'><div class='score-ring'>{score_percent}</div></div>",
                unsafe_allow_html=True,
            )

        with row_cols[3]:
            st.markdown(
                f"<div class='rankings-row'><span class='fit-pill {fit_class}'>{fit_text}</span></div>",
                unsafe_allow_html=True,
            )

        with row_cols[4]:
            detail_key = f"detail_{_candidate_key(c)}_{c.get('rank', '')}"
            st.markdown("<div class='rankings-row'>", unsafe_allow_html=True)
            if st.button("View Detail", key=detail_key, use_container_width=True, type="secondary"):
                selector = c.get("email") or c.get("full_name") or ""
                select_candidate(state, selector)
                state["_selected_parsed_resume"] = state.get("_parsed_lookup", {}).get(_candidate_key(c))
                state["_current_screen"] = "detail"
                st.rerun()
            st.markdown("</div>", unsafe_allow_html=True)




# -----------------------------------------------------
# Ada Guo
# Implement candidate detail view
# CHANGED:
# - Added better tables for section scores and weights.
# - Added optional interview questions panel using Cell 4.
#
# Aniya Stanford UI UPDATE:
# - Redesigned detail screen to match wireframe 3
# - Added back button and larger score display
#
# PERFORMANCE CHANGED:
# - Interview questions are no longer generated automatically on page load.
# - Added button-based generation only when the recruiter requests it.
# - Added question caching so rerenders do not repeat heavy work.
# - Added timing log for question generation.
# -----------------------------------------------------
def recruiter_candidate_detail_view(state: Dict[str, Any]) -> None:
    candidate = state.get("selected_candidate")

    if not candidate:
        st.info("No candidate selected.")
        return

    profile = candidate_profile(candidate)
    parsed_resume = state.get("_selected_parsed_resume")
    if parsed_resume is None:
        parsed_resume = get_selected_candidate_parsed_resume(state)

    top_left, top_right = st.columns([1, 10], vertical_alignment="top")
    with top_left:
        if st.button("←", key="back_to_results_detail"):
            state["_current_screen"] = "results"
            st.rerun()

    with top_right:
        st.markdown("<div class='page-header-title'>Candidate Details</div>", unsafe_allow_html=True)
        st.markdown(
            "<div class='page-header-subtitle'>Review match strength, explanation, and interview questions.</div>",
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height: 0.4rem;'></div>", unsafe_allow_html=True)

    file_label = ""
    if parsed_resume:
        file_label = _safe_str(parsed_resume.get("_source_file", ""))

    score_percent = _score_to_percent(profile["overall_score"])

    left_col, right_col = st.columns([1.1, 1.35], gap="large")

    with left_col:
        
        st.markdown(
            f"<div class='detail-candidate-name'>{profile['full_name'] or 'Unknown Candidate'}</div>",
            unsafe_allow_html=True,
        )

        if file_label:
            st.markdown(f"<div class='detail-muted'>{file_label}</div>", unsafe_allow_html=True)
        elif profile["email"]:
            st.markdown(f"<div class='detail-muted'>{profile['email']}</div>", unsafe_allow_html=True)

        st.markdown("<div style='height: 1rem;'></div>", unsafe_allow_html=True)

        score_cols = st.columns([1, 2.1], vertical_alignment="center")
        with score_cols[0]:
            st.markdown(
                f"<div class='detail-score-circle'>{score_percent}</div>",
                unsafe_allow_html=True,
            )
        with score_cols[1]:
            st.markdown("<div class='detail-section-heading'>Overall Match Score</div>", unsafe_allow_html=True)

            if score_percent >= 70:
                fit_class, fit_text = "strong", "Strong Match"
            elif score_percent >= 40:
                fit_class, fit_text = "moderate", "Moderate Match"
            elif score_percent >= 20:
                fit_class, fit_text = "low", "Low Match"
            else:
                fit_class, fit_text = "weak", "Weak Match"

            st.markdown(
                f"<span class='fit-pill {fit_class}'>{fit_text}</span>",
                unsafe_allow_html=True,
            )

        st.markdown("<div class='detail-divider'></div>", unsafe_allow_html=True)

        st.markdown("<div class='detail-section-heading'>Top Matching Sections</div>", unsafe_allow_html=True)
        if profile["top_sections"]:
            for section, score in profile["top_sections"][:3]:
                st.markdown(
                    f"<div class='detail-chip-row'><span class='detail-chip'>{section.replace('_', ' ').title()}</span><span class='detail-chip-score'>{_score_to_percent(score)}%</span></div>",
                    unsafe_allow_html=True,
                )
        else:
            st.write("No top matching sections available.")

        st.markdown("<div class='detail-divider'></div>", unsafe_allow_html=True)

        st.markdown("<div class='detail-section-heading'>Missing / Weak Areas</div>", unsafe_allow_html=True)
        if profile["missing_sections"]:
            for section in profile["missing_sections"]:
                st.markdown(
                    f"<div class='detail-warning-chip'>{section.replace('_', ' ').title()}</div>",
                    unsafe_allow_html=True,
                )
        else:
            st.write("No major weak areas detected.")

        st.markdown("<div class='detail-divider'></div>", unsafe_allow_html=True)

        st.markdown("<div class='detail-section-heading'>Technical Details</div>", unsafe_allow_html=True)

        tech_rows = [
            ("Extraction Mode", profile["extraction_mode"]),
            ("Character Count", profile["char_count"]),
            ("Used TF-IDF Fallback", profile["flags"]["used_tfidf_fallback"]),
            ("Quality Penalty Applied", profile["flags"]["quality_penalty_applied"]),
        ]

        for label, value in tech_rows:
            tech_left, tech_right = st.columns([1.6, 1], vertical_alignment="center")
            with tech_left:
                st.markdown(f"<div class='detail-tech-label'>{label}</div>", unsafe_allow_html=True)
            with tech_right:
                st.markdown(f"<div class='detail-tech-value'>{value}</div>", unsafe_allow_html=True)

        

    with right_col:
        
        st.markdown("<div class='detail-section-heading'>Score Breakdown</div>", unsafe_allow_html=True)

        section_scores = profile["section_scores"] or {}
        if section_scores:
            for section, score in section_scores.items():
                pct = _score_to_percent(score)
                row_left, row_mid, row_right = st.columns([2.4, 2.8, 0.7], vertical_alignment="center")
                with row_left:
                    st.markdown(
                        f"<div class='detail-score-label'>{section.replace('_', ' ').title()}</div>",
                        unsafe_allow_html=True,
                    )
                with row_mid:
                    st.progress(max(0, min(100, pct)) / 100)
                with row_right:
                    st.markdown(f"<div class='detail-score-pct'>{pct}%</div>", unsafe_allow_html=True)
        else:
            st.write("No section score breakdown available.")

        st.markdown("<div class='detail-divider'></div>", unsafe_allow_html=True)

        st.markdown("<div class='detail-section-heading'>Explanation</div>", unsafe_allow_html=True)

        summary = profile["reason_summary"] or ""
        summary = re.sub(r"\b\w+=\d*\.?\d+\b,?\s*", "", summary).strip(" ,")

        if summary:
            st.markdown(f"<div class='detail-body-text'>{summary}</div>", unsafe_allow_html=True)

        if profile["top_sections"]:
            strongest = [
                section.replace("_", " ").title()
                for section, _ in profile["top_sections"][:2]
            ]
            st.markdown(
                f"<div class='detail-highlight-box'>Strongest alignment in <b>{', '.join(strongest)}</b>.</div>",
                unsafe_allow_html=True,
            )

        st.markdown("<div class='detail-divider'></div>", unsafe_allow_html=True)

        st.markdown("<div class='detail-section-heading'>Interview Questions</div>", unsafe_allow_html=True)

        if parsed_resume is None:
            st.write("Interview questions could not be generated for this candidate.")
            return

        cache_key = _question_cache_key(candidate, state.get("job_description", ""))
        question_cache = state.setdefault("_question_cache", {})
        questions_out = question_cache.get(cache_key)


    # -----------------------------------------------------
    # Aniya Stanford PERFORMANCE UPDATE
    # - Generate only when the recruiter clicks the button.
    # -----------------------------------------------------
        if st.button(
            "Generate Interview Questions",
            key=f"gen_q_{_candidate_key(candidate)}_{profile['full_name']}_{file_label}",
            use_container_width=True,
            type="primary",
        ):
            start_questions = time.time()
            with st.spinner("Preparing interview questions..."):
                questions_out = generate_recruiter_ready_questions(
                    parsed_resume=parsed_resume,
                    job_description=state.get("job_description", "")
                )
            question_time = time.time() - start_questions

            print(f"Interview question generation time: {question_time:.2f}s")

            _log(
                state,
                "question_generation_timing",
                {
                    "candidate": profile["full_name"],
                    "candidate_key": _candidate_key(candidate),
                    "question_time_sec": round(question_time, 2),
                },
            )

            if questions_out:
                question_cache[cache_key] = questions_out

        if not questions_out:
            st.markdown(
                "<div class='detail-muted'>Click the button above to generate interview questions.</div>",
                unsafe_allow_html=True,
            )
            st.markdown("</div>", unsafe_allow_html=True)
            return

        reviewed = questions_out.get("reviewed_questions", {})

        question_list: List[str] = []
        for section_key in [
            "technical_questions",
            "skill_questions",
            "general_questions",
            "non_technical_questions",
            "other_questions",
        ]:
            items = reviewed.get(section_key, []) or []
            for q in items:
                question_list.append(q)

        if question_list:
            for q in question_list:
                st.markdown(f"<div class='question-item'>• {q}</div>", unsafe_allow_html=True)
        else:
            st.write("No interview questions available.")

        st.markdown("</div>", unsafe_allow_html=True)

    


# -----------------------------------------------------
# Terrence Wesh
# Usability review support and UI testing inputs
# CHANGED:
# - Fixed syntax, indentation, variable name, and print issues.
# - Returns a structured report instead of printing broken partial logic.
# -----------------------------------------------------
def run_ui_usability_checks(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Run simple UI usability checks for validation and testing.
    """
    print("\n--- UI Usability Review ---")
    ranked = state.get("ranked_candidates", []) or []

    if not ranked:
        print("No candidates ranked.")
        return {
            "status": "no_candidates",
            "ranked_count": 0,
            "filtered_count": 0,
            "missing_field_flags": [],
            "selection_ok": False,
        }

    print(f"Total candidates ranked: {len(ranked)}")

    required_fields = [
        "full_name",
        "email",
        "phone_number",
        "overall_score",
        "reason_summary",
        "missing_sections",
        "extraction_mode",
    ]

    missing_field_flags: List[Dict[str, Any]] = []

    for i, candidate in enumerate(ranked[:3]):
        print(f"\nCandidate {i + 1}: {candidate.get('full_name', 'Unknown')}")
        for field in required_fields:
            if field == "missing_sections":
                if field not in candidate:
                    print(f"Missing field: {field}")
                    missing_field_flags.append({"candidate": candidate.get("full_name", ""), "field": field})
                else:
                    print(f"{field} OK")
                continue

            if field not in candidate or candidate[field] in [None, ""]:
                print(f"Missing field: {field}")
                missing_field_flags.append({"candidate": candidate.get("full_name", ""), "field": field})
            else:
                print(f"{field} OK")

    filtered_candidates = apply_filters(state)

    print("\n--- Filter Test Results ---")
    print(f"Total candidates filtered: {len(filtered_candidates)}")

    selection_ok = False
    if filtered_candidates:
        test_name = filtered_candidates[0].get("full_name", "")
        select_candidate(state, test_name)

        if state.get("selected_candidate"):
            print(f"Candidate selected successfully: '{test_name}'")
            selection_ok = True
        else:
            print("No candidate selected.")

    print("\nUI usability checks complete.\n")

    return {
        "status": "ok",
        "ranked_count": len(ranked),
        "filtered_count": len(filtered_candidates),
        "missing_field_flags": missing_field_flags,
        "selection_ok": selection_ok,
    }


def display_simple_ui(state: Dict[str, Any]) -> None:
    """
    Console summary view for quick readability/layout testing without Streamlit.
    """
    visible = apply_filters(state)

    print("\n--- Recruiter UI Summary ---")
    print(f"Visible candidates: {len(visible)}")
    print("-" * 60)

    for c in visible[:5]:
        print(f"[{c.get('rank')}] {c.get('full_name', '')} | score={c.get('overall_score', 0.0)}")
        print(f"reason: {c.get('reason_summary', '')}")
        print("-" * 60)


# -----------------------------------------------------
# Optional full page renderer
# NEW:
# - One function to render the full dashboard in Streamlit.
# - Keeps the app organized and prevents scattered UI calls.
#
# Aniya Stanford UI UPDATE:
# - Renders three main screens:
#   1) upload
#   2) results
#   3) detail
# -----------------------------------------------------
def render_recruiter_dashboard_page(state: Dict[str, Any]) -> Dict[str, Any]:
    _apply_wireframe_style()

    current_screen = state.get("_current_screen", "upload")

    if current_screen == "upload":
        recruiter_upload_panel(state)
    elif current_screen == "results":
        recruiter_candidate_ranking_list_view(state)
    elif current_screen == "detail":
        recruiter_candidate_detail_view(state)
    else:
        recruiter_upload_panel(state)

    return state

