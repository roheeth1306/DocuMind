"""DocuMind local web server.

This is a thin UI/API layer around the existing RAG pipeline. It reuses
document_processor, embedder, vector_store and llm exactly as they are; no
external AI service is involved.
"""

import base64
import hashlib
import json
import os
import re
import shutil
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pymupdf
from starlette.applications import Starlette
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.requests import Request
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from document_processor import chunk_pages, extract_pages
from llm import (
    LLMError,
    MODEL_LABEL,
    MODEL_NAME,
    OLLAMA_BASE_URL,
    ask_llm,
    get_ollama_status,
)
from vector_store import CACHE, add_to_index, build_index, load_store, save_store, search

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DATA_DIR = Path(os.environ.get("DOCUMIND_DATA_DIR", BASE_DIR / "data"))
DOCS_DIR = DATA_DIR / "documents"
UPLOADS_DIR = DATA_DIR / "uploads"
MANIFEST_PATH = DATA_DIR / "documents.json"

PARSER_VERSION = 3
EMBEDDING_MODEL = "all-MiniLM-L6-v2"
MAX_UPLOAD_BYTES = 40 * 1024 * 1024
MAX_SEARCH_MATCHES = 150

_state_lock = threading.RLock()
_ingest_lock = threading.Lock()
_index = None
_chunks = []
_docs = {}
_jobs = {}
_jobs_lock = threading.Lock()


class UploadError(ValueError):
    """A user-facing problem with an uploaded document."""


def _now_iso():
    return datetime.now(timezone.utc).isoformat()


def _id_for(filename):
    return hashlib.sha1(filename.lower().encode("utf-8")).hexdigest()[:12]


def _safe_filename(filename):
    name = Path(filename or "document.pdf").name
    name = re.sub(r"[\x00-\x1f]", "", name).strip()
    return name or "document.pdf"


def _find_original_pdf(filename):
    candidates = [
        BASE_DIR / filename,
        DOCS_DIR / filename,
        BASE_DIR / Path(filename).name,
        DOCS_DIR / Path(filename).name,
    ]
    for candidate in candidates:
        try:
            if candidate.is_file() and str(candidate).lower().endswith(".pdf"):
                return candidate
        except OSError:
            continue
    return None


def _load_manifest():
    if not MANIFEST_PATH.exists():
        return {}
    try:
        payload = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        documents = payload.get("documents", payload if isinstance(payload, list) else [])
        return {d["id"]: d for d in documents if isinstance(d, dict) and d.get("id")}
    except Exception as exc:  # noqa: BLE001
        print(f"Could not read documents manifest: {exc}")
        return {}


def _save_manifest_locked():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": 1,
        "documents": sorted(_docs.values(), key=lambda d: d.get("uploaded_at", "")),
    }
    temp = MANIFEST_PATH.with_suffix(".tmp")
    temp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    os.replace(temp, MANIFEST_PATH)


def _copy_source_pdf(doc):
    """Make sure an indexed document has a PDF file we can preview."""
    stored = DOCS_DIR / doc["stored_name"]
    if stored.exists():
        return True
    original = _find_original_pdf(doc["filename"])
    if original is None:
        return False
    try:
        DOCS_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original, stored)
        return True
    except OSError as exc:
        print(f"Could not copy {original}: {exc}")
        return False


def _chunk_count(source):
    return sum(1 for c in _chunks if c["source"] == source)


def _import_documents_from_chunks():
    sources = {}
    for chunk in _chunks:
        sources.setdefault(chunk["source"], set()).add(chunk.get("page", 0))

    imported = {}
    for source, page_numbers in sources.items():
        doc_id = _id_for(source)
        original = _find_original_pdf(source)
        stored_name = f"{doc_id}.pdf"
        size = 0
        uploaded_at = _now_iso()
        if original is not None:
            try:
                size = original.stat().st_size
                uploaded_at = datetime.fromtimestamp(
                    original.stat().st_mtime, tz=timezone.utc
                ).isoformat()
                shutil.copyfile(original, DOCS_DIR / stored_name)
            except OSError:
                pass
        imported[doc_id] = {
            "id": doc_id,
            "filename": source,
            "stored_name": stored_name,
            "pages": max(1, len(page_numbers)),
            "chunks": _chunk_count(source),
            "size": size,
            "uploaded_at": uploaded_at,
            "status": "indexed",
        }
    return imported


