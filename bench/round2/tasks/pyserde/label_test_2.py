import datetime
import enum
from typing import Optional

import pytest

from serde import serde, field, from_dict, to_dict, SerdeError
from serde.json import from_json, to_json


class Color(enum.Enum):
    RED = "red"
    BLUE = "blue"


# ---------------- S1 ----------------


def test_s1_int_field_round_trips_through_json_and_dict():
    @serde
    class Foo:
        a: int = field(rename="z", alias=["b", "c"])

    f = Foo(a=1)
    assert to_json(f) == '{"z":1}'
    assert from_json(Foo, to_json(f)) == f
    assert to_dict(f) == {"z": 1}
    assert from_dict(Foo, to_dict(f)) == f
    assert from_dict(Foo, {"z": 5}) == Foo(5)
    assert from_dict(Foo, {"b": 6}) == Foo(6)
    assert from_dict(Foo, {"c": 7}) == Foo(7)


def test_s1_str_float_bool_fields_round_trip():
    @serde
    class Foo:
        s: str = field(rename="S", alias=["ss"])
        x: float = field(rename="X", alias=["xx"])
        t: bool = field(rename="T", alias=["tt"])

    f = Foo("hi", 1.5, True)
    assert from_json(Foo, to_json(f)) == f
    assert from_dict(Foo, to_dict(f)) == f
    assert from_dict(Foo, {"ss": "a", "xx": 2.5, "tt": False}) == Foo("a", 2.5, False)


def test_s1_container_fields_round_trip():
    @serde
    class Foo:
        l: list[int] = field(rename="L", alias=["ll"])
        d: dict[str, int] = field(rename="D", alias=["dd"])
        t: tuple[int, str] = field(rename="T", alias=["tt"])
        st: set[int] = field(rename="S", alias=["ss"])

    f = Foo([1, 2], {"k": 3}, (4, "x"), {5, 6})
    assert from_json(Foo, to_json(f)) == f
    assert from_dict(Foo, to_dict(f)) == f
    data = {"ll": [7], "dd": {"q": 8}, "tt": [9, "y"], "ss": [1]}
    assert from_dict(Foo, data) == Foo([7], {"q": 8}, (9, "y"), {1})


def test_s1_datetime_and_enum_fields_round_trip():
    @serde
    class Foo:
        when: datetime.datetime = field(rename="W", alias=["ww"])
        c: Color = field(rename="C", alias=["cc"])

    f = Foo(datetime.datetime(2020, 1, 2, 3, 4, 5), Color.BLUE)
    assert from_json(Foo, to_json(f)) == f
    got = from_dict(Foo, {"ww": "2021-02-03T04:05:06", "cc": "red"})
    assert got == Foo(datetime.datetime(2021, 2, 3, 4, 5, 6), Color.RED)
    got = from_dict(Foo, {"W": "2021-02-03T04:05:06", "C": "blue"})
    assert got == Foo(datetime.datetime(2021, 2, 3, 4, 5, 6), Color.BLUE)


def test_s1_dataclass_typed_fields_round_trip():
    @serde
    class Inner:
        v: int

    @serde
    class Foo:
        inner: Inner = field(rename="I", alias=["ii"])
        maybe: Optional[Inner] = field(rename="M", alias=["mm"])

    f = Foo(Inner(1), Inner(2))
    assert from_json(Foo, to_json(f)) == f
    assert from_dict(Foo, to_dict(f)) == f
    assert from_dict(Foo, {"ii": {"v": 3}, "mm": {"v": 4}}) == Foo(Inner(3), Inner(4))


def test_s1_optional_fields_round_trip():
    @serde
    class Foo:
        a: Optional[int] = field(rename="z", alias=["b"])
        l: Optional[list[str]] = field(rename="L", alias=["ll"])

    for f in (Foo(1, ["x"]), Foo(None, None), Foo(0, [])):
        assert from_json(Foo, to_json(f)) == f
        assert from_dict(Foo, to_dict(f)) == f
    assert from_dict(Foo, {"b": 3, "ll": ["q"]}) == Foo(3, ["q"])


