"""Character detection and alias-merge evaluation against gold sets."""

from __future__ import annotations

from collections import Counter
from itertools import combinations

from pydantic import BaseModel

from novelgraph.aliases import Character
from novelgraph.gold import GoldBook


class CharacterScores(BaseModel):
    slug: str
    detected: int
    neutral: int  # detected characters matching a gold "minor" character (not scored)
    gold: int
    true_positives: int
    precision: float
    recall: float
    f1: float
    alias_pairs_precision: float
    alias_pairs_recall: float
    alias_pairs_f1: float
    alias_accuracy: float
    false_positives: list[str]
    false_negatives: list[str]
    duplicates: list[str]


def _f1(p: float, r: float) -> float:
    return 2 * p * r / (p + r) if p + r else 0.0


def match_characters(
    detected: list[Character], gold: GoldBook
) -> tuple[dict[str, str | None], dict[str, str]]:
    """Map each detected character id to a gold name (or None) by mention-weighted alias overlap.

    Returns (detected id -> gold name, surface -> gold name).
    """
    owner = gold.alias_owner()
    minor = set(gold.minor)
    out: dict[str, str | None] = {}
    for c in detected:
        votes: Counter[str] = Counter()
        for i, a in enumerate(c.aliases):
            if a in owner:
                votes[owner[a]] += len(c.aliases) - i  # aliases are sorted by frequency
        if not votes and any(a in minor for a in c.aliases):
            out[c.id] = "__minor__"
            continue
        out[c.id] = votes.most_common(1)[0][0] if votes else None
    return out, owner


def score(slug: str, detected: list[Character], gold: GoldBook) -> CharacterScores:
    mapping, owner = match_characters(detected, gold)
    gold_names = [c.name for c in gold.characters]
    claimed: dict[str, str] = {}
    fps, dups = [], []
    neutral = 0
    for c in sorted(detected, key=lambda c: -c.mentions):
        g = mapping[c.id]
        if g == "__minor__":
            neutral += 1
        elif g is None:
            fps.append(c.name)
        elif g in claimed:
            dups.append(f"{c.name} (= {g})")
        else:
            claimed[g] = c.id
    scored = len(detected) - neutral
    tp = len(claimed)
    precision = tp / scored if scored else 0.0
    recall = tp / len(gold_names) if gold_names else 0.0

    # Pairwise alias merge over surfaces present in both detection and gold.
    pred_cluster = {a: c.id for c in detected for a in c.aliases if a in owner}
    surfaces = sorted(pred_cluster)
    pred_pairs = {(a, b) for a, b in combinations(surfaces, 2) if pred_cluster[a] == pred_cluster[b]}
    gold_pairs = {(a, b) for a, b in combinations(surfaces, 2) if owner[a] == owner[b]}
    both = pred_pairs & gold_pairs
    pp = len(both) / len(pred_pairs) if pred_pairs else 1.0
    pr = len(both) / len(gold_pairs) if gold_pairs else 1.0
    correct = sum(1 for a in surfaces if mapping.get(pred_cluster[a]) == owner[a])
    return CharacterScores(
        slug=slug,
        detected=len(detected),
        neutral=neutral,
        gold=len(gold_names),
        true_positives=tp,
        precision=precision,
        recall=recall,
        f1=_f1(precision, recall),
        alias_pairs_precision=pp,
        alias_pairs_recall=pr,
        alias_pairs_f1=_f1(pp, pr),
        alias_accuracy=correct / len(surfaces) if surfaces else 1.0,
        false_positives=fps,
        false_negatives=[g for g in gold_names if g not in claimed],
        duplicates=dups,
    )


# --------------------------------------------------------------------------- dialogue
class DialogueGoldItem(BaseModel):
    chapter: int
    paragraph: int
    quote: str
    speaker: str
    addressee: str | None = None


class DialogueGold(BaseModel):
    book: str
    unit: str = ""
    note: str = ""
    utterances: list[DialogueGoldItem]


class DialogueScores(BaseModel):
    book: str
    n: int
    attributed: int
    correct: int
    accuracy: float  # correct / n (unattributed counts as wrong)
    precision: float  # correct / attributed
    addressee_n: int
    addressee_correct: int
    addressee_accuracy: float
    by_method: dict[str, tuple[int, int]]  # method -> (correct, total)
    errors: list[str]


def load_dialogue_gold(path) -> DialogueGold:
    from pathlib import Path

    import yaml

    return DialogueGold.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))


def score_dialogue(utterances, gold: DialogueGold, characters) -> DialogueScores:
    names = {c.id: c.name for c in characters}
    by_pos = {(u.chapter, u.paragraph): u for u in utterances}
    correct = attributed = a_n = a_ok = 0
    by_method: dict[str, list[int]] = {}
    errors = []
    for g in gold.utterances:
        u = by_pos.get((g.chapter, g.paragraph))
        got = names.get(u.speaker) if u and u.speaker else None
        method = (u.method if u else None) or "none"
        ok = got == g.speaker
        correct += ok
        attributed += got is not None
        stat = by_method.setdefault(method, [0, 0])
        stat[0] += ok
        stat[1] += 1
        if not ok:
            errors.append(
                f"ch{g.chapter} ¶{g.paragraph} “{g.quote}…” — gold {g.speaker}, got {got or '—'} ({method})"
            )
        if g.addressee:
            a_n += 1
            a_ok += (names.get(u.addressee) if u and u.addressee else None) == g.addressee
    n = len(gold.utterances)
    return DialogueScores(
        book=gold.book,
        n=n,
        attributed=attributed,
        correct=correct,
        accuracy=correct / n if n else 0.0,
        precision=correct / attributed if attributed else 0.0,
        addressee_n=a_n,
        addressee_correct=a_ok,
        addressee_accuracy=a_ok / a_n if a_n else 0.0,
        by_method={k: (v[0], v[1]) for k, v in by_method.items()},
        errors=errors,
    )
