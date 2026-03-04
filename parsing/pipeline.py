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
# -----------------------------------------------------

from typing import Dict, Optional

from .extractor import extract_text_from_pdf
from .cleaning import clean_ocr_artifacts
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


def evaluate_resume(pdf_path: str) -> Dict:
    resume_text, extraction_mode = extract_text_from_pdf(pdf_path, min_chars=80)

    if extraction_mode == "ocr":
        resume_text = clean_ocr_artifacts(resume_text)

    resume_data = {
        "full_name": extract_full_name(resume_text),
        "email": extract_email(resume_text),
        "phone_number": extract_phone_number(resume_text),
        "education": extract_education(resume_text),
        "work_experience": extract_work_experience(resume_text),
        "skills": extract_skills(resume_text),
        "projects": extract_projects(resume_text),
        "relevant_coursework": extract_relevant_coursework(resume_text),
        "raw_text": resume_text,
        "extraction_mode": extraction_mode,
    }
    return resume_data


def parse_resume_application(pdf_path: str) -> Optional[Dict]:
    """
    Main workflow integration for resume parsing.
    Coordinates extraction + parsing.
    """
    try:
        parsed_data = evaluate_resume(pdf_path)
        parsed_data = validate_parsed_resume(parsed_data)
        return parsed_data
    except Exception as e:
        print(f"Error parsing resume: {e}")
        return None
    