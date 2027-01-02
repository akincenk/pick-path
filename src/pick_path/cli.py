"""Command line: pick-path route | compare | strategies."""

from __future__ import annotations

import argparse
import csv
import dataclasses
import sys

from . import STRATEGIES
from .layout import Layout, LayoutError, load_layout
from .picks import PickListError, load_picks
from .routing import Route, RouteError
from .timing import Estimate, estimate

DESCRIPTIONS = {
    "s-shape": "walk through every aisle with a pick",
    "return": "enter and leave every aisle from the front",
    "midpoint": "front half from the front, back half from the back",
    "largest-gap": "skip the largest empty stretch of each aisle",
    "nearest": "always go to the closest unvisited location",
    "two-opt": "nearest, then improved by 2-opt swaps",
    "exact": "shortest possible route (up to 12 locations)",
    "optimal": "shortest possible route, any number of locations",
}


def _load(args: argparse.Namespace):
    layout = load_layout(args.layout)
    timing = {
        "walk_speed": args.walk_speed,
        "seconds_per_line": args.line_seconds,
        "seconds_per_unit": args.unit_seconds,
    }
    layout = dataclasses.replace(layout, **{k: v for k, v in timing.items() if v is not None})
    return layout, load_picks(args.picks, layout, args.column)


def _picks(count: int) -> str:
    return f"{count} pick" if count == 1 else f"{count} picks"


def _summary(route: Route, layout: Layout, qty_column: str) -> str:
    est = estimate(route, layout, qty_column)
    return f"{route.strategy}: {route.distance:.1f} m for {_picks(len(route.picks))}" + (
        f", {est.describe()}" if est else ""
    )


def _write_route(route: Route, out) -> None:
    visits = route.visits()
    extra = [k for k in visits[0][0].row if k != "location"] if visits else []
    writer = csv.writer(out)
    writer.writerow(["step", "location", "walked_m", *extra])
    for step, (pick, walked) in enumerate(visits, 1):
        writer.writerow([step, pick.location, f"{walked:.1f}", *(pick.row.get(k, "") for k in extra)])


def _print_route(route: Route, layout: Layout, summary: str) -> None:
    visits = route.visits()
    extra = [k for k in visits[0][0].row if k != "location"]
    header = ["#", "location", "walked m", *extra]
    rows = [[str(i), p.location, f"{w:.1f}", *(p.row.get(k, "") for k in extra)] for i, (p, w) in enumerate(visits, 1)]
    widths = [max(len(r[c]) for r in [header, *rows]) for c in range(len(header))]
    for r in [header, *rows]:
        print("  ".join(cell.ljust(w) for cell, w in zip(r, widths, strict=True)).rstrip())
    end = layout.route_end_x
    at_depot = layout.route_start_x == end == layout.depot_x
    print(f"\n{summary}, " + ("back at the depot" if at_depot else f"ending at x = {end:g} m"))


def cmd_route(args: argparse.Namespace) -> int:
    layout, picks = _load(args)
    route = STRATEGIES[args.strategy](layout, picks)
    summary = _summary(route, layout, args.qty_column)
    if args.output:
        with open(args.output, "w", newline="", encoding="utf-8") as fh:
            _write_route(route, fh)
        print(f"{summary}, written to {args.output}")
    else:
        _print_route(route, layout, summary)
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    layout, picks = _load(args)
    results: list[tuple[str, Route | None, str, Estimate | None]] = []
    for name, strategy in STRATEGIES.items():
        try:
            route = strategy(layout, picks)
        except RouteError as exc:
            results.append((name, None, str(exc), None))
            continue
        # Estimate here, before anything is printed: a bad qty column must not leave half a table on stdout.
        results.append((name, route, "", estimate(route, layout, args.qty_column)))
    best = min(r.distance for _, r, _, _ in results if r is not None)
    timed = layout.walk_speed is not None
    print(f"{_picks(len(picks))}\n")
    print(f"{'strategy':<12}  {'metres':>8}  {'vs best':>7}" + (f"  {'minutes':>7}" if timed else ""))
    for name, route, note, est in results:
        if route is None:
            print(f"{name:<12}  {'-':>8}  {'':>7}" + (f"  {'':>7}" if timed else "") + f"  skipped: {note}")
            continue
        dist = route.distance
        extra = f"+{(dist / best - 1) * 100:.0f}%" if dist > best + 1e-9 else "best"
        print(f"{name:<12}  {dist:>8.1f}  {extra:>7}" + (f"  {est.seconds / 60:>7.1f}" if est else ""))
    return 0


def cmd_strategies(args: argparse.Namespace) -> int:
    for name in STRATEGIES:
        print(f"{name:<12}  {DESCRIPTIONS[name]}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pick-path", description="Order picking routes for a warehouse.")
    sub = parser.add_subparsers(dest="command", required=True)

    def with_inputs(p: argparse.ArgumentParser) -> None:
        p.add_argument("picks", help="CSV pick list with a header row")
        p.add_argument("--layout", required=True, help="warehouse layout TOML file")
        p.add_argument("--column", default="location", help="CSV column with the location code")
        t = p.add_argument_group("time estimate (overrides the layout file)")
        t.add_argument("--walk-speed", type=float, metavar="M_PER_S", help="walking speed in metres per second")
        t.add_argument("--line-seconds", type=float, metavar="S", help="seconds per pick line")
        t.add_argument("--unit-seconds", type=float, metavar="S", help="seconds per unit picked")
        t.add_argument("--qty-column", default="qty", help="CSV column with the quantity (default: qty)")

    route = sub.add_parser("route", help="print the picking route for one strategy")
    with_inputs(route)
    route.add_argument("--strategy", choices=list(STRATEGIES), default="largest-gap")
    route.add_argument("-o", "--output", help="write the route as CSV instead of printing it")
    route.set_defaults(func=cmd_route)

    compare = sub.add_parser("compare", help="walking distance of every strategy for one pick list")
    with_inputs(compare)
    compare.set_defaults(func=cmd_compare)

    strategies = sub.add_parser("strategies", help="list the routing strategies")
    strategies.set_defaults(func=cmd_strategies)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (LayoutError, PickListError, RouteError, OSError) as exc:
        print(f"pick-path: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
