"""Resolve a target string such as ``button=Login`` into a Playwright locator.

Targets are explicit about *how* an element is found, so the same test works
on any website (React, Angular, plain HTML) as long as the element is
reachable by role, label, placeholder, text, test id, id or CSS.
"""
from __future__ import annotations

import re
import time

from .actions import TARGET_KINDS


class LocatorError(Exception):
    pass


class LocatorNotFound(LocatorError):
    pass


class AmbiguousLocator(LocatorError):
    pass


def split_target(target: str) -> tuple[str, str]:
    kind, sep, rest = target.partition("=")
    if sep and kind in TARGET_KINDS:
        return kind, rest.strip() if kind not in ("css", "xpath") else rest
    raise LocatorError(f"Unsupported target '{target}'.")


def _variants(name: str) -> list[str]:
    out = [name]
    for alt in (name.replace(" ", "_"), name.replace(" ", "-"), name.replace(" ", "")):
        if alt not in out:
            out.append(alt)
    return out


def _candidates(page, kind: str, rest: str) -> list:
    """Ordered locators to try for the 'smart' kinds."""
    esc = rest.replace('"', '\\"')
    if kind == "button":
        return [
            page.get_by_role("button", name=rest, exact=True),
            page.get_by_role("button", name=rest),
            page.locator(f'input[type=submit][value="{esc}" i], input[type=button][value="{esc}" i]'),
            *[page.locator(f'[data-test="{v}"], [data-testid="{v}"], #{v}') for v in _variants(rest) if re.fullmatch(r"[\w-]+", v)],
        ]
    if kind == "link":
        return [page.get_by_role("link", name=rest, exact=True), page.get_by_role("link", name=rest)]
    if kind == "submit":
        return [page.locator("button[type=submit], input[type=submit]")]
    if kind == "field":
        out = [
            page.get_by_label(rest, exact=True),
            page.get_by_placeholder(rest, exact=True),
            page.get_by_label(rest),
            page.get_by_placeholder(rest),
        ]
        for v in _variants(rest):
            if re.fullmatch(r"[\w-]+", v):
                out.append(page.locator(f'[name="{v}"], #{v}, [data-test="{v}"], [data-testid="{v}"]'))
        return out
    raise LocatorError(f"Unsupported smart target kind '{kind}'.")


def resolve_locator(page, target: str, timeout_ms: int = 10000):
    """Return a Playwright Locator or raise LocatorNotFound / AmbiguousLocator."""
    kind, rest = split_target(target)

    if kind == "css":
        return page.locator(rest)
    if kind == "xpath":
        return page.locator(f"xpath={rest}")
    if kind == "text":
        return page.get_by_text(rest)
    if kind == "label":
        return page.get_by_label(rest)
    if kind == "placeholder":
        return page.get_by_placeholder(rest)
    if kind == "testid":
        return page.get_by_test_id(rest)
    if kind == "id":
        return page.locator(f"#{rest}")
    if kind == "role":
        match = re.fullmatch(r"(\w+)(?:\[name=(.+)\])?", rest)
        if not match:
            raise LocatorError(f"Bad role target '{target}'. Use role=button[name=Save].")
        return page.get_by_role(match.group(1), name=match.group(2)) if match.group(2) else page.get_by_role(match.group(1))

    # smart kinds: poll until exactly one candidate matches exactly one element
    deadline = time.monotonic() + timeout_ms / 1000
    ambiguous = None
    while True:
        ambiguous = None
        for candidate in _candidates(page, kind, rest):
            count = candidate.count()
            if count == 1:
                return candidate
            if count > 1 and ambiguous is None:
                ambiguous = count
        if time.monotonic() >= deadline:
            break
        time.sleep(0.1)
    if ambiguous:
        raise AmbiguousLocator(
            f"'{target}' matches {ambiguous} elements. Use a more specific target (css=, id=, testid=)."
        )
    raise LocatorNotFound(f"No element found for '{target}' within {timeout_ms} ms.")
