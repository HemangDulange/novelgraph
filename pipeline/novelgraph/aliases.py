"""Alias resolution: merge surface forms into characters.

Rules, applied in order (each is a separate function with its own tests):

1. ``surface_gender``   — gender of a surface from its title, the nickname/first-name
   table, or pronoun statistics.
2. ``merge_full_names`` — multi-token names with the same first name (after nickname
   canonicalisation) and surname are one character ("Jo March" = "Josephine March").
3. ``group_single``     — surname-only / single-token forms with the same token are grouped
   by title role: "Mr. Bennet", "Mrs. Bennet" and "Miss Bennet" stay apart because their
   genders or roles conflict; an untitled "Bennet" joins the dominant compatible group.
4. ``link_single``      — a single-token group links to a full-name character by first name
   ("Elizabeth" → "Elizabeth Bennet"), by nickname ("Lizzy" → Elizabeth) or by surname
   ("Mr. Collins" → "William Collins"), if genders agree and one candidate dominates.
   "Mrs. X" / "Lady X" never link by surname (a married woman or a title is rarely
   "<Firstname> X" — usually the mother or the wife).
5. ``apply_overrides``  — per-book YAML for the hard cases.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from pydantic import BaseModel

from novelgraph.names import (
    MARRIED_OR_RANK,
    Gender,
    NameParts,
    NicknameTable,
    genders_compatible,
    load_nicknames,
    parse_name,
)

OVERRIDES_DIR = Path(__file__).with_name("overrides")
DOMINANCE = 2.0  # a candidate must have >= DOMINANCE x the mentions of the runner-up
# Female role titles that never denote the same person when they differ for one surname.
ROLE_CONFLICTS = {frozenset(p) for p in [("Mrs", "Miss"), ("Mrs", "Lady"), ("Miss", "Lady")]}
NO_SURNAME_LINK = (MARRIED_OR_RANK - {"Sir"}) | {"Aunt", "Uncle", "Cousin"}
# Titles that combine with a first name ("Miss Elizabeth", "Sir William", "Lady Catherine").
# Others ("Mr.", "Mrs.", "Colonel", "Dr.") take a surname, so they never link by first name.
FIRSTNAME_TITLES = {
    "Miss",
    "Lady",
    "Sir",
    "Lord",
    "Master",
    "Aunt",
    "Uncle",
    "Old",
    "Young",
    "Little",
    "Sister",
    "Brother",
    "Madam",
    "Madame",
    "Mademoiselle",
    "Dame",
    "Queen",
    "King",
    "Prince",
    "Princess",
}


class Character(BaseModel):
    id: str
    name: str
    gender: Gender
    aliases: list[str]
    mentions: int


class Overrides(BaseModel):
    """Per-book hand fixes. All keys optional.

    add:       surface forms to detect even if NER misses them ("Count" in Dracula)
    ignore:    surface forms that are never characters (places, ships, titles of works)
    merge:     surface -> surface it must share a character with
    separate:  surfaces that must not be linked to anything by the rules
    canonical: surface -> display name for the character containing it
    gender:    surface -> gender for the character containing it
    """

    add: list[str] = []
    ignore: list[str] = []
    merge: dict[str, str] = {}
    separate: list[str] = []
    canonical: dict[str, str] = {}
    gender: dict[str, Gender] = {}


def load_overrides(slug: str, directory: Path = OVERRIDES_DIR) -> Overrides:
    path = directory / f"{slug}.yaml"
    if not path.exists():
        return Overrides()
    return Overrides.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")) or {})


# --------------------------------------------------------------------------- union-find
class _UF:
    def __init__(self, items):
        self.parent = {i: i for i in items}

    def find(self, x):
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra

    def groups(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for x in self.parent:
            out.setdefault(self.find(x), []).append(x)
        return out


# --------------------------------------------------------------------------- rule 1
def surface_gender(
    p: NameParts, pronouns: tuple[int, int] | None, nick: NicknameTable, min_votes: int = 3
) -> Gender:
    g = p.title_gender
    if g != "unknown":
        return g
    first = p.first or (p.surname if p.single else None)
    if first:
        g = nick.gender_of(first)
        if g != "unknown":
            return g
    if pronouns:
        m, f = pronouns
        if m + f >= min_votes:
            if m >= 0.7 * (m + f):
                return "male"
            if f >= 0.7 * (m + f):
                return "female"
    return "unknown"


def canonical_first(first: str, nick: NicknameTable) -> set[str]:
    return {first, *nick.canonical(first)}


# --------------------------------------------------------------------------- rule 2
def merge_full_names(
    parts: dict[str, NameParts], genders: dict[str, Gender], nick: NicknameTable, uf: _UF
) -> None:
    full = [s for s, p in parts.items() if not p.single]
    for i, a in enumerate(full):
        pa = parts[a]
        for b in full[i + 1 :]:
            pb = parts[b]
            if pa.surname_key != pb.surname_key:
                continue
            if not genders_compatible(genders[a], genders[b]):
                continue
            if canonical_first(pa.first, nick) & canonical_first(pb.first, nick):
                uf.union(a, b)


# --------------------------------------------------------------------------- rule 3
FEMALE_TITLES = {
    "Mrs",
    "Miss",
    "Ms",
    "Lady",
    "Madam",
    "Madame",
    "Mademoiselle",
    "Dame",
    "Countess",
    "Duchess",
    "Princess",
    "Queen",
    "Frau",
    "Fraulein",
}


def _roles_conflict(a: NameParts, b: NameParts) -> bool:
    """Two titled forms of one surname are different people if their titles clash.

    Female titles only merge with the same title: "Miss Roylott" is not "Dr. Roylott".
    """
    ta, tb = a.title, b.title
    if not (ta and tb) or ta == tb:
        return False
    return ta in FEMALE_TITLES or tb in FEMALE_TITLES


def group_single(
    parts: dict[str, NameParts],
    genders: dict[str, Gender],
    counts: Counter[str],
    uf: _UF,
    nick: NicknameTable | None = None,
) -> set[str]:
    """Group single-token forms by surname; return untitled forms left ambiguous.

    An untitled bare surname that fits several titled groups ("Bingley": "Mr. Bingley",
    "Miss Bingley") goes to the dominant group; if none dominates and the token is not a
    known first name, the male group wins — in these novels women are almost never
    referred to by bare surname.
    """
    nick = nick or load_nicknames()
    by_key: dict[str, list[str]] = {}
    for s, p in parts.items():
        if p.single:
            by_key.setdefault(p.surname_key, []).append(s)
    ambiguous = set()
    for forms in by_key.values():
        titled = sorted((s for s in forms if parts[s].titles), key=lambda s: -counts[s])
        bare = [s for s in forms if not parts[s].titles]
        groups: list[list[str]] = []
        for s in titled:
            for g in groups:
                head = g[0]
                if genders_compatible(genders[s], genders[head]) and not _roles_conflict(
                    parts[s], parts[head]
                ):
                    g.append(s)
                    break
            else:
                groups.append([s])
        for g in groups:
            for s in g[1:]:
                uf.union(g[0], s)
        for s in bare:
            options = [g for g in groups if genders_compatible(genders[s], genders[g[0]])]
            if not options:
                continue
            totals = sorted(((sum(counts[x] for x in g), g[0]) for g in options), reverse=True)
            if len(totals) == 1 or totals[0][0] >= DOMINANCE * totals[1][0]:
                uf.union(totals[0][1], s)
                continue
            male = [t for t in totals if genders[t[1]] == "male"]
            if genders[s] == "unknown" and nick.gender_of(s) == "unknown" and len(male) == 1:
                uf.union(male[0][1], s)
            else:
                ambiguous.add(s)
    return ambiguous


# --------------------------------------------------------------------------- rule 4
def _cluster_gender(members: list[str], genders: dict[str, Gender], counts: Counter[str]) -> Gender:
    votes: Counter[str] = Counter()
    for m in members:
        if genders[m] != "unknown":
            votes[genders[m]] += max(counts[m], 1)
    if not votes:
        return "unknown"
    (g, n), *rest = votes.most_common()
    if rest and rest[0][1] * 3 > n:
        return "unknown"
    return g  # type: ignore[return-value]


def link_single(
    parts: dict[str, NameParts],
    genders: dict[str, Gender],
    counts: Counter[str],
    nick: NicknameTable,
    uf: _UF,
    separate: set[str] = frozenset(),
) -> set[str]:
    """Link single-token groups to full-name characters. Returns ambiguous untitled groups."""
    groups = uf.groups()
    full_roots = {r for r, ms in groups.items() if any(not parts[m].single for m in ms)}
    single_roots = [r for r in groups if r not in full_roots]
    mass = {r: sum(counts[m] for m in ms) for r, ms in groups.items()}
    gender_of = {r: _cluster_gender(ms, genders, counts) for r, ms in groups.items()}

    # Index full-name characters by first name (incl. nickname canonical) and surname.
    by_first: dict[str, set[str]] = {}  # literal first name and its nickname canonical
    by_first_exact: dict[str, set[str]] = {}  # literal first name only
    by_surname: dict[str, set[str]] = {}
    for r in full_roots:
        for m in groups[r]:
            p = parts[m]
            if p.single:
                continue
            for f in canonical_first(p.first, nick):
                by_first.setdefault(f, set()).add(r)
            by_first_exact.setdefault(p.first, set()).add(r)
            by_surname.setdefault(p.surname_key, set()).add(r)
    # Single-token groups also act as first-name targets for nicknames ("Lizzy" -> "Elizabeth").
    single_by_token = {}
    for r in single_roots:
        for m in groups[r]:
            if not parts[m].titles:
                single_by_token.setdefault(parts[m].surname, r)
    titles_of = {r: {t for m in ms for t in parts[m].titles} for r, ms in groups.items()}

    def conflicts(a: set[str], b: set[str]) -> bool:
        return any(frozenset((x, y)) in ROLE_CONFLICTS for x in a for y in b if x != y)

    ambiguous = set()
    for r in single_roots:
        members = groups[r]
        if any(m in separate for m in members):
            continue
        titles = {t for m in members for t in parts[m].titles}
        token = parts[members[0]].surname
        key = parts[members[0]].surname_key
        untitled = sum(counts[m] for m in members if not parts[m].titles)
        firstname_use = titles <= FIRSTNAME_TITLES or untitled >= 0.5 * mass[r]
        cands: set[str] = set()
        if firstname_use:
            cands |= by_first.get(token, set())
            for canon in nick.canonical(token):
                cands |= {c for c in by_first_exact.get(canon, set()) if not titles_of[c] & MARRIED_OR_RANK}
        blocked = titles & NO_SURNAME_LINK
        # "Lord St. Simon" may still link to "Lord Robert St. Simon": same rank title.
        cands |= {c for c in by_surname.get(key, set()) if blocked <= titles_of[c]}
        cands = {
            c
            for c in cands
            if genders_compatible(gender_of[r], gender_of[c]) and not conflicts(titles, titles_of[c])
        }
        if not cands:
            continue
        ranked = sorted(cands, key=lambda c: -mass[c])
        if len(ranked) == 1 or mass[ranked[0]] >= DOMINANCE * mass[ranked[1]]:
            uf.union(ranked[0], r)
        elif not titles:
            ambiguous.add(r)
    # Nickname -> bare canonical first name ("Meg" -> "Margaret"): when several nickname
    # groups claim the same bare name, the bare name joins the largest claimant only.
    claims: dict[str, list[str]] = {}
    for r in single_roots:
        if any(m in separate for m in groups[r]) or titles_of[r] & MARRIED_OR_RANK:
            continue
        for m in groups[r]:
            if parts[m].titles:
                continue
            for canon in nick.canonical(parts[m].surname):
                target = single_by_token.get(canon)
                if (
                    target is not None
                    and target != r
                    and not titles_of[target] & MARRIED_OR_RANK
                    and genders_compatible(gender_of[r], gender_of[target])
                ):
                    claims.setdefault(target, []).append(r)
    for target, claimants in claims.items():
        best = max(set(claimants), key=lambda c: mass[c])
        uf.union(best, target)
    return {m for r in ambiguous for m in groups[r]}


# --------------------------------------------------------------------------- rule 5
def apply_overrides(groups: list[list[str]], ov: Overrides) -> list[list[str]]:
    groups = [[m for m in g if m not in ov.ignore] for g in groups]
    for surface in ov.separate:
        g = next((g for g in groups if surface in g), None)
        if g is not None and len(g) > 1:
            g.remove(surface)
            groups.append([surface])
    for surface, target in ov.merge.items():
        src = next((g for g in groups if surface in g), None)
        dst = next((g for g in groups if target in g), None)
        if src is None:
            src = [surface]
            groups.append(src)
        if dst is None:
            dst = [target]
            groups.append(dst)
        if src is dst:
            continue
        src.remove(surface)
        dst.append(surface)
    return [g for g in groups if g]


# --------------------------------------------------------------------------- driver
@dataclass
class Resolution:
    characters: list[Character]
    unresolved: list[str] = field(default_factory=list)


def canonical_name(members: list[str], parts: dict[str, NameParts], counts: Counter[str]) -> str:
    fulls = [m for m in members if not parts[m].single and not parts[m].titles and counts[m] >= 2]
    if fulls:
        return max(fulls, key=lambda m: (counts[m], -len(m)))
    return max(members, key=lambda m: (counts[m], len(m)))


def slugify(name: str) -> str:
    return "".join(c.lower() if c.isalnum() else "-" for c in name).strip("-").replace("--", "-")


def resolve(
    counts: Counter[str],
    pronouns: dict[str, tuple[int, int]] | None = None,
    overrides: Overrides | None = None,
    min_mentions: int = 1,
    nick: NicknameTable | None = None,
) -> Resolution:
    nick = nick or load_nicknames()
    ov = overrides or Overrides()
    pronouns = pronouns or {}
    surfaces = [s for s in counts if s not in ov.ignore]
    parts = {s: parse_name(s) for s in surfaces}
    genders = {s: surface_gender(parts[s], pronouns.get(s), nick) for s in surfaces}
    uf = _UF(surfaces)
    merge_full_names(parts, genders, nick, uf)
    ambiguous = group_single(parts, genders, counts, uf, nick)
    ambiguous |= link_single(parts, genders, counts, nick, uf, set(ov.separate))
    groups = [g for g in uf.groups().values() if not set(g) <= ambiguous]
    groups = apply_overrides(groups, ov)
    for g in groups:
        for m in g:
            parts.setdefault(m, parse_name(m))
            genders.setdefault(m, "unknown")

    chars = []
    used_ids: set[str] = set()
    for g in groups:
        total = sum(counts[m] for m in g)
        if total < min_mentions:
            continue
        g = sorted(g, key=lambda m: (-counts[m], m))
        name = next((ov.canonical[m] for m in g if m in ov.canonical), None) or canonical_name(
            g, parts, counts
        )
        gender = next((ov.gender[m] for m in g if m in ov.gender), None) or _cluster_gender(
            g, genders, counts
        )
        cid = slugify(name)
        while cid in used_ids:
            cid += "-2"
        used_ids.add(cid)
        chars.append(Character(id=cid, name=name, gender=gender, aliases=g, mentions=total))
    chars.sort(key=lambda c: -c.mentions)
    return Resolution(characters=chars, unresolved=sorted(ambiguous))
