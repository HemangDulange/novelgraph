import pytest

from novelgraph.aliases import Character
from novelgraph.evaluate import score
from novelgraph.gold import GoldBook, GoldCharacter, alias_occurs, load_gold

from .conftest import SLUGS


@pytest.mark.parametrize("slug", SLUGS)
def test_gold_files_valid(sources, slug):
    gold = load_gold(slug)
    assert 15 <= len(gold.characters) <= 45
    aliases = [a for c in gold.characters for a in c.aliases]
    assert len(aliases) == len(set(aliases)), "aliases must be unique within a book"
    text = sources[slug]
    for a in aliases + gold.minor:
        assert alias_occurs(a, text), (slug, a)


def test_alias_occurs_word_bounded():
    assert alias_occurs("Jo", "said Jo.")
    assert not alias_occurs("Jo", "Joe said")
    assert alias_occurs("Mr. Darcy", "Mr.\nDarcy")


def _gold():
    return GoldBook(
        book="t",
        characters=[
            GoldCharacter(name="Elizabeth Bennet", gender="female", aliases=["Elizabeth", "Lizzy"]),
            GoldCharacter(name="Mr. Darcy", gender="male", aliases=["Darcy", "Mr. Darcy"]),
            GoldCharacter(name="Jane Bennet", gender="female", aliases=["Jane"]),
        ],
        minor=["Hill"],
    )


def _c(cid, aliases, n=10):
    return Character(id=cid, name=aliases[0], gender="unknown", aliases=aliases, mentions=n)


def test_score_perfect():
    det = [_c("e", ["Elizabeth", "Lizzy"]), _c("d", ["Mr. Darcy", "Darcy"]), _c("j", ["Jane"])]
    s = score("t", det, _gold())
    assert s.precision == s.recall == s.f1 == 1.0
    assert s.alias_pairs_f1 == 1.0 and s.alias_accuracy == 1.0


def test_score_split_fp_neutral_and_missing():
    det = [
        _c("e", ["Elizabeth"], 100),
        _c("l", ["Lizzy"], 50),  # split -> duplicate
        _c("x", ["Longbourn"]),  # false positive
        _c("h", ["Hill"]),  # neutral
    ]
    s = score("t", det, _gold())
    assert s.true_positives == 1
    assert s.neutral == 1
    assert s.precision == pytest.approx(1 / 3)
    assert s.recall == pytest.approx(1 / 3)
    assert s.false_positives == ["Longbourn"]
    assert s.duplicates and s.false_negatives == ["Mr. Darcy", "Jane Bennet"]
    assert s.alias_pairs_recall == 0.0


def test_score_wrong_merge_hurts_alias_precision():
    det = [_c("m", ["Elizabeth", "Jane", "Lizzy"]), _c("d", ["Darcy"])]
    s = score("t", det, _gold())
    assert s.alias_pairs_precision == pytest.approx(1 / 3)


def test_character_f1_target():
    """Regression guard for the Phase 2 target: mean character F1 >= 0.85."""
    from statistics import mean

    from novelgraph.cast import build_cast

    scores = [score(s, build_cast(s).characters, load_gold(s)) for s in SLUGS]
    assert mean(s.f1 for s in scores) >= 0.85
    assert mean(s.alias_pairs_f1 for s in scores) >= 0.85
