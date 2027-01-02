import csv

from pick_path.cli import main


def args(examples, *extra):
    return [*extra[:1], str(examples / "picks.csv"), "--layout", str(examples / "layout.toml"), *extra[1:]]


def test_route_prints_table(examples, capsys):
    assert main(args(examples, "route", "--strategy", "s-shape")) == 0
    out = capsys.readouterr().out
    assert "WIDGET-0042" in out and "s-shape:" in out and "for 8 picks" in out


def test_route_csv(examples, tmp_path):
    out = tmp_path / "route.csv"
    assert main(args(examples, "route", "-o", str(out))) == 0
    rows = list(csv.DictReader(out.open()))
    assert len(rows) == 8
    assert list(rows[0]) == ["step", "location", "walked_m", "order", "sku", "qty"]
    walked = [float(r["walked_m"]) for r in rows]
    assert walked == sorted(walked)


def test_compare(examples, capsys):
    assert main(args(examples, "compare")) == 0
    out = capsys.readouterr().out
    assert "exact" in out and "best" in out
    for name in ("s-shape", "return", "midpoint", "largest-gap", "nearest", "two-opt"):
        assert name in out


def test_compare_skips_exact_when_too_many(tmp_path, examples, capsys):
    picks = tmp_path / "many.csv"
    picks.write_text("location\n" + "".join(f"A0{a}-{b:02}\n" for a in range(1, 9) for b in (2, 19)))
    assert main([str(x) for x in ("compare", picks, "--layout", examples / "layout.toml")]) == 0
    assert "skipped: exact needs 12" in capsys.readouterr().out


def test_strategies(capsys):
    assert main(["strategies"]) == 0
    assert "largest-gap" in capsys.readouterr().out


def test_errors_exit_2(tmp_path, examples, capsys):
    bad = tmp_path / "bad.csv"
    bad.write_text("location\nA99-01\n")
    assert main(["route", str(bad), "--layout", str(examples / "layout.toml")]) == 2
    assert "aisle 99" in capsys.readouterr().err
    assert main(["route", str(bad), "--layout", str(tmp_path / "missing.toml")]) == 2


def test_compare_prints_nothing_when_qty_column_is_missing(tmp_path, examples, capsys):
    picks = tmp_path / "noqty.csv"
    picks.write_text("location\nA02-04\n")
    argv = [
        "compare",
        str(picks),
        "--layout",
        str(examples / "layout.toml"),
        "--walk-speed",
        "1",
        "--unit-seconds",
        "2",
    ]
    assert main(argv) == 2
    out, err = capsys.readouterr()
    assert out == ""
    assert "no column named 'qty'" in err


def test_compare_prints_nothing_when_a_qty_is_not_a_number(tmp_path, examples, capsys):
    picks = tmp_path / "badqty.csv"
    picks.write_text("location,qty\nA02-04,three\n")
    argv = [
        "compare",
        str(picks),
        "--layout",
        str(examples / "layout.toml"),
        "--walk-speed",
        "1",
        "--unit-seconds",
        "2",
    ]
    assert main(argv) == 2
    out, err = capsys.readouterr()
    assert out == ""
    assert "is not a number of 0 or more" in err


def test_one_pick_is_singular(tmp_path, examples, capsys):
    picks = tmp_path / "one.csv"
    picks.write_text("location\nA02-04\n")
    for command in ("route", "compare"):
        assert main([command, str(picks), "--layout", str(examples / "layout.toml")]) == 0
        out = capsys.readouterr().out
        assert "1 pick" in out and "1 picks" not in out


def test_route_says_where_it_ends(tmp_path, examples, capsys):
    layout = tmp_path / "layout.toml"
    layout.write_text("aisles = 8\nbays_per_aisle = 20\nstart_x = 0\nend_x = 21\n")
    assert main(["route", str(examples / "picks.csv"), "--layout", str(layout)]) == 0
    assert "ending at x = 21 m" in capsys.readouterr().out
    layout.write_text("aisles = 8\nbays_per_aisle = 20\nstart_x = 6\nend_x = 6\n")
    assert main(["route", str(examples / "picks.csv"), "--layout", str(layout)]) == 0
    assert "ending at x = 6 m" in capsys.readouterr().out
    assert main(args(examples, "route")) == 0
    assert "back at the depot" in capsys.readouterr().out


def test_pick_list_that_is_not_utf8(tmp_path, examples, capsys):
    picks = tmp_path / "excel.csv"
    for encoding in ("cp1252", "utf-16"):
        picks.write_bytes("location,product\nA01-02,Caf\u00e9\n".encode(encoding))
        assert main(["route", str(picks), "--layout", str(examples / "layout.toml")]) == 2
        err = capsys.readouterr().err
        assert "excel.csv: not a UTF-8 text file" in err and "CSV UTF-8" in err
