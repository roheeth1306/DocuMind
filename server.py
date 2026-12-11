"""DocuMind web server: a local FastAPI app that serves the UI and the document Q&A API.

Run with:  python server.py
"""

import base64
import logging
import mimetypes
import os
import re
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import List, Optional
from urllib.parse import urlparse

import pymupdf
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from config import (
    DATA_DIR,
    DEFAULT_TOP_K,
    EMBEDDING_MODEL,
    HOST,
    MAX_DOCUMENTS,
    MAX_QUESTION_CHARS,
    MAX_SEARCH_MATCHES,
    MAX_TOP_K,
    MAX_UPLOAD_MB,
    MODEL_LABEL,
    MODEL_NAME,
    OLLAMA_URL,
    PORT,
    STATIC_DIR,
)
from document_processor import PDF_LOCK
from library import ID_RE, DocumentLibrary
from llm import LLMError, ask_llm, check_ollama
from vector_store import search_many

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("documind")

# Windows can map .js to text/plain, which browsers reject for ES modules.
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")

LOCAL_HOSTS = {"127.0.0.1", "localhost"}
NO_ANSWER = "I could not find enough information in the documents."

library = DocumentLibrary(DATA_DIR)
upload_dir = DATA_DIR / "uploads"
upload_dir.mkdir(parents=True, exist_ok=True)

# Indexing runs one document at a time in the background.
executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="indexer")
jobs = {}
jobs_lock = threading.Lock()

app = FastAPI(title="DocuMind", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=sorted(LOCAL_HOSTS | {"testserver"}))


# --------------------------------------------------------------------------
# Safety headers, same-origin guard and friendly errors
# --------------------------------------------------------------------------
@app.middleware("http")
async def guard(request: Request, call_next):
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        if origin and urlparse(origin).hostname not in LOCAL_HOSTS:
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


@app.exception_handler(RequestValidationError)
async def validation_error(_request: Request, _error: RequestValidationError):
    return JSONResponse({"detail": "The request was not valid. Please refresh the page and try again."}, status_code=422)


@app.exception_handler(Exception)
async def unexpected_error(_request: Request, error: Exception):
    log.exception("Unhandled error: %s", error)
    return JSONResponse({"detail": "Something went wrong on the server. Check the terminal for details."}, status_code=500)


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def require_document(document_id: str):
    meta = library.get(document_id) if ID_RE.match(document_id or "") else None
    if not meta:
        raise HTTPException(status_code=404, detail="That document was not found. It may have been removed.")
    return meta


def clean_filename(name: Optional[str]) -> str:
    name = (name or "document.pdf").replace("\\", "/").split("/")[-1]
    name = re.sub(r"[\x00-\x1f]", "", name).strip()
    return name[:200] or "document.pdf"


def set_job(job_id: str, **changes):
    with jobs_lock:
        if job_id in jobs:
            jobs[job_id].update(changes)


def prune_jobs():
    cutoff = time.time() - 3600
    with jobs_lock:
        for job_id in [key for key, job in jobs.items() if job["created"] < cutoff and job["status"] in ("done", "error")]:
            jobs.pop(job_id, None)


def public_job(job: dict) -> dict:
    return {key: value for key, value in job.items() if key != "created"}


def run_index_job(job_id: str, tmp_path, filename: str):
    set_job(job_id, status="processing", stage="Starting…")

    def progress(percent, stage, pages=None, chunks=None):
        changes = {"progress": round(min(percent, 100), 1), "stage": stage}
        if pages is not None:
            changes["pages"] = pages
        if chunks is not None:
            changes["chunks"] = chunks
        set_job(job_id, **changes)

    try:
        record, existed = library.add_document(tmp_path, filename, progress)
        set_job(
            job_id,
            status="done",
            progress=100,
            stage="Ready",
            document_id=record["id"],
            filename=record["filename"],
            pages=record["pages"],
            chunks=record["chunks"],
            duplicate=existed,
        )
    except ValueError as error:
        set_job(job_id, status="error", error=str(error))
    except Exception:
        log.exception("Indexing failed for %s", filename)
        set_job(job_id, status="error", error="Could not read this PDF. It may be damaged or password-protected.")
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass


# --------------------------------------------------------------------------
# Routes
# --------------------------------------------------------------------------
@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "model": MODEL_NAME,
        "model_label": MODEL_LABEL,
        "ollama_url": OLLAMA_URL,
        "ollama": check_ollama(),
        "embedding_model": EMBEDDING_MODEL,
        "documents": len(library.list_documents()),
        "chunks": library.total_chunks(),
    }


@app.get("/api/documents")
def list_documents():
    return {"documents": library.list_documents()}


@app.delete("/api/documents")
def clear_documents():
    return {"deleted": library.clear()}


@app.delete("/api/documents/{document_id}")
def delete_document(document_id: str):
    require_document(document_id)
    library.delete(document_id)
    return {"deleted": 1}


