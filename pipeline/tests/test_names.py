import pytest

from novelgraph.names import (
    clean_span,
    genders_compatible,
    load_nicknames,
    norm_title,
    parse_name,
    strip_titles,
)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("Mr. Bennet", "Mr. Bennet"),
        ("Lady Catherine’s", "Lady Catherine"),  # possessive stripped
        ("Darcy's", "Darcy"),
        ("Seward’s Diary", "Seward"),  # cut at possessive
        ("Jane Bennet,--she", "Jane Bennet"),
        ("Said Jo", "Jo"),  # leading junk
        ("Mr.", None),  # honorific only
        ("Sir", None),
        ("JONATHAN HARKER", None),  # all-caps header
        ("God", None),  # stoplist
        ("Chapter 3", None),  # digits
        ("Jo warmly", None),  # lowercase token
        ("Barnard’s Inn", None),  # possessive place
        ("Boscombe Pool", None),  # place word
        ("_Mrs. Bennet_", "Mrs. Bennet"),
        ("Mr", None),
    ],
)
def test_clean_span(raw, expected):
    assert clean_span(raw) == expected


def test_norm_title():
    assert norm_title("Mr.") == "Mr"
    assert norm_title("Mrs") == "Mrs"
    assert norm_title("Bennet") is None


def test_parse_name_titles_given_surname():
    p = parse_name("Lady Catherine de Bourgh")
    assert p.titles == ("Lady",) and p.given == ("Catherine",) and p.surname == "de Bourgh"
    assert p.title_gender == "female"
    p = parse_name("Mr. Darcy")
    assert p.single and p.surname == "Darcy" and p.title_gender == "male"
    p = parse_name("Abraham Van Helsing")
    assert p.first == "Abraham" and p.surname == "Van Helsing"
    assert parse_name("Van Helsing").single


def test_surname_key_particles_case_folded():
    assert parse_name("Miss De Bourgh").surname_key == parse_name("Lady Catherine de Bourgh").surname_key


def test_strip_titles():
    assert strip_titles("Sir William Lucas") == "William Lucas"
    assert strip_titles("Elizabeth") == "Elizabeth"


def test_gender_compatibility():
    assert genders_compatible("male", "unknown")
    assert not genders_compatible("male", "female")


def test_nickname_table():
    nick = load_nicknames()
    assert "Elizabeth" in nick.canonical("Lizzy")
    assert "Elizabeth" in nick.canonical("Eliza")
    assert "Josephine" in nick.canonical("Jo")
    assert "Philip" in nick.canonical("Pip")
    assert nick.gender_of("Elizabeth") == "female"
    assert nick.gender_of("Lizzy") == "female"
    assert nick.gender_of("Zzyzx") == "unknown"
