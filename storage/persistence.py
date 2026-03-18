# -----------------------------------------------------
# Storage and Persistence
# Owners: Neal Valdez, Terrence Wesh, James Sharman, Ada Guo, Aniya Stanford
# -----------------------------------------------------

# -----------------------------------------------------
# Neal Valdez
# Database connection setup and configuration
# TYPE CODE BELOW
# -----------------------------------------------------
# IMPROVEMENTS MADE:
# - Removed duplicate imports and duplicate connection setup blocks.
# - Kept one shared database connection/configuration layer for all sections below.
# - Added safe parent-folder creation for Colab/local use.
# - Added PRAGMA settings for better SQLite reliability.
# - Updated default DB path for local repo use instead of Colab /content path.
# - Removed auto-executing test code at import time so this module is safe to import in VS Code/scripts.
# -----------------------------------------------------

import os
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, List, Any

# Default SQLite database path for local repo runs
# Aniya Stanford:
# - Switched the default from Colab /content path to the local project data folder.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "recruiter_dashboard.db"
DB_PATH = os.environ.get("RECRUITER_DB_PATH", str(DEFAULT_DB_PATH))


def get_db_connection(db_path: Optional[str] = None) -> sqlite3.Connection:
    """
    Create and configure a SQLite connection for the recruiter pipeline.

    Why SQLite here:
    - works well in Google Colab
    - no external server required
    - easy to test with the rest of the cells
    """
    path = db_path or DB_PATH

    # Make sure parent folder exists before connecting
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)

    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    configure_database(conn)
    return conn


def configure_database(conn: sqlite3.Connection) -> None:
    """
    Apply SQLite settings for consistency and safer relational behavior.
    """
    cursor = conn.cursor()

    # Enable foreign key support
    cursor.execute("PRAGMA foreign_keys = ON;")

    # Better write behavior for lightweight app usage
    cursor.execute("PRAGMA journal_mode = WAL;")

    # Good durability/performance balance
    cursor.execute("PRAGMA synchronous = NORMAL;")

    # Use memory for temp objects when possible
    cursor.execute("PRAGMA temp_store = MEMORY;")

    conn.commit()


def close_db_connection(conn: Optional[sqlite3.Connection]) -> None:
    """
    Safely close an open SQLite connection.
    """
    if conn is not None:
        conn.close()


