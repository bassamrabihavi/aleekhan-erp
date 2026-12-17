"""OPC dependency graph (PHASE_04 / 04.3; OPC-01, INV-04-07, Gate item c). Pure functions, no database.

An OPC revision is a set of operations and finish-to-start edges (C-139: parallel = no edge, a wait is a WAIT
operation, alternatives are an ``alternative_group``). The graph must be a DAG: :func:`find_cycle` returns one
cycle (as a closed list of nodes) or ``None``; :func:`topological_levels` returns the operations level by
level (operations of one level have no path between them and may run in parallel). Both are deterministic for
a given input (nodes and edges are sorted by their text form), so a refusal always names the same cycle.

The database holds the same rule independently (0040 ``ck_engineering_opc_dependency_acyclic`` trigger); the
engine checks before the insert and again on submit / approve (defence in depth, OPC-01).
"""

from __future__ import annotations

from collections.abc import Hashable, Iterable


def _adjacency[H: Hashable](
    nodes: Iterable[H], edges: Iterable[tuple[H, H]]
) -> tuple[list[H], dict[H, list[H]]]:
    ordered = sorted(set(nodes), key=str)
    adj: dict[H, list[H]] = {n: [] for n in ordered}
    for a, b in edges:
        if a not in adj or b not in adj:
            raise ValueError("an edge names a node outside the graph")
        adj[a].append(b)
    for n in adj:
        adj[n] = sorted(set(adj[n]), key=str)
    return ordered, adj


def find_cycle[H: Hashable](nodes: Iterable[H], edges: Iterable[tuple[H, H]]) -> list[H] | None:
    """A cycle ``[a, b, ..., a]`` if the edges contain one (a self edge is a cycle of length 1), else
    ``None``.

    Iterative depth-first search with three colours (no recursion limit for long routes)."""
    ordered, adj = _adjacency(nodes, edges)
    white, grey, black = 0, 1, 2
    colour = dict.fromkeys(ordered, white)
    parent: dict[H, H] = {}
    for start in ordered:
        if colour[start] != white:
            continue
        stack: list[tuple[H, int]] = [(start, 0)]
        colour[start] = grey
        while stack:
            node, i = stack[-1]
            succ = adj[node]
            if i < len(succ):
                stack[-1] = (node, i + 1)
                nxt = succ[i]
                if colour[nxt] == grey:
                    cycle = [nxt]
                    cur = node
                    while cur != nxt:
                        cycle.append(cur)
                        cur = parent[cur]
                    cycle.append(nxt)
                    cycle.reverse()
                    return cycle
                if colour[nxt] == white:
                    parent[nxt] = node
                    colour[nxt] = grey
                    stack.append((nxt, 0))
            else:
                colour[node] = black
                stack.pop()
    return None


def has_cycle[H: Hashable](nodes: Iterable[H], edges: Iterable[tuple[H, H]]) -> bool:
    return find_cycle(nodes, edges) is not None


def would_close_cycle[H: Hashable](
    nodes: Iterable[H], edges: Iterable[tuple[H, H]], new_edge: tuple[H, H]
) -> bool:
    """True if adding ``new_edge`` to an acyclic graph closes a cycle (the successor already reaches the
    predecessor, or the edge is a self edge)."""
    a, b = new_edge
    if a == b:
        return True
    _ordered, adj = _adjacency(nodes, edges)
    seen = {b}
    todo = [b]
    while todo:
        cur = todo.pop()
        if cur == a:
            return True
        for nxt in adj[cur]:
            if nxt not in seen:
                seen.add(nxt)
                todo.append(nxt)
    return False


def topological_levels[H: Hashable](nodes: Iterable[H], edges: Iterable[tuple[H, H]]) -> list[list[H]]:
    """Kahn's algorithm by levels: level 0 = operations without a predecessor; every operation sits one level
    after its latest predecessor. Raises ``ValueError`` on a cycle."""
    ordered, adj = _adjacency(nodes, edges)
    indeg = dict.fromkeys(ordered, 0)
    for succ in adj.values():
        for b in succ:
            indeg[b] += 1
    level = [n for n in ordered if indeg[n] == 0]
    out: list[list[H]] = []
    placed = 0
    while level:
        out.append(level)
        placed += len(level)
        nxt: set[H] = set()
        for n in level:
            for b in adj[n]:
                indeg[b] -= 1
                if indeg[b] == 0:
                    nxt.add(b)
        level = sorted(nxt, key=str)
    if placed != len(ordered):
        raise ValueError("the graph has a cycle")
    return out
