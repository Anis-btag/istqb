"""Translate generated (natural-language) test cases into executable actions.

Design rule: never guess. A step that cannot be mapped to an action with a
concrete target and a literal value makes the whole test BLOCKED. Anything
uncertain makes it REVIEW, which the runner only executes after the tester
approved it. Only fully understood tests are READY.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Callable

from .actions import TARGET_KINDS, Action, validate_action
from .profile import SiteProfile, normalize

logger = logging.getLogger(__name__)

READY, REVIEW, BLOCKED = "READY", "REVIEW", "BLOCKED"

_DESTRUCTIVE = [
    r"delete", r"remove (my |the )?account", r"deactivate", r"close (my |the )?account",
    r"cancel (my |the )?(subscription|account|order)", r"\bpay\b", r"payment", r"purchase",
    r"\bbuy\b", r"place (the |an |your )?order", r"confirm (the |your )?order", r"\bfinish\b",
    r"\btransfer\b", r"withdraw", r"unsubscribe", r"sign ?up", r"\bregister", r"create (an |a |new )?account",
    r"\bsubscribe", r"submit (the |an )?order", r"\bwipe\b", r"reset (the )?(database|data)",
]


@dataclass
class TranslationResult:
    status: str
    actions: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def is_destructive(text: str, extra: list[str] | None = None) -> bool:
    low = text.lower()
    patterns = _DESTRUCTIVE + [re.escape(k.lower()) for k in (extra or [])]
    return any(re.search(p, low) for p in patterns)


def _quoted(text: str) -> str | None:
    match = re.search(r"(?<!\w)'(.+?)'(?!\w)|\"(.+?)\"|‘(.+?)’|“(.+?)”", text)
    if match:
        return next(g for g in match.groups() if g is not None)
    return None


def _all_quoted(text: str) -> list[str]:
    return [next(g for g in m.groups() if g is not None)
            for m in re.finditer(r"(?<!\w)'(.+?)'(?!\w)|\"(.+?)\"|‘(.+?)’|“(.+?)”", text)]


def _loose(text: str) -> str:
    return " " + re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", text.lower().replace("_", " "))).strip() + " "


def _keys_in(text: str, test_data: dict) -> list[str]:
    hay = _loose(text)
    found = []
    for key in test_data:
        pos = hay.find(_loose(str(key)))
        if pos >= 0:
            found.append((pos, key))
    return [k for _, k in sorted(found)]


def _field_target(name: str, profile: SiteProfile) -> str:
    return profile.element(name) or f"field={normalize(name) or name}"


def _literal(value) -> str | None:
    if isinstance(value, bool) or value is None or isinstance(value, (dict, list)):
        return None
    return str(value)


def _descriptive(value: str) -> bool:
    """True when test data looks like a description rather than a literal."""
    return bool(re.match(r"^(a|an|any|some|the)\s", value.lower())) or bool(
        re.search(r"\b(characters?|chars|long string|valid|invalid)\b", value.lower())
        and " " in value
    )


# --------------------------------------------------------------------------- steps
StepOutcome = tuple[list[Action] | None, list[str]]   # (actions or None, review notes)


def _navigate(step: str, profile: SiteProfile) -> StepOutcome | None:
    m = re.match(r"^(?:go to|navigate to|open|visit|browse to)\s+(.+)$", step, re.I)
    if not m:
        return None
    what = m.group(1).strip()
    url = re.search(r"https?://\S+", what)
    if url:
        return [Action("navigate", value=url.group(0).rstrip(".,"))], []
    mapped = profile.url_for(what)
    if mapped is not None:
        return [Action("navigate", value=mapped)], []
    if normalize(what) in ("application", "website", "site", "web application", "home", "home page",
                           "homepage", "start", "start page", "main", "main page", "landing page"):
        return [Action("navigate", value=profile.start_path)], []
    return None, []


def _select(step: str, td: dict, profile: SiteProfile) -> StepOutcome | None:
    m = re.match(r"^(?:select|choose|pick)\s+(?P<opt>.+?)\s+(?:from|in)\s+(?:the\s+)?(?P<f>.+)$", step, re.I)
    if not m:
        return None
    opt, fld = m.group("opt"), m.group("f")
    value = _quoted(opt)
    if value is None:
        keys = _keys_in(opt, td)
        if keys and _literal(td[keys[0]]) is not None:
            value = _literal(td[keys[0]])
        elif not re.match(r"^(a|an|any|some|first|last|random|valid|invalid|another)\b", opt, re.I):
            value = re.sub(r"^(the )?option\s+", "", opt, flags=re.I).strip()
    if not value:
        return None, []
    return [Action("select", target=_field_target(fld, profile), value=value)], []


def _click(step: str, profile: SiteProfile) -> StepOutcome | None:
    m = re.match(r"^(?:click|press|tap|hit|check|tick|toggle)(?:\s+on)?\s+(?P<what>.+)$", step, re.I)
    if not m:
        return None
    what = m.group("what").strip()
    if re.search(r"\b(enter key|keyboard|browser|back button|escape)\b", what, re.I):
        return None, []
    q = _quoted(what)
    after = what[what.rfind(q) + len(q):] if q else what
    kind_match = re.search(r"\b(button|link|tab|checkbox|radio button|icon)\s*$", after.strip(), re.I)
    kind = kind_match.group(1).lower() if kind_match else None
    name = q or re.sub(r"^(the|a|an)\s+", "", re.sub(r"\s+(button|link|tab|checkbox|radio button|icon)$", "", what, flags=re.I), flags=re.I).strip()
    if not name:
        return None, []
    target = profile.element(name) or profile.element(what)
    if not target:
        target = {
            "button": f"button={name}", "link": f"link={name}", "tab": f"role=tab[name={name}]",
            "checkbox": f"field={name}", "radio button": f"field={name}",
        }.get(kind or "", f"text={name}")
    notes = [] if kind else [f"'{name}' has no element type (button/link); matched by visible text."]
    return [Action("click", target=target)], notes


def _fill(step: str, td: dict, profile: SiteProfile) -> StepOutcome | None:
    m = re.match(r"^(enter|type|input|fill(?: in| out)?|provide|write|leave)\b\s*(.*)$", step, re.I)
    if not m:
        return None
    verb, rest = m.group(1).lower(), m.group(2)
    empty = verb == "leave" or bool(re.search(r"\b(empty|blank)\b", step, re.I))
    quoted = _quoted(rest)
    keys = _keys_in(rest, td)
    notes: list[str] = []

    if empty:
        if len(keys) > 1:
            return None, []
        if keys:
            names = [keys[0]]
        else:
            fm = re.search(r"(?:leave\s+)?(?:an?\s+|the\s+)?(?:empty\s+|blank\s+)?(.+?)(?:\s+(?:field|input|box|textbox))?(?:\s+(?:empty|blank))?$", rest, re.I)
            if not fm or not fm.group(1).strip():
                return None, []
            names = [fm.group(1).strip()]
        return [Action("fill", target=_field_target(names[0], profile), value="")], []

    if quoted is not None:
        pm = re.search(r"\b(?:in|into|on|as)\s+(?:the\s+)?(.+?)(?:\s+(?:field|input|box|textbox))?$", rest, re.I)
        name = keys[0] if keys else (pm.group(1) if pm else None)
        if not name:
            return None, []
        return [Action("fill", target=_field_target(name, profile), value=quoted)], []

    if not keys:
        return None, []
    actions = []
    for key in keys:
        value = _literal(td[key])
        if value is None:
            return None, []
        if _descriptive(value):
            notes.append(f"Test data '{key}' looks descriptive ('{value}'), not literal: confirm the value.")
        actions.append(Action("fill", target=_field_target(key, profile), value=value))
    return actions, notes


def _wait(step: str, profile: SiteProfile) -> StepOutcome | None:
    m = re.match(r"^wait (?:for|until)\s+(?:the\s+)?(.+)$", step, re.I)
    if not m:
        return None
    what = m.group(1).strip()
    target = profile.element(what) or (f"text={_quoted(what)}" if _quoted(what) else None)
    return ([Action("wait_for", target=target)], []) if target else (None, [])


def _submit(step: str) -> StepOutcome | None:
    if re.match(r"^submit\b(?!.*\border\b)", step, re.I) and len(step.split()) <= 5:
        return [Action("click", target="submit=form")], []
    return None


def translate_step(step: str, td: dict, profile: SiteProfile) -> StepOutcome:
    """(actions, notes). actions is None when the step cannot be translated safely."""
    s = step.strip().rstrip(".!")
    if re.match(r"^(verify|confirm|ensure|assert|validate|observe)\b|^check (that|whether|if)\b", s, re.I):
        actions, unresolved = translate_expected(s, profile)
        return (actions, []) if actions and not unresolved else (None, [])
    for handler in (
        lambda: _navigate(s, profile), lambda: _select(s, td, profile), lambda: _click(s, profile),
        lambda: _fill(s, td, profile), lambda: _wait(s, profile), lambda: _submit(s),
    ):
        outcome = handler()
        if outcome is not None:
            return outcome
    return None, []


# --------------------------------------------------------------------------- expected result
_NEGATION = re.compile(r"\b(not|no longer|isn't|doesn't|never|without|cannot|can't)\b", re.I)
_VISIBLE = re.compile(r"\b(displayed|visible|shown|appears?|present|shows?|displays?)\b", re.I)


def translate_expected(text: str, profile: SiteProfile) -> tuple[list[Action], list[str]]:
    """Return (assertions, unresolved sentences)."""
    actions: list[Action] = []
    unresolved: list[str] = []
    for sentence in [x.strip() for x in re.split(r"(?<=[.!?;])\s+", text) if x.strip()]:
        found: list[Action] = []
        hay = _loose(sentence)
        # negation only counts outside quoted messages ("do not match" is part of the text)
        negated = bool(_NEGATION.search(re.sub(r"(?<!\w)'.+?'(?!\w)|\".+?\"|‘.+?’|“.+?”", " ", sentence)))

        for phrase, assertions in profile.pages.items():
            if _loose(normalize(phrase)).strip() and _loose(normalize(phrase)) in hay:
                for a in assertions:
                    found.append(Action(**{**a, "description": f"Verify: {sentence}"}))
        for q in _all_quoted(sentence):
            if negated:
                found.append(Action("assert_not_visible", target=f"text={q}"))
            else:
                found.append(Action("assert_text", value=q))
        url = re.search(r"\b(?:redirected|navigated|taken|url)\b.*?\b(?:to|contains)\s+(https?://\S+|/\S+)", sentence, re.I)
        if url:
            found.append(Action("assert_url", value=url.group(1).rstrip(".,")))
        if _VISIBLE.search(sentence):
            for key, target in profile.elements.items():
                if _loose(normalize(key)) in hay and _loose(normalize(key)).strip():
                    found.append(Action("assert_not_visible" if negated else "assert_visible", target=target))

        for a in found:
            a.description = a.description or f"Verify: {sentence}"
        if not found:
            unresolved.append(sentence)
        actions.extend(found)

    unique, seen = [], set()
    for a in actions:
        key = json.dumps(a.to_dict(), sort_keys=True)
        if key not in seen:
            seen.add(key)
            unique.append(a)
    return unique, unresolved


# --------------------------------------------------------------------------- LLM assist
_LLM_SYSTEM = """You convert ONE manual test step into executable browser actions.
Return JSON only: {"actions": [ ... ]}. Allowed action names: navigate, click, fill, select,
assert_visible, assert_not_visible, assert_text, assert_url, wait_for.
Each action: {"action": str, "target": str|null, "value": str|null}.
Targets must start with one of: css=, xpath=, text=, label=, placeholder=, testid=, id=,
role=, button=, link=, field=, submit=.
Use ONLY values that appear in the step or in the provided test_data. If the step cannot be
converted without guessing, return {"actions": []}."""


def _llm_step(step: str, td: dict, profile: SiteProfile, llm: Callable[[str, str], str]) -> list[Action] | None:
    prompt = json.dumps({"step": step, "test_data": td, "known_elements": profile.elements}, ensure_ascii=False)
    try:
        data = json.loads(llm(_LLM_SYSTEM, prompt))
        raw = data["actions"] if isinstance(data, dict) else data
    except Exception as exc:
        logger.warning("LLM translation failed for %r: %s", step, exc)
        return None
    allowed_values = {str(v) for v in td.values()} | {""}
    result = []
    for item in raw or []:
        if not isinstance(item, dict) or validate_action({**item, "value": item.get("value")}):
            return None
        value = item.get("value")
        if item.get("action") in ("fill", "select") and value not in allowed_values and value not in step:
            logger.warning("LLM invented value %r for step %r; rejected", value, step)
            return None
        known = {k: item.get(k) for k in ("action", "target", "value", "match", "state") if item.get(k) is not None}
        result.append(Action(**known))
    return result or None


# --------------------------------------------------------------------------- whole test case
_BENIGN_PRECONDITION = re.compile(
    r"(on the .* page|is open|has opened|browser|application is (available|accessible|running)|"
    r"website is|site is|is accessible|is available|navigated to)", re.I)


def translate_test_case(tc: dict, profile: SiteProfile,
                        llm_assist: Callable[[str, str], str] | None = None) -> TranslationResult:
    td = tc.get("test_data") or {}
    notes: list[str] = []
    review = False
    blocked = False
    actions: list[Action] = []
    extra = profile.destructive_keywords

    for i, step in enumerate(tc.get("steps", []), 1):
        translated, step_notes = translate_step(step, td, profile)
        if translated is None and llm_assist is not None:
            translated = _llm_step(step, td, profile, llm_assist)
            if translated:
                step_notes = [f"Step {i} was translated by the LLM; check it."]
        if translated is None:
            blocked = True
            notes.append(f"Step {i} cannot be translated reliably: \"{step}\" "
                         "(add a site-profile mapping or write the action by hand).")
            continue
        if step_notes:
            review = True
            notes += [f"Step {i}: {n}" for n in step_notes]
        for action in translated:
            action.step_ref = i - 1
            action.description = action.description or f"Step {i}: {step}"
            action.destructive = is_destructive(step, extra)
        actions.extend(translated)

    if not blocked and not actions:
        blocked = True
        notes.append("No executable action could be derived from the steps.")

    expected, unresolved = translate_expected(tc.get("expected_result", ""), profile)
    if not expected:
        blocked = True
        notes.append("Expected result cannot be verified automatically (no quoted text, URL or known "
                     "element/page in the site profile). Add an assertion or a profile page/element mapping.")
    elif unresolved:
        review = True
        notes.append("Part of the expected result is not verified automatically: " + " | ".join(unresolved))

    for sentence in re.split(r"(?<=[.!?])\s+", tc.get("preconditions", "") or ""):
        if sentence.strip() and not _BENIGN_PRECONDITION.search(sentence):
            review = True
            notes.append(f"Precondition needs manual set-up/check: \"{sentence.strip()}\"")

    if actions and actions[0].action != "navigate":
        actions.insert(0, Action("navigate", value=profile.start_path,
                                 description="Open the application start page"))
    actions.extend(expected)
    for a in actions:
        if a.action == "navigate" and not a.description:
            a.description = f"Open {a.value or 'the start page'}"

    if blocked:
        status = BLOCKED
    elif review:
        status = REVIEW
    else:
        status = READY
    return TranslationResult(status, [a.to_dict() for a in actions], notes)