def _upgrade_extraction():
    """Reparse legacy cached passages once. Never discard a missing source."""
    global _index, _chunks
    replacements = {}
    for doc in _docs.values():
        if doc.get("parser_version", 1) >= PARSER_VERSION:
            continue
        pdf = DOCS_DIR / doc["stored_name"]
        if not pdf.is_file():
            continue
        try:
            pages = extract_pages(str(pdf))
            fresh = chunk_pages(pages, doc["filename"])
            if fresh:
                replacements[doc["filename"]] = (fresh, len(pages))
        except Exception as exc:
            print(f"Keeping existing passages for {doc['filename']}: {exc}")
    if not replacements:
        return
    merged = [c for c in _chunks if c["source"] not in replacements]
    for fresh, _ in replacements.values():
        merged.extend(fresh)
    try:
        index = build_index(merged)
        save_store(index, merged, folder=str(DATA_DIR))
    except Exception as exc:
        print(f"Keeping existing library after reindex failure: {exc}")
        return
    _index, _chunks = index, merged
    for doc in _docs.values():
        if doc["filename"] in replacements:
            fresh, count = replacements[doc["filename"]]
            doc.update(parser_version=PARSER_VERSION, pages=count,
                       chunks=len(fresh), status="indexed")


def initialize():
    """Load the existing index/chunks and reconcile the document manifest."""
    global _index, _chunks, _docs

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

    with _state_lock:
        _index, loaded_chunks = load_store(folder=str(DATA_DIR))
        _chunks = loaded_chunks or []
        _docs = _load_manifest()

        if _chunks and not _docs:
            _docs = _import_documents_from_chunks()
        if _docs:
            for doc in _docs.values():
                _copy_source_pdf(doc)
                count = _chunk_count(doc["filename"])
                if count:
                    doc["chunks"] = count
                doc["status"] = (
                    "indexed" if _index is not None and count else "index_missing"
                )
            _upgrade_extraction()
            _save_manifest_locked()


def _public_doc(doc):
    stored = DOCS_DIR / doc.get("stored_name", "")
    count = _chunk_count(doc["filename"])
    return {
        "id": doc["id"],
        "filename": doc["filename"],
        "pages": int(doc.get("pages", 0)),
        "chunks": count or int(doc.get("chunks", 0)),
        "size": stored.stat().st_size if stored.exists() else int(doc.get("size", 0)),
        "uploaded_at": doc.get("uploaded_at"),
        "status": (
            "indexed" if _index is not None and count else doc.get("status", "index_missing")
        ),
        "pdf_available": stored.is_file(),
    }


def _public_docs():
    with _state_lock:
        docs = [_public_doc(doc) for doc in _docs.values()]
    return sorted(docs, key=lambda d: d.get("uploaded_at") or "", reverse=True)


def _new_job(filename, size):
    job_id = uuid.uuid4().hex
    with _jobs_lock:
        _jobs[job_id] = {
            "id": job_id,
            "filename": filename,
            "size": size,
            "status": "queued",
            "stage": "Waiting to start",
            "progress": 0,
            "error": None,
            "document_id": None,
            "pages": 0,
            "chunks": 0,
        }
    return job_id


def _update_job(job_id, **fields):
    with _jobs_lock:
        if job_id in _jobs:
            _jobs[job_id].update(fields)


def _get_job(job_id):
    with _jobs_lock:
        job = _jobs.get(job_id)
        return dict(job) if job else None


