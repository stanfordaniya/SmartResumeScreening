# -----------------------------------------------------
# Resume Integration and PDF Parsing
# Owners: Neal Valdez, Terrence Wesh, James Sharman, Ada Guo, Aniya Stanford
# -----------------------------------------------------
# Aniya Stanford:
# - OCR cleanup helper for better readability and parsing reliability
# - Safe list normalization helper for string/list/None values
# -----------------------------------------------------

import re
from typing import Any, List


def clean_ocr_artifacts(text: str) -> str:
    """
    OCR often turns bullets into 'e ' at the start of lines.
    Convert those to '- ' so the output is easier to read and parse.
    """
    return re.sub(r"(?m)^\s*e\s+", "- ", text)


def _as_list(value: Any) -> List[str]:
    """
    Normalize a field into a clean list of strings.

    Handles:
    - None -> []
    - list -> cleaned list of non-empty strings
    - string -> [string] if non-empty
    - other values -> [stringified value] if non-empty

    This helps when parsed resume fields may come in as
    a list, a single string, or None.
    """
    if value is None:
        return []

    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]

    text = str(value).strip()
    return [text] if text else []