def test_s1_custom_field_deserializer_round_trip():
    @serde
    class Foo:
        a: int = field(
            rename="z",
            alias=["b"],
            serializer=lambda v: str(v),
            deserializer=lambda v: int(v),
        )

    f = Foo(7)
    assert to_dict(f) == {"z": "7"}
    assert from_dict(Foo, to_dict(f)) == f
    assert from_json(Foo, to_json(f)) == f
    assert from_dict(Foo, {"b": "3"}) == Foo(3)


def test_s1_class_nested_in_other_class_and_containers():
    @serde
    class Foo:
        a: int = field(rename="z", alias=["b", "c"])

    @serde
    class Outer:
        one: Foo
        many: list[Foo]
        by_key: dict[str, Foo]
        maybe: Optional[Foo]

    o = Outer(Foo(1), [Foo(2), Foo(3)], {"k": Foo(4)}, Foo(5))
    assert from_json(Outer, to_json(o)) == o
    assert from_dict(Outer, to_dict(o)) == o
    data = {
        "one": {"b": 1},
        "many": [{"c": 2}, {"z": 3}],
        "by_key": {"k": {"b": 4}},
        "maybe": {"c": 5},
    }
    assert from_dict(Outer, data) == o


def test_s1_top_level_list_of_class():
    @serde
    class Foo:
        a: int = field(rename="z", alias=["b", "c"])

    items = [Foo(1), Foo(2)]
    assert from_json(list[Foo], to_json(items)) == items
    assert from_json(list[Foo], '[{"z":1},{"c":2}]') == items


def test_s1_several_fields_repeated_calls():
    @serde
    class Foo:
        x: int = field(rename="X", alias=["xx"])
        y: str = field(rename="Y", alias=["yy"])

    for i in range(3):
        f = Foo(i, str(i))
        assert from_json(Foo, to_json(f)) == f
        assert from_dict(Foo, {"xx": i, "Y": "q"}) == Foo(i, "q")
        assert from_dict(Foo, {"X": i, "yy": "r"}) == Foo(i, "r")


# ---------------- S2 ----------------


def test_s2_rename_all_round_trip_and_alias_exact():
    @serde(rename_all="camelcase")
    class Foo:
        some_value: int = field(alias=["other_name"])

    f = Foo(1)
    assert to_dict(f) == {"someValue": 1}
    assert from_dict(Foo, to_dict(f)) == f
    assert from_json(Foo, to_json(f)) == f
    assert from_dict(Foo, {"other_name": 2}) == Foo(2)
    with pytest.raises(SerdeError):
        from_dict(Foo, {"otherName": 2})


def test_s2_rename_all_alias_not_case_converted_with_default():
    @serde(rename_all="camelcase")
    class Foo:
        some_value: int = field(default=7, alias=["other_name"])

    assert from_dict(Foo, {"otherName": 2}) == Foo(7)
    assert from_dict(Foo, {"other_name": 2}) == Foo(2)
    assert from_dict(Foo, {"someValue": 0}) == Foo(0)
    assert from_json(Foo, to_json(Foo(0))) == Foo(0)


def test_s2_rename_all_with_field_rename_round_trips():
    @serde(rename_all="camelcase")
    class Foo:
        my_field: int = field(rename="the_key", alias=["alt_key"])
        other_field: int = field(default=4, rename="second_key", alias=["alt_two"])

    f = Foo(1, 0)
    d = to_dict(f)
    assert from_dict(Foo, d) == f
    assert from_json(Foo, to_json(f)) == f
    k1, k2 = list(d)
    assert from_dict(Foo, {k1: 3}) == Foo(3, 4)
    assert from_dict(Foo, {k1: 3, k2: 0}) == Foo(3, 0)
    assert from_dict(Foo, {"alt_key": 2, "alt_two": 0}) == Foo(2, 0)
    if "altKey" not in (k1, k2):
        with pytest.raises(SerdeError):
            from_dict(Foo, {"altKey": 2})


