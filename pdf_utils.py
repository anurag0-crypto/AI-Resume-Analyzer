"""
pdf_utils.py
------------
The "tool" the Extractor Agent uses to turn an uploaded PDF into something an
LLM can read.

Most resumes are text-based PDFs, so extract_text_from_pdf() is the fast path.
Some resumes are scanned images or flattened exports with no text layer at
all — for those, render_pdf_as_images() rasterizes each page so the workflow
can fall back to a vision-capable model instead (see workflow.py).
"""

import io
from pypdf import PdfReader
import fitz  # PyMuPDF


def extract_text_from_pdf(file_bytes: bytes) -> str:
    """Extracts selectable text from a PDF. Raises ValueError if none is found."""
    reader = PdfReader(io.BytesIO(file_bytes))
    pages = [page.extract_text() or "" for page in reader.pages]
    full_text = "\n".join(pages).strip()

    if not full_text:
        raise ValueError("NO_TEXT_LAYER")
    return full_text


def render_pdf_as_images(file_bytes: bytes, dpi: int = 150, max_pages: int = 4) -> list:
    """
    Fallback for scanned/image-only PDFs: rasterizes up to `max_pages` pages
    to PNG bytes so they can be sent to a vision-capable model.
    """
    doc = fitz.open(stream=file_bytes, filetype="pdf")
    images = []
    for page in doc[:max_pages]:
        pix = page.get_pixmap(dpi=dpi)
        images.append(pix.tobytes("png"))
    doc.close()
    return images


def page_count(file_bytes: bytes) -> int:
    reader = PdfReader(io.BytesIO(file_bytes))
    return len(reader.pages)
