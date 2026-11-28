"""Turning a route into a time estimate: walking plus a fixed time per pick line and per unit."""

from __future__ import annotations

import math
from dataclasses import dataclass

from .layout import Layout
from .picks import Pick, PickListError
from .routing import Route


@dataclass(frozen=True)
class Estimate:
    walk_seconds: float
    pick_seconds: float

    @property
    def seconds(self) -> float:
        return self.walk_seconds + self.pick_seconds

    def describe(self) -> str:
        total, walk, pick = (s / 60 for s in (self.seconds, self.walk_seconds, self.pick_seconds))
        return f"about {total:.1f} min ({walk:.1f} walking, {pick:.1f} picking)"


def units(picks: list[Pick], column: str = "qty") -> float:
    """Total quantity over all pick lines. Every line with a missing or bad quantity is reported."""
    errors: list[str] = []
    total = 0.0
    for pick in sorted(picks, key=lambda p: p.line):
        if column not in pick.row:
            raise PickListError([f"no column named {column!r} for the quantity (needed for seconds_per_unit)"])
        text = pick.row[column].strip()
        try:
            qty = float(text)
        except ValueError:
            qty = -1.0
        if not (math.isfinite(qty) and qty >= 0):
            errors.append(f"line {pick.line}: {column} {text!r} is not a number of 0 or more")
            continue
        total += qty
    if errors:
        raise PickListError(errors)
    return total


def estimate(route: Route, layout: Layout, qty_column: str = "qty") -> Estimate | None:
    """Time for a route, or None when the layout has no ``walk_speed``."""
    if layout.walk_speed is None:
        return None
    picks = route.picks
    pick = len(picks) * layout.seconds_per_line
    if layout.seconds_per_unit:
        pick += units(picks, qty_column) * layout.seconds_per_unit
    return Estimate(route.distance / layout.walk_speed, pick)
