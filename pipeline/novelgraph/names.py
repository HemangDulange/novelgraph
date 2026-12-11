"""Name-level rules: titles, cleaning, parsing, nicknames and gender cues."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml

Gender = Literal["male", "female", "unknown"]

# Title -> gender implied by it ("unknown" when the title is gender-neutral).
TITLES: dict[str, Gender] = {
    "Mr": "male",
    "Mister": "male",
    "Master": "male",
    "Sir": "male",
    "Lord": "male",
    "Count": "male",
    "Baron": "male",
    "Duke": "male",
    "King": "male",
    "Prince": "male",
    "Uncle": "male",
    "Father": "male",
    "Brother": "male",
    "Colonel": "unknown",
    "Captain": "unknown",
    "Major": "unknown",
    "General": "unknown",
    "Lieutenant": "unknown",
    "Inspector": "unknown",
    "Dr": "unknown",
    "Doctor": "unknown",
    "Professor": "unknown",
    "Judge": "unknown",
    "Mrs": "female",
    "Miss": "female",
    "Ms": "female",
    "Madam": "female",
    "Madame": "female",
    "Mademoiselle": "female",
    "Lady": "female",
    "Dame": "female",
    "Queen": "female",
    "Princess": "female",
    "Countess": "female",
    "Duchess": "female",
    "Aunt": "female",
    "Mother": "female",
    "Sister": "female",
    "Herr": "male",
    "Monsieur": "male",
    "Signor": "male",
    "Frau": "female",
    "Fraulein": "female",
    "Cousin": "unknown",
    "Old": "unknown",
    "Young": "unknown",
    "Little": "unknown",
}
# Titles that denote a married woman / a rank: "Mrs. X" and "Lady X" are not
# assumed to be "<Firstname> X".
MARRIED_OR_RANK = {"Mrs", "Lady", "Madam", "Madame", "Sir", "Lord", "Count", "Countess", "Baron"}
TITLE_RE = "|".join(sorted(TITLES, key=len, reverse=True))
# A title followed by 1-4 capitalised name tokens (with particles like "de", "van").
TITLED_NAME_RE = re.compile(
    rf"(?<![\w’'])(?:{TITLE_RE})\.?(?:[ \t]+|\n)"
    r"(?:(?:de|van|von|du|le|St\.)[ \t\n]+)?[A-Z][a-zA-Z’'\-]+"
    r"(?:[ \t\n]+(?:(?:de|van|von|du|le|St\.)[ \t\n]+)?[A-Z][a-zA-Z’'\-]+){0,3}"
)
PRECEDING_TITLE_RE = re.compile(rf"(?<![\w’'])((?:{TITLE_RE})\.?)[ \t\n]+$")
PARTICLES = {"de", "van", "von", "du", "le", "St.", "De", "Van", "Von"}

# Single-word spans that NER tags as PERSON but are not characters.
STOPWORDS = {
    "God",
    "Heaven",
    "Lord",
    "Christ",
    "Jesus",
    "Providence",
    "Sir",
    "Madam",
    "Ma'am",
    "Ma’am",
    "Mamma",
    "Mama",
    "Papa",
    "Mother",
    "Father",
    "Uncle",
    "Aunt",
    "Grandpa",
    "Grandma",
    "Granny",
    "Majesty",
    "Highness",
    "Ladyship",
    "Lordship",
    "Mister",
    "Miss",
    "Mr",
    "Mrs",
    "Dr",
    "Professor",
    "Oh",
    "Ah",
    "Ha",
    "Hey",
    "Yes",
    "No",
    "Well",
    "Thankee",
    "Lookee",
    "Halloa",
    "Hush",
    "Bless",
    "Good",
    "Dear",
    "Poor",
    "Dearest",
    "Mem",
    "Vampire",
    "Undead",
    "Death",
    "Nature",
    "Fate",
    "Love",
    "Christmas",
    "Sunday",
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
    "English",
    "French",
    "German",
    "Italian",
    "Bible",
    "Latin",
    "Shakespeare",
    "Pickwick",
    "Napoleon",
    "Bunyan",
    "Dickens",
    "Pope",
    "Burns",
    "Milton",
    "Slovak",
    "Slovaks",
    "Turk",
    "Turks",
    "Saxon",
    "Britain",
    "Russian",
    "Szgany",
    "Szekely",
    "Sacred",
    "Wafer",
    "Host",
    "Satan",
    "Devil",
    "Lucifer",
    "Mum",
    "Ma",
    "Pa",
    "Gran",
    "Nurse",
    "Doctor",
    "Captain",
    "Colonel",
    "Herr",
    "Frau",
    "Cousin",
    "Master",
    "Missis",
    "Mistress",
}
# Final tokens that make a capitalised phrase a place, not a person.
PLACE_WORDS = {
    "Pool",
    "Bank",
    "Lane",
    "Street",
    "House",
    "Hall",
    "Park",
    "Lodge",
    "Inn",
    "Square",
    "Road",
    "Bridge",
    "Church",
    "Castle",
    "Pier",
    "Woods",
    "Wood",
    "Abbey",
    "Court",
    "Place",
    "Green",
    "Common",
    "Station",
    "Hotel",
    "Gardens",
    "Gate",
    "Row",
    "Terrace",
    "Hill",
    "Valley",
    "River",
    "Moor",
    "Heath",
    "Cross",
    "Chapel",
    "Cathedral",
    "Office",
    "Club",
    "College",
    "Asylum",
    "Rope-walk",
    "Walk",
    "Wharf",
    "Yard",
    "Market",
    "Tavern",
    "Arms",
    "Theatre",
}
# Sentence-start words that NER sometimes glues onto names ("Said Jo").
LEADING_JUNK = {"The", "A", "An", "Said", "Says", "Cried", "Dear", "Poor", "Old", "Young", "Little", "My"}


def norm_title(token: str) -> str | None:
    """'Mr.' -> 'Mr'; returns None if the token is not a title."""
    t = token.rstrip(".")
    return t if t in TITLES else None


def clean_span(text: str) -> str | None:
    """Clean a raw PERSON span; return None if it is not a usable name."""
    s = " ".join(text.split())
    s = s.replace("_", "")
    if re.search(r"[’']s (?:" + "|".join(PLACE_WORDS) + r")\b", s):
        return None  # "Barnard's Inn"
    # Cut at a possessive: "Seward’s Diary" -> "Seward", "Lady Catherine's" -> "Lady Catherine".
    s = re.split(r"[’']s\b", s, maxsplit=1)[0]
    s = re.split(r"--|—|;|:|,|\(|\)|“|”|\"|!|\?", s, maxsplit=1)[0]
    s = s.strip(" .’'-")
    if s.endswith(("Mr", "Mrs", "Dr", "St", "Ms")):
        s = s + "."
    tokens = s.split()
    while tokens and tokens[0] in LEADING_JUNK and len(tokens) > 1:
        tokens = tokens[1:]
    if not tokens or len(tokens) > 5:
        return None
    s = " ".join(tokens)
    if any(ch.isdigit() for ch in s):
        return None
    if not s[0].isupper():
        return None
    letters = [c for c in s if c.isalpha()]
    if len(letters) < 2:
        return None
    if len(letters) > 3 and all(c.isupper() for c in letters):
        return None  # all-caps headers / signatures
    if all(norm_title(t) for t in tokens):
        return None  # honorific-only
    name_tokens = [t for t in tokens if not norm_title(t) and t not in PARTICLES]
    if not name_tokens:
        return None
    if any(not t[0].isupper() for t in name_tokens):
        return None  # "Jo warmly", "Elizabeth said"
    if len(tokens) == 1 and s in STOPWORDS:
        return None
    if tokens[-1] in PLACE_WORDS and not norm_title(tokens[0]):
        return None
    if any(len(t.rstrip(".")) == 1 and not t.endswith(".") for t in name_tokens):
        return None
    return s


@dataclass(frozen=True)
class NameParts:
    """A surface form split into titles, given names and surname.

    "Lady Catherine de Bourgh" -> titles ("Lady",), given ("Catherine",), surname "de Bourgh".
    A single token after titles ("Mr. Darcy", "Elizabeth") is stored as the surname with no
    given names; whether it is really a first name is decided during alias resolution.
    """

    surface: str
    titles: tuple[str, ...]
    given: tuple[str, ...]
    surname: str

    @property
    def first(self) -> str | None:
        return self.given[0] if self.given else None

    @property
    def single(self) -> bool:
        return not self.given

    @property
    def title(self) -> str | None:
        return self.titles[-1] if self.titles else None

    @property
    def surname_key(self) -> str:
        return surname_key(self.surname)

    @property
    def title_gender(self) -> Gender:
        for t in reversed(self.titles):
            g = TITLES[t]
            if g != "unknown":
                return g
        return "unknown"


def surname_key(surname: str) -> str:
    """Case-fold particles so "De Bourgh" == "de Bourgh"."""
    return " ".join(t.lower() if t in PARTICLES else t for t in surname.split())


def parse_name(surface: str) -> NameParts:
    tokens = surface.split()
    titles: list[str] = []
    while len(tokens) > 1 and norm_title(tokens[0]):
        titles.append(norm_title(tokens[0]))  # type: ignore[arg-type]
        tokens = tokens[1:]
    particle_at = next((i for i, t in enumerate(tokens) if t in PARTICLES and i < len(tokens) - 1), None)
    if particle_at is not None:
        given, surname = tokens[:particle_at], " ".join(tokens[particle_at:])
    elif len(tokens) == 1:
        given, surname = [], tokens[0]
    else:
        given, surname = tokens[:-1], tokens[-1]
    return NameParts(surface=surface, titles=tuple(titles), given=tuple(given), surname=surname)


def strip_titles(surface: str) -> str:
    p = parse_name(surface)
    return " ".join([*p.given, p.surname])


def genders_compatible(a: Gender, b: Gender) -> bool:
    return a == "unknown" or b == "unknown" or a == b


@dataclass(frozen=True)
class NicknameTable:
    to_canonical: dict[str, tuple[str, ...]]  # nickname -> canonical first names
    gender: dict[str, Gender]  # first name or nickname -> gender

    def canonical(self, name: str) -> tuple[str, ...]:
        return self.to_canonical.get(name, ())

    def gender_of(self, first: str) -> Gender:
        return self.gender.get(first, "unknown")


@lru_cache(maxsize=4)
def load_nicknames(path: Path | None = None) -> NicknameTable:
    path = path or Path(__file__).with_name("nicknames.yaml")
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))["names"]
    to_canon: dict[str, list[str]] = {}
    gender: dict[str, Gender] = {}
    for canon, info in raw.items():
        g = info.get("gender", "unknown")
        gender[canon] = g
        for nick in info.get("nicknames") or []:
            to_canon.setdefault(nick, []).append(canon)
            prev = gender.get(nick)
            gender[nick] = g if prev in (None, g) else "unknown"
    return NicknameTable({k: tuple(v) for k, v in to_canon.items()}, gender)
