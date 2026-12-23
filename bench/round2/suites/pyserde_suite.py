import datetime
import enum
from typing import Dict, List, Optional, Set, Tuple, Union

import pytest

import serde
import serde.json
from serde import SerdeError, field, serde as serde_deco
from serde.json import from_json, to_json


def J(**kw):
    import json

    return json.dumps(kw)


# ---------------------------------------------------------------- reported case


def test_reported_no_default_roundtrip():
    @serde_deco
    class Foo:
        a: int = field(rename="z", alias=["b", "c"])

    assert to_json(Foo(a=1)) == '{"z":1}'
    assert from_json(Foo, '{"z":1}') == Foo(a=1)


def test_reported_with_default_value_not_replaced():
    @serde_deco
    class Bar:
        a: int = field(default=2, rename="z", alias=["b", "c"])

    assert to_json(Bar(a=1)) == '{"z":1}'
    assert from_json(Bar, '{"z":1}') == Bar(a=1)


@pytest.mark.parametrize("key,expected", [("z", 1), ("b", 1), ("c", 1)])
def test_all_keys_read_no_default(key, expected):
    @serde_deco
    class Foo:
        a: int = field(rename="z", alias=["b", "c"])

    assert from_json(Foo, J(**{key: 1})) == Foo(a=expected)


@pytest.mark.parametrize("key", ["z", "b", "c"])
def test_all_keys_read_with_default(key):
    @serde_deco
    class Bar:
        a: int = field(default=2, rename="z", alias=["b", "c"])

    assert from_json(Bar, J(**{key: 7})) == Bar(a=7)


def test_default_applies_when_missing():
    @serde_deco
    class Bar:
        a: int = field(default=2, rename="z", alias=["b", "c"])

    assert from_json(Bar, "{}") == Bar(a=2)


def test_default_factory_applies_when_missing_and_not_when_present():
    @serde_deco
    class Bar:
        a: List[int] = field(default_factory=lambda: [9], rename="z", alias=["b"])

    assert from_json(Bar, "{}") == Bar(a=[9])
    assert from_json(Bar, '{"z":[1]}') == Bar(a=[1])
    assert from_json(Bar, '{"b":[2]}') == Bar(a=[2])


def test_missing_no_default_raises():
    @serde_deco
    class Foo:
        a: int = field(rename="z", alias=["b", "c"])

    with pytest.raises(SerdeError):
        from_json(Foo, "{}")


def test_from_dict_roundtrip():
    @serde_deco
    class Foo:
        a: int = field(rename="z", alias=["b"])

    assert serde.to_dict(Foo(a=3)) == {"z": 3}
    assert serde.from_dict(Foo, {"z": 3}) == Foo(a=3)
    assert serde.from_dict(Foo, {"b": 4}) == Foo(a=4)


# ---------------------------------------------------------------- precedence


def test_serialized_key_wins_over_aliases():
    @serde_deco
    class Foo:
        a: int = field(rename="z", alias=["b", "c"])

    assert from_json(Foo, '{"c":3,"b":2,"z":1}') == Foo(a=1)


def test_aliases_in_listed_order():
    @serde_deco
    class Foo:
        a: int = field(rename="z", alias=["b", "c"])

    assert from_json(Foo, '{"c":3,"b":2}') == Foo(a=2)
    assert from_json(Foo, '{"b":2,"c":3}') == Foo(a=2)


def test_alias_order_not_alphabetical():
    @serde_deco
    class Foo:
        a: int = field(rename="z", alias=["y", "b"])

    assert from_json(Foo, '{"b":2,"y":3}') == Foo(a=3)


def test_precedence_with_default():
    @serde_deco
    class Bar:
        a: int = field(default=0, rename="z", alias=["b", "c"])

    assert from_json(Bar, '{"c":3,"z":1}') == Bar(a=1)
    assert from_json(Bar, '{"c":3,"b":2}') == Bar(a=2)


def test_precedence_optional():
    @serde_deco
    class Foo:
        a: Optional[int] = field(default=5, rename="z", alias=["b"])

    assert from_json(Foo, '{"z":1,"b":2}') == Foo(a=1)
    # serialized key present with null still wins over alias
    assert from_json(Foo, '{"z":null,"b":2}') == Foo(a=None)


# ---------------------------------------------------------------- not other keys