def test_database_connection(db_path: Optional[str] = None) -> Dict[str, Any]:
    """
    Quick smoke test to verify DB connectivity and configuration.
    """
    conn = None
    try:
        conn = get_db_connection(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT sqlite_version() AS version;")
        version = cursor.fetchone()["version"]

        return {
            "status": "PASS",
            "db_path": db_path or DB_PATH,
            "sqlite_version": version,
            "tested_at": datetime.utcnow().isoformat() + "Z"
        }
    except Exception as e:
        return {
            "status": "FAIL",
            "db_path": db_path or DB_PATH,
            "error": str(e),
            "tested_at": datetime.utcnow().isoformat() + "Z"
        }
    finally:
        close_db_connection(conn)


def reset_database_file(db_path: Optional[str] = None) -> bool:
    """
    Optional helper for development/testing.
    Deletes the database file so the schema can be recreated cleanly.
    """
    path = db_path or DB_PATH
    if os.path.exists(path):
        os.remove(path)
        return True
    return False


# -----------------------------------------------------
# Terrence Wesh
# Resume text storage schema
# TYPE CODE BELOW
# -----------------------------------------------------
# IMPROVEMENTS MADE:
# - Fixed SQL syntax errors and indentation issues.
# - Fixed invalid type annotations and variable names.
# - Updated table name to Resume so it matches James's foreign key reference.
# - Stores extracted resume text and parsed sections only.
# - Does NOT store original PDF files.
# -----------------------------------------------------

def _json_dump(value: Any) -> str:
    """
    Safely convert Python values to JSON text for SQLite storage.
    """
    try:
        return json.dumps(value if value is not None else [], ensure_ascii=False)
    except Exception:
        return json.dumps(str(value), ensure_ascii=False)


def _json_load(value: Any, default: Any) -> Any:
    """
    Safely convert JSON text back into Python objects.
    """
    try:
        return json.loads(value) if value not in (None, "") else default
    except Exception:
        return default


def create_resume_table(conn: sqlite3.Connection) -> None:
    """
    Create a table to store parsed resume data.
    This stores extracted resume text and parsed sections, not the original PDF file.
    """
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS Resume (
        resume_id INTEGER PRIMARY KEY AUTOINCREMENT,
        candidate_name TEXT,
        email TEXT,
        phone_number TEXT,
        education TEXT,
        work_experience TEXT,
        skills TEXT,
        projects TEXT,
        relevant_coursework TEXT,
        raw_text TEXT NOT NULL,
        extraction_mode TEXT,
        char_count INTEGER DEFAULT 0,
        created_at TEXT NOT NULL
    );
    """)

    conn.commit()


def insert_resume(
    conn: sqlite3.Connection,
    candidate_name: str,
    email: str,
    phone_number: str,
    raw_text: str,
    education: Optional[List[str]] = None,
    work_experience: Optional[List[str]] = None,
    skills: Optional[List[str]] = None,
    projects: Optional[List[str]] = None,
    relevant_coursework: Optional[List[str]] = None,
    extraction_mode: str = ""
) -> int:
    """
    Insert one parsed resume into the Resume table.
    """
    create_resume_table(conn)

    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO Resume (
        candidate_name,
        email,
        phone_number,
        education,
        work_experience,
        skills,
        projects,
        relevant_coursework,
        raw_text,
        extraction_mode,
        char_count,
        created_at
    )
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        candidate_name,
        email,
        phone_number,
        _json_dump(education or []),
        _json_dump(work_experience or []),
        _json_dump(skills or []),
        _json_dump(projects or []),
        _json_dump(relevant_coursework or []),
        raw_text or "",
        extraction_mode or "",
        len(raw_text or ""),
        datetime.utcnow().isoformat() + "Z"
    ))

    conn.commit()
    return cursor.lastrowid


def insert_parsed_resume(conn: sqlite3.Connection, parsed_resume: Dict[str, Any]) -> int:
    """
    Convenience wrapper that inserts a Cell 1 parsed resume dictionary directly.
    """
    return insert_resume(
        conn=conn,
        candidate_name=parsed_resume.get("full_name", ""),
        email=parsed_resume.get("email", ""),
        phone_number=parsed_resume.get("phone_number", ""),
        raw_text=parsed_resume.get("raw_text", "") or "",
        education=parsed_resume.get("education", []),
        work_experience=parsed_resume.get("work_experience", []),
        skills=parsed_resume.get("skills", []),
        projects=parsed_resume.get("projects", []),
        relevant_coursework=parsed_resume.get("relevant_coursework", []),
        extraction_mode=parsed_resume.get("extraction_mode", "")
    )


def fetch_all_resumes(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    """
    Fetch all resumes from the database.
    Converts JSON section fields back into Python lists.
    """
    create_resume_table(conn)

    cursor = conn.cursor()
    cursor.execute("""
    SELECT *
    FROM Resume
    ORDER BY created_at DESC, resume_id DESC
    """)
    rows = cursor.fetchall()

    results: List[Dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["education"] = _json_load(item.get("education"), [])
        item["work_experience"] = _json_load(item.get("work_experience"), [])
        item["skills"] = _json_load(item.get("skills"), [])
        item["projects"] = _json_load(item.get("projects"), [])
        item["relevant_coursework"] = _json_load(item.get("relevant_coursework"), [])
        results.append(item)

    return results


def fetch_resume_by_id(conn: sqlite3.Connection, resume_id: int) -> Optional[Dict[str, Any]]:
    """
    Fetch one resume by resume_id.
    """
    cursor = conn.cursor()
    cursor.execute("""
    SELECT *
    FROM Resume
    WHERE resume_id = ?
    """, (resume_id,))
    row = cursor.fetchone()

    if not row:
        return None

    item = dict(row)
    item["education"] = _json_load(item.get("education"), [])
    item["work_experience"] = _json_load(item.get("work_experience"), [])
    item["skills"] = _json_load(item.get("skills"), [])
    item["projects"] = _json_load(item.get("projects"), [])
    item["relevant_coursework"] = _json_load(item.get("relevant_coursework"), [])
    return item


def delete_resume(conn: sqlite3.Connection, resume_id: int) -> bool:
    """
    Delete a resume from the database by resume_id.
    """
    cursor = conn.cursor()
    cursor.execute("DELETE FROM Resume WHERE resume_id = ?", (resume_id,))
    conn.commit()
    return cursor.rowcount > 0


def test_resume_storage(conn: sqlite3.Connection) -> Dict[str, Any]:
    """
    Simple smoke test for resume storage.
    """
    try:
        create_resume_table(conn)

        resume_id = insert_resume(
            conn=conn,
            candidate_name="Test Candidate",
            email="test@example.com",
            phone_number="555-123-4567",
            raw_text="Python SQL Linux Azure Help Desk Support Internship",
            education=["B.S. Information Technology"],
            work_experience=["IT Support Intern"],
            skills=["Python", "SQL", "Linux"],
            projects=["Resume Screening App"],
            relevant_coursework=["Databases", "Networking"],
            extraction_mode="text"
        )

        row = fetch_resume_by_id(conn, resume_id)

        return {
            "status": "PASS" if row else "FAIL",
            "resume_id": resume_id,
            "candidate_name": row["candidate_name"] if row else None
        }
    except Exception as e:
        return {
            "status": "FAIL",
            "error": str(e)
        }


# -----------------------------------------------------
# James Sharman
# Similarity score and ranking storage
# TYPE CODE BELOW
# -----------------------------------------------------
# IMPROVEMENTS MADE:
# - Kept Ranking table aligned with Cell 2/Cell 3 output.
# - Uses Resume(resume_id) foreign key correctly now that Resume table is fixed.
# - Stores overall score, section score breakdown, weights used, and transparency data.
# -----------------------------------------------------

def create_ranking_table(conn: sqlite3.Connection) -> None:
    """
    Create a table to store similarity scores and ranking output from Cell 2/Cell 3.
    Stores both overall ranking data and section-level score details.
    """
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS Ranking (
        ranking_id INTEGER PRIMARY KEY AUTOINCREMENT,
        resume_id INTEGER,
        candidate_name TEXT,
        email TEXT,
        overall_score REAL,
        rank_position INTEGER,
        job_description TEXT,
        section_scores TEXT,
        weights_used TEXT,
        missing_sections TEXT,
        reason_summary TEXT,
        extraction_mode TEXT,
        char_count INTEGER,
        used_tfidf_fallback INTEGER DEFAULT 0,
        quality_penalty_applied REAL,
        created_at TEXT NOT NULL,
        FOREIGN KEY (resume_id) REFERENCES Resume(resume_id)
    );
    """)

    conn.commit()


