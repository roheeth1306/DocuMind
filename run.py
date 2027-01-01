"""Launch the DocuMind workspace UI.

Usage:
    venv\\Scripts\\python.exe run.py

The existing Streamlit app (app.py) is still available and untouched.
"""

import os
import threading
import webbrowser

import uvicorn

HOST = os.environ.get("DOCUMIND_HOST", "127.0.0.1")
PORT = int(os.environ.get("DOCUMIND_PORT", "8000"))
URL = f"http://{HOST}:{PORT}"


def open_browser():
    try:
        webbrowser.open(URL)
    except Exception:
        pass


if __name__ == "__main__":
    print(f"DocuMind is starting at {URL}")
    threading.Timer(1.2, open_browser).start()
    uvicorn.run("server:app", host=HOST, port=PORT, reload=False)
