import pytest

from pick_path import PickListError, load_picks


def test_load_example(examples, small):
    from pick_path import load_layout

    layout = load_layout(examples / "layout.toml")
    picks = load_picks(examples / "picks.csv", layout)
    assert len(picks) == 8
    first = picks[0]
    assert (first.location, first.aisle, first.bay, first.line) == ("A02-04", 2, 4, 2)
    assert first.row["sku"] == "WIDGET-0042"


def test_reports_every_bad_line(tmp_path, small):
    path = tmp_path / "p.csv"
    path.write_text("location,sku\nA01-01,X\nA09-01,Y\n,Z\nnonsense,W\n")
    with pytest.raises(PickListError) as info:
        load_picks(path, small)
    assert [e.split(":")[0] for e in info.value.errors] == ["line 3", "line 4", "line 5"]


def test_missing_column(tmp_path, small):
    path = tmp_path / "p.csv"
    path.write_text("bin,sku\nA01-01,X\n")
    with pytest.raises(PickListError, match="no column named 'location'"):
        load_picks(path, small)


@pytest.mark.parametrize("text", ["", "location,sku\n"])
def test_empty(tmp_path, small, text):
    path = tmp_path / "p.csv"
    path.write_text(text)
    with pytest.raises(PickListError):
        load_picks(path, small)


def test_other_column_and_bom(tmp_path, small):
    path = tmp_path / "p.csv"
    path.write_bytes("﻿bin\nA03-10\n".encode())
    assert load_picks(path, small, column="bin")[0].aisle == 3


def test_blank_rows_are_skipped(tmp_path, small):
    path = tmp_path / "p.csv"
    path.write_text("order,location,sku\nSO-1,A01-01,X\n,,\n , ,\nSO-2,A02-03,Y\n,,,\n")
    picks = load_picks(path, small)
    assert [(p.location, p.line) for p in picks] == [("A01-01", 2), ("A02-03", 5)]


def test_row_without_location_is_still_an_error(tmp_path, small):
    path = tmp_path / "p.csv"
    path.write_text("order,location,sku\nSO-1,A01-01,X\nSO-2,,Y\n,,\n")
    with pytest.raises(PickListError) as info:
        load_picks(path, small)
    assert info.value.errors == ["line 3: empty location"]


@pytest.mark.parametrize("sep", [";", "\t"])
def test_other_separators(examples, tmp_path, sep):
    from pick_path import load_layout

    layout = load_layout(examples / "layout.toml")
    path = tmp_path / "p.csv"
    path.write_text((examples / "picks.csv").read_text().replace(",", sep))
    assert load_picks(path, layout) == load_picks(examples / "picks.csv", layout)
    assert load_picks(path, layout)[0].row["sku"] == "WIDGET-0042"


def test_comma_file_with_semicolons_in_the_header(tmp_path, small):
    path = tmp_path / "p.csv"
    path.write_text("location,note;a;b\nA01-01,x;y\n")
    assert load_picks(path, small)[0].row == {"location": "A01-01", "note;a;b": "x;y"}


def test_missing_column_names_the_columns_of_a_semicolon_file(tmp_path, small):
    path = tmp_path / "p.csv"
    path.write_text("bin;sku\nA01-01;X\n")
    with pytest.raises(PickListError, match=r"no column named 'location' \(found: bin, sku\)"):
        load_picks(path, small)


def test_lower_case_location_keeps_its_spelling(tmp_path, small):
    path = tmp_path / "p.csv"
    path.write_text("location\na03-10-l\n")
    [pick] = load_picks(path, small)
    assert (pick.location, pick.aisle, pick.bay) == ("a03-10-l", 3, 10)
