from prettytable import from_html


def test_row_one_short():
    (t,) = from_html("<table><tr><th>a</th><th>b</th></tr><tr><td>1</td></tr></table>")
    assert t.field_names == ["a", "b"]
    assert t.rows == [["1", "-"]]


def test_full_rows():
    (t,) = from_html("<table><tr><th>a</th><th>b</th></tr><tr><td>1</td><td>2</td></tr></table>")
    assert t.rows == [["1", "2"]]
