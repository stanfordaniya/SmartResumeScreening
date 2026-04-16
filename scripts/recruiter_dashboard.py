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
            background-color: white;
            color: black;
        }

        .block-container {
            padding-top: 1.0rem;
            padding-bottom: 2rem;
            max-width: 1050px;
        }

        /* FIX: removed div, span (was overriding Streamlit internals) */
        h1, h2, h3, h4, h5, h6, p, label {
            color: black !important;
        }

        .wireframe-card {
            background: #f1f1f1;
            border-radius: 14px;
            padding: 20px;
            border: 1px solid #e3e3e3;
        }

        .wireframe-upload-box {
            background: #e9e9e9;
            border-radius: 14px;
            padding: 24px;
            border: 1px solid #d8d8d8;
            text-align: center;
            margin-bottom: 18px;
        }

        .wireframe-rank-circle {
            width: 42px;
            height: 42px;
            border-radius: 50%;
            background: #dddddd;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: 700;
            margin-top: 4px;
        }

        .wireframe-score-circle {
            width: 52px;
            height: 52px;
            border-radius: 50%;
            background: #dddddd;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: 700;
            margin-top: 2px;
        }

        .wireframe-header-row {
            background: #e5e5e5;
            padding: 10px 12px;
            border-radius: 6px;
            font-weight: 700;
            margin-top: 12px;
            margin-bottom: 8px;
        }

        .wireframe-divider {
            border-bottom: 1px solid #d9d9d9;
            margin-top: 8px;
            margin-bottom: 8px;
        }

        .wireframe-detail-score-title {
            font-size: 1.75rem;
            font-weight: 700;
            margin-top: 6px;
        }

        .wireframe-small-muted {
            color: #444444 !important;
            font-size: 0.95rem;
        }

        .stTextInput > div > div > input,
        .stTextArea textarea {
            background-color: #f5f5f5 !important;
            color: black !important;
            border: 1px solid #d8d8d8 !important;
        }

        .stButton button {
            background-color: #dddddd !important;
            color: black !important;
            border: 1px solid #cfcfcf !important;
            border-radius: 8px !important;
            font-weight: 600 !important;
        }

        .stDownloadButton button {
            background-color: #dddddd !important;
            color: black !important;
            border: 1px solid #cfcfcf !important;
            border-radius: 8px !important;
            font-weight: 600 !important;
        }

        /* File uploader styling */
        [data-testid="stFileUploader"] {
            background: transparent !important;
        }

        [data-testid="stFileUploader"] section {
            background: #e9e9e9 !important;
            border: 1px dashed #cfcfcf !important;
            border-radius: 12px !important;
            padding: 12px !important;
        }

        [data-testid="stFileUploader"] section * {
            color: black !important;
        }

        [data-testid="stFileUploaderDropzone"] {
            background: #e9e9e9 !important;
            border: 1px dashed #cfcfcf !important;
            border-radius: 12px !important;
        }

        [data-testid="stFileUploaderDropzone"] * {
            color: black !important;
        }

        [data-testid="stFileUploaderDropzoneInstructions"] {
            color: black !important;
        }

        [data-testid="stFileUploaderDropzone"] button {
            background: #efefef !important;
            color: black !important;
            border: 1px solid #c2c2c2 !important;
        }

        /* FIX: only restore uploader arrows */
        [data-testid="stFileUploader"] button svg {
         fill: black !important;
        }

        /* Fix uploaded file names / page count / helper text showing white */
        [data-testid="stFileUploader"] small,
        [data-testid="stFileUploader"] span,
        [data-testid="stFileUploader"] p,
        [data-testid="stFileUploader"] label,
        [data-testid="stFileUploaderFile"] *,
        [data-testid="stFileUploaderDropzone"] span,
        [data-testid="stFileUploaderDropzone"] small,
        [data-testid="stFileUploader"] button span,
        [data-testid="stFileUploader"] div[role="button"] span {
            color: black !important;
        }

        /* Hide Streamlit header (black bar fix) */
        [data-testid="stHeader"] {
            display: none !important;
        }

        [data-testid="stToolbar"] {
            display: none !important;
        }

        #MainMenu {
            visibility: hidden !important;
        }

        header {
            visibility: hidden !important;
            height: 0px !important;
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
        return max(0, min(100, int(round(float(score) * 100))))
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
    st.markdown("<h1 style='text-align:center;'>Smart Resume Screening</h1>", unsafe_allow_html=True)
    st.markdown("<div style='height: 10px;'></div>", unsafe_allow_html=True)

    left, center, right = st.columns([1, 2.8, 1])

    with center:
        st.markdown("<h3>Upload Resume Files</h3>", unsafe_allow_html=True)

        
        uploaded_files = st.file_uploader(
            "Drag and drop PDFs or DOCX files or Browse",
            type=["pdf", "docx"],
            accept_multiple_files=True,
            key="resume_uploader",
        )
        

        st.markdown("<h3>Job Description</h3>", unsafe_allow_html=True)
        state["job_description"] = st.text_area(
            "Job Description",
            value=state.get("job_description", ""),
            height=180,
            help="Paste the target job description here before ranking.",
            label_visibility="collapsed",
            key="job_description_input",
        )

        st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)

        run_col1, run_col2, run_col3 = st.columns([1.2, 1.1, 1.2])
        with run_col2:
            run_clicked = st.button("Run Screening", width="stretch")

        if run_clicked:
            if not uploaded_files:
                st.warning("Please upload at least one PDF or DOCX resume.")
                return state

            if not _safe_str(state.get("job_description", "")):
                st.warning("Please enter a job description before running screening.")
                return state

            with st.spinner("Parsing, ranking, and saving resumes..."):
                start_total = time.time()

                start_parse = time.time()
                parsed_resumes = _parse_uploaded_resumes(uploaded_files)
                parse_time = time.time() - start_parse

                start_rank = time.time()
                ingest_candidates(state, parsed_resumes=parsed_resumes)
                run_ranking(state)
                rank_time = time.time() - start_rank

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

                    # Store parsed resumes
                    for parsed_resume in parsed_resumes:
                        resume_id = insert_parsed_resume(conn, parsed_resume)

                        email_key = (parsed_resume.get("email", "") or "").strip().lower()
                        name_key = (parsed_resume.get("full_name", "") or "").strip().lower()

                        if email_key:
                            resume_id_lookup[email_key] = resume_id
                        elif name_key:
                            resume_id_lookup[name_key] = resume_id

                    # Store ranked candidates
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

            st.success(f"Screening complete. Parsed {len(parsed_resumes)} resume(s) and saved results to the database.")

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

    top_left, top_right = st.columns([1, 11], vertical_alignment="center")
    with top_left:
        if st.button("←", key="back_to_upload_results"):
            state["_current_screen"] = "upload"
            st.rerun()

    with top_right:
        st.markdown("<div style='height:10px;'></div>", unsafe_allow_html=True)

    visible = state.get("ranked_candidates", [])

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

    q = st.text_input("Search candidates...", value="", key="candidate_search").strip().lower()
    if q:
        visible = [
            c for c in visible
            if q in _safe_str(c.get("full_name", "")).lower()
            or q in _safe_str(c.get("email", "")).lower()
            or q in _safe_str(c.get("_source_file", "")).lower()
        ]

    if not visible:
        st.warning("No candidates match current filters/search.")
        return

    header_cols = st.columns([1.1, 3.4, 2.0, 1.6])
    header_cols[0].markdown("**Rank**")
    header_cols[1].markdown("**Candidate / Resume**")
    header_cols[2].markdown("**Overall Matching Score**")
    header_cols[3].markdown("**Details**")

    st.markdown("<div class='wireframe-divider'></div>", unsafe_allow_html=True)

    for c in visible:
        row_cols = st.columns([1.1, 3.4, 2.0, 1.6], vertical_alignment="center")

        with row_cols[0]:
            st.markdown(
                f"<div class='wireframe-rank-circle'>{c.get('rank', '-')}</div>",
                unsafe_allow_html=True
            )

        with row_cols[1]:
            resume_label = _safe_str(c.get("_source_file", "")) or _safe_str(c.get("full_name", "Unknown"))
            st.markdown(f"**{resume_label}**")
            if _safe_str(c.get("full_name", "")) and resume_label != _safe_str(c.get("full_name", "")):
                st.caption(c.get("full_name", ""))
            elif _safe_str(c.get("email", "")):
                st.caption(c.get("email", ""))

        with row_cols[2]:
            score_percent = _score_to_percent(float(c.get("overall_score", 0.0) or 0.0))
            st.markdown(
                f"<div class='wireframe-score-circle'>{score_percent}</div>",
                unsafe_allow_html=True
            )

        with row_cols[3]:
            detail_key = f"detail_{_candidate_key(c)}_{c.get('rank', '')}"
            if st.button("View Detail", key=detail_key, width="stretch"):
                selector = c.get("email") or c.get("full_name") or ""
                select_candidate(state, selector)
                state["_selected_parsed_resume"] = state.get("_parsed_lookup", {}).get(_candidate_key(c))
                state["_current_screen"] = "detail"
                st.rerun()

        st.markdown("<div class='wireframe-divider'></div>", unsafe_allow_html=True)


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

    top_left, top_right = st.columns([1, 8], vertical_alignment="center")
    with top_left:
        if st.button("←", key="back_to_results_detail"):
            state["_current_screen"] = "results"
            st.rerun()
    with top_right:
        st.markdown("<h1 style='margin-bottom: 0;'>Candidate Details</h1>", unsafe_allow_html=True)

    st.markdown(f"### {profile['full_name']}")
    file_label = ""
    if parsed_resume:
        file_label = _safe_str(parsed_resume.get("_source_file", ""))
    if file_label:
        st.markdown(f"<div class='wireframe-small-muted'>{file_label}</div>", unsafe_allow_html=True)
    elif profile["email"]:
        st.markdown(f"<div class='wireframe-small-muted'>{profile['email']}</div>", unsafe_allow_html=True)

    st.markdown("<div class='wireframe-divider'></div>", unsafe_allow_html=True)

    score_cols = st.columns([1.2, 6.5], vertical_alignment="center")
    with score_cols[0]:
        score_percent = _score_to_percent(profile["overall_score"])
        st.markdown(
            f"<div class='wireframe-score-circle' style='width:70px;height:70px;font-size:1.8rem;'>{score_percent}</div>",
            unsafe_allow_html=True
        )
    with score_cols[1]:
        st.markdown("<div class='wireframe-detail-score-title'>Overall Match Score</div>", unsafe_allow_html=True)

    st.markdown("<div class='wireframe-divider'></div>", unsafe_allow_html=True)

    st.markdown("## Score Breakdown")
    section_rows = [
        {
            "section": k.replace("_", " ").title(),
            "score": f"{_score_to_percent(v)}%"
        }
        for k, v in (profile["section_scores"] or {}).items()
    ]
    if section_rows:
        st.dataframe(pd.DataFrame(section_rows), width="stretch", hide_index=True)
    else:
        st.write("No section score breakdown available.")

    st.markdown("<div class='wireframe-divider'></div>", unsafe_allow_html=True)

    st.markdown("## Explanation")

    summary = profile["reason_summary"] or ""
    summary = re.sub(r"\b\w+=\d*\.?\d+\b,?\s*", "", summary).strip(" ,")

    if summary:
        st.write(summary)

    if profile["top_sections"]:
        strongest = [
            section.replace("_", " ").title()
            for section, _ in profile["top_sections"][:2]
        ]
        st.write(f"This candidate shows strongest alignment in {', '.join(strongest)}.")

        st.write("Top Matching Sections:")
        for section, score in profile["top_sections"]:
            st.write(f"- {section.replace('_', ' ').title()}: {_score_to_percent(score)}%")

    if profile["missing_sections"]:
        st.write("Missing or Weak Areas:")
        for section in profile["missing_sections"]:
            st.write(f"- {section.replace('_', ' ')}")

    st.write("Technical Details:")

    explanation_cols = st.columns(2)
    with explanation_cols[0]:
        st.write(f"Extraction Mode: {profile['extraction_mode']}")
        st.write(f"Character Count: {profile['char_count']}")
    with explanation_cols[1]:
        st.write(f"Used TF-IDF Fallback: {profile['flags']['used_tfidf_fallback']}")
        st.write(f"Quality Penalty Applied: {profile['flags']['quality_penalty_applied']}")

    st.markdown("<div class='wireframe-divider'></div>", unsafe_allow_html=True)

    st.markdown("## Interview Questions")

    if parsed_resume is None:
        st.write("Interview questions could not be generated for this candidate.")
        return

    # -----------------------------------------------------
    # Aniya Stanford PERFORMANCE UPDATE
    # - Check cache first so previously generated questions are reused.
    # -----------------------------------------------------
    cache_key = _question_cache_key(candidate, state.get("job_description", ""))
    question_cache = state.setdefault("_question_cache", {})
    questions_out = question_cache.get(cache_key)


    # -----------------------------------------------------
    # Aniya Stanford PERFORMANCE UPDATE
    # - Generate only when the recruiter clicks the button.
    # -----------------------------------------------------
    if st.button("Generate Interview Questions", key=f"gen_q_{_candidate_key(candidate)}", width="stretch"):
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
        st.write("Click the button above to generate interview questions.")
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
            st.write(f"• {q}")
    else:
        st.write("No interview questions available.")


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