@app.post("/api/documents/upload", status_code=202)
def upload_document(file: UploadFile = File(...)):
    filename = clean_filename(file.filename)
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")
    if len(library.list_documents()) >= MAX_DOCUMENTS:
        raise HTTPException(status_code=400, detail=f"The library is full ({MAX_DOCUMENTS} documents). Remove some first.")

    prune_jobs()
    limit = MAX_UPLOAD_MB * 1024 * 1024
    tmp_path = upload_dir / f"{uuid.uuid4().hex}.pdf"
    size = 0
    try:
        with open(tmp_path, "wb") as out:
            first = True
            while True:
                block = file.file.read(1024 * 1024)
                if not block:
                    break
                if first:
                    if not block.lstrip(b"\x00 \t\r\n").startswith(b"%PDF"):
                        raise HTTPException(status_code=400, detail="This file does not look like a valid PDF.")
                    first = False
                size += len(block)
                if size > limit:
                    raise HTTPException(status_code=413, detail=f"That file is too large (limit {MAX_UPLOAD_MB} MB).")
                out.write(block)
        if size == 0:
            raise HTTPException(status_code=400, detail="That file is empty.")
    except Exception:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise

    job_id = uuid.uuid4().hex
    job = {
        "job_id": job_id,
        "status": "queued",
        "progress": 0,
        "stage": "Waiting to start…",
        "filename": filename,
        "created": time.time(),
    }
    with jobs_lock:
        jobs[job_id] = job
    executor.submit(run_index_job, job_id, tmp_path, filename)
    return public_job(job)


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="That upload is no longer being tracked.")
        return public_job(job)


@app.get("/api/documents/{document_id}/page/{page_number}")
def get_page(document_id: str, page_number: int, zoom: float = 1.0, q: str = "", hit: int = 0):
    require_document(document_id)
    zoom = min(max(zoom, 0.25), 4.0)
    scale = min(max(zoom * 1.6, 1.5), 4.0)  # render sharper than the on-screen size
    query = q.strip()

    try:
        with PDF_LOCK:
            with pymupdf.open(library.pdf_path(document_id)) as pdf:
                count = pdf.page_count
                if page_number < 1 or page_number > count:
                    raise HTTPException(status_code=404, detail=f"This document has {count} pages.")
                page = pdf[page_number - 1]
                width, height = page.rect.width, page.rect.height

                if len(query) >= 2:
                    for position, rect in enumerate(page.search_for(query)[:200]):
                        annot = page.add_highlight_annot(rect)
                        annot.set_colors(stroke=(0.0, 0.85, 1.0) if position == hit else (1.0, 0.85, 0.2))
                        annot.update()

                pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
                png = pixmap.tobytes("png")
    except HTTPException:
        raise
    except Exception:
        log.exception("Could not render page %s of %s", page_number, document_id)
        raise HTTPException(status_code=500, detail="This page could not be rendered.")

    return {
        "page": page_number,
        "page_count": count,
        "width": round(width, 2),
        "height": round(height, 2),
        "image": "data:image/png;base64," + base64.b64encode(png).decode("ascii"),
    }


@app.get("/api/documents/{document_id}/search")
def search_document(document_id: str, q: str = ""):
    require_document(document_id)
    query = q.strip()
    if len(query) < 2:
        return {"query": query, "matches": [], "truncated": False}

    matches, truncated = [], False
    try:
        with PDF_LOCK:
            with pymupdf.open(library.pdf_path(document_id)) as pdf:
                for number in range(pdf.page_count):
                    for hit in range(len(pdf[number].search_for(query))):
                        if len(matches) >= MAX_SEARCH_MATCHES:
                            truncated = True
                            break
                        matches.append({"page": number + 1, "hit": hit})
                    if truncated:
                        break
    except Exception:
        log.exception("Search failed in %s", document_id)
        raise HTTPException(status_code=500, detail="Searching this document failed.")
    return {"query": query, "matches": matches, "truncated": truncated}


class ChatRequest(BaseModel):
    document_ids: List[str]
    question: str
    top_k: Optional[int] = None


@app.post("/api/chat")
def chat(request: ChatRequest):
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Please type a question.")
    if len(question) > MAX_QUESTION_CHARS:
        raise HTTPException(status_code=400, detail=f"Questions are limited to {MAX_QUESTION_CHARS} characters.")

    ids = list(dict.fromkeys(request.document_ids))
    if not ids:
        raise HTTPException(status_code=400, detail="Select at least one document first.")
    for document_id in ids:
        require_document(document_id)

    top_k = min(max(request.top_k or DEFAULT_TOP_K, 1), MAX_TOP_K)
    sources = search_many(library.stores_for(ids), question, top_k)

    if sources:
        try:
            answer = ask_llm(question, sources)
        except LLMError as error:
            raise HTTPException(status_code=error.status_code, detail=str(error))
    else:
        answer = NO_ANSWER

    return {
        "answer": answer,
        "sources": [
            {
                "source": item["source"],
                "document_id": item.get("document_id", ""),
                "page": item["page"],
                "text": item["text"],
                "score": round(item["score"], 4),
            }
            for item in sources
        ],
        "model": MODEL_NAME,
        "model_label": MODEL_LABEL,
    }


# --------------------------------------------------------------------------
# Front end
# --------------------------------------------------------------------------
@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return FileResponse(STATIC_DIR / "favicon.svg", media_type="image/svg+xml")


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def main():
    import uvicorn
    import webbrowser

    url = f"http://{HOST}:{PORT}"
    print(f"\n  DocuMind is running at {url}\n  Press Ctrl+C to stop.\n")

    # Load the embedding model in the background so the first upload is quicker.
    def warm_up():
        try:
            from embedder import get_model

            get_model()
        except Exception:
            log.exception("Could not load the embedding model")

    threading.Thread(target=warm_up, daemon=True).start()
    if os.environ.get("DOCUMIND_NO_BROWSER") != "1":
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host=HOST, port=PORT, log_level="info")


if __name__ == "__main__":
    main()
