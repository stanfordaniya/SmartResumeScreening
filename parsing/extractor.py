# -----------------------------------------------------
# Resume Integration and PDF Parsing
# Owners: Neal Valdez, Terrence Wesh, James Sharman, Ada Guo, Aniya Stanford
# -----------------------------------------------------
# Neal Valdez:
# - Tooling exploration (pdfplumber / PyMuPDF)
# James Sharman:
# - Hybrid extraction design: text-first, OCR fallback
# Terrence Wesh:
# - Multi-page stitching handled by reading all pages
# Aniya Stanford:
# - Removed textExtractor.py dependency, kept built-in hybrid extractor
# -----------------------------------------------------

import fitz  # PyMuPDF
import pdfplumber
from typing import List, Tuple

from .ocr import _ocr_pdf_with_pymupdf


def _extract_text_pymupdf(pdf_path: str) -> str:
    """Fast embedded-text extraction using PyMuPDF (works for text-based PDFs)."""
    parts: List[str] = []
    with fitz.open(pdf_path) as doc:
        for page in doc:
            parts.append(page.get_text("text") or "")
    return "\n".join(parts).strip()


def _extract_text_pdfplumber(pdf_path: str) -> str:
    """Embedded-text extraction using pdfplumber (another text-based extractor)."""
    parts: List[str] = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            parts.append(page.extract_text() or "")
    return "\n".join(parts).strip()


def extract_text_from_pdf(pdf_path: str, min_chars: int = 80) -> Tuple[str, str]:
    """
    Hybrid extraction:
    1) Try normal text extraction first (PyMuPDF, then pdfplumber)
    2) If text is too short, run OCR (Tesseract)
    Returns: (extracted_text, mode)
      mode ∈ {"text", "ocr", "fail"}
    """
    # 1) Try embedded text (fastest, best quality)
    txt = _extract_text_pymupdf(pdf_path)
    if len(txt.strip()) >= min_chars:
        return txt.strip(), "text"

    # 2) Try pdfplumber as a second embedded-text attempt
    txt2 = _extract_text_pdfplumber(pdf_path)
    if len(txt2.strip()) >= min_chars:
        return txt2.strip(), "text"

    # 3) OCR fallback (for scanned/image PDFs)
    ocr_txt = _ocr_pdf_with_pymupdf(pdf_path, dpi=300)
    if len(ocr_txt.strip()) >= min_chars:
        return ocr_txt.strip(), "ocr"

    return (ocr_txt or "").strip(), "fail"