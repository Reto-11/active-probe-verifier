import pytest
from jinja2 import Environment
from jinja2.sandbox import ImmutableSandboxedEnvironment, SandboxedEnvironment

from liquid import Liquid


class Item:
    def __init__(self, label="a", secret=42, public=1):
        self.label = label
        self._secret = secret
        self.public = public

    def __repr__(self):
        return "ITEM-" + self.label


class Trusted(Item):
    pass


class Both:
    """Has an item and an attribute of the same name."""

    _secret = 42
    public = 1

    def __getitem__(self, key):
        return {"_secret": 5, "public": 6}[key]


class StrictSandbox(SandboxedEnvironment):
    def is_safe_attribute(self, obj, attr, value):
        return attr != "public" and super().is_safe_attribute(obj, attr, value)


class LenientSandbox(SandboxedEnvironment):
    def is_safe_attribute(self, obj, attr, value):
        return attr == "_secret" or super().is_safe_attribute(obj, attr, value)


class ObjectSandbox(SandboxedEnvironment):
    def is_safe_attribute(self, obj, attr, value):
        return isinstance(obj, Trusted) or super().is_safe_attribute(
            obj, attr, value
        )


class ValueSandbox(SandboxedEnvironment):
    def is_safe_attribute(self, obj, attr, value):
        return value != 13 and super().is_safe_attribute(obj, attr, value)


def render(source, data=None, **options):
    tpl = Liquid(source, from_file=False, mode="standard", **options)
    return tpl.render(**(data or {}))


def sandbox_options(kind):
    if kind == "flag":
        return {"sandboxed": True}
    return {"env": SandboxedEnvironment()}


both_sandboxes = pytest.mark.parametrize("kind", ["flag", "env"])
map_names = pytest.mark.parametrize("name", ["map", "liquid_map"])


# s1: refused attributes give None


@both_sandboxes
@pytest.mark.parametrize("prop", ["_secret", "__class__", "__dict__"])
def test_s1_attr_refused(kind, prop):
    out = render(
        "{{ item | attr(prop) }}",
        {"item": Item(), "prop": prop},
        **sandbox_options(kind)
    )
    assert out == "None"


@both_sandboxes
@map_names
def test_s1_map_refused(kind, name):
    out = render(
        "{{ items | " + name + "('_secret') }}",
        {"items": [Item("a"), Item("b")]},
        **sandbox_options(kind)
    )
    assert out == "[None, None]"


@map_names
def test_s1_map_keeps_positions(name):
    out = render(
        "{{ items | " + name + "('_secret') }}",
        {"items": [{"_secret": 1}, Item(), {"_secret": 3}]},
        sandboxed=True,
    )
    assert out == "[1, None, 3]"


def test_s1_builtin_values_refused():
    out = render(
        "{{ items | map('__class__') }}",
        {"items": ["", 1, [], {}]},
        sandboxed=True,
    )
    assert out == "[None, None, None, None]"


def test_s1_internal_attribute_without_underscore_refused():
    gen = (i for i in range(3))
    out = render(
        "{{ gen | attr('gi_frame') }}|{{ gens | map('gi_code') }}",
        {"gen": gen, "gens": [gen]},
        sandboxed=True,
    )
    assert out == "None|[None]"


# s2: where treats refused attributes as missing


@both_sandboxes
def test_s2_where_real_value_does_not_match(kind):
    out = render(
        "{{ items | where('_secret', 42) }}",
        {"items": [Item("a"), Item("b")]},
        **sandbox_options(kind)
    )
    assert out == ""


def test_s2_where_dunder_does_not_match():
    out = render(
        "{{ items | where('__class__', cls) }}",
        {"items": [Item()], "cls": Item},
        sandboxed=True,
    )
    assert out == ""


def test_s2_where_none_matches_refused():
    out = render(
        "{{ items | where('_secret', wanted) }}",
        {"items": [Item("a"), Item("b")], "wanted": None},
        sandboxed=True,
    )
    assert out == "[ITEM-a, ITEM-b]"


def test_s2_where_mixed_items_and_attributes():
    out = render(
        "{{ items | where('_secret', 42) | map('n') }}",
        {"items": [Item(), {"_secret": 42, "n": 9}]},
        sandboxed=True,
    )
    assert out == "[9]"


# s3: the environment's own policy decides


def test_s3_stricter_policy_attr():
    out = render(
        "{{ item | attr('public') }}|{{ item | attr('label') }}",
        {"item": Item()},
        env=StrictSandbox(),
    )
    assert out == "None|a"


