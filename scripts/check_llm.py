"""Quick Ollama check:  python scripts/check_llm.py"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from generator.llm_client import ask_llm, check_connection  # noqa: E402
from generator.prompts import SYSTEM_PROMPT  # noqa: E402

ok, message = check_connection()
print(message)
if not ok:
    sys.exit(1)
raw = ask_llm(SYSTEM_PROMPT, "Generate one simple test case for a login page. Return a JSON array with one test case.")
print("Raw response:\n", raw)
print("JSON OK, items:", len(json.loads(raw)))
