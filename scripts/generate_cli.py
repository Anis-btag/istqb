"""Generate test cases without the UI:  python scripts/generate_cli.py requirements/requirements.json out.json"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import setup_logging  # noqa: E402
from generator.generator import generate_with_report  # noqa: E402

setup_logging()
src = sys.argv[1] if len(sys.argv) > 1 else "requirements/requirements.json"
out = sys.argv[2] if len(sys.argv) > 2 else "generated_test_cases.json"
cases = []
for feature in json.loads(Path(src).read_text(encoding="utf-8")):
    result = generate_with_report(feature)
    print(f"{feature['id']}: {len(result.test_cases)} test cases, attempts={result.attempts}, status={result.report.summary()}")
    cases += result.test_cases
Path(out).write_text(json.dumps(cases, indent=2, ensure_ascii=False), encoding="utf-8")
print("Saved", out)
