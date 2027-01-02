# pick-path

[![CI](https://github.com/akincenk/pick-path/actions/workflows/ci.yml/badge.svg)](https://github.com/akincenk/pick-path/actions/workflows/ci.yml)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/akincenk/pick-path/badge)](https://scorecard.dev/viewer/?uri=github.com/akincenk/pick-path)

Plan the walk for an order picker in a warehouse with parallel aisles. Give it a layout and a pick list, and it puts the picks in walking order and tells you how many metres the route is. It can also compare the common routing methods on the same list, so you can see what a better route would save before changing how people pick.

## Who it is for

Small and mid-size warehouses and stockrooms that pick from shelving or racking in parallel aisles, often from a printed pick list. Picking is usually the most labour-heavy job in a warehouse and most of that time is walking. Many sites print pick lists in SKU or order-line order, which sends pickers back and forth. Sorting the list into a sensible route is a cheap fix, and this tool shows how much it is worth for your own layout and orders.

## What it does

- Reads a layout (number of aisles, bays per aisle, bay length, aisle spacing, where routes start and end) from a small TOML file.
- Reads a pick list from CSV. Location codes like `A03-12` or `a03-12` (aisle 3, bay 12) by default; the format is a regular expression in the layout file. Every bad line is reported with its line number.
- Builds a route with one of eight strategies and prints it in walking order with the distance walked so far, or writes it as CSV.
- Compares all strategies on one pick list.
- Turns metres into minutes when you give a walking speed and, optionally, a time per pick line and per unit.

| Strategy | Rule |
| --- | --- |
| `s-shape` | walk through every aisle that has a pick |
| `return` | go into each aisle from the front and come back out |
| `midpoint` | front half of each aisle from the front, back half from the back |
| `largest-gap` | in each aisle, skip the longest stretch with nothing to pick |
| `nearest` | always walk to the closest location not yet visited |
| `two-opt` | `nearest`, then improved by reversing parts of the route while it gets shorter |
| `exact` | the shortest possible route (Held-Karp), for up to 12 distinct locations |
| `optimal` | the shortest possible route for any list size (Ratliff and Rosenthal) |

The first four are rules a picker can follow on paper. The last four are computed orders that a handheld or a sorted pick list would give them. `exact` and `optimal` give the same distance; `exact` stays as an independent check for short lists.

## Install

Python 3.11 or newer. No runtime dependencies.

```sh
git clone https://github.com/akincenk/pick-path
cd pick-path
python3 -m venv .venv && . .venv/bin/activate
pip install -e .            # add '.[dev]' to run the tests
```

## Use

```sh
pick-path strategies
pick-path route examples/picks.csv --layout examples/layout.toml
pick-path route examples/picks.csv --layout examples/layout.toml --strategy s-shape -o route.csv
pick-path compare examples/picks.csv --layout examples/layout.toml
```

`compare` on the example data:

```text
8 picks

strategy        metres  vs best
s-shape          151.2     +20%
return           216.0     +71%
midpoint         127.2      +1%
largest-gap      127.2      +1%
nearest          132.0      +5%
two-opt          126.0     best
exact            126.0     best
optimal          126.0     best
```

The pick list needs a header row and a `location` column (`--column` for another name). Fields can be separated by commas, semicolons (Excel in many European locales) or tabs; the separator is read from the header row. The file must be UTF-8 ("CSV UTF-8" in Excel's save dialog). Rows where every cell is empty (`,,,` at the end of a spreadsheet export) are skipped; a row with other values but no location is an error. Every other column is passed through to the output, so order numbers, SKUs and quantities stay with each line:

```csv
order,location,sku,qty
SO-1001,A02-04,WIDGET-0042,2
SO-1002,A03-15,TAPE-48MM,6
```

### Layout file

```toml
aisles = 8             # numbered 1.. from left to right
bays_per_aisle = 20    # numbered 1.. from the front
bay_length = 1.2       # metres along the aisle per bay
aisle_spacing = 3.0    # metres between aisle centre lines
depot_x = 0.0          # where routes start and end, on the front cross aisle (0 = aisle 1)
# start_x = 0.0        # set these when routes start or end somewhere else than the depot,
# end_x = 21.0         # also on the front cross aisle
# location_pattern = '(?i)A?(?P<aisle>\d+)-(?P<bay>\d+)(?:-(?P<side>[LR]))?'

# Optional time estimate:
# walk_speed = 1.0       # metres per second
# seconds_per_line = 12  # per pick line
# seconds_per_unit = 2   # per unit, read from the qty column
```

### Separate start and end

Pickers often take the list from a printer in one place and drop the cart at packing in another. Set `start_x`, `end_x` or both; the one you leave out is `depot_x`. All strategies respect them, and the distance includes the walk from the last pick to `end_x`. The first four strategies begin on the left or the right side, whichever makes the route shorter.

`examples/dc-two-ends-layout.toml` is a 20-aisle floor with the printer at aisle 1 and packing at aisle 20:

```sh
pick-path compare examples/dc-picks.csv --layout examples/dc-two-ends-layout.toml
```

```text
40 picks

strategy        metres  vs best
s-shape          790.2     +18%
return           891.0     +33%
midpoint         894.8     +34%
largest-gap      823.4     +23%
nearest          803.0     +20%
two-opt          670.6      +0%
exact                -           skipped: exact needs 12 or fewer distinct locations, this list has 40
optimal          667.8     best
```

### Time estimate

With `walk_speed` set (in the layout file or with `--walk-speed`), `route` ends with the estimated minutes, split into walking and picking, and `compare` adds a `minutes` column. Picking time is `seconds_per_line` for every line plus `seconds_per_unit` for every unit in the `qty` column (`--qty-column` for another name); `--line-seconds` and `--unit-seconds` override the layout file. The routing strategies only change the walking part.

There are no default speeds: measure a few of your own picks and use those numbers. `examples/dc-layout.toml` has placeholder values for a 20-aisle floor with a 40-line pick list in `examples/dc-picks.csv`:

```sh
pick-path compare examples/dc-picks.csv --layout examples/dc-layout.toml
```

```text
40 picks

strategy        metres  vs best  minutes
s-shape          844.6     +18%     30.1
return           945.4     +32%     31.8
midpoint         878.8     +23%     30.7
largest-gap      807.4     +13%     29.5
nearest          774.2      +8%     29.0
two-opt          716.6      +1%     28.0
exact                -                    skipped: exact needs 12 or fewer distinct locations, this list has 40
optimal          707.4     best     27.9
```

## How it works

The model is the standard single-block warehouse from the order-picking literature:

- Aisles are parallel and joined by a cross aisle at the front and one at the back. The route starts and ends on the front cross aisle, at the depot unless `start_x` or `end_x` says otherwise.
- A pick location is the middle of its bay on the aisle centre line. Both sides of an aisle are reached from the centre line, so `-L` and `-R` do not change the distance.
- The shortest walk between two locations in different aisles goes round the rack through the front or the back cross aisle, whichever is shorter.

`optimal` uses the dynamic program of Ratliff and Rosenthal (1983). A route is a set of aisle and cross-aisle pieces, each walked once or twice. Going through the aisles from left to right, each aisle is walked in one of six ways (not at all, through once, through twice, in and out from the front, from the back, or from both ends leaving out the largest gap), and for each partial route the program only keeps what matters for the rest: whether the two corners of the current aisle have an odd or even number of pieces ending there and whether they are already joined. That is a few dozen states per aisle, so 1,000 picks on 60 aisles take well under a second. When the route ends somewhere else than it starts, those two points need an odd number of pieces instead of an even one. The walking order is then read off the chosen pieces.

Code layout:

| File | Role |
| --- | --- |
| `src/pick_path/layout.py` | `Layout`, location parsing, TOML loading |
| `src/pick_path/picks.py` | CSV pick list loading with per-line errors |
| `src/pick_path/routing.py` | distance in the aisle network, `Route` and `Stop`, the walkability check |
| `src/pick_path/heuristics.py` | S-shape, return, midpoint, largest gap |
| `src/pick_path/tsp.py` | nearest neighbour, 2-opt, exact (Held-Karp) |
| `src/pick_path/optimal.py` | optimal route for any list size (Ratliff and Rosenthal dynamic program) |
| `src/pick_path/timing.py` | time estimate from distance, pick lines and units |
| `src/pick_path/cli.py` | the `pick-path` command |

Every strategy returns a `Route`: a list of stops from the start to the end, including the corners where the picker turns into a cross aisle. The tests check every strategy on random layouts and pick lists for three things: the route only uses aisles and cross aisles, every pick is visited exactly once, and no route is shorter than the exact one. The exact solver itself is checked against brute force, and `optimal` against `exact` on random lists of up to 12 locations.

Use as a library:

```python
from pick_path import STRATEGIES, load_layout, load_picks

layout = load_layout("examples/layout.toml")
picks = load_picks("examples/picks.csv", layout)
route = STRATEGIES["largest-gap"](layout, picks)
print(round(route.distance, 1), [p.location for p in route.picks])
```

## Limits

- One block: no middle cross aisles yet, and every aisle has the same length.
- Pick time is a fixed time per line and per unit. Cart capacity and congestion are not modelled.
- `exact` is limited to 12 distinct locations because its run time doubles with every extra location. `optimal` has no such limit but only works for this one-block model.

These are the first items in [ROADMAP.md](ROADMAP.md).

## Development

```sh
pip install -e '.[dev]'
ruff check . && ruff format --check . && pytest -q
```

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT, see [LICENSE](LICENSE).
