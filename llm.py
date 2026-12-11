"""Talk to the local language model through Ollama."""

import re

import requests

from config import LLM_TIMEOUT_SECONDS, MODEL_NAME, OLLAMA_URL


class LLMError(Exception):
    """A problem talking to the local model, with a friendly message."""

    def __init__(self, message, status_code=503):
        super().__init__(message)
        self.status_code = status_code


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


def ask_llm(question, chunks):
    """Send the prompt to Ollama and return the answer text."""
    prompt = build_prompt(question, chunks)

    try:
        response = requests.post(
            f"{OLLAMA_URL}/api/chat",
            json={
                "model": MODEL_NAME,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "think": False,  # skip the long "thinking" phase for faster answers
                "options": {"temperature": 0.2},  # low = stick to the facts
            },
            timeout=(5, LLM_TIMEOUT_SECONDS),
        )
    except requests.exceptions.ConnectionError:
        raise LLMError(f"Cannot reach Ollama at {OLLAMA_URL}. Start Ollama and try again.", 503)
    except requests.exceptions.Timeout:
        raise LLMError("The local model took too long to respond. Try a shorter question or fewer sources.", 504)
    except requests.exceptions.RequestException as error:
        raise LLMError(f"Could not talk to Ollama: {error}", 503)

    if response.status_code == 404:
        raise LLMError(f"The model '{MODEL_NAME}' is not installed. Run: ollama pull {MODEL_NAME}", 503)
    if not response.ok:
        try:
            detail = response.json().get("error", "")
        except ValueError:
            detail = response.text[:200]
        raise LLMError(f"Ollama returned an error ({response.status_code}): {detail}", 502)

    try:
        answer = response.json().get("message", {}).get("content", "")
    except ValueError:
        raise LLMError("Ollama sent a reply that could not be read. Try again.", 502)

    # Some models still print their reasoning in <think> tags; hide it.
    answer = re.sub(r"<think>.*?</think>", "", answer, flags=re.DOTALL).strip()
    if not answer:
        raise LLMError("The model returned an empty answer. Try again.", 502)
    return answer


def check_ollama():
    """Report whether Ollama is running and whether the configured model is installed."""
    try:
        response = requests.get(f"{OLLAMA_URL}/api/tags", timeout=2)
        response.raise_for_status()
        names = [item.get("name", "") for item in response.json().get("models", [])]
    except Exception:
        return {"reachable": False, "model_available": False}

    def normal(name):
        name = name.lower()
        return name if ":" in name else name + ":latest"

    available = any(normal(name) == normal(MODEL_NAME) for name in names)
    return {"reachable": True, "model_available": available}
