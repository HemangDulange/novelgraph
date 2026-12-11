"""Gold character annotations (data/gold/<slug>.yaml)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, field_validator

from novelgraph.paths import GOLD_DIR

Gender = Literal["male", "female", "unknown"]


class GoldCharacter(BaseModel):
    name: str
    gender: Gender
    aliases: list[str]

    @field_validator("aliases")
    @classmethod
    def _non_empty(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError("a gold character needs at least one alias")
        return v


class GoldBook(BaseModel):
    """Gold characters for a book.

    ``minor`` lists real but insignificant people (a servant named once or twice, a
    character in a play the sisters perform). A detected character that matches one is
    neither a true nor a false positive: it is excluded from precision.
    """

    book: str
    characters: list[GoldCharacter]
    minor: list[str] = []

    def alias_owner(self) -> dict[str, str]:
        """Surface form → canonical name."""
        out: dict[str, str] = {}
        for c in self.characters:
            for a in c.aliases:
                out[a] = c.name
        return out


def gold_path(slug: str, gold_dir: Path = GOLD_DIR) -> Path:
    return gold_dir / f"{slug}.yaml"


def load_gold(slug: str, gold_dir: Path = GOLD_DIR) -> GoldBook:
    return GoldBook.model_validate(yaml.safe_load(gold_path(slug, gold_dir).read_text(encoding="utf-8")))


def alias_pattern(alias: str) -> re.Pattern[str]:
    """Case-sensitive, word-bounded, whitespace-tolerant pattern for a surface form."""
    parts = [re.escape(p) for p in alias.split()]
    return re.compile(r"(?<![\w’'])" + r"\s+".join(parts) + r"(?![\w])")


def alias_occurs(alias: str, text: str) -> bool:
    return alias_pattern(alias).search(text) is not None
