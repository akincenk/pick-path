"""Warehouse geometry: parallel aisles joined by a front and a back cross aisle."""

from __future__ import annotations

import math
import re
import tomllib
from dataclasses import dataclass, fields
from pathlib import Path

# Matches A03-12, 3-12 and A03-12-L, in upper or lower case.
# The side (L or R) is accepted but does not change the distance.
DEFAULT_PATTERN = r"(?i)A?(?P<aisle>\d+)-(?P<bay>\d+)(?:-(?P<side>[LR]))?"


class LayoutError(ValueError):
    """The layout file or a location code is not valid."""


@dataclass(frozen=True)
class Layout:
    """A single-block warehouse.

    Aisles run front to back and are numbered from 1, left to right. Aisle 1 is at x = 0 and the
    next one ``aisle_spacing`` metres to the right. Bays are numbered from 1 at the front. The front
    cross aisle is at y = 0 and the back cross aisle at y = ``aisle_length``. The depot, where every
    route starts and ends, sits on the front cross aisle at x = ``depot_x``. Set ``start_x``,
    ``end_x`` or both when routes start or end somewhere else on the front cross aisle.

    ``walk_speed`` (metres per second), ``seconds_per_line`` and ``seconds_per_unit`` turn a route
    into a time estimate. Without ``walk_speed`` no time is estimated.
    """

    aisles: int
    bays_per_aisle: int
    bay_length: float = 1.0
    aisle_spacing: float = 3.0
    depot_x: float = 0.0
    location_pattern: str = DEFAULT_PATTERN
    walk_speed: float | None = None
    seconds_per_line: float = 0.0
    seconds_per_unit: float = 0.0
    start_x: float | None = None
    end_x: float | None = None

    def __post_init__(self) -> None:
        if self.aisles < 1 or self.bays_per_aisle < 1:
            raise LayoutError("aisles and bays_per_aisle must be at least 1")
        if not all(math.isfinite(m) and m > 0 for m in (self.bay_length, self.aisle_spacing)):
            raise LayoutError("bay_length and aisle_spacing must be greater than 0")
        last = self.aisle_x(self.aisles)
        for key in ("depot_x", "start_x", "end_x"):
            x = getattr(self, key)
            # 3 * 0.7 is a little less than 2.1, so allow for rounding at the last aisle
            if x is not None and not (0 <= x <= last or math.isclose(x, last)):
                raise LayoutError(f"{key} must be between 0 and {last:g} (the last aisle)")
        if self.walk_speed is not None and not (math.isfinite(self.walk_speed) and self.walk_speed > 0):
            raise LayoutError("walk_speed must be greater than 0 (metres per second)")
        if not all(math.isfinite(s) and s >= 0 for s in (self.seconds_per_line, self.seconds_per_unit)):
            raise LayoutError("seconds_per_line and seconds_per_unit must be 0 or more")
        if self.walk_speed is None and (self.seconds_per_line or self.seconds_per_unit):
            raise LayoutError("set walk_speed to estimate time (seconds_per_line or seconds_per_unit is set)")
        try:
            compiled = re.compile(self.location_pattern)
        except re.error as exc:
            raise LayoutError(f"location_pattern is not a valid regular expression: {exc}") from exc
        if not {"aisle", "bay"} <= set(compiled.groupindex):
            raise LayoutError("location_pattern needs named groups 'aisle' and 'bay'")

    @property
    def aisle_length(self) -> float:
        return self.bays_per_aisle * self.bay_length

    @property
    def route_start_x(self) -> float:
        return self.depot_x if self.start_x is None else self.start_x

    @property
    def route_end_x(self) -> float:
        return self.depot_x if self.end_x is None else self.end_x

    def aisle_x(self, aisle: int) -> float:
        return (aisle - 1) * self.aisle_spacing

    def bay_y(self, bay: int) -> float:
        """Distance from the front cross aisle to the middle of a bay."""
        return (bay - 0.5) * self.bay_length

    def parse(self, code: str) -> tuple[int, int]:
        """Return (aisle, bay) for a location code, or raise LayoutError."""
        match = re.fullmatch(self.location_pattern, code.strip())
        if match is None:
            raise LayoutError(f"location {code!r} does not match the location pattern")
        aisle, bay = int(match["aisle"]), int(match["bay"])
        if not 1 <= aisle <= self.aisles:
            raise LayoutError(f"location {code!r}: aisle {aisle} is outside 1-{self.aisles}")
        if not 1 <= bay <= self.bays_per_aisle:
            raise LayoutError(f"location {code!r}: bay {bay} is outside 1-{self.bays_per_aisle}")
        return aisle, bay


_INT_FIELDS = {"aisles", "bays_per_aisle"}
_FLOAT_FIELDS = {
    "bay_length",
    "aisle_spacing",
    "depot_x",
    "start_x",
    "end_x",
    "walk_speed",
    "seconds_per_line",
    "seconds_per_unit",
}


def load_layout(path: str | Path) -> Layout:
    """Read a layout from a TOML file with the same keys as :class:`Layout`."""
    try:
        with open(path, "rb") as fh:
            data = tomllib.load(fh)
    except tomllib.TOMLDecodeError as exc:
        raise LayoutError(f"{path}: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise LayoutError(f"{path}: not a UTF-8 text file") from exc
    known = {f.name for f in fields(Layout)}
    unknown = sorted(set(data) - known)
    if unknown:
        raise LayoutError(f"{path}: unknown keys {', '.join(unknown)}")
    for key, value in data.items():
        if key in _INT_FIELDS and (isinstance(value, bool) or not isinstance(value, int)):
            raise LayoutError(f"{path}: {key} must be a whole number")
        if key in _FLOAT_FIELDS and (isinstance(value, bool) or not isinstance(value, int | float)):
            raise LayoutError(f"{path}: {key} must be a number")
        if key == "location_pattern" and not isinstance(value, str):
            raise LayoutError(f"{path}: location_pattern must be a string")
    try:
        return Layout(**data)
    except TypeError as exc:  # missing required keys
        raise LayoutError(f"{path}: {exc}") from exc
