"""Graphs and analytics: per-chapter and cumulative networks, centralities, communities."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence

import networkx as nx

from novelgraph.interactions import Interaction
from novelgraph.schema import EdgeOut, GraphOut, NodeOut, RankMove

LOUVAIN_SEED = 42


def build_graph(
    interactions: Iterable[Interaction],
    dialogue_weight: float = 2.0,
    nodes: Iterable[str] = (),
) -> nx.Graph:
    """Undirected weighted graph. Edge weight = co-occurrences + dialogue_weight × spoke_to."""
    g = nx.Graph()
    g.add_nodes_from(nodes)
    acc: dict[tuple[str, str], dict[str, float]] = defaultdict(
        lambda: {"co": 0, "sp": 0, "sent": 0.0, "n": 0}
    )
    for i in interactions:
        a, b = sorted((i.source, i.target))
        e = acc[(a, b)]
        if i.type == "spoke_to":
            e["sp"] += 1
        else:
            e["co"] += 1
        e["sent"] += i.sentiment
        e["n"] += 1
    for (a, b), e in acc.items():
        g.add_edge(
            a,
            b,
            weight=e["co"] + dialogue_weight * e["sp"],
            co_occurrence=int(e["co"]),
            spoke_to=int(e["sp"]),
            sentiment=e["sent"] / e["n"],
        )
    return g


def eigenvector(g: nx.Graph) -> dict[str, float]:
    """Weighted eigenvector centrality via a dense symmetric eigensolver.

    Character graphs have at most a few dozen nodes, so ``numpy.linalg.eigh`` is exact,
    deterministic and avoids ARPACK's small-matrix fallbacks. Normalised to unit length
    like networkx. On a disconnected graph the score concentrates on the dominant component.
    """
    import numpy as np

    nodes = list(g)
    if g.number_of_edges() == 0:
        return dict.fromkeys(nodes, 0.0)
    a = nx.to_numpy_array(g, nodelist=nodes, weight="weight")
    _, vecs = np.linalg.eigh(a)
    v = np.abs(vecs[:, -1])
    v = v / (np.linalg.norm(v) or 1.0)
    return {n: float(x) for n, x in zip(nodes, v, strict=True)}


def betweenness(g: nx.Graph) -> dict[str, float]:
    if g.number_of_edges() == 0:
        return dict.fromkeys(g, 0.0)
    # Strong ties are short paths.
    h = g.copy()
    for _, _, d in h.edges(data=True):
        d["distance"] = 1.0 / d["weight"]
    return nx.betweenness_centrality(h, weight="distance", normalized=True)


def louvain(g: nx.Graph) -> list[set[str]]:
    if g.number_of_nodes() == 0:
        return []
    comms = nx.community.louvain_communities(g, weight="weight", seed=LOUVAIN_SEED)
    return sorted((set(c) for c in comms), key=lambda c: (-len(c), sorted(c)))


def stable_labels(
    communities: Sequence[set[str]], previous: dict[str, int], next_label: int
) -> tuple[dict[str, int], int]:
    """Give each community the label of the previous-chapter community it overlaps most
    (greedy, largest overlap first), so colours stay stable while scrubbing."""
    prev_groups: dict[int, set[str]] = defaultdict(set)
    for node, lab in previous.items():
        prev_groups[lab].add(node)
    pairs = []
    for ci, c in enumerate(communities):
        for lab, members in prev_groups.items():
            overlap = len(c & members)
            if overlap:
                pairs.append((overlap, -lab, ci, lab))
    pairs.sort(reverse=True)
    assigned: dict[int, int] = {}
    used: set[int] = set()
    for _, _, ci, lab in pairs:
        if ci in assigned or lab in used:
            continue
        assigned[ci] = lab
        used.add(lab)
    out = {}
    for ci, c in enumerate(communities):
        if ci not in assigned:
            assigned[ci] = next_label
            next_label += 1
        for n in c:
            out[n] = assigned[ci]
    return out, next_label


def ranks(scores: dict[str, float]) -> dict[str, int]:
    order = sorted(scores, key=lambda k: (-scores[k], k))
    return {k: i + 1 for i, k in enumerate(order)}


def analyse(g: nx.Graph, mentions: dict[str, int], communities: dict[str, int]) -> GraphOut:
    deg = nx.degree_centrality(g) if g.number_of_nodes() > 1 else dict.fromkeys(g, 0.0)
    bet = betweenness(g)
    ev = eigenvector(g)
    rk = ranks(ev)
    nodes = [
        NodeOut(
            id=n,
            mentions=mentions.get(n, 0),
            degree=round(deg[n], 4),
            strength=round(sum(d["weight"] for *_, d in g.edges(n, data=True)), 2),
            betweenness=round(bet[n], 4),
            eigenvector=round(ev[n], 4),
            community=communities.get(n, -1),
            rank=rk[n],
        )
        for n in sorted(g, key=lambda n: rk[n])
    ]
    edges = [edge_out(a, b, d) for a, b, d in g.edges(data=True)]
    edges.sort(key=lambda e: (-e.weight, e.source, e.target))
    return GraphOut(nodes=nodes, edges=edges)


def edge_out(a: str, b: str, d: dict) -> EdgeOut:
    a, b = sorted((a, b))
    return EdgeOut(
        source=a,
        target=b,
        weight=round(d["weight"], 2),
        co_occurrence=d["co_occurrence"],
        spoke_to=d["spoke_to"],
        sentiment=round(d["sentiment"], 4),
    )


def rank_moves(
    before: dict[str, int], after: dict[str, int], top: int = 3
) -> tuple[list[RankMove], list[RankMove]]:
    common = [k for k in after if k in before]
    moves = sorted(common, key=lambda k: (after[k] - before[k], k))
    risers = [RankMove(id=k, from_rank=before[k], to_rank=after[k]) for k in moves if after[k] < before[k]][
        :top
    ]
    fallers = [
        RankMove(id=k, from_rank=before[k], to_rank=after[k]) for k in reversed(moves) if after[k] > before[k]
    ][:top]
    return risers, fallers
