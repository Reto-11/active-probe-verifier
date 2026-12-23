import datetime
import decimal
import enum
from typing import Any, Optional, Union

import pytest

from serde import SerdeError, field, from_dict, serde, to_dict
from serde.json import from_json, to_json


class Color(enum.Enum):
    RED = "red"
    BLUE = "blue"


@serde
class Leaf:
    v: int


@serde
class Inner:
    a: int = field(rename="z", alias=["b", "c"])


@serde
class InnerDefault:
    a: int = field(default=2, rename="z", alias=["b", "c"])


@serde
class Outer:
    one: Inner
    many: list[Inner]
    named: dict[str, InnerDefault]
    maybe: Optional[InnerDefault]


def round_trip(obj):
    cls = type(obj)
    assert from_dict(cls, to_dict(obj)) == obj
    assert from_json(cls, to_json(obj)) == obj


@pytest.mark.parametrize(
    "tp,value",
    [
        (int, 1),
        (str, "x"),
        (list[int], [1, 2]),
        (dict[str, int], {"k": 1}),
        (tuple[int, str], (1, "x")),
        (set[int], {1, 2}),
        (datetime.date, datetime.date(2024, 1, 2)),
        (decimal.Decimal, decimal.Decimal("1.5")),
        (Color, Color.BLUE),
        (Leaf, Leaf(3)),
        (list[Leaf], [Leaf(3), Leaf(4)]),
        (Union[int, str], "x"),
        (Any, 5),
        (Optional[int], 7),
        (Optional[Leaf], Leaf(8)),
        (Optional[list[int]], [9]),
    ],
)
def test_s1_round_trip_types(tp, value):
    @serde
    class Foo:
        a: tp = field(rename="z", alias=["b", "c"])

    f = Foo(a=value)
    assert list(to_dict(f)) == ["z"]
    round_trip(f)


def test_s1_custom_field_deserializer():
    def ser(x):
        return f"<{x}>"

    def deser(s):
        return int(s[1:-1])

    @serde
    class Foo:
        a: int = field(rename="z", alias=["b"], serializer=ser, deserializer=deser)

    round_trip(Foo(a=12))
    assert from_dict(Foo, {"b": "<3>"}) == Foo(a=3)


def test_s1_nested_positions():
    round_trip(
        Outer(
            one=Inner(1),
            many=[Inner(3), Inner(4)],
            named={"k": InnerDefault(5)},
            maybe=InnerDefault(6),
        )
    )


@pytest.mark.parametrize("case,key", [("pascalcase", "SomeField"), ("camelcase", "someField")])
def test_s2_rename_all(case, key):
    @serde(rename_all=case)
    class Foo:
        some_field: int = field(alias=["other_field"])
        opt_field: Optional[int] = field(default=5, alias=["other_opt"])

    f = Foo(1, 2)
    assert key in to_dict(f)
    round_trip(f)
    assert from_dict(Foo, {"other_field": 3, "other_opt": 4}) == Foo(3, 4)
    assert from_dict(Foo, {key: 3}) == Foo(3, 5)


def test_s2_aliases_are_not_converted():
    @serde(rename_all="pascalcase")
    class Foo:
        some_field: int = field(default=2, alias=["other_field"])

    assert from_dict(Foo, {"OtherField": 9}) == Foo(2)
    assert from_dict(Foo, {"other_field": 9}) == Foo(9)


def test_s2_rename_all_with_field_rename():
    @serde(rename_all="pascalcase")
    class Foo:
        some_field: int = field(default=2, rename="zz", alias=["other_field"])

    f = Foo(1)
    assert "some_field" not in to_dict(f)
    round_trip(f)


@pytest.mark.parametrize("value", [1, 0])
def test_s3_default_not_used_when_key_present(value):
    @serde
    class Foo:
        a: int = field(default=2, rename="z", alias=["b", "c"])

    round_trip(Foo(value))
    assert from_dict(Foo, {"z": value}) == Foo(value)
    assert from_dict(Foo, {"c": value}) == Foo(value)
    assert from_dict(Foo, {}) == Foo(2)
    assert from_dict(Foo, {"unrelated": 9}) == Foo(2)


