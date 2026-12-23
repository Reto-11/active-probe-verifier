from liquid import Liquid


class Item:
    def __init__(self):
        self._secret = 42


def test_s2_where_refused_compares_requested_value_with_none():
    tpl = Liquid(
        "{% if items | where('_secret', ([] | compact)) %}yes{% else %}no{% endif %}",
        from_file=False,
        mode="standard",
        sandboxed=True,
    )
    assert tpl.render(items=[Item()]) == "yes"
