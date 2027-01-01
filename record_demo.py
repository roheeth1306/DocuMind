"""Capture a captioned walkthrough using a temporary library and a fresh Edge context."""
import os
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright
import imageio_ffmpeg


def capture(folder):
    os.environ["DOCUMIND_DATA_DIR"] = str(folder / "library")
    import server
    service = uvicorn.Server(uvicorn.Config(server.app, host="127.0.0.1", port=0, log_level="warning"))
    thread = threading.Thread(target=service.run, daemon=True)
    thread.start()
    while not service.started:
        if not thread.is_alive():
            raise RuntimeError("Startup failed")
        time.sleep(.1)
    port = service.servers[0].sockets[0].getsockname()[1]
    frames = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", headless=True)
        page = browser.new_page(viewport=dict(width=1440,height=810))
        page.set_default_timeout(90000)
        page.goto(f"http://127.0.0.1:{port}", wait_until="networkidle")
        def snap(title, seconds):
            page.wait_for_timeout(500)
            path = folder / f"shot{len(frames)}.png"
            page.screenshot(path=path)
            frame = Image.new("RGB",(1440,900),"#101921")
            frame.paste(Image.open(path))
            draw = ImageDraw.Draw(frame)
            font = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf",26)
            draw.text((38,835), "DocuMind", font=font, fill="#69e3c3")
            draw.text((210,835), title, font=font, fill="white")
            frame.save(path)
            print(title, flush=True)
            frames.append((path, seconds))
        snap("Ask a question, then check the original PDF.", 3)
        page.click("#uploadBtn")
        page.set_input_files("#uploadFileInput","tests/fixtures/projections.pdf")
        snap("01    Start with the Federal Reserve economic projections.",3)
        page.click("#uploadSubmitBtn")
        snap("02    Extract text and tables, then build a local search index.",3)
        page.locator("#uploadSubmitBtn").filter(has_text="Done").click()
        page.fill("#chatInput","What December median real GDP growth is projected for 2025 in Table 1? Give only the percentage and source number.")
        snap("03    Specify the measure, the year and the table.",4)
        def ask():
            with page.expect_response("**/api/chat") as event:
                page.click("#sendBtn")
            response = event.value
            print(ascii(response.text()[:200]),flush=True)
            assert response.ok
            page.wait_for_timeout(1300)
            return response.json()["answer"]
        result = ask()
        assert "2.1" in result and "conflict" not in result.lower()
        snap("04    Qdrant combines semantic search and BM25. Qwen answers locally.",5)
        page.locator(".source-details-toggle").first.click()
        page.locator(".source-card").first.scroll_into_view_if_needed()
        snap("05    Inspect the retrieved rows and their page numbers.",5)
        page.locator('.source-chip[data-page="2"]').first.click()
        page.wait_for_selector("#pdfPageImage:visible")
        snap("06    Open page 2 to verify the value against the original table.",5)
        page.click("#closePdfBtn")
        page.locator(".source-details-toggle").first.click()
        page.fill("#chatInput","What was the closing share price of Apple on December 18, 2024?")
        snap("07    Try a question the report cannot answer.",3)
        answer = ask()
        assert "not" in answer.lower() or "no " in answer.lower()
        snap("08    The assistant flags missing evidence. The PDF stays local.",5)
        browser.close()
    service.should_exit = True
    thread.join(8)
    manifest = folder / "frames.txt"
    manifest.write_text("".join(f"file '{p.name}'\nduration {s}\n" for p,s in frames)+f"file '{frames[-1][0].name}'\n")
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),"-loglevel","error","-y","-f","concat","-i",str(manifest),
                    "-vf","fps=24","-c:v","libx264","-preset","veryfast","-crf","16","-pix_fmt","yuv420p",
                    "-movflags","+faststart","docs/DocuMind.mp4"],check=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        capture(Path(temp))
