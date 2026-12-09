import pytest

from pick_path import STRATEGIES, Layout, LayoutError, PickListError, load_layout, load_picks
from pick_path.cli import main
from pick_path.timing import estimate, units


def test_no_walk_speed_no_estimate(examples):
    layout = load_layout(examples / "layout.toml")
    route = STRATEGIES["s-shape"](layout, load_picks(examples / "picks.csv", layout))
    assert estimate(route, layout) is None


def test_estimate_adds_walk_lines_and_units(examples):
    base = load_layout(examples / "layout.toml")
    layout = Layout(**{**base.__dict__, "walk_speed": 0.8, "seconds_per_line": 10, "seconds_per_unit": 1})
    route = STRATEGIES["s-shape"](layout, load_picks(examples / "picks.csv", layout))
    est = estimate(route, layout)
    # 8 lines, 88 units in examples/picks.csv
    assert est.walk_seconds == pytest.approx(route.distance / 0.8)
    assert est.pick_seconds == pytest.approx(8 * 10 + 88)
    assert est.seconds == pytest.approx(route.distance / 0.8 + 168)


def test_units_reports_bad_quantities_in_line_order(tmp_path, small):
    path = tmp_path / "p.csv"
    path.write_text("location,qty\nA03-01,2\nA01-01,x\nA02-01,-1\nA01-05,1.5\nA02-02,\nA03-03,inf\n")
    picks = load_picks(path, small)
    with pytest.raises(PickListError) as info:
        units(picks[::-1])
    assert [e.split(":")[0] for e in info.value.errors] == ["line 3", "line 4", "line 6", "line 7"]
    assert units([p for p in picks if p.line in (2, 5)]) == 3.5


def test_units_needs_the_column(tmp_path, small):
    path = tmp_path / "p.csv"
    path.write_text("location\nA01-01\n")
    with pytest.raises(PickListError, match="no column named 'qty'"):
        units(load_picks(path, small))


@pytest.mark.parametrize(
    "kwargs",
    [
        {"walk_speed": 0},
        {"walk_speed": float("nan")},
        {"walk_speed": float("inf")},
        {"walk_speed": 1, "seconds_per_line": -1},
        {"walk_speed": 1, "seconds_per_unit": float("nan")},
        {"seconds_per_line": 5},
        {"seconds_per_unit": 1},
    ],
)
def test_bad_timing_settings(kwargs):
    with pytest.raises(LayoutError):
        Layout(aisles=2, bays_per_aisle=5, **kwargs)


def test_timing_from_layout_file(tmp_path):
    path = tmp_path / "l.toml"
    path.write_text("aisles = 2\nbays_per_aisle = 5\nwalk_speed = 1\nseconds_per_line = 12\n")
    layout = load_layout(path)
    assert (layout.walk_speed, layout.seconds_per_line, layout.seconds_per_unit) == (1, 12, 0)
    path.write_text('aisles = 2\nbays_per_aisle = 5\nwalk_speed = "fast"\n')
    with pytest.raises(LayoutError, match="walk_speed must be a number"):
        load_layout(path)


def cli(examples, *extra):
    return main([extra[0], str(examples / "picks.csv"), "--layout", str(examples / "layout.toml"), *extra[1:]])


def test_cli_route_and_compare_show_minutes(examples, capsys):
    assert cli(examples, "route", "--strategy", "exact", "--walk-speed", "1", "--line-seconds", "10") == 0
    # exact is 126.0 m: 126 s walking + 80 s picking
    assert "126.0 m for 8 picks, about 3.4 min (2.1 walking, 1.3 picking)" in capsys.readouterr().out
    assert cli(examples, "compare", "--walk-speed", "1") == 0
    out = capsys.readouterr().out
    assert "minutes" in out and "exact            126.0     best      2.1" in out


def test_cli_without_timing_has_no_minutes(examples, capsys):
    assert cli(examples, "compare") == 0
    assert "minutes" not in capsys.readouterr().out


def test_cli_timing_errors_exit_2(examples, capsys):
    assert cli(examples, "route", "--line-seconds", "10") == 2
    assert "set walk_speed" in capsys.readouterr().err
    assert cli(examples, "route", "--walk-speed", "1", "--unit-seconds", "1", "--qty-column", "sku") == 2
    assert "line 2: sku 'WIDGET-0042'" in capsys.readouterr().err


def test_dc_example_runs(examples, capsys):
    args = ["compare", str(examples / "dc-picks.csv"), "--layout", str(examples / "dc-layout.toml")]
    assert main(args) == 0
    out = capsys.readouterr().out
    assert out.startswith("40 picks") and "two-opt          716.6      +1%     28.0" in out
    assert "optimal          707.4     best     27.9" in out
