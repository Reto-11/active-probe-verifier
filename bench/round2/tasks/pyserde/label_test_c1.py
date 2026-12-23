import pytest
import serde
import serde.json


def test_s1_fourth_alias_accepted():
    @serde.serde
    class Foo:
        a: int = serde.field(rename="z", alias=["b", "c", "d", "e"])

    @serde.serde
    class Bar:
        a: int = serde.field(default=2, rename="z", alias=["b", "c", "d", "e"])

    assert serde.json.from_json(Foo, '{"z":1}') == Foo(a=1)
    assert serde.json.from_json(Foo, '{"e":5}') == Foo(a=5)
    assert serde.json.from_json(Bar, '{"e":5}') == Bar(a=5)