def test_attribute_name_not_a_key_when_renamed_no_default():
    @serde_deco
    class Foo:
        a: int = field(rename="z", alias=["b"])

    with pytest.raises(SerdeError):
        from_json(Foo, '{"a":1}')


def test_attribute_name_not_a_key_when_renamed_with_default():
    @serde_deco
    class Bar:
        a: int = field(default=2, rename="z", alias=["b"])

    assert from_json(Bar, '{"a":1}') == Bar(a=2)


def test_attribute_name_works_if_listed_as_alias():
    @serde_deco
    class Foo:
        a: int = field(rename="z", alias=["a", "b"])

    assert from_json(Foo, '{"a":1}') == Foo(a=1)
    assert from_json(Foo, '{"z":2,"a":1}') == Foo(a=2)


def test_unrelated_key_ignored_default_used():
    @serde_deco
    class Bar:
        a: int = field(default=2, rename="z", alias=["b"])

    assert from_json(Bar, '{"q":1}') == Bar(a=2)


def test_rename_only_unchanged():
    @serde_deco
    class Foo:
        a: int = field(rename="z")

    assert from_json(Foo, '{"z":1}') == Foo(a=1)
    with pytest.raises(SerdeError):
        from_json(Foo, '{"a":1}')


def test_rename_only_default_unchanged():
    @serde_deco
    class Foo:
        a: int = field(default=4, rename="z")

    assert from_json(Foo, '{"z":1}') == Foo(a=1)
    assert from_json(Foo, '{"a":1}') == Foo(a=4)
    assert from_json(Foo, "{}") == Foo(a=4)


def test_alias_only_unchanged():
    @serde_deco
    class Foo:
        a: int = field(alias=["b", "c"])

    assert to_json(Foo(a=1)) == '{"a":1}'
    assert from_json(Foo, '{"a":1}') == Foo(a=1)
    assert from_json(Foo, '{"b":2}') == Foo(a=2)
    assert from_json(Foo, '{"c":3}') == Foo(a=3)
    assert from_json(Foo, '{"c":3,"b":2}') == Foo(a=2)
    assert from_json(Foo, '{"c":3,"a":1}') == Foo(a=1)
    with pytest.raises(SerdeError):
        from_json(Foo, "{}")


def test_alias_only_default_unchanged():
    @serde_deco
    class Foo:
        a: int = field(default=8, alias=["b"])

    assert from_json(Foo, '{"b":2}') == Foo(a=2)
    assert from_json(Foo, "{}") == Foo(a=8)


# ---------------------------------------------------------------- rename_all


def test_rename_all_alias_exact_spelling():
    @serde_deco(rename_all="camelcase")
    class Foo:
        a_field: int = field(alias=["alias_one", "AliasTwo"])

    assert to_json(Foo(a_field=1)) == '{"aField":1}'
    assert from_json(Foo, '{"aField":1}') == Foo(a_field=1)
    assert from_json(Foo, '{"alias_one":2}') == Foo(a_field=2)
    assert from_json(Foo, '{"AliasTwo":3}') == Foo(a_field=3)
    # aliases are not transformed by rename_all
    with pytest.raises(SerdeError):
        from_json(Foo, '{"aliasOne":2}')
    # python attribute name is not a key
    with pytest.raises(SerdeError):
        from_json(Foo, '{"a_field":2}')


def test_rename_all_alias_with_default():
    @serde_deco(rename_all="pascalcase")
    class Foo:
        a_field: int = field(default=5, alias=["b_field"])

    assert to_json(Foo(a_field=1)) == '{"AField":1}'
    assert from_json(Foo, '{"AField":1}') == Foo(a_field=1)
    assert from_json(Foo, '{"b_field":2}') == Foo(a_field=2)
    assert from_json(Foo, '{"BField":2}') == Foo(a_field=5)
    assert from_json(Foo, '{"a_field":2}') == Foo(a_field=5)
    assert from_json(Foo, "{}") == Foo(a_field=5)


def test_rename_all_precedence():
    @serde_deco(rename_all="camelcase")
    class Foo:
        a_field: int = field(alias=["x_y", "w_v"])

    assert from_json(Foo, '{"w_v":3,"x_y":2,"aField":1}') == Foo(a_field=1)
    assert from_json(Foo, '{"w_v":3,"x_y":2}') == Foo(a_field=2)


