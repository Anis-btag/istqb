"""Tests that need a running Ollama server. If it is unavailable they are SKIPPED with an explicit
'OLLAMA UNAVAILABLE' reason (shown in the summary) - never reported as passed."""
import json
from pathlib import Path

from generator.generator import generate_with_report
from generator.llm_client import ask_llm, check_connection
from generator.prompts import SYSTEM_PROMPT

ROOT = Path(__file__).resolve().parents[1]


def test_ollama_connectivity(ollama_available):
    ok, message = check_connection()
    assert ok, message


def test_llm_returns_parseable_json(ollama_available):
    raw = ask_llm(SYSTEM_PROMPT, "Generate one simple test case for a login page. Return a JSON array with one test case.")
    assert json.loads(raw)


def test_live_generation_on_sample_requirements(ollama_available):
    feature = json.loads((ROOT / "requirements" / "requirements.json").read_text(encoding="utf-8"))[0]
    result = generate_with_report(feature)
    assert result.test_cases, result.report.summary()
    ids = [t["id"] for t in result.test_cases]
    assert len(ids) == len(set(ids))
    print("coverage:", result.report.coverage, "problems:", result.report.summary())
