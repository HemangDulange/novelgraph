from __future__ import annotations

import pytest

from novelgraph import ingest as ing

SLUGS = ["dracula", "pride-and-prejudice", "sherlock-holmes", "great-expectations", "little-women"]


@pytest.fixture(scope="session")
def books():
    return {s: ing.ingest(s) for s in SLUGS}


@pytest.fixture(scope="session")
def sources():
    return {s: ing.load_source(s) for s in SLUGS}