def test_explicit_rename_overrides_rename_all_with_alias():
    @serde_deco(rename_all="uppercase")
    class Foo:
        a: int = field(rename="z", alias=["b"])
        c: int = 0

    assert to_json(Foo(a=1, c=2)) == '{"z":1,"C":2}'
    assert from_json(Foo, '{"z":1,"C":2}') == Foo(a=1, c=2)
    assert from_json(Foo, '{"b":1}') == Foo(a=1, c=0)
    with pytest.raises(SerdeError):
        from_json(Foo, '{"A":1}')


# ---------------------------------------------------------------- falsy / null


@pytest.mark.parametrize("key", ["z", "b"])
def test_zero_present_not_missing(key):
    @serde_deco
    class Bar:
        a: int = field(default=2, rename="z", alias=["b"])

    assert from_json(Bar, J(**{key: 0})) == Bar(a=0)


@pytest.mark.parametrize("key", ["z", "b"])
def test_empty_list_present_not_missing(key):
    @serde_deco
    class Bar:
        a: List[int] = field(default_factory=lambda: [1], rename="z", alias=["b"])

    assert from_json(Bar, J(**{key: []})) == Bar(a=[])


@pytest.mark.parametrize("key", ["z", "b"])
def test_empty_str_and_false_present(key):
    @serde_deco
    class Bar:
        s: str = field(default="d", rename="zs", alias=["bs"])
        f: bool = field(default=True, rename="zf", alias=["bf"])

    sk, fk = key + "s", key + "f"
    assert from_json(Bar, J(**{sk: "", fk: False})) == Bar(s="", f=False)


@pytest.mark.parametrize("key", ["z", "b"])
def test_optional_null_present_with_default(key):
    @serde_deco
    class Foo:
        a: Optional[int] = field(default=5, rename="z", alias=["b"])

    assert from_json(Foo, J(**{key: None})) == Foo(a=None)
    assert from_json(Foo, "{}") == Foo(a=5)


def test_optional_missing_no_default_is_none():
    @serde_deco
    class Foo:
        a: Optional[int] = field(rename="z", alias=["b"])

    assert from_json(Foo, "{}") == Foo(a=None)
    assert from_json(Foo, '{"z":1}') == Foo(a=1)
    assert from_json(Foo, '{"b":2}') == Foo(a=2)
    assert from_json(Foo, '{"z":null}') == Foo(a=None)
    assert from_json(Foo, '{"b":null}') == Foo(a=None)


def test_optional_attribute_name_not_key():
    @serde_deco
    class Foo:
        a: Optional[int] = field(rename="z", alias=["b"])

    assert from_json(Foo, '{"a":5}') == Foo(a=None)


def test_optional_roundtrip_with_values():
    @serde_deco
    class Foo:
        a: Optional[int] = field(default=3, rename="z", alias=["b"])

    for v in (None, 0, 1):
        f = Foo(a=v)
        assert from_json(Foo, to_json(f)) == f


# ---------------------------------------------------------------- field types


class Color(enum.Enum):
    RED = "r"
    BLUE = "b"


@serde_deco
class Inner:
    x: int
    y: str = "d"


@pytest.mark.parametrize(
    "typ,value,raw",
    [
        (int, 5, 5),
        (float, 1.5, 1.5),
        (str, "hi", "hi"),
        (bool, True, True),
        (List[int], [1, 2, 3], [1, 2, 3]),
        (Dict[str, int], {"k": 1}, {"k": 1}),
        (Tuple[int, str], (1, "a"), [1, "a"]),
        (Set[int], {1, 2}, [1, 2]),
        (Color, Color.BLUE, "b"),
        (Inner, Inner(x=1, y="q"), {"x": 1, "y": "q"}),
        (List[Inner], [Inner(x=1), Inner(x=2)], [{"x": 1, "y": "d"}, {"x": 2, "y": "d"}]),
        (Dict[str, Inner], {"a": Inner(x=1)}, {"a": {"x": 1, "y": "d"}}),
        (Optional[Inner], Inner(x=3), {"x": 3, "y": "d"}),
        (Optional[List[int]], [1], [1]),
        (Union[int, str], "s", "s"),
        (datetime.datetime, datetime.datetime(2020, 1, 2, 3, 4, 5), "2020-01-02T03:04:05"),
        (datetime.date, datetime.date(2020, 1, 2), "2020-01-02"),
    ],
)
@pytest.mark.parametrize("key", ["z", "b", "c"])
def test_types_no_default(typ, value, raw, key):
    @serde_deco
    class Foo:
        a: typ = field(rename="z", alias=["b", "c"])

    assert from_json(Foo, J(**{key: raw})) == Foo(a=value)
    assert from_json(Foo, to_json(Foo(a=value))) == Foo(a=value)


