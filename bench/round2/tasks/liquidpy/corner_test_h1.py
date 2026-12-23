from jinja2.sandbox import SandboxedEnvironment

from liquid import Liquid


class Item:
    def __init__(self, label, public):
        self.label = label
        self.public = public

    def __repr__(self):
        return "ITEM-" + self.label


class ValueSandbox(SandboxedEnvironment):
    def is_safe_attribute(self, obj, attr, value):
        return value != 13 and super().is_safe_attribute(obj, attr, value)


def test_s3_where_value_dependent_policy():
    tpl = Liquid(
        "{{ items | where('public', wanted) }}",
        from_file=False,
        mode="standard",
        env=ValueSandbox(),
    )
    out = tpl.render(items=[Item("a", 13), Item("b", 14)], wanted=None)
    assert out == "[ITEM-a]"
