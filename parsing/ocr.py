# -----------------------------------------------------
# Resume Integration and PDF Parsing
# Owners: Neal Valdez, Terrence Wesh, James Sharman, Ada Guo, Aniya Stanford
# -----------------------------------------------------
# James Sharman:
# - OCR fallback approach (render PDF pages to images, run Tesseract)
#
# Aniya Stanford:
# - Ensured pytesseract can locate the Tesseract executable on Windows
# - Kept OCR behavior consistent with the original Colab version
# -----------------------------------------------------

import fitz  # PyMuPDF
import pytesseract
import os
import shutil
from PIL import Image
from typing import List

# -----------------------------------------------------
# Aniya Stanford
# Ensure pytesseract can locate the Tesseract executable on Windows
# (Required if the executable is not automatically detected)
# Updated by James - Fixed path issue to work on Linux and Mac
# -----------------------------------------------------
tesseract_path = shutil.which("tesseract")

if tesseract_path:
    pytesseract.pytesseract.tesseract_cmd = tesseract_path
elif os.name == "nt":
    pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
else:
    raise RuntimeError("Tesseract is not installed or not in PATH.")


def _ocr_pdf_with_pymupdf(pdf_path: str, dpi: int = 300) -> str:
    """
    OCR for scanned/image PDFs.

    Process:
    1. Render each PDF page as a high-resolution image using PyMuPDF.
    2. Convert the rendered page into a PIL Image object.
    3. Run Tesseract OCR on the image.
    4. Collect text from all pages into a single string.

    Args:
        pdf_path: Path to the PDF file.
        dpi: Resolution scaling for OCR clarity (default 300).

    Returns:
        Extracted text from the entire PDF.
    """

    text_parts: List[str] = []

    # PDF coordinates are 72 DPI; scale up to improve OCR accuracy
    zoom = dpi / 72
    mat = fitz.Matrix(zoom, zoom)

    with fitz.open(pdf_path) as doc:
        for page in doc:
            # Render page to an image
            pix = page.get_pixmap(matrix=mat, alpha=False)

            # Convert pixmap to PIL image
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

            # Run Tesseract OCR
            ocr_text = pytesseract.image_to_string(img)

            text_parts.append(ocr_text or "")

    return "\n".join(text_parts).strip()=mat, alpha=False)

            # Convert pixmap to PIL image
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

            # Run Tesseract OCR
            ocr_text = pytesseract.image_to_string(img)

            text_parts.append(ocr_text or "")

    return "\n".join(text_parts).strip()