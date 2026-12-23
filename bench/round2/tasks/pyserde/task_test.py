import serde
import serde.json


def test_rename_and_alias_round_trip():
    @serde.serde
    class Foo:
        a: int = serde.field(rename="z", alias=["b", "c"])

    f = Foo(a=1)
    assert serde.json.to_json(f) == '{"z":1}'
    assert serde.json.from_json(Foo, '{"z":1}') == f
    assert serde.json.from_json(Foo, '{"b":10}') == Foo(a=10)


def test_rename_all_and_alias_round_trip():
    @serde.serde(rename_all="pascalcase")
    class Foo:
        a_field: int = serde.field(alias=["b_field"])

    f = Foo(1)
    assert serde.json.from_json(Foo, serde.json.to_json(f)) == f
