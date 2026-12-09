"""Shortest route for any list size in a single-block warehouse (Ratliff and Rosenthal, 1983).

The route is built as a set of edges in the aisle network: pieces of aisles and of the two cross
aisles, each walked once or twice. A set of edges is a picking tour when it is connected, touches
the depot and every pick, and every point has an even number of edge ends. The dynamic program
goes through the aisles from left to right and, for each partial solution, only remembers what
matters for the rest: whether the front and back corner of the current aisle have no edges, an
odd number or an even number, and whether the two corners are already joined. That is a few
dozen states per aisle, so the run time grows linearly with the number of aisles and picks.

The depot gets a column of its own on the front cross aisle (or shares one with an aisle when it
sits at the aisle's front). The tour is then read off the chosen edges with Hierholzer's algorithm.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass

from .layout import Layout
from .picks import Pick
from .routing import Route, Stop

# Degree classes of a corner: no edges, an odd number of edge ends, an even number (more than 0).
ZERO, ODD, EVEN = 0, 1, 2


@dataclass(frozen=True)
class _Column:
    x: float
    ys: tuple[float, ...]  # distinct pick positions in the aisle, front to back
    is_aisle: bool  # False for the depot column between two aisles: no vertical walking there
    needs_front: bool  # the depot is at this column's front corner


@dataclass(frozen=True)
class _State:
    front: int  # degree class of the front corner of the last column
    back: int
    joined: bool  # front and back corner are in the same piece of the tour
    closed: bool  # a finished tour lies to the left; nothing may be added any more


def _columns(layout: Layout, picks: list[Pick]) -> list[_Column]:
    ys: dict[float, set[float]] = defaultdict(set)
    for pick in picks:
        ys[pick.x].add(pick.y)
    columns = []
    depot_done = False
    for aisle in range(1, layout.aisles + 1):
        x = layout.aisle_x(aisle)
        if not depot_done and layout.depot_x < x and not math.isclose(layout.depot_x, x):
            columns.append(_Column(layout.depot_x, (), False, True))
            depot_done = True
        at_depot = not depot_done and math.isclose(layout.depot_x, x)
        depot_done = depot_done or at_depot
        columns.append(_Column(x, tuple(sorted(ys.get(x, ()))), True, at_depot))
    return columns


def _vertical_options(col: _Column, length: float) -> list[tuple[str, float, int, int, bool]]:
    """Ways to walk one aisle: (name, metres, edge ends at front, at back, joins front and back)."""
    if not col.is_aisle:
        return [("none", 0.0, 0, 0, False)]
    ys = col.ys
    if not ys:
        return [("none", 0.0, 0, 0, False), ("through", length, 1, 1, True), ("twice", 2 * length, 2, 2, True)]
    options = [
        ("through", length, 1, 1, True),
        ("twice", 2 * length, 2, 2, True),
        ("front", 2 * ys[-1], 2, 0, False),
        ("back", 2 * (length - ys[0]), 0, 2, False),
    ]
    if len(ys) > 1:
        gap = max(b - a for a, b in zip(ys, ys[1:], strict=False))
        options.append(("gap", 2 * (length - gap), 2, 2, False))
    return options


def _cls(ends: int, before: int = ZERO) -> int:
    """Degree class after adding ``ends`` edge ends to a corner of class ``before``."""
    if before == ZERO and ends == 0:
        return ZERO
    return EVEN if (before + ends) % 2 == 0 else ODD


def _step(
    state: _State,
    front_edges: int,
    back_edges: int,
    vertical: tuple[str, float, int, int, bool],
    depot_behind: bool,
) -> _State | None:
    """Add cross-aisle edges to the next column and that column's aisle edges. None if no tour can follow.

    ``depot_behind`` is set when the depot is at the front corner of the column just left behind.
    """
    _, _, v_front, v_back, v_joined = vertical
    # The old corners get no more edges after this step, so their degree must be even now.
    if (state.front + front_edges) % 2 or (state.back + back_edges) % 2:
        return None
    if depot_behind and state.front == ZERO and front_edges == 0:
        return None
    new_front = front_edges + v_front
    new_back = back_edges + v_back
    if state.closed:
        return state if new_front == new_back == 0 else None
    # Union-find over the old corners (0 front, 1 back) and the new ones (2 front, 3 back).
    parent = [0, 1, 2, 3]

    def find(i: int) -> int:
        while parent[i] != i:
            i = parent[i]
        return i

    def union(i: int, j: int) -> None:
        parent[find(i)] = find(j)

    if state.joined:
        union(0, 1)
    if front_edges:
        union(0, 2)
    if back_edges:
        union(1, 3)
    if v_joined:
        union(2, 3)
    used = [state.front != ZERO, state.back != ZERO, new_front > 0, new_back > 0]
    alive = {find(i) for i in (2, 3) if used[i]}
    dead = {find(i) for i in (0, 1) if used[i]} - alive
    if dead:
        # A piece that no longer reaches the current column can never be joined to anything else.
        if len(dead) > 1 or alive:
            return None
        return _State(ZERO, ZERO, False, True)
    return _State(_cls(new_front), _cls(new_back), used[2] and used[3] and find(2) == find(3), False)


def optimal(layout: Layout, picks: list[Pick]) -> Route:
    """Shortest possible route, for pick lists of any size."""
    columns = _columns(layout, picks)
    length = layout.aisle_length
    # best[state] = (metres, previous state, choice); one table per column for the way back.
    tables: list[dict[_State, tuple[float, _State | None, tuple]]] = []
    start = _State(ZERO, ZERO, False, False)
    current: dict[_State, tuple[float, _State | None, tuple]] = {start: (0.0, None, ())}
    prev: _Column | None = None
    for col in columns:
        dx = 0.0 if prev is None else col.x - prev.x
        crossings = [(0, 0)] if prev is None else [(f, b) for f in range(3) for b in range(3)]
        depot_behind = prev is not None and prev.needs_front
        nxt: dict[_State, tuple[float, _State | None, tuple]] = {}
        for state, (cost, _, _) in current.items():
            for front_edges, back_edges in crossings:
                for vertical in _vertical_options(col, length):
                    new = _step(state, front_edges, back_edges, vertical, depot_behind)
                    if new is None:
                        continue
                    total = cost + (front_edges + back_edges) * dx + vertical[1]
                    if new not in nxt or total < nxt[new][0] - 1e-9:
                        nxt[new] = (total, state, (front_edges, back_edges, vertical[0]))
        tables.append(nxt)
        current = nxt
        prev = col

    def finished(s: _State) -> bool:
        if columns[-1].needs_front and s.front == ZERO:
            return False
        return s.closed or (s.front != ODD and s.back != ODD and (s.joined or ZERO in (s.front, s.back)))

    last = min((s for s in current if finished(s)), key=lambda s: current[s][0])
    choices: list[tuple] = []
    state: _State | None = last
    for table in reversed(tables):
        assert state is not None
        _, state, choice = table[state]
        choices.append(choice)
    return _walk(layout, picks, columns, choices[::-1])


def _walk(layout: Layout, picks: list[Pick], columns: list[_Column], choices: list[tuple]) -> Route:
    """Turn the chosen edges into a walk from the depot that picks everything on the way."""
    length = layout.aisle_length
    edges: list[tuple[tuple[float, float], tuple[float, float]]] = []

    def add(a: tuple[float, float], b: tuple[float, float], times: int = 1) -> None:
        edges.extend([(a, b)] * times)

    def chain(x: float, ys: list[float], times: int) -> None:
        for y1, y2 in zip(ys, ys[1:], strict=False):
            add((x, y1), (x, y2), times)

    for i, (col, (front_edges, back_edges, name)) in enumerate(zip(columns, choices, strict=True)):
        if i:
            px = columns[i - 1].x
            add((px, 0.0), (col.x, 0.0), front_edges)
            add((px, length), (col.x, length), back_edges)
        full = [0.0, *col.ys, length]
        if name == "through":
            chain(col.x, full, 1)
        elif name == "twice":
            chain(col.x, full, 2)
        elif name == "front":
            chain(col.x, full[:-1], 2)
        elif name == "back":
            chain(col.x, full[1:], 2)
        elif name == "gap":
            cut = max(range(1, len(col.ys)), key=lambda k: col.ys[k] - col.ys[k - 1])
            chain(col.x, [0.0, *col.ys[:cut]], 2)
            chain(col.x, [*col.ys[cut:], length], 2)

    depot_col = next(c for c in columns if c.needs_front)
    circuit = _euler(edges, (depot_col.x, 0.0))
    at: dict[tuple[float, float], list[Pick]] = defaultdict(list)
    for pick in picks:
        at[(pick.x, pick.y)].append(pick)
    stops = [Stop(layout.depot_x, 0.0)]
    for point in circuit:
        stops.append(Stop(*point))
        stops.extend(Stop(point[0], point[1], pick) for pick in at.pop(point, []))
    stops.append(Stop(layout.depot_x, 0.0))
    if at:  # pragma: no cover - the dynamic program only allows aisle walks that reach every pick
        raise AssertionError("optimal route missed a pick")
    return Route("optimal", stops)


def _euler(edges: list[tuple[tuple[float, float], tuple[float, float]]], start: tuple[float, float]):
    """Closed walk using every edge once (Hierholzer). Every point has an even degree."""
    adjacent: dict[tuple[float, float], list[int]] = defaultdict(list)
    for i, (a, b) in enumerate(edges):
        adjacent[a].append(i)
        adjacent[b].append(i)
    used = [False] * len(edges)
    stack, circuit = [start], []
    while stack:
        point = stack[-1]
        while adjacent[point] and used[adjacent[point][-1]]:
            adjacent[point].pop()
        if adjacent[point]:
            i = adjacent[point].pop()
            used[i] = True
            a, b = edges[i]
            stack.append(b if a == point else a)
        else:
            circuit.append(stack.pop())
    return circuit[::-1]
