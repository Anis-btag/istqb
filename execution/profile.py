"""Site profile: maps human wording to concrete locators/assertions for one website."""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from urllib.parse import urlparse

_TRAILING = r"\s+(button|link|field|input|box|textbox|dropdown|menu|icon|page|screen|list|checkbox|tab)$"


def normalize(phrase: str) -> str:
    text = phrase.lower().replace("_", " ").replace("-", " ").strip(" .'\"")
    text = re.sub(r"^(the|a|an)\s+", "", text)
    text = re.sub(_TRAILING, "", text)
    return re.sub(r"\s+", " ", text).strip()


@dataclass
class SiteProfile:
    name: str = "Default"
    base_url: str = ""
    start_path: str = ""
    urls: dict[str, str] = field(default_factory=dict)          # "login page" -> "/login"
    elements: dict[str, str] = field(default_factory=dict)      # "error message" -> "css=[data-test=error]"
    pages: dict[str, list[dict]] = field(default_factory=dict)  # "products page" -> [assert actions]
    allowed_domains: list[str] = field(default_factory=list)
    destructive_keywords: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "SiteProfile":
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**known)

    @classmethod
    def load(cls, path: str | Path) -> "SiteProfile":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    def to_dict(self) -> dict:
        return asdict(self)

    def element(self, phrase: str) -> str | None:
        wanted = normalize(phrase)
        for key, target in self.elements.items():
            if normalize(key) == wanted:
                return target
        return None

    def url_for(self, phrase: str) -> str | None:
        wanted = normalize(phrase)
        for key, url in self.urls.items():
            if normalize(key) == wanted:
                return url
        return None

    def domains(self, run_url: str = "") -> set[str]:
        hosts = {urlparse(u).hostname for u in (self.base_url, run_url) if u}
        hosts |= set(self.allowed_domains)
        return {h for h in hosts if h}