@map_names
def test_s3_stricter_policy_map(name):
    out = render(
        "{{ items | " + name + "('public') }}",
        {"items": [Item()]},
        env=StrictSandbox(),
    )
    assert out == "[None]"


def test_s3_stricter_policy_where():
    out = render(
        "{{ items | where('public', 1) }}",
        {"items": [Item()]},
        env=StrictSandbox(),
    )
    assert out == ""


def test_s3_more_permissive_policy():
    out = render(
        "{{ item | attr('_secret') }}|{{ items | map('_secret') }}|"
        "{{ items | where('_secret', 42) }}|{{ item | attr('__class__') }}",
        {"item": Item(), "items": [Item()]},
        env=LenientSandbox(),
    )
    assert out == "42|[42]|[ITEM-a]|None"


def test_s3_policy_depending_on_object():
    out = render(
        "{{ items | map('_secret') }}|{{ items | where('_secret', 42) }}",
        {"items": [Trusted("t"), Item("i")]},
        env=ObjectSandbox(),
    )
    assert out == "[42, None]|[ITEM-t]"


def test_s3_policy_depending_on_value():
    out = render(
        "{{ items | map('public') }}",
        {"items": [Item(public=13), Item(public=14)]},
        env=ValueSandbox(),
    )
    assert out == "[None, 14]"


def test_s3_immutable_sandbox_policy():
    out = render(
        "{{ items | map('append') }}",
        {"items": [[1]]},
        env=ImmutableSandboxedEnvironment(),
    )
    assert out == "[None]"


# s4: item lookup and allowed attributes in a sandbox


@both_sandboxes
def test_s4_underscore_keys_still_readable(kind):
    row = {"_key": 1, "__class__": 2}
    out = render(
        "{{ row | attr('_key') }}|{{ row | attr('__class__') }}|"
        "{{ rows | map('_key') }}|{{ rows | where('_key', 1) | map('_key') }}",
        {"row": row, "rows": [row]},
        **sandbox_options(kind)
    )
    assert out == "1|2|[1]|[1]"


def test_s4_item_lookup_comes_first_and_ignores_policy():
    out = render(
        "{{ item | attr('_secret') }}|{{ item | attr('public') }}",
        {"item": Both()},
        env=StrictSandbox(),
    )
    assert out == "5|6"


def test_s4_indexes():
    out = render(
        "{{ xs | attr(1) }}|{{ xs | attr(5) }}|{{ rows | map(0) }}",
        {"xs": [10, 20], "rows": [[1, 2], [], [3]]},
        sandboxed=True,
    )
    assert out == "20|None|[1, None, 3]"


@both_sandboxes
def test_s4_allowed_attributes(kind):
    out = render(
        "{{ item | attr('public') }}|{{ items | map('public') }}|"
        "{{ items | where('public', 2) }}",
        {"item": Item(), "items": [Item("a"), Item("b", public=2)]},
        **sandbox_options(kind)
    )
    assert out == "1|[1, 2]|[ITEM-b]"


def test_s4_missing_gives_none():
    out = render(
        "{{ item | attr('nope') }}|{{ row | attr('nope') }}|"
        "{{ items | map('nope') }}",
        {"item": Item(), "row": {"a": 1}, "items": [Item(), {}]},
        sandboxed=True,
    )
    assert out == "None|None|[None, None]"


# s5: no sandbox, no change


@pytest.mark.parametrize("kind", ["default", "env"])
def test_s5_private_attributes_readable_without_sandbox(kind):
    options = {} if kind == "default" else {"env": Environment()}
    out = render(
        "{{ item | attr('_secret') }}|{{ items | map('_secret') }}|"
        "{{ items | liquid_map('_secret') }}|{{ items | where('_secret', 42) }}",
        {"item": Item(), "items": [Item()]},
        **options
    )
    assert out == "42|[42]|[42]|[ITEM-a]"


def test_s5_dunder_readable_without_sandbox():
    out = render("{{ '' | attr('__class__') | attr('__name__') }}")
    assert out == "str"


def test_s5_items_and_missing_without_sandbox():
    out = render(
        "{{ row | attr('_k') }}|{{ row | attr('nope') }}|"
        "{{ xs | attr(0) }}|{{ xs | attr(9) }}|{{ items | where('public', 7) }}",
        {"row": {"_k": 1}, "xs": [4], "items": [Item()]},
    )
    assert out == "1|None|4|None|"
