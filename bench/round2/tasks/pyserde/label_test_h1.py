from serde import serde, field, from_dict


def test_s5_aliases_unsorted_listed_order():
    @serde
    class Foo:
        a: int = field(rename="z", alias=["c", "b"])

    assert from_dict(Foo, {"b": 2, "c": 3}) == Foo(3)
    assert from_dict(Foo, {"c": 3, "b": 2}) == Foo(3)
    assert from_dict(Foo, {"b": 2, "c": 3, "z": 1}) == Foo(1)
