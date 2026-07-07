"""
pdf_service.py
--------------
Handles PDF ingestion: reads an uploaded file object (BytesIO / UploadedFile)
and returns cleaned plain text using pdfplumber.
"""

from __future__ import annotations

import io
import logging

import pdfplumber

logger = logging.getLogger(__name__)


def extract_text_from_pdf(file_bytes: bytes) -> str:
    """
    Extract all text from a PDF given its raw bytes.

    Parameters
    ----------
    file_bytes : bytes
        Raw PDF content.

    Returns
    -------
    str
        Concatenated plain text from every page, separated by newlines.

    Raises
    ------
    ValueError
        If the PDF has no extractable text (e.g. scanned image-only PDF).
    RuntimeError
        If pdfplumber fails to open the file.
    """
    try:
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            pages_text: list[str] = []
            for page_num, page in enumerate(pdf.pages, start=1):
                text = page.extract_text(x_tolerance=2, y_tolerance=2) or ""
                logger.debug("Page %d: %d chars extracted", page_num, len(text))
                pages_text.append(text)

        full_text = "\n\n".join(t for t in pages_text if t.strip()).strip()

        if not full_text:
            raise ValueError(
                "No text could be extracted from this PDF. "
                "It may be a scanned image. Please use a text-based PDF."
            )

        logger.info(
            "PDF extraction complete: %d pages, %d total chars",
            len(pages_text),
            len(full_text),
        )
        return full_text

    except ValueError:
        raise
    except Exception as exc:
        logger.error("pdfplumber failed: %s", exc)
        raise RuntimeError(f"Failed to read PDF: {exc}") from exc
