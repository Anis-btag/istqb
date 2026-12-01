"""Subprocess entry point:  python -m execution.cli spec.json result.json

Running Playwright in its own process keeps Streamlit responsive and avoids
asyncio event-loop problems on Windows. Progress is printed as JSON lines.
"""
from __future__ import annotations

import json
import sys

from config import setup_logging

from .models import ExecutableTest
from .runner import ExecutionRunner, RunConfig


def main(spec_path: str, out_path: str) -> int:
    setup_logging()
    with open(spec_path, encoding="utf-8") as fh:
        spec = json.load(fh)
    config = RunConfig(**spec["config"])
    tests = [ExecutableTest(**t) for t in spec["tests"]]

    def progress(done: int, total: int, tc_id: str, status: str) -> None:
        print(json.dumps({"done": done, "total": total, "tc_id": tc_id, "status": status}), flush=True)

    result = ExecutionRunner(config).run(tests, progress)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(result.to_dict(), fh, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