def insert_ranking_result(
    conn: sqlite3.Connection,
    candidate_name: str,
    email: Optional[str],
    overall_score: Optional[float],
    rank_position: Optional[int],
    job_description: str,
    section_scores: Optional[Dict[str, Any]] = None,
    weights_used: Optional[Dict[str, Any]] = None,
    missing_sections: Optional[List[str]] = None,
    reason_summary: Optional[str] = None,
    extraction_mode: Optional[str] = None,
    char_count: Optional[int] = None,
    used_tfidf_fallback: bool = False,
    quality_penalty_applied: Optional[float] = None,
    resume_id: Optional[int] = None,
) -> int:
    """
    Insert one ranking result row into the Ranking table.
    Compatible with Cell 3 rank_candidates() output.
    """
    create_ranking_table(conn)

    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO Ranking (
        resume_id,
        candidate_name,
        email,
        overall_score,
        rank_position,
        job_description,
        section_scores,
        weights_used,
        missing_sections,
        reason_summary,
        extraction_mode,
        char_count,
        used_tfidf_fallback,
        quality_penalty_applied,
        created_at
    )
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        resume_id,
        candidate_name,
        email,
        overall_score,
        rank_position,
        job_description,
        _json_dump(section_scores or {}),
        _json_dump(weights_used or {}),
        _json_dump(missing_sections or []),
        reason_summary or "",
        extraction_mode or "",
        char_count,
        1 if used_tfidf_fallback else 0,
        quality_penalty_applied,
        datetime.utcnow().isoformat() + "Z"
    ))

    conn.commit()
    return cursor.lastrowid