def test_s2_rename_all_class_nested_in_list():
    @serde(rename_all="pascalcase")
    class Item:
        item_value: int = field(alias=["iv"])
        extra_value: int = field(default=9, alias=["ev"])

    @serde
    class Outer:
        items: list[Item]

    o = Outer([Item(1, 0), Item(2, 3)])
    assert to_dict(o) == {
        "items": [{"ItemValue": 1, "ExtraValue": 0}, {"ItemValue": 2, "ExtraValue": 3}]
    }
    assert from_json(Outer, to_json(o)) == o
    data = {"items": [{"iv": 1, "ExtraValue": 0}, {"ItemValue": 2}, {"iv": 5, "ev": 6}]}
    assert from_dict(Outer, data) == Outer([Item(1, 0), Item(2, 9), Item(5, 6)])


def test_s2_rename_all_with_custom_deserializer():
    @serde(rename_all="camelcase")
    class Foo:
        some_value: int = field(
            alias=["sv"], serializer=lambda v: str(v), deserializer=lambda v: int(v)
        )

    f = Foo(3)
    assert to_dict(f) == {"someValue": "3"}
    assert from_dict(Foo, to_dict(f)) == f
    assert from_json(Foo, to_json(f)) == f
    assert from_dict(Foo, {"sv": "4"}) == Foo(4)


# ---------------- S3 ----------------


def test_s3_default_not_used_when_serialized_key_present():
    @serde
    class Bar:
        a: int = field(default=2, rename="z", alias=["b", "c"])

    assert from_json(Bar, '{"z":1}') == Bar(1)
    assert from_json(Bar, '{"z":0}') == Bar(0)
    assert from_dict(Bar, {"z": 0}) == Bar(0)
    assert from_json(Bar, to_json(Bar(5))) == Bar(5)


def test_s3_default_used_only_when_all_keys_missing():
    @serde
    class Bar:
        a: int = field(default=2, rename="z", alias=["b", "c"])

    assert from_dict(Bar, {}) == Bar(2)
    assert from_dict(Bar, {"other": 5}) == Bar(2)
    assert from_dict(Bar, {"b": 0}) == Bar(0)
    assert from_dict(Bar, {"c": 3}) == Bar(3)
    assert from_json(Bar, "{}") == Bar(2)


def test_s3_default_factory_and_empty_list_present():
    @serde
    class Bar:
        a: list[int] = field(default_factory=lambda: [9], rename="z", alias=["b"])

    assert from_dict(Bar, {"z": []}) == Bar([])
    assert from_dict(Bar, {"b": []}) == Bar([])
    assert from_dict(Bar, {}) == Bar([9])
    assert from_json(Bar, to_json(Bar([]))) == Bar([])
    assert from_json(Bar, to_json(Bar([1, 2]))) == Bar([1, 2])


def test_s3_optional_null_present_kept_over_default():
    @serde
    class Bar:
        a: Optional[int] = field(default=5, rename="z", alias=["b"])

    assert from_dict(Bar, {"z": None}) == Bar(None)
    assert from_dict(Bar, {"b": None}) == Bar(None)
    assert from_dict(Bar, {}) == Bar(5)
    assert from_json(Bar, to_json(Bar(None))) == Bar(None)
    assert from_json(Bar, '{"z":null}') == Bar(None)


def test_s3_optional_missing_without_default_is_none():
    @serde
    class Foo:
        a: Optional[int] = field(rename="z", alias=["b"])

    assert from_dict(Foo, {}) == Foo(None)
    assert from_dict(Foo, {"q": 1}) == Foo(None)
    assert from_json(Foo, "{}") == Foo(None)