def _process_upload(job_id, temp_path, filename, size):
    """Extract, embed and index one uploaded PDF in the background."""
    global _index, _chunks
    stored_path = None
    try:
        temp_path = Path(temp_path)
        _update_job(job_id, status="processing", stage="Validating PDF", progress=4)

        try:
            pdf = pymupdf.open(temp_path)
        except Exception as exc:  # noqa: BLE001
            raise UploadError("This file is not a valid PDF.") from exc

        try:
            if pdf.needs_pass:
                raise UploadError("Password-protected PDFs are not supported.")
            page_count = pdf.page_count
        finally:
            pdf.close()

        if page_count < 1:
            raise UploadError("This PDF has no pages.")

        _update_job(job_id, stage="Reading document text", progress=12)
        pages = extract_pages(
            str(temp_path),
            progress=lambda done, total: _update_job(
                job_id, stage=f"Reading PDF pages {done}/{total}",
                progress=12 + int(14 * done / total),
            ),
        )
        if not pages:
            raise UploadError(
                "No readable text was found after PDF extraction and OCR."
            )

        _update_job(
            job_id,
            stage=f"Extracted {len(pages)} pages with text",
            progress=26,
        )
        chunks = chunk_pages(pages, filename)
        if not chunks:
            raise UploadError("No indexable text was found in this PDF.")

        _update_job(
            job_id,
            stage=f"Prepared {len(chunks)} text chunks",
            progress=34,
        )

        with _ingest_lock:
            with _state_lock:
                if any(
                    doc["filename"].casefold() == filename.casefold()
                    for doc in _docs.values()
                ):
                    raise UploadError(
                        f"`{filename}` is already in your library. "
                        "Clear it from Settings before uploading it again."
                    )

            stored_path = DOCS_DIR / f"{_id_for(filename)}.pdf"
            shutil.copyfile(temp_path, stored_path)

            def on_progress(done, total):
                pct = 38 + int(58 * (done / max(total, 1)))
                _update_job(
                    job_id,
                    progress=pct,
                    stage=f"Creating local embeddings {done}/{total}",
                )

            with _state_lock:
                new_index = add_to_index(
                    _index, chunks, batch_size=32, progress=on_progress, existing=_chunks
                )

                _update_job(job_id, stage="Saving local index", progress=97)
                all_chunks = _chunks + chunks
                save_store(new_index, all_chunks, folder=str(DATA_DIR))

                doc = {
                    "id": _id_for(filename),
                    "filename": filename,
                    "stored_name": stored_path.name,
                    "parser_version": PARSER_VERSION,
                    "pages": len(pages),
                    "chunks": len(chunks),
                    "size": size,
                    "uploaded_at": _now_iso(),
                    "status": "indexed",
                }
                _index = new_index
                _chunks = all_chunks
                _docs[doc["id"]] = doc
                _save_manifest_locked()

        _update_job(
            job_id,
            status="done",
            stage="Indexed successfully",
            progress=100,
            document_id=_id_for(filename),
            pages=len(pages),
            chunks=len(chunks),
        )
    except UploadError as exc:
        if stored_path and stored_path.exists():
            stored_path.unlink(missing_ok=True)
        _update_job(job_id, status="error", stage="Could not index document", error=str(exc))
    except Exception as exc:  # noqa: BLE001
        print(f"Upload failed: {exc}")
        if stored_path and stored_path.exists():
            stored_path.unlink(missing_ok=True)
        _update_job(
            job_id,
            status="error",
            stage="Could not index document",
            error=(
                "Indexing failed unexpectedly. Check the server console for details "
                "and try again."
            ),
        )
    finally:
        try:
            Path(temp_path).unlink(missing_ok=True)
        except OSError:
            pass


def _document_pdf(doc_id):
    with _state_lock:
        doc = _docs.get(doc_id)
        if not doc:
            return None, None
        path = DOCS_DIR / doc["stored_name"]
    if not path.is_file():
        return doc, None
    return doc, path


def _make_snippet(text, query, occurrence):
    lower = text.lower()
    needle = query.lower()
    index = -1
    start = 0
    for _ in range(occurrence + 1):
        index = lower.find(needle, start)
        if index == -1:
            break
        start = index + max(len(needle), 1)
    if index == -1:
        return re.sub(r"\s+", " ", text[:180]).strip()
    start = max(0, index - 70)
    end = min(len(text), index + len(query) + 110)
    snippet = re.sub(r"\s+", " ", text[start:end]).strip()
    if start > 0:
        snippet = "… " + snippet
    if end < len(text):
        snippet += " …"
    return snippet


