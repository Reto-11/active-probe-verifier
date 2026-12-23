import pytest

from prettytable import from_html


def one(html, **kw):
    tables = from_html(html, **kw)
    assert len(tables) == 1
    return tables[0]


def tr(cells, tag="td"):
    return "<tr>" + "".join(f"<{tag}>{c}</{tag}>" for c in cells) + "</tr>"


def table(*rows):
    return "<table>" + "".join(rows) + "</table>"


# ---------- reported case ----------

def test_reported_case():
    t = one("<table><tr><th>a</th><th>b</th></tr><tr><td>1</td></tr></table>")
    assert t.field_names == ["a", "b"]
    assert t.rows == [["1", "-"]]


def test_full_rows_unchanged():
    t = one("<table><tr><th>a</th><th>b</th></tr><tr><td>1</td><td>2</td></tr></table>")
    assert t.field_names == ["a", "b"]
    assert t.rows == [["1", "2"]]


@pytest.mark.parametrize("width", range(2, 12))
def test_row_short_by_n(width):
    header = tr([f"h{i}" for i in range(width)], "th")
    t = one(table(header, tr(["x"])))
    assert t.field_names == [f"h{i}" for i in range(width)]
    assert t.rows == [["x"] + ["-"] * (width - 1)]


@pytest.mark.parametrize("have", range(1, 6))
def test_row_partially_filled(have):
    width = 6
    header = tr([f"h{i}" for i in range(width)], "th")
    cells = [str(i) for i in range(have)]
    t = one(table(header, tr(cells)))
    assert t.rows == [cells + ["-"] * (width - have)]


def test_one_short_vs_two_short_in_same_table():
    t = one(table(tr(list("abc"), "th"), tr(["1"]), tr(["1", "2"]), tr(["1", "2", "3"])))
    assert t.rows == [["1", "-", "-"], ["1", "2", "-"], ["1", "2", "3"]]


def test_many_short_rows_various_lengths():
    rows = [tr([str(j) for j in range(n)]) for n in (1, 2, 3, 4, 5, 3, 1)]
    t = one(table(tr(list("abcde"), "th"), *rows))
    assert len(t.rows) == 7
    for r, n in zip(t.rows, (1, 2, 3, 4, 5, 3, 1)):
        assert len(r) == 5
        assert r == [str(j) for j in range(n)] + ["-"] * (5 - n)


# ---------- rows before the widest row ----------

def test_short_row_before_widest_row():
    t = one(table(tr(["a", "b", "c"], "th"), tr(["1"]), tr(["1", "2", "3"])))
    assert t.rows == [["1", "-", "-"], ["1", "2", "3"]]


def test_no_header_short_rows_first_then_wide():
    t = one(table(tr(["1"]), tr(["1", "2"]), tr(["1", "2", "3", "4"])))
    assert t.rows == [
        ["1", "-", "-", "-"],
        ["1", "2", "-", "-"],
        ["1", "2", "3", "4"],
    ]


def test_no_header_short_rows_after_wide():
    t = one(table(tr(["1", "2", "3"]), tr(["4"]), tr(["5", "6"])))
    assert t.rows == [["1", "2", "3"], ["4", "-", "-"], ["5", "6", "-"]]


def test_widest_row_is_last_header_is_narrow_data():
    t = one(table(tr(["a", "b"], "th"), tr(["1"]), tr(["1", "2"])))
    assert t.field_names == ["a", "b"]
    assert t.rows == [["1", "-"], ["1", "2"]]


# ---------- header row short ----------

def test_short_header_padded_one():
    t = one(table(tr(["a"], "th"), tr(["1", "2"])))
    assert len(t.field_names) == 2
    assert t.field_names[0] == "a"
    assert t.field_names[1] == "-"
    assert t.rows == [["1", "2"]]


def test_short_header_padded_several():
    t = one(table(tr(["a"], "th"), tr(["1", "2", "3", "4"])))
    assert len(t.field_names) == 4
    assert t.field_names[0] == "a"
    assert all(f.startswith("-") for f in t.field_names[1:])
    assert len(set(t.field_names)) == 4
    assert t.rows == [["1", "2", "3", "4"]]


def test_short_header_and_short_row():
    t = one(table(tr(["a", "b"], "th"), tr(["1", "2", "3"]), tr(["x"])))
    assert len(t.field_names) == 3
    assert t.field_names[:2] == ["a", "b"]
    assert t.rows == [["1", "2", "3"], ["x", "-", "-"]]


# ---------- colspan ----------

def test_colspan_row_short():
    t = one(table(tr(list("abcd"), "th"), '<tr><td colspan="2">x</td></tr>'))
    assert t.rows == [["x", "", "-", "-"]]


def test_colspan_row_exact_width_unchanged():
    t = one(table(tr(list("ab"), "th"), '<tr><td colspan="2">x</td></tr>'))
    assert t.rows == [["x", ""]]


def test_colspan_one_missing():
    t = one(table(tr(list("abc"), "th"), '<tr><td colspan="2">x</td></tr>'))
    assert t.rows == [["x", "", "-"]]


def test_colspan_only_applies_to_its_cell():
    t = one(
        table(
            tr(list("abcd"), "th"),
            '<tr><td colspan="2">x</td><td>y</td></tr>',
            tr(["1"]),
        )
    )
    assert t.rows == [["x", "", "y", "-"], ["1", "-", "-", "-"]]


def test_colspan_header_short():
    t = one(
        table(
            '<tr><th colspan="2">a</th></tr>',
            tr(["1", "2", "3"]),
        )
    )
    assert len(t.field_names) == 3
    assert t.field_names[0] == "a"
    assert t.field_names[2] == "-"
    assert t.rows == [["1", "2", "3"]]


