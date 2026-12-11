"""Build a book's cast: detection + alias resolution, with mentions tagged by character."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from novelgraph import config as config_mod
from novelgraph.aliases import Character, Overrides, load_overrides, resolve
from novelgraph.characters import Mention, detect


class CharacterMention(Mention):
    character: str  # character id


class Cast(BaseModel):
    slug: str
    characters: list[Character]
    mentions: list[CharacterMention]
    unresolved: list[str]
    dropped_places: list[str]

    def by_id(self) -> dict[str, Character]:
        return {c.id: c for c in self.characters}


def build_cast(slug: str, overrides: dict[str, Any] | None = None) -> Cast:
    cfg = config_mod.load(overrides)["characters"]
    ov = load_overrides(slug) if cfg["use_overrides"] else Overrides()
    det = detect(
        slug,
        min_seed=cfg["min_seed"],
        place_ratio=cfg["place_ratio"],
        extra=tuple(ov.add),
        ignore=tuple(ov.ignore),
    )
    res = resolve(det.counts, det.pronouns, overrides=ov, min_mentions=cfg["min_mentions"])
    owner = {a: c.id for c in res.characters for a in c.aliases}
    mentions = [
        CharacterMention(**m.model_dump(), character=owner[m.surface])
        for m in det.mentions
        if m.surface in owner
    ]
    return Cast(
        slug=slug,
        characters=res.characters,
        mentions=mentions,
        unresolved=res.unresolved,
        dropped_places=sorted(det.dropped_places),
    )
