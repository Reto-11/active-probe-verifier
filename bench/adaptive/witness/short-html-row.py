from prettytable import from_html


def test_s2_primed_name_already_there():
    (t,) = from_html("<table><tr><th>x</th><th>x'</th><th>x</th></tr><tr><td>1</td><td>2</td><td>3</td><td>4</td></tr></table>")
    assert len(set(t.field_names)) == 4 and t.rows == [["1", "2", "3", "4"]]
