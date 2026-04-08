# -----------------------------------------------------
# Resume Integration and PDF Parsing
# Owners: Neal Valdez, Terrence Wesh, James Sharman, Ada Guo, Aniya Stanford
# -----------------------------------------------------
# Aniya Stanford:
# - Parsed-data validation and QA checks
# James Sharman:
# - Extraction QA approach (text vs OCR vs fail)
# -----------------------------------------------------

import logging

from typing import Dict

logger = logging.getLogger(__name__)

def validate_parsed_resume(parsed_data: Dict) -> Dict:
    parsed_data.setdefault("full_name", "")
    parsed_data.setdefault("email", "")
    parsed_data.setdefault("phone_number", "")
    parsed_data.setdefault("education", [])
    parsed_data.setdefault("work_experience", [])
    parsed_data.setdefault("skills", [])
    parsed_data.setdefault("projects", [])
    parsed_data.setdefault("relevant_coursework", [])
    parsed_data.setdefault("raw_text", "")
    parsed_data.setdefault("extraction_mode", "fail")
    
    # Check if extraction failed
    if parsed_data.get("extraction_mode") == "fail":
        logger.warning("Resume extraction failed - no usable text extracted")
    
    return parsed_data


def validate_extraction(pdf_path: str, extracted_text: str, extraction_mode: str, extract_email_fn, extract_phone_fn) -> Dict:
    looks_empty = len(extracted_text.strip()) < 80

    status = "FAIL"
    if not looks_empty and extraction_mode == "text":
        status = "PASS (text)"
    elif not looks_empty and extraction_mode == "ocr":
        status = "PASS (ocr)"

    checks = {
        "pdf_path": pdf_path,
        "char_count": len(extracted_text),
        "has_email": bool(extract_email_fn(extracted_text)),
        "has_phone": bool(extract_phone_fn(extracted_text)),
        "looks_empty": looks_empty,
        "extraction_mode": extraction_mode,
        "status": status,
    }
    return checks