def store_ranked_candidates(
    conn: sqlite3.Connection,
    ranked_candidates: List[Dict[str, Any]],
    job_description: str,
    resume_id_lookup: Optional[Dict[str, int]] = None,
) -> List[int]:
    """
    Store multiple ranked candidates from Cell 3 rank_candidates() output.
    """
    inserted_ids: List[int] = []

    for candidate in ranked_candidates or []:
        email = (candidate.get("email") or "").strip().lower()
        name = (candidate.get("full_name") or "").strip()

        resume_id = None
        if resume_id_lookup:
            if email and email in resume_id_lookup:
                resume_id = resume_id_lookup[email]
            elif name and name.lower() in resume_id_lookup:
                resume_id = resume_id_lookup[name.lower()]

        row_id = insert_ranking_result(
            conn=conn,
            resume_id=resume_id,
            candidate_name=name,
            email=candidate.get("email", ""),
            overall_score=candidate.get("overall_score"),
            rank_position=candidate.get("rank"),
            job_description=job_description,
            section_scores=candidate.get("section_scores", {}),
            weights_used=candidate.get("weights_used", {}),
            missing_sections=candidate.get("missing_sections", []),
            reason_summary=candidate.get("reason_summary", ""),
            extraction_mode=candidate.get("extraction_mode", ""),
            char_count=candidate.get("char_count"),
            used_tfidf_fallback=bool(candidate.get("used_tfidf_fallback", False)),
            quality_penalty_applied=candidate.get("quality_penalty_applied"),
        )
        inserted_ids.append(row_id)

    return inserted_ids


def store_baseline_ranked_results(
    conn: sqlite3.Connection,
    baseline_ranked_results: List[Dict[str, Any]],
    job_description: str,
    parsed_resumes: Optional[List[Dict[str, Any]]] = None,
    resume_id_lookup: Optional[Dict[str, int]] = None,
) -> List[int]:
    """
    Store simpler baseline ranking output from rank_resumes().
    """
    inserted_ids: List[int] = []
    parsed_lookup: Dict[str, Dict[str, Any]] = {}

    for resume in parsed_resumes or []:
        email = (resume.get("email") or "").strip().lower()
        name = (resume.get("full_name") or "").strip().lower()
        key = email if email else name
        if key:
            parsed_lookup[key] = resume

    for idx, row in enumerate(baseline_ranked_results or [], start=1):
        name = (row.get("candidate_name") or "Unknown").strip()
        score = row.get("score", 0.0)

        parsed = parsed_lookup.get(name.lower(), {})

        email = parsed.get("email", "")
        extraction_mode = parsed.get("extraction_mode", "")
        raw_text = parsed.get("raw_text", "")
        char_count = len(str(raw_text or ""))

        resume_id = None
        if resume_id_lookup:
            email_key = (email or "").strip().lower()
            name_key = name.lower()
            if email_key and email_key in resume_id_lookup:
                resume_id = resume_id_lookup[email_key]
            elif name_key in resume_id_lookup:
                resume_id = resume_id_lookup[name_key]

        row_id = insert_ranking_result(
            conn=conn,
            resume_id=resume_id,
            candidate_name=name,
            email=email,
            overall_score=score,
            rank_position=idx,
            job_description=job_description,
            section_scores={},
            weights_used={},
            missing_sections=[],
            reason_summary="Stored from baseline rank_resumes() output",
            extraction_mode=extraction_mode,
            char_count=char_count,
            used_tfidf_fallback=True,
            quality_penalty_applied=0.0,
        )
        inserted_ids.append(row_id)

    return inserted_ids


