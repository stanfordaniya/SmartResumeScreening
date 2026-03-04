# -----------------------------------------------------
# Resume Integration and PDF Parsing
# Owners: Neal Valdez, Terrence Wesh, James Sharman, Ada Guo, Aniya Stanford
# -----------------------------------------------------
# Aniya Stanford:
# - OCR cleanup helper for better readability and parsing reliability
# -----------------------------------------------------

import re


def clean_ocr_artifacts(text: str) -> str:
    """
    OCR often turns bullets into 'e ' at the start of lines.
    Convert those to '- ' so the output is easier to read and parse.
    """
    return re.sub(r"(?m)^\s*e\s+", "- ", text)