@pytest.mark.parametrize(
    "typ,value,raw,default",
    [
        (int, 5, 5, 1),
        (str, "hi", "hi", "d"),
        (List[int], [1, 2], [1, 2], None),
        (Dict[str, int], {"k": 1}, {"k": 1}, None),
        (Color, Color.BLUE, "b", Color.RED),
        (Inner, Inner(x=1), {"x": 1, "y": "d"}, Inner(x=0)),
        (Tuple[int, int], (1, 2), [1, 2], (0, 0)),
        (datetime.datetime, datetime.datetime(2020, 1, 2), "2020-01-02T00:00:00",
         datetime.datetime(1999, 1, 1)),
    ],
)
@pytest.mark.parametrize("key", ["z", "b"])
def test_types_with_default(typ, value, raw, default, key):
    if default is None:
        @serde_deco
        class Foo:
            a: typ = field(default_factory=list if typ is List[int] else dict,
                           rename="z", alias=["b"])
        dflt = [] if typ is List[int] else {}
    else:
        @serde_deco
        class Foo:
            a: typ = field(default=default, rename="z", alias=["b"])
        dflt = default

    assert from_json(Foo, J(**{key: raw})) == Foo(a=value)
    assert from_json(Foo, "{}") == Foo(a=dflt)


def test_custom_field_deserializer_with_rename_and_alias():
    @serde_deco
    class Foo:
        a: int = field(rename="z", alias=["b"], deserializer=lambda x: x * 2)

    assert from_json(Foo, '{"z":2}') == Foo(a=4)
    assert from_json(Foo, '{"b":3}') == Foo(a=6)
    with pytest.raises(SerdeError):
        from_json(Foo, '{"a":3}')


def test_custom_field_deserializer_with_default():
    @serde_deco
    class Foo:
        a: int = field(default=1, rename="z", alias=["b"], deserializer=lambda x: x * 2)

    assert from_json(Foo, '{"z":2}') == Foo(a=4)
    assert from_json(Foo, '{"b":3}') == Foo(a=6)
    assert from_json(Foo, '{"z":0}') == Foo(a=0)
    assert from_json(Foo, "{}") == Foo(a=1)


# ---------------------------------------------------------------- nesting


def test_nested_in_other_class():
    @serde_deco
    class Child:
        a: int = field(rename="z", alias=["b"])

    @serde_deco
    class Parent:
        child: Child

    p = Parent(child=Child(a=1))
    assert to_json(p) == '{"child":{"z":1}}'
    assert from_json(Parent, to_json(p)) == p
    assert from_json(Parent, '{"child":{"b":2}}') == Parent(child=Child(a=2))


def test_nested_with_default_in_list_and_dict_and_optional():
    @serde_deco
    class Child:
        a: int = field(default=9, rename="z", alias=["b"])

    @serde_deco
    class Parent:
        l: List[Child]
        d: Dict[str, Child]
        o: Optional[Child] = None

    p = Parent(l=[Child(a=1), Child(a=0)], d={"k": Child(a=3)}, o=Child(a=4))
    assert from_json(Parent, to_json(p)) == p
    got = from_json(Parent, '{"l":[{"b":5},{}],"d":{"k":{"z":6}},"o":{"b":7}}')
    assert got == Parent(l=[Child(a=5), Child(a=9)], d={"k": Child(a=6)}, o=Child(a=7))


def test_outer_field_renamed_and_aliased_holding_dataclass():
    @serde_deco
    class Child:
        v: int

    @serde_deco
    class Parent:
        c: Child = field(rename="cc", alias=["c2"])

    assert from_json(Parent, '{"cc":{"v":1}}') == Parent(c=Child(v=1))
    assert from_json(Parent, '{"c2":{"v":2}}') == Parent(c=Child(v=2))
    with pytest.raises(SerdeError):
        from_json(Parent, '{"c":{"v":2}}')


