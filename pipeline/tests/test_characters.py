from novelgraph.characters import common_words, derived_surfaces, plural_forms, surface_regex


def test_surface_regex_prefers_longest_and_spans_newlines():
    rx = surface_regex(["Bennet", "Mr. Bennet", "Elizabeth"])
    text = "Mr.\nBennet and Elizabeth’s sister, not Bennetts."
    assert [m.group(0) for m in rx.finditer(text)] == ["Mr.\nBennet", "Elizabeth"]


def test_plural_forms():
    assert plural_forms({"Mr. Bennet", "Miss Bennets", "Collins", "Collinses", "Holmes"}) == {
        "Miss Bennets",
        "Collinses",
    }


def test_derived_surfaces():
    out = derived_surfaces({"James Ryder", "Mr. Darcy", "Dr. Grimesby Roylott"})
    assert {"Ryder", "James", "Roylott", "Grimesby"} <= out
    assert "Darcy" not in out  # single names derive nothing


def test_common_words():
    story = "Long ago. Mrs. Long came. It was long, long, long, long."
    assert common_words({"Long", "Mrs. Long"}, story) == {"Long"}


def test_cast_pride_and_prejudice():
    from novelgraph.cast import build_cast

    cast = build_cast("pride-and-prejudice")
    by_name = {c.name: c for c in cast.characters}
    eliza = by_name["Elizabeth Bennet"]
    assert {"Elizabeth", "Lizzy", "Eliza"} <= set(eliza.aliases)
    assert eliza.gender == "female"
    assert by_name["Mr. Bennet"].id != by_name["Mrs. Bennet"].id
    assert "Longbourn" in cast.dropped_places
    ids = {c.id for c in cast.characters}
    assert all(m.character in ids for m in cast.mentions)
    top = cast.characters[0]
    assert top.name == "Elizabeth Bennet"
