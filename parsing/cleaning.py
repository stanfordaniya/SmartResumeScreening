# -----------------------------------------------------
# Resume Integration and PDF Parsing
# Owners: Neal Valdez, Terrence Wesh, James Sharman, Ada Guo, Aniya Stanford
# -----------------------------------------------------
# Aniya Stanford:
# - OCR cleanup helper for better readability and parsing reliability
# -----------------------------------------------------

import re

#bullets like o, 0, repeated spaces, too many blank lines are now cleaned up - James (4/8/2026)
def clean_ocr_artifacts(text: str) -> str:
    """
    OCR often turns bullets into short stray characters at the start of lines.
    Normalize a few common cases so the output is easier to read and parse.
    
    Args:
        text: Raw OCR or extracted text to clean
        
    Returns:
        Cleaned text string
    """
    # Handle None or empty input
    if not text or not isinstance(text, str):
        return ""
    
    text = re.sub(r"(?m)^\s*e\s+", "- ", text)
    text = re.sub(r"(?m)^\s*[oO0]\s+", "- ", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()
