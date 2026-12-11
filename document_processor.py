"""Read PDFs and split them into overlapping, sentence-aware chunks."""

import re
import threading

import pymupdf

from config import CHUNK_OVERLAP, CHUNK_SIZE, MIN_CHUNK_CHARS

# PyMuPDF is not thread-safe, so every PDF operation in the app takes this lock.
PDF_LOCK = threading.RLock()


def pdf_page_count(pdf_path):
    """Return the number of pages. Raises ValueError for password-protected PDFs."""
    with PDF_LOCK:
        with pymupdf.open(pdf_path) as doc:
            if doc.needs_pass:
                raise ValueError("This PDF is password-protected. Remove the password and try again.")
            return doc.page_count


def extract_pages(pdf_path, progress=None):
    """Read a PDF and return a list of {"page": n, "text": ...} for pages with text.

    `progress(done, total)` is called after each page when given.
    """
    pages = []
    with PDF_LOCK:
        with pymupdf.open(pdf_path) as doc:
            if doc.needs_pass:
                raise ValueError("This PDF is password-protected. Remove the password and try again.")
            total = doc.page_count
            for number, page in enumerate(doc, start=1):
                text = page.get_text().strip()
                if text:
                    pages.append({"page": number, "text": text})
                if progress:
                    progress(number, total)
    return pages


def chunk_pages(pages, filename, chunk_size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    """Split pages at sentence ends, keeping chunks readable.

    Each chunk remembers its file name and page number so answers can cite sources.
    """
    chunks = []

    for page in pages:
        sentences = re.split(r"(?<=[.!?])\s+|\n\n", page["text"])
        current = ""

        for sentence in sentences:
            sentence = sentence.strip()
            if not sentence:
                continue

            if len(current) + len(sentence) + 1 <= chunk_size:
                current += (" " if current else "") + sentence
            else:
                if len(current) >= MIN_CHUNK_CHARS:
                    chunks.append({"text": current, "source": filename, "page": page["page"]})
                # Carry the end of the old chunk forward, starting at a whole word.
                tail = current[-overlap:]
                tail = tail[tail.find(" ") + 1:] if " " in tail else ""
                current = (tail + " " + sentence).strip()

        if len(current) >= MIN_CHUNK_CHARS:
            chunks.append({"text": current, "source": filename, "page": page["page"]})

    return chunks
