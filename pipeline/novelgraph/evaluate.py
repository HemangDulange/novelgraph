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