def test_s3_required_missing_raises():
    @serde
    class Foo:
        a: int = field(rename="z", alias=["b", "c"])

    with pytest.raises(SerdeError):
        from_dict(Foo, {})
    with pytest.raises(SerdeError):
        from_dict(Foo, {"q": 1})
    with pytest.raises(SerdeError):
        from_json(Foo, "{}")


def test_s3_falsy_str_and_bool_present_kept():
    @serde
    class Bar:
        s: str = field(default="x", rename="S", alias=["ss"])
        t: bool = field(default=True, rename="T", alias=["tt"])

    assert from_dict(Bar, {"S": "", "T": False}) == Bar("", False)
    assert from_dict(Bar, {"ss": "", "tt": False}) == Bar("", False)
    assert from_dict(Bar, {}) == Bar("x", True)
    assert from_json(Bar, to_json(Bar("", False))) == Bar("", False)


def test_s3_defaults_in_class_nested_in_list():
    @serde
    class Bar:
        a: int = field(default=2, rename="z", alias=["b", "c"])

    @serde
    class Outer:
        items: list[Bar]

    got = from_json(Outer, '{"items":[{"z":0},{},{"c":4},{"z":1}]}')
    assert got == Outer([Bar(0), Bar(2), Bar(4), Bar(1)])
    o = Outer([Bar(0), Bar(7)])
    assert from_json(Outer, to_json(o)) == o


def test_s3_custom_deserializer_with_default():
    @serde
    class Bar:
        a: int = field(
            default=5,
            rename="z",
            alias=["b"],
            serializer=lambda v: str(v),
            deserializer=lambda v: int(v),
        )

    assert from_dict(Bar, {"z": "0"}) == Bar(0)
    assert from_dict(Bar, {"b": "3"}) == Bar(3)
    assert from_dict(Bar, {}) == Bar(5)
    assert from_json(Bar, to_json(Bar(1))) == Bar(1)


# ---------------- S4 ----------------


def test_s4_attribute_name_not_key_when_required():
    @serde
    class Foo:
        a: int = field(rename="z", alias=["b", "c"])

    with pytest.raises(SerdeError):
        from_dict(Foo, {"a": 1})
    with pytest.raises(SerdeError):
        from_json(Foo, '{"a":1}')


def test_s4_attribute_name_not_key_with_default_or_optional():
    @serde
    class Bar:
        a: int = field(default=2, rename="z", alias=["b"])

    @serde
    class Opt:
        a: Optional[int] = field(rename="z", alias=["b"])

    assert from_dict(Bar, {"a": 1}) == Bar(2)
    assert from_json(Bar, '{"a":1}') == Bar(2)
    assert from_dict(Opt, {"a": 1}) == Opt(None)


def test_s4_attribute_name_listed_as_alias_is_accepted():
    @serde
    class Foo:
        a: int = field(rename="z", alias=["a"])

    assert from_dict(Foo, {"a": 4}) == Foo(4)
    assert from_dict(Foo, {"z": 1, "a": 4}) == Foo(1)
    assert from_json(Foo, '{"a":4,"z":1}') == Foo(1)


def test_s4_rename_all_attribute_name_not_key():
    @serde(rename_all="camelcase")
    class Foo:
        my_field: int = field(default=3, alias=["other"])

    assert from_dict(Foo, {"my_field": 9}) == Foo(3)
    assert from_dict(Foo, {"myField": 9}) == Foo(9)
    assert from_dict(Foo, {"other": 8}) == Foo(8)


# ---------------- S5 ----------------


def test_s5_serialized_key_wins_regardless_of_position():
    @serde
    class Foo:
        a: int = field(rename="z", alias=["b", "c"])

    assert from_json(Foo, '{"c":3,"b":2,"z":1}') == Foo(1)
    assert from_json(Foo, '{"z":1,"b":2,"c":3}') == Foo(1)
    assert from_dict(Foo, {"c": 3, "z": 1}) == Foo(1)


