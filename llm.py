import os

import requests

# Everything stays local. Override with environment variables if needed.
OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_URL = f"{OLLAMA_BASE_URL}/api/chat"
MODEL_NAME = os.environ.get("DOCUMIND_MODEL", "qwen3.5:4b")
MODEL_LABEL = os.environ.get("DOCUMIND_MODEL_LABEL", "Qwen 3.5 4B")
REQUEST_TIMEOUT = int(os.environ.get("DOCUMIND_LLM_TIMEOUT", "300"))


class LLMError(RuntimeError):
    """Raised when the local Ollama model cannot produce an answer."""


def build_prompt(question, chunks):
    """Put the retrieved chunks and the question into one prompt."""
    context = ""
    for i, chunk in enumerate(chunks, start=1):
        context += f"[Source {i}: {chunk['source']}, page {chunk['page']}]\n"
        context += chunk["text"] + "\n\n"

    return (
        "You are a document assistant. Answer the question using ONLY the "
        "sources below. If the answer is not in the sources, say: "
        "'I could not find enough information in the documents.' "
        "Mention the source numbers you used.\n\n"
        f"{context}"
        f"Question: {question}\nAnswer:"
    )


def ask_llm(question, chunks, model=None, timeout=None):
    """Send the prompt to Ollama and return the answer text.

    The signature stays compatible with the original Streamlit app. Failures
    are converted into friendly LLMError messages so both UIs can show them.
    """
    prompt = build_prompt(question, chunks)
    model = model or MODEL_NAME
    timeout = timeout or REQUEST_TIMEOUT

    try:
        response = requests.post(
            OLLAMA_URL,
            json={
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "think": False,  # skip the long "thinking" phase for faster answers
                "options": {"temperature": 0.2},  # low = stick to the facts
            },
            timeout=timeout,
        )
    except requests.exceptions.ConnectionError as exc:
        raise LLMError(
            f"Cannot reach Ollama at {OLLAMA_BASE_URL}. "
            "Start Ollama with `ollama serve` and try again."
        ) from exc
    except requests.exceptions.Timeout as exc:
        raise LLMError(
            "The local model took too long to respond. "
            "Try a shorter question or regenerate the answer."
        ) from exc
    except requests.exceptions.RequestException as exc:
        raise LLMError(f"Ollama request failed: {exc}") from exc

    if response.status_code == 404:
        raise LLMError(
            f"The model `{model}` is not installed in Ollama. "
            f"Run `ollama pull {model}` or set DOCUMIND_MODEL."
        )

    try:
        response.raise_for_status()
    except requests.exceptions.HTTPError as exc:
        detail = response.text[:300].strip()
        raise LLMError(
            f"Ollama returned an error ({response.status_code}). {detail}"
        ) from exc

    try:
        content = response.json()["message"]["content"].strip()
    except (KeyError, TypeError, ValueError) as exc:
        raise LLMError("Ollama returned an unexpected response.") from exc

    if not content:
        raise LLMError("The local model returned an empty answer.")
    return content


def get_ollama_status():
    """Check whether Ollama and the configured model are available."""
    status = {
        "reachable": False,
        "model": MODEL_NAME,
        "model_label": MODEL_LABEL,
        "model_available": False,
        "models": [],
        "url": OLLAMA_BASE_URL,
        "error": None,
    }
    try:
        response = requests.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=2)
        response.raise_for_status()
        names = [m.get("name", "") for m in response.json().get("models", [])]
        status["reachable"] = True
        status["models"] = names
        base = MODEL_NAME.split(":")[0]
        status["model_available"] = any(
            name == MODEL_NAME or name.split(":")[0] == base for name in names
        )
    except Exception as exc:  # noqa: BLE001 - status must never crash the UI
        status["error"] = str(exc)
    return status


if __name__ == "__main__":
    from document_processor import extract_pages, chunk_pages
    from vector_store import build_index, search

    pages = extract_pages("sample.pdf")
    chunks = chunk_pages(pages, "sample.pdf")
    index = build_index(chunks)

    question = "What is a balance sheet?"
    top_chunks = search(index, chunks, question)

    print("Answer:\n")
    print(ask_llm(question, top_chunks))