def test_s3_default_factory():
    @serde
    class Foo:
        a: list[int] = field(default_factory=lambda: [7], rename="z", alias=["b"])

    round_trip(Foo([1, 2]))
    round_trip(Foo([]))
    assert from_dict(Foo, {"b": [3]}) == Foo([3])
    assert from_dict(Foo, {}) == Foo([7])


def test_s3_null_is_present_for_optional_with_default():
    @serde
    class Foo:
        a: Optional[int] = field(default=5, rename="z", alias=["b"])

    assert from_dict(Foo, {"z": None}) == Foo(None)
    assert from_json(Foo, '{"z":null}') == Foo(None)
    assert from_dict(Foo, {"z": 1}) == Foo(1)
    assert from_dict(Foo, {}) == Foo(5)


def test_s3_missing_without_default():
    @serde
    class Opt:
        a: Optional[int] = field(rename="z", alias=["b"])

    assert from_dict(Opt, {}) == Opt(None)
    with pytest.raises(SerdeError):
        from_dict(Inner, {})


def test_s4_python_name_rejected_when_required():
    with pytest.raises(SerdeError):
        from_dict(Inner, {"a": 10})
    with pytest.raises(SerdeError):
        from_json(Inner, '{"a":10}')


def test_s4_python_name_rejected_with_rename_all():
    @serde(rename_all="pascalcase")
    class Foo:
        some_field: int = field(alias=["other_field"])

    with pytest.raises(SerdeError):
        from_dict(Foo, {"some_field": 10})


def test_s4_python_name_counts_as_missing():
    @serde
    class Opt:
        a: Optional[int] = field(rename="z", alias=["b"])

    assert from_dict(InnerDefault, {"a": 10}) == InnerDefault(2)
    assert from_dict(Opt, {"a": 10}) == Opt(None)


def test_s4_python_name_listed_as_alias():
    @serde
    class Foo:
        a: int = field(default=2, rename="z", alias=["a"])

    assert from_dict(Foo, {"a": 10}) == Foo(10)
    assert from_dict(Foo, {"z": 1, "a": 10}) == Foo(1)


def test_s4_python_name_is_key_of_another_field():
    @serde
    class Foo:
        a: int = field(rename="b", alias=["old_a"])
        b: int = field(rename="c", alias=["old_b"])

    f = Foo(a=1, b=2)
    assert to_dict(f) == {"b": 1, "c": 2}
    round_trip(f)
    assert from_dict(Foo, {"b": 1, "old_b": 2}) == f


@pytest.mark.parametrize("cls", [Inner, InnerDefault])
def test_s5_precedence(cls):
    assert from_dict(cls, {"c": 30, "b": 10, "z": 1}) == cls(1)
    assert from_dict(cls, {"c": 30, "b": 10}) == cls(10)
    assert from_dict(cls, {"a": 99, "z": 1}) == cls(1)
    assert from_dict(cls, {"a": 99, "c": 30}) == cls(30)


def test_s5_precedence_optional():
    @serde
    class Foo:
        a: Optional[int] = field(rename="z", alias=["b", "c"])

    assert from_dict(Foo, {"c": 30, "b": 10, "z": 1}) == Foo(1)
    assert from_dict(Foo, {"c": 30, "b": 10}) == Foo(10)


def test_s6_serialization_output():
    assert to_dict(Inner(1)) == {"z": 1}
    assert to_json(InnerDefault(1)) == '{"z":1}'


def test_s6_alias_only():
    @serde
    class Foo:
        a: int = field(alias=["b", "c"])
        d: int = field(default=2, alias=["e"])

    round_trip(Foo(1, 3))
    assert from_dict(Foo, {"c": 4, "e": 5}) == Foo(4, 5)
    assert from_dict(Foo, {"a": 1, "b": 4}) == Foo(1, 2)


def test_s6_rename_only():
    @serde
    class Foo:
        a: int = field(rename="z")
        d: int = field(default=2, rename="y")

    round_trip(Foo(1, 3))
    assert from_dict(Foo, {"z": 1, "d": 9}) == Foo(1, 2)
    with pytest.raises(SerdeError):
        from_dict(Foo, {"a": 1})