def _render_page(path, page_number, zoom, query, selected_hit):
    with pymupdf.open(path) as pdf:
        if page_number < 1 or page_number > pdf.page_count:
            raise ValueError("Page out of range")

        page = pdf[page_number - 1]
        highlights = []
        if query:
            try:
                highlights = page.search_for(query)
            except Exception:  # noqa: BLE001 - bad query should not break the page
                highlights = []
            for hit_index, rect in enumerate(highlights):
                try:
                    annot = page.add_highlight_annot(rect)
                    if hit_index == selected_hit:
                        annot.set_colors(stroke=(1.0, 0.62, 0.18))
                    else:
                        annot.set_colors(stroke=(1.0, 0.86, 0.32))
                    annot.set_opacity(0.55)
                    annot.update()
                except Exception:  # noqa: BLE001
                    pass

        scale = max(0.4, min(zoom, 3.0)) * 1.6
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
        encoded = base64.b64encode(pixmap.tobytes("png")).decode("ascii")
        return {
            "page": page_number,
            "page_count": pdf.page_count,
            "width": page.rect.width,
            "height": page.rect.height,
            "zoom": zoom,
            "highlights": len(highlights),
            "hit": selected_hit,
            "image": f"data:image/png;base64,{encoded}",
        }


def _search_document(path, query):
    matches = []
    truncated = False
    with pymupdf.open(path) as pdf:
        for page_number, page in enumerate(pdf, start=1):
            try:
                rects = page.search_for(query)
            except Exception:  # noqa: BLE001
                rects = []
            if not rects:
                continue
            text = page.get_text("text")
            for hit_index in range(len(rects)):
                matches.append(
                    {
                        "page": page_number,
                        "hit": hit_index,
                        "snippet": _make_snippet(text, query, hit_index),
                    }
                )
                if len(matches) >= MAX_SEARCH_MATCHES:
                    truncated = True
                    break
            if truncated:
                break
    return matches, truncated


# ---------------------------------------------------------------------------
# HTTP endpoints
# ---------------------------------------------------------------------------


async def homepage(request):
    return FileResponse(STATIC_DIR / "index.html")


async def health(request):
    ollama = await run_in_threadpool(get_ollama_status)
    with _state_lock:
        index_ready = _index is not None and bool(_chunks)
        chunk_count = len(_chunks)
        document_count = len(_docs)
    return JSONResponse(
        {
            "ollama": ollama,
            "model": MODEL_NAME,
            "model_label": MODEL_LABEL,
            "ollama_url": OLLAMA_BASE_URL,
            "embedding_model": EMBEDDING_MODEL,
            "index_ready": index_ready,
            "chunks": chunk_count,
            "documents": document_count,
        }
    )


async def documents(request):
    return JSONResponse({"documents": _public_docs()})


async def document_page(request):
    doc, path = _document_pdf(request.path_params["doc_id"])
    if doc is None:
        return JSONResponse({"detail": "Document not found."}, status_code=404)
    if path is None:
        return JSONResponse(
            {"detail": "The PDF file for this document is not available."},
            status_code=404,
        )

    try:
        page_number = int(request.path_params["page"])
        zoom = float(request.query_params.get("zoom", "1"))
        selected_hit = int(request.query_params.get("hit", "0"))
    except ValueError:
        return JSONResponse({"detail": "Invalid page number or zoom."}, status_code=400)

    query = request.query_params.get("q", "").strip()[:120]
    try:
        payload = await run_in_threadpool(
            _render_page, path, page_number, zoom, query, selected_hit
        )
    except ValueError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=404)
    except Exception as exc:  # noqa: BLE001
        print(f"Page rendering failed: {exc}")
        return JSONResponse(
            {"detail": "Could not render this PDF page."}, status_code=500
        )
    return JSONResponse(payload)


async def document_search(request):
    doc, path = _document_pdf(request.path_params["doc_id"])
    if doc is None:
        return JSONResponse({"detail": "Document not found."}, status_code=404)
    if path is None:
        return JSONResponse(
            {"detail": "The PDF file for this document is not available."},
            status_code=404,
        )

    query = request.query_params.get("q", "").strip()
    if len(query) < 2:
        return JSONResponse({"query": query, "matches": [], "truncated": False})
    if len(query) > 120:
        query = query[:120]

    try:
        matches, truncated = await run_in_threadpool(_search_document, path, query)
    except Exception as exc:  # noqa: BLE001
        print(f"Search failed: {exc}")
        return JSONResponse({"detail": "Could not search this PDF."}, status_code=500)
    return JSONResponse({"query": query, "matches": matches, "truncated": truncated})


