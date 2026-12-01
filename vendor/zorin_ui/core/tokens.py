from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path
from typing import Any, Literal

Mode = Literal["light", "dark"]


def repository_root() -> Path:
    return Path(__file__).resolve().parents[3]


def tokens_root() -> Path:
    repo_tokens = repository_root() / "tokens"
    if (repo_tokens / "semantic.json").is_file():
        return repo_tokens
    return Path(__file__).resolve().parents[1] / "_tokens"


@dataclass(frozen=True)
class TokenSet:
    document: dict[str, Any]
    brand: dict[str, Any]

    def palette(self, mode: Mode) -> dict[str, str]:
        palette = dict(self.document["color"][mode])
        palette["actionPrimary"] = self.brand["accent"][mode]
        return palette

    @property
    def spacing(self) -> dict[str, float]:
        return self.document["spacing"]


BRAND_PROFILES = ("default", "sourcedock", "desktop-studio", "zclone")


@lru_cache(maxsize=12)
def load_tokens(brand: str = "default", root: str | Path | None = None) -> TokenSet:
    base = Path(root) if root is not None else tokens_root()
    if brand not in BRAND_PROFILES:
        raise ValueError(f"Unknown brand profile: {brand}")
    with (base / "semantic.json").open(encoding="utf-8") as stream:
        document = json.load(stream)
    with (base / "brands" / f"{brand}.json").open(encoding="utf-8") as stream:
        brand_document = json.load(stream)
    return TokenSet(document=document, brand=brand_document)

