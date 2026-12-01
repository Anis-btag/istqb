"""Bug workflow: failed result -> tester review -> bug report (with duplicate check)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from storage.db import BUG_STATUSES, CLOSED_STATUSES, SEVERITIES, Database, now

_STOP = {"the", "a", "an", "is", "are", "was", "to", "of", "and", "in", "on", "for", "with", "not", "should", "be"}


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", (text or "").lower()) if t not in _STOP and len(t) > 1}


def _jaccard(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    return len(ta & tb) / len(ta | tb) if ta and tb else 0.0


def _seq(a: str, b: str) -> float:
    return SequenceMatcher(None, (a or "").lower(), (b or "").lower()).ratio() if a and b else 0.0


def _similarity(a: str, b: str) -> float:
    return max(_jaccard(a, b), _seq(a, b))


@dataclass
class DuplicateCandidate:
    bug_id: str
    title: str
    status: str
    score: float
    reasons: list[str]


def _error_text(bug: dict) -> str:
    ev = bug.get("evidence") or {}
    return " ".join(ev.get("errors", [])) or bug.get("actual_result", "")


def _failed_step(bug: dict) -> str:
    return (bug.get("evidence") or {}).get("failed_step", "")


def find_duplicates(db: Database, draft: dict, threshold: float = 0.55, include_closed: bool = True) -> list[DuplicateCandidate]:
    """Rank existing bugs by similarity to a draft. NEVER decides anything: the tester confirms."""
    weights = {"title": 0.30, "description": 0.15, "module": 0.10, "error": 0.25, "failed_step": 0.20}
    out = []
    for bug in db.list_bugs():
        if not include_closed and bug["status"] in CLOSED_STATUSES:
            continue
        parts = {
            "title": _similarity(draft.get("title", ""), bug["title"]),
            "description": _jaccard(draft.get("description", ""), bug["description"]),
            "module": 1.0 if draft.get("module") and draft.get("module") == bug["module"] else 0.0,
            "error": _similarity(_error_text(draft), _error_text(bug)),
            "failed_step": _similarity(_failed_step(draft), _failed_step(bug)),
        }
        usable = {k: w for k, w in weights.items()
                  if (k != "module" or (draft.get("module") and bug["module"]))
                  and (k != "error" or (_error_text(draft) and _error_text(bug)))
                  and (k != "failed_step" or (_failed_step(draft) and _failed_step(bug)))}
        score = sum(parts[k] * w for k, w in usable.items()) / sum(usable.values())
        same_tc = (draft.get("reference") or {}).get("test_case") and \
                  (draft.get("reference") or {}).get("test_case") == (bug.get("reference") or {}).get("test_case")
        if same_tc:
            score = min(1.0, score + 0.15)
        if score >= threshold:
            reasons = [f"{k} similarity {parts[k]:.0%}" for k in usable if parts[k] >= 0.5]
            if same_tc:
                reasons.append("same test case")
            out.append(DuplicateCandidate(bug["bug_id"], bug["title"], bug["status"], round(score, 2), reasons))
    return sorted(out, key=lambda c: c.score, reverse=True)


def suggest_severity(result: dict, tc: dict) -> tuple[str, str]:
    """Heuristic SUGGESTION only; the tester decides."""
    text = f"{tc.get('objective', '')} {tc.get('expected_result', '')} {result.get('actual', '')}".lower()
    if re.search(r"crash|data loss|security|payment|unauthori[sz]ed|exception|500", text):
        return "Critical", "Mentions security, payment, data loss or a crash."
    if result["status"] == "ERROR":
        return "Minor", "The step could not be executed; verify whether it is a real defect or a test issue."
    if tc.get("type") == "positive":
        return "Major", "A positive (happy-path) scenario does not work."
    return "Major", "The application does not enforce an expected rule/validation."


def build_bug_draft(result: dict, tc: dict, feature: dict | None, run: dict, settings: dict | None = None) -> dict:
    """Pre-fill a bug report from a failed result. Nothing is saved."""
    settings = settings or {}
    severity, why = suggest_severity(result, tc)
    kind = "failed" if result["status"] == "FAIL" else "could not be executed"
    short = (result.get("actual") or result.get("error") or "unexpected behaviour")[:90]
    steps = [f"{i}. {s}" for i, s in enumerate(tc.get("steps", []), 1)]
    if tc.get("test_data"):
        steps.append("Test data: " + ", ".join(f"{k}={v!r}" if "pass" not in k.lower() else f"{k}=***" for k, v in tc["test_data"].items()))
    module = (feature or {}).get("title") or tc.get("user_story", "")
    errors = [e for e in (result.get("error"),) if e] + result.get("console_log", [])[:5]
    return {
        "title": f"[{tc['id']}] {tc.get('objective', '')}: {short}",
        "description": (f"Automated test {tc['id']} ({tc.get('objective', '')}) {kind} at step "
                        f"{result.get('failed_step_index')}: {result.get('failed_step')}. "
                        f"Observed: {result.get('actual') or result.get('error')}"),
        "module": module,
        "version": settings.get("app_version", ""),
        "preconditions": tc.get("preconditions", ""),
        "steps_to_reproduce": steps,
        "expected_result": tc.get("expected_result", ""),
        "actual_result": result.get("actual") or result.get("error") or "",
        "impact": f"Users may be unable to {tc.get('objective', 'complete this scenario').lower()}. (Tester: refine.)",
        "evidence": {
            "screenshots": [result["screenshot"]] if result.get("screenshot") else [],
            "errors": errors, "urls": [result.get("url", "")], "failed_step": result.get("failed_step", ""),
            "environment": run.get("environment", {}), "browser": run.get("browser", ""),
            "occurrences": [{"run_id": result["run_id"], "result_id": result["id"], "tc_id": tc["id"], "date": result.get("started_at", "")}],
        },
        "reference": {"requirement": tc.get("user_story", ""), "acceptance_criterion": tc.get("acceptance_criterion", ""),
                      "test_case": tc["id"], "run_id": result["run_id"], "website": run.get("website_url", "")},
        "reporter": settings.get("tester", ""),
        "status": "Open", "assigned_to": "", "fixed_by": "", "date_opened": now(), "date_closed": "",
        "severity": severity, "severity_reason": why, "duplicate_of": "",
    }


def confirm_new_bug(db: Database, draft: dict, result_id: int) -> str:
    """Tester confirmed the failure is a distinct new defect."""
    draft = {k: v for k, v in draft.items() if k != "severity_reason"}
    _validate(draft)
    bug_id = db.insert_bug(draft)
    db.set_review(result_id, "confirmed", bug_id)
    return bug_id


def link_to_existing(db: Database, bug_id: str, result: dict) -> None:
    """Tester decided this failure is another occurrence of an existing bug: add evidence, no new report."""
    bug = db.get_bug(bug_id)
    if bug is None:
        raise ValueError(f"Unknown bug {bug_id}")
    ev = bug["evidence"] or {}
    ev.setdefault("occurrences", []).append({"run_id": result["run_id"], "result_id": result["id"],
                                              "tc_id": result["tc_id"], "date": result.get("started_at", "")})
    if result.get("screenshot") and result["screenshot"] not in ev.setdefault("screenshots", []):
        ev["screenshots"].append(result["screenshot"])
    ref = bug["reference"] or {}
    extra = ref.setdefault("also_seen_in", [])
    if result["tc_id"] not in extra and result["tc_id"] != ref.get("test_case"):
        extra.append(result["tc_id"])
    db.update_bug(bug_id, evidence=ev, reference=ref)
    db.set_review(result["id"], "confirmed", bug_id)


def dismiss_failure(db: Database, result_id: int) -> None:
    """Tester judged the failure not to be a software bug (test issue, environment, ...)."""
    db.set_review(result_id, "dismissed", None)


def mark_duplicate(db: Database, bug_id: str, duplicate_of: str) -> None:
    if bug_id == duplicate_of or db.get_bug(duplicate_of) is None:
        raise ValueError("Pick a different, existing bug as the original.")
    db.update_bug(bug_id, status="Duplicate", duplicate_of=duplicate_of, date_closed=now())


def update_status(db: Database, bug_id: str, status: str, **extra) -> None:
    if status not in BUG_STATUSES:
        raise ValueError(f"Unknown status '{status}'.")
    bug = db.get_bug(bug_id)
    if bug is None:
        raise ValueError(f"Unknown bug {bug_id}")
    fields = dict(extra, status=status)
    if status in CLOSED_STATUSES:
        fields["date_closed"] = bug["date_closed"] or now()
    else:
        fields["date_closed"] = ""
    db.update_bug(bug_id, **fields)


def _validate(bug: dict) -> None:
    missing = [f for f in ("title", "description", "expected_result", "actual_result", "severity") if not bug.get(f)]
    if missing:
        raise ValueError(f"Bug report is missing: {', '.join(missing)}")
    if bug["severity"] not in SEVERITIES:
        raise ValueError(f"Severity must be one of {SEVERITIES}")
    if bug.get("status") not in BUG_STATUSES:
        raise ValueError(f"Status must be one of {BUG_STATUSES}")