async def upload_document(request):
    try:
        form = await request.form()
    except Exception:  # noqa: BLE001
        return JSONResponse({"detail": "Could not read the upload."}, status_code=400)

    upload = form.get("file")
    if not isinstance(upload, UploadFile) or not upload.filename:
        return JSONResponse({"detail": "Choose a PDF file to upload."}, status_code=400)

    filename = _safe_filename(upload.filename)
    if not filename.lower().endswith(".pdf"):
        return JSONResponse({"detail": "Only PDF files are supported."}, status_code=400)

    with _state_lock:
        if any(
            doc["filename"].casefold() == filename.casefold() for doc in _docs.values()
        ):
            return JSONResponse(
                {
                    "detail": (
                        f"`{filename}` is already in your library. "
                        "Remove it from Settings before uploading it again."
                    )
                },
                status_code=409,
            )

    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    temp_path = UPLOADS_DIR / f"{uuid.uuid4().hex}.pdf"
    size = 0
    try:
        with temp_path.open("wb") as handle:
            while True:
                block = await upload.read(1024 * 1024)
                if not block:
                    break
                size += len(block)
                if size > MAX_UPLOAD_BYTES:
                    raise UploadError("PDFs must be 40 MB or smaller.")
                handle.write(block)
        await upload.close()
    except UploadError as exc:
        temp_path.unlink(missing_ok=True)
        return JSONResponse({"detail": str(exc)}, status_code=413)
    except Exception as exc:  # noqa: BLE001
        print(f"Upload read failed: {exc}")
        temp_path.unlink(missing_ok=True)
        return JSONResponse({"detail": "Could not save the uploaded file."}, status_code=500)

    if size == 0:
        temp_path.unlink(missing_ok=True)
        return JSONResponse({"detail": "The uploaded file is empty."}, status_code=400)

    with temp_path.open("rb") as handle:
        if handle.read(5) != b"%PDF-":
            temp_path.unlink(missing_ok=True)
            return JSONResponse(
                {"detail": "This file is not a valid PDF."}, status_code=400
            )

    job_id = _new_job(filename, size)
    return JSONResponse(
        {"job_id": job_id, "filename": filename, "size": size},
        status_code=202,
        background=BackgroundTask(_process_upload, job_id, temp_path, filename, size),
    )


async def upload_job(request):
    job = _get_job(request.path_params["job_id"])
    if job is None:
        return JSONResponse({"detail": "Upload job not found."}, status_code=404)
    return JSONResponse(job)


