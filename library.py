"""The document library: stores PDFs, their chunks and their FAISS indexes on disk."""

import hashlib
import json
import logging
import os
import re
import shutil
import threading
from datetime import datetime, timezone
from pathlib import Path

from document_processor import chunk_pages, extract_pages, pdf_page_count
from vector_store import build_index, load_store, save_store

log = logging.getLogger("documind.library")

ID_RE = re.compile(r"^[a-f0-9]{12}$")


def file_id(path):
    """A short id made from the file's content, so the same PDF is never indexed twice."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()[:12]


class DocumentLibrary:
    def __init__(self, data_dir):
        self.root = Path(data_dir) / "library"
        self.root.mkdir(parents=True, exist_ok=True)
        self.meta_path = self.root / "library.json"
        self.lock = threading.RLock()
        self.docs = {}
        self._stores = {}
        self._load()

    # ---------------------------------------------------------------- storage
    def _load(self):
        try:
            records = json.loads(self.meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            records = []
        for record in records if isinstance(records, list) else []:
            doc_id = record.get("id", "")
            folder = self.root / doc_id
            if ID_RE.match(doc_id) and (folder / "original.pdf").exists() and (folder / "chunks.json").exists():
                self.docs[doc_id] = record
            else:
                log.warning("Dropping library entry %s (files missing)", doc_id)

    def _save_meta(self):
        records = sorted(self.docs.values(), key=lambda item: item.get("uploaded_at", ""))
        temp = self.meta_path.with_suffix(".tmp")
        temp.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temp, self.meta_path)

    def folder(self, doc_id):
        return self.root / doc_id

    def pdf_path(self, doc_id):
        return self.folder(doc_id) / "original.pdf"

    # ---------------------------------------------------------------- queries
    def list_documents(self):
        with self.lock:
            return sorted(self.docs.values(), key=lambda item: item.get("uploaded_at", ""))

    def get(self, doc_id):
        with self.lock:
            return self.docs.get(doc_id)

    def total_chunks(self):
        with self.lock:
            return sum(int(doc.get("chunks", 0)) for doc in self.docs.values())

    def stores_for(self, doc_ids):
        """Return [(index, chunks), ...] for the given documents, loading from disk on first use."""
        stores = []
        with self.lock:
            for doc_id in doc_ids:
                if doc_id not in self.docs:
                    continue
                if doc_id not in self._stores:
                    index, chunks = load_store(self.folder(doc_id))
                    if index is None:
                        continue
                    self._stores[doc_id] = (index, chunks)
                stores.append(self._stores[doc_id])
        return stores

    # --------------------------------------------------------------- changes
    def add_document(self, tmp_pdf, filename, progress=None):
        """Index a PDF. `progress(percent, stage, pages=None, chunks=None)` reports status.

        Returns (record, already_existed).
        """

        def report(percent, stage, pages=None, chunks=None):
            if progress:
                progress(percent, stage, pages, chunks)

        report(2, "Checking PDF…")
        doc_id = file_id(tmp_pdf)
        with self.lock:
            if doc_id in self.docs:
                return self.docs[doc_id], True

        page_total = pdf_page_count(tmp_pdf)
        report(5, "Reading pages…", pages=page_total)

        pages = extract_pages(
            tmp_pdf,
            progress=lambda done, total: report(5 + 30 * done / max(total, 1), "Reading pages…", pages=total),
        )
        if not pages:
            raise ValueError(
                "No readable text found. This looks like a scanned PDF; OCR is not supported yet."
            )

        report(36, "Splitting into passages…", pages=page_total)
        chunks = chunk_pages(pages, filename)
        if not chunks:
            raise ValueError("No readable text found in this PDF.")
        for chunk in chunks:
            chunk["document_id"] = doc_id

        index = build_index(
            chunks,
            progress=lambda done, total: report(
                40 + 52 * done / max(total, 1), "Creating embeddings…", pages=page_total, chunks=len(chunks)
            ),
        )

        report(94, "Saving index…", pages=page_total, chunks=len(chunks))
        staging = self.root / f".staging-{doc_id}"
        final = self.folder(doc_id)
        shutil.rmtree(staging, ignore_errors=True)
        try:
            save_store(index, chunks, staging)
            shutil.copyfile(tmp_pdf, staging / "original.pdf")
            with self.lock:
                shutil.rmtree(final, ignore_errors=True)
                os.replace(staging, final)
                record = {
                    "id": doc_id,
                    "filename": filename,
                    "pages": page_total,
                    "chunks": len(chunks),
                    "size": os.path.getsize(final / "original.pdf"),
                    "status": "indexed",
                    "pdf_available": True,
                    "uploaded_at": datetime.now(timezone.utc).isoformat(),
                }
                self.docs[doc_id] = record
                self._stores[doc_id] = (index, chunks)
                self._save_meta()
        finally:
            shutil.rmtree(staging, ignore_errors=True)

        report(100, "Ready", pages=page_total, chunks=len(chunks))
        return record, False

    def delete(self, doc_id):
        with self.lock:
            if doc_id not in self.docs:
                return False
            self.docs.pop(doc_id, None)
            self._stores.pop(doc_id, None)
            shutil.rmtree(self.folder(doc_id), ignore_errors=True)
            self._save_meta()
            return True

    def clear(self):
        with self.lock:
            count = len(self.docs)
            for doc_id in list(self.docs):
                shutil.rmtree(self.folder(doc_id), ignore_errors=True)
            self.docs.clear()
            self._stores.clear()
            self._save_meta()
            return count
