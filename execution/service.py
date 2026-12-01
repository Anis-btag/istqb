"""Run tests in a subprocess and return a RunResult."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path
from typing import Callable

from config import BASE_DIR

from .models import CaseResult, ExecutableTest, RunResult
from .runner import RunConfig


def run_in_subprocess(config: RunConfig, tests: list[ExecutableTest],
                      progress: Callable[[int, int, str, str], None] | None = None) -> RunResult:
    with tempfile.TemporaryDirectory() as tmp:
        spec, out = Path(tmp) / "spec.json", Path(tmp) / "result.json"
        spec.write_text(json.dumps({"config": asdict(config), "tests": [asdict(t) for t in tests]}), encoding="utf-8")
        proc = subprocess.Popen([sys.executable, "-m", "execution.cli", str(spec), str(out)], cwd=BASE_DIR,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
        for line in proc.stdout:  # type: ignore[union-attr]
            try:
                msg = json.loads(line)
                if progress:
                    progress(msg["done"], msg["total"], msg["tc_id"], msg["status"])
            except (json.JSONDecodeError, KeyError):
                continue
        stderr = proc.stderr.read()  # type: ignore[union-attr]
        proc.wait()
        if proc.returncode != 0 or not out.exists():
            raise RuntimeError(f"Test runner process failed (exit {proc.returncode}):\n{stderr[-1500:]}")
        data = json.loads(out.read_text(encoding="utf-8"))
    results = [CaseResult(**r) for r in data.pop("results")]
    return RunResult(**data, results=results)
