from novelgraph.quotes import find_quotes, narration_segments


def test_find_quotes_curly_and_unclosed():
    text = "“Hello,” said she; “how are you?” And then “an unclosed one"
    spans = find_quotes(text)
    assert [text[a:b] for a, b in spans] == ["“Hello,”", "“how are you?”", "“an unclosed one"]


def test_find_quotes_offset_and_straight():
    text = 'He said "yes" twice.'
    assert find_quotes(text, 100) == [(108, 113)]


def test_find_quotes_ignores_empty_and_punctuation_only():
    assert find_quotes("“ ” and “...”") == []


def test_narration_segments():
    text = "“Hi,” said Jo. “Bye.”"
    segs = narration_segments(text)
    assert [text[a:b] for a, b in segs] == [" said Jo. "]
