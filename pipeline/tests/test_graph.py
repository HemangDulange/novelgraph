import networkx as nx
import pytest

from novelgraph import graph as G
from novelgraph.interactions import Interaction


def _i(a, b, t="co_occurrence", s=0.0, ch=1):
    return Interaction(type=t, source=a, target=b, chapter=ch, sentence=0, sentiment=s, snippet="x")


def test_build_graph_weights_and_attributes():
    g = G.build_graph([_i("a", "b", s=0.5), _i("b", "a", "spoke_to", s=-0.5), _i("a", "c")], 2.0, ["d"])
    e = g.edges["a", "b"]
    assert e["weight"] == 3.0 and e["co_occurrence"] == 1 and e["spoke_to"] == 1
    assert e["sentiment"] == pytest.approx(0.0)
    assert "d" in g and g.degree("d") == 0


def test_eigenvector_star_and_empty():
    g = nx.star_graph(4)
    nx.set_edge_attributes(g, 1.0, "weight")
    ev = G.eigenvector(g)
    assert max(ev, key=ev.get) == 0
    assert sum(v * v for v in ev.values()) == pytest.approx(1.0)
    empty = nx.Graph()
    empty.add_nodes_from(["a", "b"])
    assert G.eigenvector(empty) == {"a": 0.0, "b": 0.0}


def test_betweenness_uses_strong_ties_as_short_paths():
    g = G.build_graph([_i("a", "b")] * 10 + [_i("b", "c")] * 10 + [_i("a", "c")], 2.0)
    bet = G.betweenness(g)
    assert bet["b"] > bet["a"]  # a-b-c (distance 0.2) beats the weak direct a-c edge (1.0)


def test_louvain_two_cliques():
    inter = [_i(a, b) for a in "abc" for b in "abc" if a < b] * 5
    inter += [_i(a, b) for a in "xyz" for b in "xyz" if a < b] * 5 + [_i("c", "x")]
    comms = G.louvain(G.build_graph(inter))
    assert {frozenset(c) for c in comms} == {frozenset("abc"), frozenset("xyz")}


def test_stable_labels_follow_previous_chapter():
    first, nxt = G.stable_labels([{"a", "b"}, {"c"}], {}, 0)
    assert first == {"a": 0, "b": 0, "c": 1} and nxt == 2
    # Communities swap order and grow; labels follow membership, new group gets a new label.
    second, nxt = G.stable_labels([{"c", "d"}, {"a", "b", "e"}, {"z"}], first, nxt)
    assert second["a"] == 0 and second["c"] == 1 and second["z"] == 2 and nxt == 3


def test_ranks_and_moves():
    r = G.ranks({"a": 0.9, "b": 0.5, "c": 0.7})
    assert r == {"a": 1, "c": 2, "b": 3}
    risers, fallers = G.rank_moves({"a": 1, "b": 2, "c": 3}, {"c": 1, "a": 2, "b": 3})
    assert risers[0].id == "c" and risers[0].from_rank == 3 and risers[0].to_rank == 1
    assert {f.id for f in fallers} == {"a", "b"}


def test_analyse_sorted_by_rank():
    g = G.build_graph([_i("a", "b")] * 3 + [_i("b", "c")], 2.0)
    out = G.analyse(g, {"a": 1, "b": 2, "c": 3}, {"a": 0, "b": 0, "c": 1})
    assert out.nodes[0].id == "b" and out.nodes[0].rank == 1
    assert out.edges[0].weight >= out.edges[-1].weight
    assert all(e.source < e.target for e in out.edges)
