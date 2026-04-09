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
# - PERFORMANCE UPDATE: increased OCR threshold to reduce unnecessary OCR calls
# - Added safer pdfplumber fallback handling
# -----------------------------------------------------

import fitz  # PyMuPDF
from docx import Document
from typing import List, Tuple

from .ocr import _ocr_pdf_with_pymupdf

# Neal Valdez:
# - pdfplumber is optional fallback support.
# Aniya Stanford:
# - Wrap import so the parser still works even if pdfplumber is unavailable.
try:
    import pdfplumber
except Exception:
    pdfplumber = None


def _extract_text_pymupdf(pdf_path: str) -> str:
    """Fast embedded-text extraction using PyMuPDF (works for text-based PDFs)."""
    parts: List[str] = []

    with fitz.open(pdf_path) as doc:
        for page in doc:
            parts.append(page.get_text("text") or "")

    return "\n".join(parts).strip()


def _extract_text_pdfplumber(pdf_path: str) -> str:
    """
    Embedded-text extraction using pdfplumber (another text-based extractor).

    Aniya Stanford:
    - Safe fallback: if pdfplumber is missing or fails, return empty string
      instead of breaking the pipeline.
    """
    if pdfplumber is None:
        return ""

    parts: List[str] = []

    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                parts.append(page.extract_text() or "")
    except Exception:
        return ""

    return "\n".join(parts).strip()


def extract_text_from_pdf(pdf_path: str, min_chars: int = 150) -> Tuple[str, str]:
    """
    Hybrid extraction:
    1) Try normal text extraction first (PyMuPDF, then pdfplumber)
    2) If text is too short, run OCR (Tesseract)

    PERFORMANCE UPDATE (Aniya Stanford):
    - Increased min_chars from 80 -> 150
    - Reduces unnecessary OCR -> improves performance

    Returns:
        (extracted_text, mode)
        mode ∈ {"text", "ocr", "fail"}
    """

    # 1) Try PyMuPDF (fastest)
    txt = _extract_text_pymupdf(pdf_path)
    if len(txt.strip()) >= min_chars:
        return txt.strip(), "text"

    # 2) Try pdfplumber
    txt2 = _extract_text_pdfplumber(pdf_path)
    if len(txt2.strip()) >= min_chars:
        return txt2.strip(), "text"

    # 3) OCR fallback
    ocr_txt = _ocr_pdf_with_pymupdf(pdf_path, dpi=300)
    if len(ocr_txt.strip()) >= min_chars:
        return ocr_txt.strip(), "ocr"

    return (ocr_txt or "").strip(), "fail"


def extract_text_from_docx(docx_path: str) -> Tuple[str, str]:
    """
    Extract text from a .docx file.

    Returns:
        (extracted_text, mode)
        mode ∈ {"docx", "fail"}
    """

    try:
        parts: List[str] = []
        doc = Document(docx_path)

        # Paragraphs 
        for para in doc.paragraphs:
            text = para.text.strip()
            if text:
                parts.append(text)

        # Tables
        for table in doc.tables:
            for row in table.rows:
                row_parts: List[str] = []
                for cell in row.cells:
                    cell_text = cell.text.strip()
                    if cell_text:
                        row_parts.append(cell_text)

                if row_parts:
                    parts.append(" | ".join(row_parts))

        extracted_text = "\n".join(parts).strip()

        if extracted_text:
            return extracted_text, "docx"

        return "", "fail"

    except Exception as e:
        print(f"[DOCX ERROR] Failed to extract {docx_path}: {e}")
        return "", "fail"