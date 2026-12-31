"""Run with python -m tests.test_rfc from the project root."""
import asyncio
import json
import os
import sys
from unittest.mock import AsyncMock
import shutil
import tempfile
from pathlib import Path


CASES = [
    ("What does HTTP status code 404 mean?", 138),
    ("What does 307 Temporary Redirect indicate?", 136),
    ("What does a 503 Service Unavailable response indicate?", 143),
    ("Which response tells a client that the content it sent was too large?", 140),
    ("Which status indicates the request succeeded and created a new resource?", 128),
]

def main():
    with tempfile.TemporaryDirectory() as folder:
        os.environ["DOCUMIND_DATA_DIR"] = folder
        import server
        from vector_store import load_store, search

        assert server.DATA_DIR == Path(folder)
        for pdf in (Path("sample_docs/Nova_Retail_Annual_Report_FY2025.pdf"),
                    Path(__file__).parent / "fixtures" / "rfc9110.pdf"):
            upload = server.UPLOADS_DIR / pdf.name
            shutil.copyfile(pdf, upload)
            size = upload.stat().st_size
            job = server._new_job(pdf.name, size)
            server._process_upload(job, upload, pdf.name, size)
            result = server._get_job(job)
            print(result, flush=True)
            assert result["status"] == "done"
        index, chunks = load_store(folder)
        assert chunks == server._chunks
        for question, page in CASES:
            hits = search(index, chunks, question, 5, pdf.name)
            pages = [hit["page"] for hit in hits]
            print(question, pages, flush=True)
            assert all(hit["source"] == pdf.name for hit in hits)
            assert page in pages
        assert not search(index, chunks, "404", source="absent.pdf")
        if "--answer" in sys.argv:
            request = AsyncMock()
            request.json.return_value = {
                "document_ids": [result["document_id"]],
                "question": "What does 503 Service Unavailable mean? Give a one-sentence answer with the page.",
            }
            response = asyncio.run(server.chat(request))
            body = json.loads(response.body)
            assert response.status_code == 200, body
            print(body["answer"], [hit["page"] for hit in body["sources"]])
            assert 143 in [hit["page"] for hit in body["sources"]]
        server._clear_all_documents()
        assert load_store(folder) == (None, None)


if __name__ == "__main__":
    main()