def test_nested_class_with_rename_all_and_alias_in_list():
    @serde_deco(rename_all="camelcase")
    class Item:
        my_val: int = field(default=1, alias=["old_val"])

    items = [Item(my_val=i) for i in range(5)]
    assert from_json(List[Item], to_json(items)) == items
    assert from_json(List[Item], '[{"old_val":4},{"myVal":0},{}]') == [
        Item(4), Item(0), Item(1)
    ]


# ---------------------------------------------------------------- multi-field / big


def test_multiple_fields_mixed():
    @serde_deco
    class Foo:
        a: int = field(rename="aa", alias=["a1"])
        b: str = field(default="d", rename="bb", alias=["b1", "b2"])
        c: Optional[int] = field(rename="cc", alias=["c1"])
        d: int = field(alias=["d1"])
        e: int = field(default=0, rename="ee")
        f: int = 7

    data = '{"a1":1,"b2":"x","d1":4,"ee":5}'
    assert from_json(Foo, data) == Foo(a=1, b="x", c=None, d=4, e=5, f=7)
    full = Foo(a=1, b="y", c=3, d=4, e=5, f=6)
    assert from_json(Foo, to_json(full)) == full


def test_many_fields_roundtrip_and_alias():
    ns = {}
    lines = ["from serde import serde, field", "@serde", "class Big:"]
    n = 40
    for i in range(n):
        lines.append(f"    f{i}: int = field(default={i}, rename='r{i}', alias=['al{i}', 'al{i}b'])")
    exec("\n".join(lines), ns)
    Big = ns["Big"]
    obj = Big(**{f"f{i}": i + 100 for i in range(n)})
    assert from_json(Big, to_json(obj)) == obj
    alias_data = {f"al{i}b": i + 200 for i in range(n)}
    import json

    got = from_json(Big, json.dumps(alias_data))
    assert got == Big(**{f"f{i}": i + 200 for i in range(n)})
    assert from_json(Big, "{}") == Big()


def test_large_list_of_objects():
    @serde_deco
    class Foo:
        a: int = field(default=-1, rename="z", alias=["b"])

    objs = [Foo(a=i) for i in range(3000)]
    assert from_json(List[Foo], to_json(objs)) == objs
    import json

    aliased = json.dumps([{"b": i} for i in range(3000)])
    assert from_json(List[Foo], aliased) == objs


def test_large_values_and_unicode_keys():
    @serde_deco
    class Foo:
        a: List[int] = field(rename="zé", alias=["bü", "日本"])

    big = list(range(5000))
    assert from_json(Foo, to_json(Foo(a=big))) == Foo(a=big)
    assert from_json(Foo, '{"日本":[1]}') == Foo(a=[1])
    assert from_json(Foo, '{"bü":[2]}') == Foo(a=[2])


def test_alias_with_quote_chars():
    @serde_deco
    class Foo:
        a: int = field(rename="z", alias=["b-c", "d e", "f.g"])

    assert from_json(Foo, '{"b-c":1}') == Foo(a=1)
    assert from_json(Foo, '{"d e":2}') == Foo(a=2)
    assert from_json(Foo, '{"f.g":3}') == Foo(a=3)


def test_single_alias_string_list_of_one():
    @serde_deco
    class Foo:
        a: int = field(rename="z", alias=["b"])

    assert from_json(Foo, '{"b":1}') == Foo(a=1)
    assert from_json(Foo, '{"z":1}') == Foo(a=1)


# ---------------------------------------------------------------- serialization unchanged


def test_serialization_unchanged():
    @serde_deco
    class Foo:
        a: int = field(rename="z", alias=["b", "c"])
        d: int = field(default=2, alias=["e"])
        f: Optional[int] = field(default=None, rename="g", alias=["h"])

    assert to_json(Foo(a=1, d=3, f=4)) == '{"z":1,"d":3,"g":4}'
    assert serde.to_dict(Foo(a=1)) == {"z": 1, "d": 2, "g": None}


def test_serialization_rename_all_unchanged():
    @serde_deco(rename_all="pascalcase")
    class Foo:
        a_field: int = field(alias=["b_field"])
        c_field: int = field(rename="cc", alias=["x"])

    assert to_json(Foo(1, 2)) == '{"AField":1,"cc":2}'