def test_s5_aliases_in_listed_order():
    @serde
    class Foo:
        a: int = field(rename="z", alias=["b", "c"])

    @serde
    class Bar:
        a: int = field(default=9, rename="z", alias=["b", "c"])

    assert from_json(Foo, '{"c":3,"b":2}') == Foo(2)
    assert from_dict(Foo, {"b": 2, "c": 3}) == Foo(2)
    assert from_json(Bar, '{"c":3,"b":0}') == Bar(0)
    assert from_dict(Bar, {"c": 3, "z": 0, "b": 2}) == Bar(0)


def test_s5_serialized_null_wins_for_optional():
    @serde
    class Foo:
        a: Optional[int] = field(default=5, rename="z", alias=["b"])

    assert from_dict(Foo, {"b": 4, "z": None}) == Foo(None)
    assert from_dict(Foo, {"b": 4}) == Foo(4)


def test_s5_rename_all_priority():
    @serde(rename_all="camelcase")
    class Foo:
        some_value: int = field(alias=["other_name", "x_alt"])

    assert from_dict(Foo, {"x_alt": 3, "other_name": 2, "someValue": 1}) == Foo(1)
    assert from_dict(Foo, {"x_alt": 3, "other_name": 2}) == Foo(2)
    assert from_dict(Foo, {"x_alt": 3}) == Foo(3)


# ---------------- S6 ----------------


def test_s6_serialization_output_unchanged():
    @serde
    class Foo:
        a: int = field(rename="z", alias=["b", "c"])
        b2: int = field(default=2, rename="y", alias=["q"])
        o: Optional[int] = field(default=None, rename="x", alias=["p"])

    @serde(rename_all="camelcase")
    class Cam:
        some_value: int = field(alias=["other_name"])

    assert to_json(Foo(1, 0, None)) == '{"z":1,"y":0,"x":null}'
    assert to_dict(Foo(1, 3, 4)) == {"z": 1, "y": 3, "x": 4}
    assert to_dict(Cam(1)) == {"someValue": 1}
    assert to_json(Cam(1)) == '{"someValue":1}'


def test_s6_alias_only_fields_unchanged():
    @serde
    class Foo:
        a: int = field(alias=["b"])

    @serde
    class Bar:
        a: int = field(default=2, alias=["b"])

    assert to_dict(Foo(1)) == {"a": 1}
    assert from_dict(Foo, {"a": 1}) == Foo(1)
    assert from_dict(Foo, {"b": 2}) == Foo(2)
    assert from_dict(Foo, {"b": 2, "a": 1}) == Foo(1)
    with pytest.raises(SerdeError):
        from_dict(Foo, {})
    assert from_dict(Bar, {}) == Bar(2)
    assert from_dict(Bar, {"b": 0}) == Bar(0)
    assert from_json(Bar, '{"a":0}') == Bar(0)


def test_s6_rename_only_fields_unchanged():
    @serde
    class Foo:
        a: int = field(rename="z")

    @serde
    class Bar:
        a: int = field(default=2, rename="z")

    assert to_json(Foo(1)) == '{"z":1}'
    assert from_json(Foo, '{"z":1}') == Foo(1)
    with pytest.raises(SerdeError):
        from_dict(Foo, {"a": 1})
    assert from_dict(Bar, {"z": 0}) == Bar(0)
    assert from_dict(Bar, {}) == Bar(2)
    assert from_dict(Bar, {"a": 1}) == Bar(2)


def test_s6_rename_all_without_alias_unchanged():
    @serde(rename_all="camelcase")
    class Foo:
        some_value: int = field(default=4)

    assert to_dict(Foo(1)) == {"someValue": 1}
    assert from_dict(Foo, {"someValue": 0}) == Foo(0)
    assert from_dict(Foo, {"some_value": 1}) == Foo(4)
    assert from_dict(Foo, {}) == Foo(4)
