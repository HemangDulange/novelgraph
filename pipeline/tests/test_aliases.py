from collections import Counter

from novelgraph.aliases import Overrides, load_overrides, resolve, surface_gender
from novelgraph.names import load_nicknames, parse_name


def groups(counts, **kw):
    res = resolve(Counter(counts), **kw)
    return {frozenset(c.aliases) for c in res.characters}, res


def together(gs, *surfaces):
    return any(set(surfaces) <= g for g in gs)


# Rule 1: gender cues -------------------------------------------------------------
def test_gender_from_title_nickname_and_pronouns():
    nick = load_nicknames()
    assert surface_gender(parse_name("Mrs. Bennet"), None, nick) == "female"
    assert surface_gender(parse_name("Lizzy"), None, nick) == "female"
    assert surface_gender(parse_name("Renfield"), (12, 1), nick) == "male"
    assert surface_gender(parse_name("Renfield"), (1, 1), nick) == "unknown"  # too few votes
    assert surface_gender(parse_name("Dr. Seward"), None, nick) == "unknown"


# Rule 2: full names --------------------------------------------------------------
def test_full_names_merge_via_nickname():
    gs, _ = groups({"Jo March": 5, "Josephine March": 2})
    assert together(gs, "Jo March", "Josephine March")


def test_full_names_with_different_surnames_stay_apart():
    gs, _ = groups({"Mina Harker": 5, "Mina Murray": 4})
    assert not together(gs, "Mina Harker", "Mina Murray")


# Rule 3: title stripping + gender agreement ---------------------------------------
def test_title_stripping_merges_bare_surname():
    gs, _ = groups({"Mr. Darcy": 100, "Darcy": 80})
    assert together(gs, "Mr. Darcy", "Darcy")


def test_gender_agreement_splits_mr_and_mrs():
    gs, _ = groups({"Mr. Bennet": 90, "Mrs. Bennet": 150})
    assert not together(gs, "Mr. Bennet", "Mrs. Bennet")


def test_female_role_titles_do_not_merge():
    gs, _ = groups({"Mrs. Bennet": 150, "Miss Bennet": 7, "Dr. Roylott": 10, "Miss Roylott": 2})
    assert not together(gs, "Mrs. Bennet", "Miss Bennet")
    assert not together(gs, "Dr. Roylott", "Miss Roylott")


def test_bare_surname_prefers_male_when_ambiguous():
    gs, _ = groups({"Mr. Bingley": 110, "Miss Bingley": 90, "Bingley": 160})
    assert together(gs, "Mr. Bingley", "Bingley")
    assert not together(gs, "Miss Bingley", "Bingley")


# Rule 4: first-name / surname / nickname linking -----------------------------------
def test_first_name_links_to_full_name():
    gs, _ = groups({"Elizabeth": 600, "Elizabeth Bennet": 5, "Miss Elizabeth": 4})
    assert together(gs, "Elizabeth", "Elizabeth Bennet", "Miss Elizabeth")


def test_nickname_links_to_canonical_first_name():
    gs, _ = groups({"Elizabeth": 600, "Elizabeth Bennet": 5, "Lizzy": 90, "Eliza": 3})
    assert together(gs, "Elizabeth", "Lizzy", "Eliza", "Elizabeth Bennet")


def test_nickname_does_not_link_to_ranked_name():
    gs, _ = groups({"Lady Catherine": 90, "Lady Catherine de Bourgh": 12, "Kitty": 40})
    assert not together(gs, "Kitty", "Lady Catherine")


def test_competing_nicknames_for_one_first_name():
    gs, _ = groups({"Meg": 680, "Daisy": 30, "Margaret": 20})
    assert together(gs, "Meg", "Margaret")
    assert not together(gs, "Daisy", "Margaret")


def test_mr_surname_links_to_full_name():
    gs, _ = groups({"Mr. Collins": 150, "William Collins": 3})
    assert together(gs, "Mr. Collins", "William Collins")


def test_mrs_and_lady_never_link_by_surname():
    gs, _ = groups({"Mrs. Westenra": 20, "Lucy Westenra": 10, "Lady Lucas": 18, "Charlotte Lucas": 8})
    assert not together(gs, "Mrs. Westenra", "Lucy Westenra")
    assert not together(gs, "Lady Lucas", "Charlotte Lucas")


def test_miss_does_not_join_cluster_with_lady_or_mrs():
    gs, _ = groups({"Lady Catherine de Bourgh": 12, "Lady Catherine": 90, "Miss de Bourgh": 10})
    assert not together(gs, "Miss de Bourgh", "Lady Catherine")


def test_miss_surname_links_to_female_full_name():
    gs, _ = groups({"Miss Bingley": 87, "Caroline Bingley": 2, "Mr. Bingley": 110, "Charles Bingley": 2})
    assert together(gs, "Miss Bingley", "Caroline Bingley")
    assert together(gs, "Mr. Bingley", "Charles Bingley")


def test_same_rank_title_links():
    gs, _ = groups({"Lord St. Simon": 28, "Lord Robert St. Simon": 6})
    assert together(gs, "Lord St. Simon", "Lord Robert St. Simon")


def test_colonel_does_not_link_by_first_name():
    gs, _ = groups({"Colonel Fitzwilliam": 25, "Mr. Fitzwilliam Darcy": 3, "Mr. Darcy": 300})
    assert not together(gs, "Colonel Fitzwilliam", "Mr. Darcy")


def test_ambiguous_first_name_is_unresolved():
    gs, res = groups({"James": 10, "James McCarthy": 4, "James Windibank": 5})
    assert "James" in res.unresolved


# Rule 5: overrides ----------------------------------------------------------------
def test_overrides_merge_separate_ignore_canonical_gender():
    ov = Overrides(
        merge={"Mrs. Collins": "Charlotte"},
        separate=["Mary"],
        ignore=["Longbourn"],
        canonical={"Charlotte": "Charlotte Lucas"},
        gender={"Mary": "female"},
    )
    res = resolve(
        Counter({"Charlotte": 100, "Mrs. Collins": 30, "Mary": 30, "Mary King": 3, "Longbourn": 40}),
        overrides=ov,
    )
    by_name = {c.name: c for c in res.characters}
    assert set(by_name["Charlotte Lucas"].aliases) == {"Charlotte", "Mrs. Collins"}
    assert by_name["Mary"].aliases == ["Mary"] and by_name["Mary"].gender == "female"
    assert all("Longbourn" not in c.aliases for c in res.characters)


def test_min_mentions_and_ids_unique():
    res = resolve(Counter({"Holmes": 400, "Watson": 80, "Peterson": 2}), min_mentions=5)
    assert [c.name for c in res.characters] == ["Holmes", "Watson"]
    assert len({c.id for c in res.characters}) == 2


def test_override_files_load():
    for slug in ["dracula", "pride-and-prejudice", "sherlock-holmes", "great-expectations", "little-women"]:
        load_overrides(slug)