def fetch_all_rankings(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    """
    Return all stored ranking rows in newest-first order.
    JSON fields are converted back into Python objects.
    """
    create_ranking_table(conn)

    cursor = conn.cursor()
    cursor.execute("""
    SELECT *
    FROM Ranking
    ORDER BY created_at DESC, rank_position ASC
    """)
    rows = cursor.fetchall()

    results: List[Dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["section_scores"] = _json_load(item.get("section_scores"), {})
        item["weights_used"] = _json_load(item.get("weights_used"), {})
        item["missing_sections"] = _json_load(item.get("missing_sections"), [])
        results.append(item)

    return results


def fetch_rankings_for_job_description(conn: sqlite3.Connection, job_description: str) -> List[Dict[str, Any]]:
    """
    Return stored rankings for one specific job description.
    """
    cursor = conn.cursor()
    cursor.execute("""
    SELECT *
    FROM Ranking
    WHERE job_description = ?
    ORDER BY rank_position ASC, overall_score DESC
    """, (job_description,))
    rows = cursor.fetchall()

    results: List[Dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["section_scores"] = _json_load(item.get("section_scores"), {})
        item["weights_used"] = _json_load(item.get("weights_used"), {})
        item["missing_sections"] = _json_load(item.get("missing_sections"), [])
        results.append(item)

    return results


def fetch_rankings_for_candidate(conn: sqlite3.Connection, candidate_name: str) -> List[Dict[str, Any]]:
    """
    Return all stored rankings for one candidate.
    """
    cursor = conn.cursor()
    cursor.execute("""
    SELECT *
    FROM Ranking
    WHERE candidate_name = ?
    ORDER BY created_at DESC, rank_position ASC
    """, (candidate_name,))
    rows = cursor.fetchall()

    results: List[Dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["section_scores"] = _json_load(item.get("section_scores"), {})
        item["weights_used"] = _json_load(item.get("weights_used"), {})
        item["missing_sections"] = _json_load(item.get("missing_sections"), [])
        results.append(item)

    return results


def delete_rankings_for_job_description(conn: sqlite3.Connection, job_description: str) -> int:
    """
    Delete ranking rows for a specific job description.
    """
    cursor = conn.cursor()
    cursor.execute("""
    DELETE FROM Ranking
    WHERE job_description = ?
    """, (job_description,))
    conn.commit()
    return cursor.rowcount


def test_ranking_storage(conn: sqlite3.Connection) -> Dict[str, Any]:
    """
    Quick smoke test for Ranking table creation and readback.
    """
    try:
        create_ranking_table(conn)

        test_id = insert_ranking_result(
            conn=conn,
            candidate_name="Test Candidate",
            email="test@example.com",
            overall_score=0.8123,
            rank_position=1,
            job_description="Test Python SQL job description",
            section_scores={"skills": 0.9, "work_experience": 0.8},
            weights_used={"skills": 0.5, "work_experience": 0.5},
            missing_sections=["projects"],
            reason_summary="Strong skills and work experience match",
            extraction_mode="text",
            char_count=1200,
            used_tfidf_fallback=False,
            quality_penalty_applied=0.0,
            resume_id=None,
        )

        cursor = conn.cursor()
        cursor.execute("SELECT * FROM Ranking WHERE ranking_id = ?", (test_id,))
        row = cursor.fetchone()

        return {
            "status": "PASS" if row else "FAIL",
            "ranking_id": test_id,
            "candidate_name": dict(row)["candidate_name"] if row else None
        }
    except Exception as e:
        return {
            "status": "FAIL",
            "error": str(e)
        }


# -----------------------------------------------------
# Ada Guo
# Interview question storage
# TYPE CODE BELOW
# -----------------------------------------------------
# IMPROVEMENTS MADE:
# - Left the structure intact because it already fits Cell 4 well.
# - Added create_interview_questions_table() call inside insert/fetch helpers for safety.
# - Keeps questions stored as JSON text.
# -----------------------------------------------------

def create_interview_questions_table(conn: sqlite3.Connection) -> None:
    """
    Create a table to store generated interview questions.
    """
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS InterviewQuestions (
        question_id INTEGER PRIMARY KEY AUTOINCREMENT,
        candidate_name TEXT,
        email TEXT,
        job_description TEXT,
        questions TEXT,
        created_at TEXT NOT NULL
    );
    """)

    conn.commit()


def insert_interview_questions(
    conn: sqlite3.Connection,
    candidate_name: str,
    email: str,
    job_description: str,
    questions: Dict[str, List[str]]
) -> int:
    """
    Insert generated interview questions into the database.
    """
    create_interview_questions_table(conn)

    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO InterviewQuestions (
        candidate_name,
        email,
        job_description,
        questions,
        created_at
    )
    VALUES (?, ?, ?, ?, ?)
    """, (
        candidate_name,
        email,
        job_description,
        json.dumps(questions, ensure_ascii=False),
        datetime.utcnow().isoformat() + "Z"
    ))

    conn.commit()
    return cursor.lastrowid


def fetch_interview_questions(
    conn: sqlite3.Connection,
    candidate_name: str
) -> List[Dict[str, Any]]:
    """
    Fetch stored interview questions for a specific candidate.
    """
    create_interview_questions_table(conn)

    cursor = conn.cursor()
    cursor.execute("""
    SELECT *
    FROM InterviewQuestions
    WHERE candidate_name = ?
    ORDER BY created_at DESC
    """, (candidate_name,))
    rows = cursor.fetchall()

    results: List[Dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["questions"] = _json_load(item.get("questions"), {})
        results.append(item)

    return results


def delete_interview_questions(
    conn: sqlite3.Connection,
    candidate_name: str
) -> int:
    """
    Delete interview questions for a candidate.
    """
    cursor = conn.cursor()
    cursor.execute("""
    DELETE FROM InterviewQuestions
    WHERE candidate_name = ?
    """, (candidate_name,))
    conn.commit()
    return cursor.rowcount


def test_interview_question_storage(conn: sqlite3.Connection) -> Dict[str, Any]:
    """
    Simple test to verify interview question storage works.
    """
    try:
        create_interview_questions_table(conn)

        sample_questions = {
            "technical_questions": ["Explain your experience with Python."],
            "non_technical_questions": ["Tell me about a team challenge."],
            "general_questions": ["Tell me about yourself."]
        }

        q_id = insert_interview_questions(
            conn=conn,
            candidate_name="Test Candidate",
            email="test@example.com",
            job_description="Python developer role",
            questions=sample_questions
        )

        cursor = conn.cursor()
        cursor.execute("SELECT * FROM InterviewQuestions WHERE question_id = ?", (q_id,))
        row = cursor.fetchone()

        return {
            "status": "PASS" if row else "FAIL",
            "question_id": q_id
        }

    except Exception as e:
        return {
            "status": "FAIL",
            "error": str(e)
        }


# -----------------------------------------------------
# Aniya Stanford
# Storage validation, documentation, and schema review
# TYPE CODE BELOW
# -----------------------------------------------------
# IMPROVEMENTS MADE:
# - Removed duplicate get_db_connection()/close_db_connection() definitions.
# - Updated validation so it checks the actual tables used by the pipeline:
#   Resume, Ranking, and InterviewQuestions.
# - Removed redundant CandidateEvaluations table because Ranking already stores
#   overall evaluation score and score breakdown.
# - Added one full validation report for the whole storage pipeline.
# -----------------------------------------------------

def _table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    cursor = conn.cursor()
    cursor.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table' AND name = ?
    """, (table_name,))
    return cursor.fetchone() is not None


def _get_table_columns(conn: sqlite3.Connection, table_name: str) -> List[Dict[str, Any]]:
    cursor = conn.cursor()
    cursor.execute(f"PRAGMA table_info({table_name});")
    rows = cursor.fetchall()

    columns: List[Dict[str, Any]] = []
    for row in rows:
        row_dict = dict(row)
        columns.append({
            "cid": row_dict.get("cid"),
            "name": row_dict.get("name"),
            "type": row_dict.get("type"),
            "notnull": row_dict.get("notnull"),
            "default_value": row_dict.get("dflt_value"),
            "primary_key": row_dict.get("pk"),
        })
    return columns


def _column_names(conn: sqlite3.Connection, table_name: str) -> List[str]:
    return [col["name"] for col in _get_table_columns(conn, table_name)]


def review_storage_schema(conn: sqlite3.Connection) -> Dict[str, Any]:
    """
    Review whether all expected storage tables exist and contain expected columns.
    """
    create_resume_table(conn)
    create_ranking_table(conn)
    create_interview_questions_table(conn)

    expected = {
        "Resume": [
            "resume_id", "candidate_name", "email", "phone_number",
            "education", "work_experience", "skills", "projects",
            "relevant_coursework", "raw_text", "extraction_mode",
            "char_count", "created_at"
        ],
        "Ranking": [
            "ranking_id", "resume_id", "candidate_name", "email",
            "overall_score", "rank_position", "job_description",
            "section_scores", "weights_used", "missing_sections",
            "reason_summary", "extraction_mode", "char_count",
            "used_tfidf_fallback", "quality_penalty_applied", "created_at"
        ],
        "InterviewQuestions": [
            "question_id", "candidate_name", "email",
            "job_description", "questions", "created_at"
        ],
    }

    report: Dict[str, Any] = {
        "status": "PASS",
        "tables": {},
        "reviewed_at": datetime.utcnow().isoformat() + "Z"
    }

    for table_name, expected_columns in expected.items():
        exists = _table_exists(conn, table_name)
        actual_columns = _column_names(conn, table_name) if exists else []
        missing_columns = [c for c in expected_columns if c not in actual_columns]

        table_status = "PASS" if exists and not missing_columns else "FAIL"
        if table_status == "FAIL":
            report["status"] = "FAIL"

        report["tables"][table_name] = {
            "exists": exists,
            "status": table_status,
            "expected_columns": expected_columns,
            "actual_columns": actual_columns,
            "missing_columns": missing_columns,
        }

    return report


def validate_storage_pipeline(conn: sqlite3.Connection) -> Dict[str, Any]:
    """
    Run schema review and smoke tests across all storage tables.
    """
    schema_review = review_storage_schema(conn)
    resume_test = test_resume_storage(conn)
    ranking_test = test_ranking_storage(conn)
    interview_test = test_interview_question_storage(conn)

    overall_status = "PASS"
    for item in [schema_review, resume_test, ranking_test, interview_test]:
        if item.get("status") != "PASS":
            overall_status = "FAIL"
            break

    return {
        "status": overall_status,
        "schema_review": schema_review,
        "resume_storage_test": resume_test,
        "ranking_storage_test": ranking_test,
        "interview_question_storage_test": interview_test,
        "validated_at": datetime.utcnow().isoformat() + "Z",
    }


def print_storage_validation_report(report: Dict[str, Any]) -> None:
    """
    Print a readable validation report for the full storage pipeline.
    """
    print("\n" + "=" * 90)
    print("Storage Validation, Documentation, and Schema Review")
    print("=" * 90)
    print(f"Overall Status: {report.get('status', 'UNKNOWN')}")
    print(f"Validated At:   {report.get('validated_at', '')}")

    schema_review = report.get("schema_review", {})
    print("\n--- Schema Review ---")
    print(f"Schema Status: {schema_review.get('status', 'UNKNOWN')}")

    for table_name, details in schema_review.get("tables", {}).items():
        print("\n" + "-" * 90)
        print(f"Table: {table_name}")
        print(f"Exists: {details.get('exists')}")
        print(f"Status: {details.get('status')}")
        print(f"Columns: {', '.join(details.get('actual_columns', [])) or 'None'}")
        if details.get("missing_columns"):
            print(f"Missing Columns: {', '.join(details['missing_columns'])}")
        else:
            print("Missing Columns: None")

    print("\n--- Storage Smoke Tests ---")
    resume_test = report.get("resume_storage_test", {})
    ranking_test = report.get("ranking_storage_test", {})
    interview_test = report.get("interview_question_storage_test", {})

    print(f"Resume Storage: {resume_test.get('status')} | ID: {resume_test.get('resume_id')}")
    print(f"Ranking Storage: {ranking_test.get('status')} | ID: {ranking_test.get('ranking_id')}")
    print(f"Interview Question Storage: {interview_test.get('status')} | ID: {interview_test.get('question_id')}")

    if resume_test.get("error"):
        print("Resume Storage Error:", resume_test["error"])
    if ranking_test.get("error"):
        print("Ranking Storage Error:", ranking_test["error"])
    if interview_test.get("error"):
        print("Interview Question Storage Error:", interview_test["error"])

    print("=" * 90 + "\n")


# -----------------------------------------------------
# Optional quick check
# Aniya Stanford:
# - Safe entry-point so test code only runs when this file is executed directly.
# -----------------------------------------------------
if __name__ == "__main__":
    db_test = test_database_connection()
    print("Database Connection Test:", db_test)

    conn = get_db_connection()
    storage_report = validate_storage_pipeline(conn)
    print_storage_validation_report(storage_report)
    close_db_connection(conn)