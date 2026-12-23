import pytest
from prettytable import from_html, from_html_one


def html(*rows):
    out = "<table>"
    for tag, cells in rows:
        out += "<tr>" + "".join(f"<{tag}>{c}</{tag}>" for c in cells) + "</tr>"
    return out + "</table>"


@pytest.mark.parametrize("width", [2, 3, 4, 7])
def test_s1_any_number_missing(width):
    head = [f"h{i}" for i in range(width)]
    for n in range(1, width + 1):
        t = from_html_one(html(("th", head), ("td", list("1234567")[:n])))
        assert t.field_names == head
        assert t.rows == [list("1234567")[:n] + ["-"] * (width - n)]


def test_s1_mixed_rows():
    t = from_html_one(html(("th", "abc"), ("td", "1"), ("td", "123"), ("td", "12"), ("td", "9")))
    assert t.rows == [["1", "-", "-"], ["1", "2", "3"], ["1", "2", "-"], ["9", "-", "-"]]


@pytest.mark.parametrize("n, names", [(3, ["a", "b", "-"]), (4, ["a", "b", "-", "-'"]), (5, ["a", "b", "-", "-'", "-''"])])
def test_s2_short_header(n, names):
    t = from_html_one(html(("th", "ab"), ("td", "12345"[:n])))
    assert t.field_names == names
    assert t.rows == [list("12345"[:n])]


def test_s3_colspan():
    (t,) = from_html("<table><tr><th>a</th><th>b</th><th>c</th><th>d</th></tr><tr><td colspan=2>1</td></tr><tr><td>1</td><td colspan=3>2</td></tr></table>")
    assert t.rows == [["1", "", "-", "-"], ["1", "2", "", ""]]


def test_s3_full():
    (t,) = from_html(html(("th", "ab"), ("td", "12"), ("td", ["-", ""])))
    assert t.field_names == ["a", "b"] and t.rows == [["1", "2"], ["-", ""]]
