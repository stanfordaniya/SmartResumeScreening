"""
- Originally developed by JKS on 2/19/2026 through TBD
- textExtractor.py for extracting text from PDF resumes for the SmartResumeScreening project for Team 1.
- This module is expected to be used an import to the main Python file, so extractText([Path]/[ResumeName]) can be used
- Requires Python 3.13 or newer

*******The following requirements/packages/libraries are used by this module (these will be added to the main
        requirements.txt so a simpler "pip install -r requirements.txt" can be used):
python -m pip install --upgrade pip
python -m pip install pymupdf pdfplumber pytesseract pillow
python -m pip install pytesseract
Additional Information:
    For local test:
        winget install -e --id UB-Mannheim.TesseractOCR (native binary, not sure how to get this on Colab other than using packages.txt.
                                                         it's the only way I can find to do OCR, which is needed for some resumes.)
    In Colab you can install system packages at runtime to install TesseractOCR:
        !apt-get update
        !apt-get install -y tesseract-ocr

How to Import this Python script as module:
    from textExtractor import extractText

    text = extractText("/content/resumes/Resume.pdf", debug=False, enable_ocr=True)

***General Usage:
    usage: textExtractor.py [-h] [--debug] [--no-ocr] [--min-chars MIN_CHARS]
                            [--ocr-dpi OCR_DPI] [--ocr-lang OCR_LANG]
                            [--tesseract-cmd TESSERACT_CMD]
                            pdf_path

***CLI Usage Examples:
    python textExtractor.py "C:\\Users\\james\\school\\IT4983 - Capstone\\example_resumes\\Resume-EricCareerChanger.pdf"
    python textExtractor.py "C:/Users/james/school/IT4983 - Capstone/example_resumes/Resume-EricCareerChanger.pdf"
    python textExtractor.py "/home/james/example_resumes/Resume.pdf" --no-ocr
    python textExtractor.py "/Users/james/example_resumes/Resume.pdf" --tesseract-cmd "/opt/homebrew/bin/tesseract" --debug


******Please note: OpenAI's ChatGPT was used in this coding. The following prompts were used in ChatGPT 5.2 Standard Thinking Mode:
Prompt 1) "I am working on text extraction from PDF files. For now, let's focus on extracting text that is readable in a PDF,
            meaning OCR is not needed as we will not be using scanned image-based resumes at this point. This will be coded as a modular Python
            script that will be incorporated into a main Python file and called from the main as extractText('"'[PATH][ResumeName]'). Keep the code
            simple, so it easy to debug. Include brief, but useful comments so anyone can understand what each section does. Also, consider adding
            comments to any parts that may be confusing, again, so anyone can understand what the code is doing. Generate the python file and print it
            out here. I have attached some sample resume PDFs for clarity. Finally, make it clear which dependencies should be included in the requirements.txt
            for packages used. Use function names that make sense and are readable so it is easily understood what the function does. When extracting text, try to keep
            the formatting as accurate as possible; I understand that it cannot be perfect as plain text."
Prompt 2) "Since several of the resumes did not extract text with that code, incorporate OCR into the code, and advise on any new packages
            required. I believe this will cause some complication in Google Colab or Streamlit as Terrasect will be required as a native binary.
            Please include how this should be handled."
Prompt 3) "How should I incorporate pathlib.Path for tesseract OCR for users running Max and Linux? This impacts the resume file locations
            and tesseract native binary location."
Prompt 4) "I want to change the code so resume path/location so that it can be located via command line argument. Right now it is
            hardcoded, but this is ineffective for real use. This will eventually be in Google Colab and called from another Python
            file, so it makes sense to accept the resume location as an argument. Do not remove my header comments/prompts."
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path
from typing import Optional, Union

import fitz  #PyMuPDF
import pdfplumber


def _normalize_text(text: str) -> str:
    #Light cleanup to make output consistent
    if not text:
        return ""

    text = text.replace("\r\n", "\n").replace("\r", "\n")

    #Trim trailing spaces per line
    lines = [line.rstrip() for line in text.split("\n")]
    text = "\n".join(lines)

    #Collapse extra blank lines
    while "\n\n\n" in text:
        text = text.replace("\n\n\n", "\n\n")

    return text.strip()


def _extract_with_pymupdf(pdf_path: Path, debug: bool = False) -> str:
    #Extract selectable text using PyMuPDF
    page_texts: list[str] = []

    doc = fitz.open(str(pdf_path))
    try:
        for i in range(doc.page_count):
            page = doc.load_page(i)
            text = page.get_text("text") or ""

            if debug:
                print(f"[PyMuPDF] page {i+1}/{doc.page_count} chars={len(text.strip())}")

            if text.strip():
                page_texts.append(text)
    finally:
        doc.close()

    return _normalize_text("\n\n".join(page_texts))


def _extract_with_pdfplumber(pdf_path: Path, debug: bool = False) -> str:
    #Fallback extractor using pdfplumber
    page_texts: list[str] = []

    with pdfplumber.open(str(pdf_path)) as pdf:
        for i, page in enumerate(pdf.pages):
            text = page.extract_text() or ""

            if debug:
                print(f"[pdfplumber] page {i+1}/{len(pdf.pages)} chars={len(text.strip())}")

            if text.strip():
                page_texts.append(text)

    return _normalize_text("\n\n".join(page_texts))


def _find_tesseract_cmd(user_value: Optional[Union[str, Path]]) -> Optional[str]:
    #Returns a usable tesseract executable path string (or None if not found)

    #If user passed a value, trust it (but validate existence if it looks like a path)
    if user_value:
        p = Path(user_value)
        if p.exists():
            return str(p)
        #If it doesn't exist, keep it as-is and let pytesseract try (it might be on PATH)
        return str(user_value)

    #Try PATH first (best for macOS/Linux and also Windows if PATH is set)
    found = shutil.which("tesseract")
    if found:
        return found

    #Common install locations fallback
    candidates: list[Path] = []

    #Windows
    candidates += [
        Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
        Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
    ]

    #macOS Homebrew (Intel + Apple Silicon)
    candidates += [
        Path("/opt/homebrew/bin/tesseract"),
        Path("/usr/local/bin/tesseract"),
    ]

    #Linux common paths (usually already on PATH)
    candidates += [
        Path("/usr/bin/tesseract"),
        Path("/bin/tesseract"),
    ]

    for c in candidates:
        if c.exists():
            return str(c)

    return None


def _ocr_with_tesseract(
        pdf_path: Path,
        debug: bool = False,
        ocr_dpi: int = 300,
        ocr_lang: str = "eng",
        tesseract_cmd: Optional[Union[str, Path]] = None,
) -> str:
    #OCR fallback for image-based PDFs
    #Note:pytesseract is a wrapper and still needs the Tesseract binary installed on the OS
    try:
        import pytesseract
        from PIL import Image
    except Exception as e:
        raise RuntimeError(
            "OCR requested but missing Python packages. Install: pytesseract pillow"
        ) from e

    #Auto-locate Tesseract unless user explicitly provided a value
    resolved_cmd = _find_tesseract_cmd(tesseract_cmd)
    if resolved_cmd:
        pytesseract.pytesseract.tesseract_cmd = resolved_cmd
        if debug:
            print(f"[OCR] using tesseract_cmd: {resolved_cmd}")

    #Verify the native tesseract binary exists and is callable
    try:
        _ = pytesseract.get_tesseract_version()
    except Exception as e:
        raise RuntimeError(
            "Tesseract OCR binary not found.\n"
            "Windows: install UB-Mannheim Tesseract and/or add it to PATH.\n"
            "macOS: brew install tesseract\n"
            "Linux: sudo apt-get install tesseract-ocr\n"
            "Or pass tesseract_cmd=PathToTesseract."
        ) from e

    #Render pages to images with PyMuPDF, then OCR the images
    zoom = ocr_dpi / 72.0
    matrix = fitz.Matrix(zoom, zoom)

    doc = fitz.open(str(pdf_path))
    page_texts: list[str] = []

    try:
        for i in range(doc.page_count):
            page = doc.load_page(i)
            pix = page.get_pixmap(matrix=matrix, alpha=False)

            mode = "RGB" if pix.n < 4 else "RGBA"
            img = Image.frombytes(mode, (pix.width, pix.height), pix.samples)

            #Grayscale helps OCR in many cases
            img = img.convert("L")

            text = pytesseract.image_to_string(img, lang=ocr_lang) or ""

            if debug:
                print(f"[OCR] page {i+1}/{doc.page_count} chars={len(text.strip())}")

            if text.strip():
                page_texts.append(text)
    finally:
        doc.close()

    return _normalize_text("\n\n".join(page_texts))


def extractText(
        pdf_file_path: Union[str, Path],
        debug: bool = False,
        min_chars: int = 25,
        enable_ocr: bool = True,
        ocr_dpi: int = 300,
        ocr_lang: str = "eng",
        tesseract_cmd: Optional[Union[str, Path]] = None,
) -> str:
    #Text-first extraction, then OCR fallback if needed
    pdf_path = Path(pdf_file_path)

    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    if pdf_path.suffix.lower() != ".pdf":
        raise ValueError(f"Expected a .pdf file, got: {pdf_path.name}")

    #1)PyMuPDF
    text = ""
    try:
        text = _extract_with_pymupdf(pdf_path, debug=debug)
    except Exception as e:
        if debug:
            print(f"[PyMuPDF] failed: {type(e).__name__}: {e}")

    if len(text) >= min_chars:
        return text

    #2)pdfplumber
    text2 = ""
    try:
        text2 = _extract_with_pdfplumber(pdf_path, debug=debug)
    except Exception as e:
        if debug:
            print(f"[pdfplumber] failed: {type(e).__name__}: {e}")

    best = text2 if len(text2) > len(text) else text
    if len(best) >= min_chars:
        return best

    #3)OCR fallback
    if not enable_ocr:
        if debug:
            print("[extractText] no selectable text found and OCR is disabled")
        return best

    ocr_text = _ocr_with_tesseract(
        pdf_path,
        debug=debug,
        ocr_dpi=ocr_dpi,
        ocr_lang=ocr_lang,
        tesseract_cmd=tesseract_cmd,
    )

    return ocr_text if len(ocr_text) > len(best) else best


def _parse_args() -> argparse.Namespace:
    #Command line arguments for running this module directly
    parser = argparse.ArgumentParser(
        prog="textExtractor.py",
        description="Extract text from a PDF resume (text-first, OCR fallback if needed).",
    )

    #Positional PDF path (required)
    parser.add_argument(
        "pdf_path",
        type=str,
        help="Path to the PDF resume file",
    )

    #Optional flags
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Print page-by-page extraction stats",
    )

    parser.add_argument(
        "--no-ocr",
        action="store_true",
        help="Disable OCR fallback (text-only extraction)",
    )

    parser.add_argument(
        "--min-chars",
        type=int,
        default=25,
        help="Minimum number of characters required to accept text extraction before OCR (default: 25)",
    )

    parser.add_argument(
        "--ocr-dpi",
        type=int,
        default=300,
        help="DPI used when rendering pages for OCR (default: 300)",
    )

    parser.add_argument(
        "--ocr-lang",
        type=str,
        default="eng",
        help="Tesseract language code (default: eng)",
    )

    parser.add_argument(
        "--tesseract-cmd",
        type=str,
        default=None,
        help="Optional explicit path to the tesseract binary (useful if not on PATH)",
    )

    return parser.parse_args()


if __name__ == "__main__":
    #Run this file directly from the command line
    #Example:
    #python textExtractor.py "C:/path/to/resume.pdf" --debug
    args = _parse_args()

    text = extractText(
        args.pdf_path,
        debug=args.debug,
        min_chars=args.min_chars,
        enable_ocr=(not args.no_ocr),
        ocr_dpi=args.ocr_dpi,
        ocr_lang=args.ocr_lang,
        tesseract_cmd=args.tesseract_cmd,
    )

    print("\n---EXTRACTED TEXT (full)---\n")
    print(text)