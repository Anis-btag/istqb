"""Thin wrapper around the local Ollama server."""
import logging
import os

import ollama
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

MODEL = os.getenv("OLLAMA_MODEL", "qwen3.5:9b")
HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
TIMEOUT = float(os.getenv("OLLAMA_TIMEOUT", "600"))
TEMPERATURE = float(os.getenv("OLLAMA_TEMPERATURE", "0.2"))

client = ollama.Client(host=HOST, timeout=TIMEOUT)


def ask_llm(system: str, prompt: str) -> str:
    kwargs = {}
    think = os.getenv("OLLAMA_THINK", "").strip().lower()
    if think in ("true", "false"):
        kwargs["think"] = think == "true"

    response = client.chat(
        model=MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
        format="json",
        options={"temperature": TEMPERATURE},
        **kwargs,
    )
    return response.message.content


def check_connection() -> tuple[bool, str]:
    """Return (ok, message). Never raises."""
    try:
        listing = client.list()
        names = [m.model for m in listing.models]
    except Exception as exc:  # connection refused, timeout, ...
        return False, f"Cannot reach Ollama at {HOST}: {exc}"
    wanted = {MODEL, f"{MODEL}:latest"}
    if not wanted & set(names):
        return False, (
            f"Ollama is running but model '{MODEL}' is not installed. "
            f"Run: ollama pull {MODEL}  (installed: {', '.join(names) or 'none'})"
        )
    return True, f"Ollama is reachable at {HOST} and model '{MODEL}' is installed."