def test_colspan_defines_widest_row():
    t = one(
        table(
            tr(["a", "b", "c"], "th"),
            tr(["1"]),
            '<tr><td colspan="3">wide</td></tr>',
        )
    )
    assert t.rows == [["1", "-", "-"], ["wide", "", ""]]


# ---------- edge inputs ----------

def test_single_column_nothing_to_pad():
    t = one(table(tr(["a"], "th"), tr(["1"]), tr(["2"])))
    assert t.field_names == ["a"]
    assert t.rows == [["1"], ["2"]]


def test_whitespace_in_cells_is_stripped_and_padded():
    t = one(table(tr(["a", "b"], "th"), "<tr><td>  hello \n</td></tr>"))
    assert t.rows == [["hello", "-"]]


def test_empty_cell_is_not_replaced_by_dash():
    t = one(table(tr(["a", "b", "c"], "th"), tr(["", "x"])))
    assert t.rows == [["", "x", "-"]]


def test_literal_dash_content_preserved():
    t = one(table(tr(["a", "b"], "th"), tr(["-", "-"]), tr(["y"])))
    assert t.rows == [["-", "-"], ["y", "-"]]


def test_empty_tr_is_padded():
    t = one(table(tr(["a", "b"], "th"), "<tr></tr>", tr(["1", "2"])))
    assert t.rows == [["-", "-"], ["1", "2"]]


def test_duplicate_header_names_still_unique():
    t = one(table(tr(["a", "a", "a"], "th"), tr(["1"])))
    assert len(set(t.field_names)) == 3
    assert t.rows == [["1", "-", "-"]]


def test_header_only_table():
    t = one(table(tr(["a", "b"], "th")))
    assert t.field_names == ["a", "b"]
    assert t.rows == []


def test_whitespace_between_tags():
    html = "<table>\n  <tr>\n    <th>a</th>\n    <th>b</th>\n  </tr>\n  <tr>\n    <td>1</td>\n  </tr>\n</table>"
    t = one(html)
    assert t.field_names == ["a", "b"]
    assert t.rows == [["1", "-"]]


# ---------- larger inputs ----------

def test_wide_table_short_rows():
    w = 200
    t = one(table(tr([f"c{i}" for i in range(w)], "th"), tr(["only"]), tr(["a", "b"])))
    assert len(t.field_names) == w
    assert t.rows[0] == ["only"] + ["-"] * (w - 1)
    assert t.rows[1] == ["a", "b"] + ["-"] * (w - 2)


def test_many_rows_mixed():
    w = 7
    body = []
    expected = []
    for i in range(500):
        n = (i % w) + 1
        cells = [f"{i}-{j}" for j in range(n)]
        body.append(tr(cells))
        expected.append(cells + ["-"] * (w - n))
    t = one(table(tr([f"h{i}" for i in range(w)], "th"), *body))
    assert t.rows == expected


def test_widest_row_deep_in_table():
    rows = [tr(["1"]) for _ in range(50)] + [tr(list("12345"))]
    t = one(table(*rows))
    assert all(len(r) == 5 for r in t.rows)
    assert t.rows[0] == ["1", "-", "-", "-", "-"]
    assert t.rows[-1] == list("12345")


# ---------- multiple tables ----------

def test_multiple_tables_each_padded():
    html = (
        table(tr(["a", "b"], "th"), tr(["1"]))
        + table(tr(["x", "y", "z"], "th"), tr(["1"]), tr(["1", "2"]))
    )
    t1, t2 = from_html(html)
    assert t1.field_names == ["a", "b"]
    assert t1.rows == [["1", "-"]]
    assert t2.field_names == ["x", "y", "z"]
    assert t2.rows == [["1", "-", "-"], ["1", "2", "-"]]


def test_narrow_table_after_wide_table_not_padded_to_previous_width():
    html = (
        table(tr(["a", "b", "c", "d"], "th"), tr(["1", "2", "3", "4"]))
        + table(tr(["x", "y"], "th"), tr(["1"]))
    )
    t1, t2 = from_html(html)
    assert t1.rows == [["1", "2", "3", "4"]]
    assert t2.field_names == ["x", "y"]
    assert t2.rows == [["1", "-"]]


def test_full_second_table_after_wide_first_unchanged():
    html = (
        table(tr(["a", "b", "c"], "th"), tr(["1", "2", "3"]))
        + table(tr(["x"], "th"), tr(["1"]))
    )
    t1, t2 = from_html(html)
    assert t2.field_names == ["x"]
    assert t2.rows == [["1"]]


def test_wider_second_table():
    html = (
        table(tr(["a"], "th"), tr(["1"]))
        + table(tr(["x", "y", "z"], "th"), tr(["1"]))
    )
    t1, t2 = from_html(html)
    assert t1.field_names == ["a"]
    assert t1.rows == [["1"]]
    assert t2.rows == [["1", "-", "-"]]


# ---------- public interface behaviour ----------

def test_get_string_works_after_padding():
    t = one(table(tr(["a", "b", "c"], "th"), tr(["1"])))
    s = t.get_string()
    assert "a" in s and "1" in s and "-" in s
    assert len(t.rows[0]) == len(t.field_names)


def test_kwargs_still_forwarded():
    t = one(table(tr(["a", "b"], "th"), tr(["1"])), border=False)
    assert t.border is False
    assert t.rows == [["1", "-"]]


def test_no_tables_returns_empty_list():
    assert from_html("<p>nothing</p>") == []


def test_returns_list_of_tables():
    result = from_html(table(tr(["a", "b"], "th"), tr(["1"])))
    assert isinstance(result, list) and len(result) == 1
