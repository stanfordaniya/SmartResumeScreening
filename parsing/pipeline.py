# -----------------------------------------------------
# Resume Integration and PDF Parsing
# Owners: Neal Valdez, Terrence Wesh, James Sharman, Ada Guo, Aniya Stanford
# -----------------------------------------------------
# Terrence Wesh:
# - evaluate_resume and edge-case handling
# Ada Guo:
# - parse_resume_application workflow integration
# Aniya Stanford:
# - OCR cleanup, section parsing updates, validation hooks
# - Improved raw_text construction using normalized lists
# - PERFORMANCE UPDATE: pass min_chars=150 to reduce unnecessary OCR runs
# -----------------------------------------------------

import os
from typing import Dict, Optional

from .extractor import extract_text_from_pdf, extract_text_from_docx
from .cleaning import clean_ocr_artifacts, _as_list
from .sections import (
    extract_full_name,
    extract_email,
    extract_phone_number,
    extract_education,
    extract_work_experience,
    extract_skills,
    extract_projects,
    extract_relevant_coursework,
)
from .validators import validate_parsed_resume


def evaluate_resume(file_path: str) -> Dict:
    ext = os.path.splitext(file_path)[1].lower()

    # -----------------------------------------------------
    # Aniya Stanford PERFORMANCE UPDATE
    # - Raise PDF extraction threshold from 80 to 150
    # - Reduces unnecessary OCR fallback runs
    # -----------------------------------------------------
    if ext == ".pdf":
        resume_text, extraction_mode = extract_text_from_pdf(file_path, min_chars=150)
    elif ext == ".docx":
        resume_text, extraction_mode = extract_text_from_docx(file_path)
    else:
        raise ValueError(f"Unsupported file type: {ext}")

    if extraction_mode == "ocr":
        resume_text = clean_ocr_artifacts(resume_text)

    # Extract structured sections first
    education = extract_education(resume_text)
    work = extract_work_experience(resume_text)
    skills = extract_skills(resume_text)
    projects = extract_projects(resume_text)
    coursework = extract_relevant_coursework(resume_text)

    # Improved raw_text construction (clean + consistent)
    raw_text = " ".join(
        _as_list(education)
        + _as_list(work)
        + _as_list(skills)
        + _as_list(projects)
        + _as_list(coursework)
    ).strip()

    # Fallback: if structured extraction fails, keep original text
    if not raw_text:
        raw_text = resume_text.strip()

    resume_data = {
        "full_name": extract_full_name(resume_text),
        "email": extract_email(resume_text),
        "phone_number": extract_phone_number(resume_text),
        "education": education,
        "work_experience": work,
        "skills": skills,
        "projects": projects,
        "relevant_coursework": coursework,
        "raw_text": raw_text,
        "extraction_mode": extraction_mode,
    }

    return resume_data


def parse_resume_application(file_path: str) -> Optional[Dict]:
    """
    Main workflow integration for resume parsing.
    Coordinates extraction + parsing.
    """
    try:
        parsed_data = evaluate_resume(file_path)
        parsed_data = validate_parsed_resume(parsed_data)
        return parsed_data
    except Exception as e:
        print(f"Error parsing resume: {e}")
        return None