async def chat(request):
    try:
        payload = await request.json()
    except Exception:  # noqa: BLE001
        return JSONResponse({"detail": "Invalid request body."}, status_code=400)

    question = str(payload.get("question", "")).strip()

    raw_ids = payload.get("document_ids")
    if isinstance(raw_ids, list):
        doc_ids = list(
            dict.fromkeys(
                str(item).strip() for item in raw_ids if str(item).strip()
            )
        )
    else:
        legacy_id = str(payload.get("document_id", "")).strip()
        doc_ids = [legacy_id] if legacy_id else []

    try:
        top_k = int(payload.get("top_k", 6))
    except (TypeError, ValueError):
        top_k = 6
    top_k = max(1, min(top_k, 12))

    if not question:
        return JSONResponse({"detail": "Ask a question first."}, status_code=400)
    if not doc_ids:
        return JSONResponse(
            {"detail": "Select at least one document to ask about."}, status_code=400
        )
    if len(doc_ids) > 12:
        return JSONResponse(
            {"detail": "You can ask about up to 12 documents at once."}, status_code=400
        )
    if len(question) > 4000:
        return JSONResponse(
            {"detail": "Please keep your question under 4,000 characters."},
            status_code=400,
        )

    documents = []
    for doc_id in doc_ids:
        doc, path = _document_pdf(doc_id)
        if doc is None:
            return JSONResponse(
                {"detail": f"Document {doc_id} is no longer available."},
                status_code=404,
            )
        if path is None:
            return JSONResponse(
                {
                    "detail": (
                        f"The PDF for {doc['filename']} is not available. "
                        "Re-upload it to ask questions."
                    )
                },
                status_code=409,
            )
        documents.append(doc)

    with _state_lock:
        index = _index
        chunks = _chunks
        unindexed = [
            doc["filename"] for doc in documents if _chunk_count(doc["filename"]) == 0
        ]

    if index is None or unindexed:
        detail = "The index is not ready yet. Please try again shortly."
        if unindexed:
            detail = f"Not indexed yet: {', '.join(unindexed)}"
        return JSONResponse({"detail": detail}, status_code=409)

    try:
        per_document_k = max(top_k, 4)

        def retrieve_all():
            # Cross-document scores must come from the same scoring model.
            multi = len(documents) > 1
            collected = []
            for doc in documents:
                collected.extend(
                    search(index, chunks, question, per_document_k, doc["filename"],
                           mode="always" if multi else "adaptive")
                )
            # Merge overlapping passages from different documents by score.
            seen = set()
            unique = []
            if multi:
                collected.sort(key=lambda x: x["rerank_score"], reverse=True)
            for item in collected:
                key = (item.get("source", ""), item.get("page", 0), item.get("text", ""))
                if key in seen:
                    continue
                seen.add(key)
                unique.append(item)
                if len(unique) >= max(top_k, 8):
                    break
            return unique

        sources = await run_in_threadpool(retrieve_all)
        ids = {doc["filename"]: doc["id"] for doc in documents}
        for source in sources:
            source["document_id"] = ids.get(source["source"])
    except Exception as exc:  # noqa: BLE001
        print(f"Retrieval failed: {exc}")
        return JSONResponse(
            {"detail": "Local retrieval failed. Please try again."}, status_code=500
        )

    if not sources:
        return JSONResponse(
            {"detail": "No relevant passages were found in the selected documents."},
            status_code=404,
        )

    try:
        answer = await run_in_threadpool(ask_llm, question, sources)
    except LLMError as exc:
        return JSONResponse(
            {"detail": str(exc), "kind": "llm_unavailable"}, status_code=503
        )
    except Exception as exc:  # noqa: BLE001
        print(f"LLM failed: {exc}")
        return JSONResponse(
            {
                "detail": "The local model could not answer. Check Ollama and try again.",
                "kind": "llm_error",
            },
            status_code=503,
        )

    return JSONResponse(
        {
            "answer": answer,
            "sources": sources,
            "documents": [
                {"id": doc["id"], "filename": doc["filename"]} for doc in documents
            ],
            "model": MODEL_NAME,
            "model_label": MODEL_LABEL,
        }
    )


def _clear_all_documents():
    global _index, _chunks, _docs
    with _ingest_lock:
        with _state_lock:
            _index = None
            _chunks = []
            _docs = {}
            for path in (
                MANIFEST_PATH,
                DATA_DIR / "index.faiss",
                DATA_DIR / CACHE,
                DATA_DIR / "chunks.json",
            ):
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass
            shutil.rmtree(DOCS_DIR, ignore_errors=True)
            shutil.rmtree(UPLOADS_DIR, ignore_errors=True)
            DOCS_DIR.mkdir(parents=True, exist_ok=True)
            UPLOADS_DIR.mkdir(parents=True, exist_ok=True)


async def clear_documents(request):
    if request.method != "DELETE":
        return JSONResponse({"detail": "Method not allowed."}, status_code=405)
    await run_in_threadpool(_clear_all_documents)
    return JSONResponse({"ok": True})


async def index_missing(request):
    return JSONResponse({"detail": "Not found."}, status_code=404)


initialize()


async def guard(request: Request, call_next):
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            return JSONResponse({"detail": "Cross-origin requests are not allowed."}, status_code=403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        "script-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
    )
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


app = Starlette(
    middleware=[Middleware(BaseHTTPMiddleware, dispatch=guard)],
    routes=[
        Route("/", homepage),
        Route("/api/health", health),
        Route("/api/documents", documents),
        Route("/api/documents/upload", upload_document, methods=["POST"]),
        Route("/api/documents", clear_documents, methods=["DELETE"]),
        Route("/api/documents/{doc_id}/page/{page}", document_page),
        Route("/api/documents/{doc_id}/search", document_search),
        Route("/api/jobs/{job_id}", upload_job),
        Route("/api/chat", chat, methods=["POST"]),
        Mount("/static", app=StaticFiles(directory=STATIC_DIR), name="static"),
        Route("/{path:path}", index_missing),
    ]
)
