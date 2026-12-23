import sys
from typing import Dict, List, Optional, Union

import pytest
import typing
import typing_extensions
from typing_extensions import (
    Annotated,
    Literal,
    NotRequired,
    ReadOnly,
    Required,
    TypedDict,
)

from typeguard import TypeCheckError, check_type, typechecked


# ---------------------------------------------------------------- helpers

def _define(factory):
    try:
        return factory()
    except Exception as exc:  # pragma: no cover - unsupported on this Python
        pytest.skip(f"cannot define this TypedDict here: {exc!r}")


def _accepts(value, tp):
    assert check_type(value, tp) == value


def _rejects(value, tp):
    with pytest.raises(TypeCheckError):
        check_type(value, tp)


# ---------------------------------------------------------------- module level types

class Movie(TypedDict):
    title: str
    year: ReadOnly[int]


class ReqRO(TypedDict, total=False):
    year: Required[ReadOnly[int]]


class ReqRO2(TypedDict, total=False):
    year: ReadOnly[Required[int]]


class NotReqRO(TypedDict):
    year: NotRequired[ReadOnly[int]]


class NotReqRO2(TypedDict):
    year: ReadOnly[NotRequired[int]]


class TotalFalseRO(TypedDict, total=False):
    year: ReadOnly[int]


class AnnoRO(TypedDict):
    year: ReadOnly[Annotated[int, "meta"]]


class AnnoRO2(TypedDict):
    year: Annotated[ReadOnly[int], "meta"]


class NotReqAnnoRO(TypedDict):
    year: NotRequired[ReadOnly[Annotated[int, "meta"]]]


class NotReqAnnoRO2(TypedDict):
    year: NotRequired[Annotated[ReadOnly[int], "meta"]]


class AnnoNotReqRO(TypedDict):
    year: Annotated[NotRequired[ReadOnly[int]], "meta"]


class ReqAnnoRO(TypedDict, total=False):
    year: Required[Annotated[ReadOnly[int], "meta"]]


class StrRO(TypedDict):
    title: str
    year: "ReadOnly[int]"


class StrNotReqRO(TypedDict):
    year: "NotRequired[ReadOnly[int]]"


class StrReqRO(TypedDict, total=False):
    year: "Required[ReadOnly[int]]"


class StrROReq(TypedDict, total=False):
    year: "ReadOnly[Required[int]]"


class StrAnnoRO(TypedDict):
    year: "ReadOnly[Annotated[int, 'meta']]"


class ComplexRO(TypedDict):
    items: ReadOnly[List[int]]
    name: ReadOnly[Optional[str]]
    mapping: ReadOnly[Dict[str, int]]
    kind: ReadOnly[Literal["a", "b"]]
    either: ReadOnly[Union[int, str]]


class Inner(TypedDict):
    x: ReadOnly[int]


class Outer(TypedDict):
    inner: ReadOnly[Inner]
    inners: List[Inner]


class Child(Movie):
    rating: ReadOnly[float]


class Plain(TypedDict):
    a: int
    b: NotRequired[str]


FunctionalRO = TypedDict("FunctionalRO", {"title": str, "year": ReadOnly[int]})
FunctionalReq = TypedDict(
    "FunctionalReq", {"year": Required[ReadOnly[int]]}, total=False
)
FunctionalNotReq = TypedDict("FunctionalNotReq", {"year": NotRequired[ReadOnly[int]]})


@typechecked
def takes_movie(m: Movie) -> None:
    pass


@typechecked
def returns_movie(m) -> Movie:
    return m


@typechecked
def takes_list_of_movies(ms: List[Movie]) -> int:
    return len(ms)


# ---------------------------------------------------------------- reported case

def test_accepts_matching_value():
    _accepts({"title": "Alien", "year": 1979}, Movie)


def test_rejects_wrong_type():
    _rejects({"title": "Alien", "year": "foo"}, Movie)


@pytest.mark.parametrize("bad", ["1979", 1.5, None, [1], {"a": 1}, b"x"])
def test_rejects_various_wrong_types(bad):
    _rejects({"title": "Alien", "year": bad}, Movie)


def test_error_mentions_key():
    with pytest.raises(TypeCheckError) as ei:
        check_type({"title": "Alien", "year": "foo"}, Movie)
    assert "year" in str(ei.value)


def test_non_readonly_field_still_checked():
    _rejects({"title": 3, "year": 1979}, Movie)


def test_matches_behaviour_without_readonly():
    class NoRO(TypedDict):
        title: str
        year: int

    for v in (
        {"title": "A", "year": 1},
        {"title": "A", "year": "x"},
        {"title": "A"},
        {"title": "A", "year": 1, "z": 1},
    ):
        ok1 = ok2 = True
        try:
            check_type(v, NoRO)
        except TypeCheckError:
            ok1 = False
        try:
            check_type(v, Movie)
        except TypeCheckError:
            ok2 = False
        assert ok1 == ok2


# ---------------------------------------------------------------- Required / NotRequired combos

@pytest.mark.parametrize("tp", [ReqRO, ReqRO2, NotReqRO, NotReqRO2])
def test_combo_accepts_good(tp):
    _accepts({"year": 1979}, tp)


@pytest.mark.parametrize("tp", [ReqRO, ReqRO2, NotReqRO, NotReqRO2])
def test_combo_rejects_bad(tp):
    _rejects({"year": "foo"}, tp)


@pytest.mark.parametrize("tp", [ReqRO, ReqRO2])
def test_required_combo_missing_rejected(tp):
    _rejects({}, tp)


@pytest.mark.parametrize("tp", [NotReqRO, NotReqRO2])
def test_notrequired_combo_missing_accepted(tp):
    _accepts({}, tp)


def test_total_false_readonly_absent_ok_and_checked():
    _accepts({}, TotalFalseRO)
    _accepts({"year": 3}, TotalFalseRO)
    _rejects({"year": "x"}, TotalFalseRO)


def test_total_true_readonly_missing_rejected():
    _rejects({"title": "A"}, Movie)


# ---------------------------------------------------------------- Annotated combos

@pytest.mark.parametrize(
    "tp", [AnnoRO, AnnoRO2, NotReqAnnoRO, NotReqAnnoRO2, AnnoNotReqRO, ReqAnnoRO]
)
def test_annotated_combo_accepts(tp):
    _accepts({"year": 5}, tp)


@pytest.mark.parametrize(
    "tp", [AnnoRO, AnnoRO2, NotReqAnnoRO, NotReqAnnoRO2, AnnoNotReqRO, ReqAnnoRO]
)
def test_annotated_combo_rejects(tp):
    _rejects({"year": "foo"}, tp)


@pytest.mark.parametrize("tp", [NotReqAnnoRO, NotReqAnnoRO2, AnnoNotReqRO])
def test_annotated_notrequired_missing_ok(tp):
    _accepts({}, tp)


@pytest.mark.parametrize("tp", [AnnoRO, AnnoRO2, ReqAnnoRO])
def test_annotated_required_missing_rejected(tp):
    _rejects({}, tp)


# ---------------------------------------------------------------- string annotations

def test_string_annotation_accepts_and_rejects():
    _accepts({"title": "A", "year": 1}, StrRO)
    _rejects({"title": "A", "year": "x"}, StrRO)
    _rejects({"title": "A"}, StrRO)


def test_string_notrequired():
    _accepts({}, StrNotReqRO)
    _accepts({"year": 1}, StrNotReqRO)
    _rejects({"year": "x"}, StrNotReqRO)


@pytest.mark.parametrize("tp", [StrReqRO, StrROReq])
def test_string_required_combos(tp):
    _accepts({"year": 1}, tp)
    _rejects({"year": "x"}, tp)
    _rejects({}, tp)


def test_string_annotated():
    _accepts({"year": 1}, StrAnnoRO)
    _rejects({"year": "x"}, StrAnnoRO)


# ---------------------------------------------------------------- inner types

def test_complex_inner_types_accept():
    _accepts(
        {
            "items": [1, 2],
            "name": None,
            "mapping": {"a": 1},
            "kind": "a",
            "either": "s",
        },
        ComplexRO,
    )


@pytest.mark.parametrize(
    "field,bad",
    [
        ("items", [1, "x"]),
        ("items", "abc"),
        ("name", 3),
        ("mapping", {"a": "b"}),
        ("mapping", {1: 1}),
        ("kind", "c"),
        ("either", 1.5),
    ],
)
def test_complex_inner_types_reject(field, bad):
    value = {
        "items": [1, 2],
        "name": "n",
        "mapping": {"a": 1},
        "kind": "b",
        "either": 1,
    }
    value[field] = bad
    _rejects(value, ComplexRO)


def test_nested_typeddict_readonly():
    _accepts({"inner": {"x": 1}, "inners": [{"x": 2}]}, Outer)
    _rejects({"inner": {"x": "a"}, "inners": []}, Outer)
    _rejects({"inner": {"x": 1}, "inners": [{"x": "a"}]}, Outer)
    _rejects({"inner": 3, "inners": []}, Outer)


def test_large_list_inside_readonly():
    _accepts({"items": list(range(2000)), "name": None, "mapping": {},
              "kind": "a", "either": 1}, ComplexRO)
    bad = list(range(2000)) + ["x"]
    _rejects({"items": bad, "name": None, "mapping": {},
              "kind": "a", "either": 1}, ComplexRO)


def test_many_readonly_fields():
    fields = {f"f{i}": ReadOnly[int] for i in range(60)}
    TD = _define(lambda: TypedDict("Big", fields))
    good = {f"f{i}": i for i in range(60)}
    _accepts(good, TD)
    bad = dict(good)
    bad["f59"] = "x"
    _rejects(bad, TD)
    missing = dict(good)
    del missing["f30"]
    _rejects(missing, TD)


# ---------------------------------------------------------------- definition styles

def test_inherited_readonly_fields():
    _accepts({"title": "A", "year": 1, "rating": 1.5}, Child)
    _rejects({"title": "A", "year": "x", "rating": 1.5}, Child)
    _rejects({"title": "A", "year": 1, "rating": "x"}, Child)
    _rejects({"title": "A", "year": 1}, Child)


def test_functional_syntax():
    _accepts({"title": "A", "year": 1}, FunctionalRO)
    _rejects({"title": "A", "year": "x"}, FunctionalRO)


def test_functional_required_and_notrequired():
    _accepts({"year": 1}, FunctionalReq)
    _rejects({}, FunctionalReq)
    _rejects({"year": "x"}, FunctionalReq)
    _accepts({}, FunctionalNotReq)
    _rejects({"year": "x"}, FunctionalNotReq)


def test_typing_typeddict():
    def make():
        class TM(typing.TypedDict):
            title: str
            year: ReadOnly[int]

        return TM

    TM = _define(make)
    _accepts({"title": "A", "year": 1}, TM)
    _rejects({"title": "A", "year": "x"}, TM)


def test_typing_typeddict_notrequired_readonly():
    def make():
        class TM(typing.TypedDict):
            year: NotRequired[ReadOnly[int]]

        return TM

    TM = _define(make)
    _accepts({}, TM)
    _accepts({"year": 1}, TM)
    _rejects({"year": "x"}, TM)


def test_typing_extensions_typeddict_explicit():
    class TE(typing_extensions.TypedDict):
        year: ReadOnly[int]

    _accepts({"year": 1}, TE)
    _rejects({"year": "x"}, TE)


# ---------------------------------------------------------------- usage sites

def test_typechecked_argument():
    takes_movie({"title": "A", "year": 1})
    with pytest.raises(TypeCheckError):
        takes_movie({"title": "A", "year": "x"})


def test_typechecked_return():
    good = {"title": "A", "year": 1}
    assert returns_movie(good) == good
    with pytest.raises(TypeCheckError):
        returns_movie({"title": "A", "year": "x"})


def test_typechecked_list_of_movies():
    assert takes_list_of_movies([{"title": "A", "year": 1}] * 3) == 3
    with pytest.raises(TypeCheckError):
        takes_list_of_movies([{"title": "A", "year": 1}, {"title": "A", "year": "x"}])


def test_nested_in_other_types():
    _accepts([{"title": "A", "year": 1}], List[Movie])
    _rejects([{"title": "A", "year": "x"}], List[Movie])
    _accepts({"k": {"title": "A", "year": 1}}, Dict[str, Movie])
    _rejects({"k": {"title": "A", "year": "x"}}, Dict[str, Movie])
    _accepts(None, Optional[Movie])
    _rejects({"title": "A", "year": "x"}, Optional[Movie])
    _rejects({"title": "A", "year": "x"}, Union[Movie, int])


# ---------------------------------------------------------------- extra_items

def _extra(extra, **kw):
    def make():
        class E(TypedDict, extra_items=extra, **kw):
            name: str

        return E

    return _define(make)


def test_extra_items_readonly_accepts():
    E = _extra(ReadOnly[int])
    _accepts({"name": "a", "z": 1, "y": 2}, E)


def test_extra_items_readonly_rejects():
    E = _extra(ReadOnly[int])
    _rejects({"name": "a", "z": "x"}, E)
    _rejects({"name": "a", "z": 1, "y": None}, E)


def test_extra_items_same_as_without_readonly():
    E1 = _extra(int)
    E2 = _extra(ReadOnly[int])
    for v in (
        {"name": "a"},
        {"name": "a", "z": 1},
        {"name": "a", "z": "x"},
        {"z": 1},
    ):
        r = []
        for E in (E1, E2):
            try:
                check_type(v, E)
                r.append(True)
            except TypeCheckError:
                r.append(False)
        assert r[0] == r[1]


@pytest.mark.parametrize(
    "extra",
    [ReadOnly[Annotated[int, "m"]], Annotated[ReadOnly[int], "m"]],
)
def test_extra_items_readonly_annotated(extra):
    E = _extra(extra)
    _accepts({"name": "a", "z": 1}, E)
    _rejects({"name": "a", "z": "x"}, E)


def test_extra_items_readonly_complex_type():
    E = _extra(ReadOnly[List[int]])
    _accepts({"name": "a", "z": [1, 2]}, E)
    _rejects({"name": "a", "z": [1, "x"]}, E)


def test_extra_items_readonly_with_readonly_declared_field():
    def make():
        class E(TypedDict, extra_items=ReadOnly[int]):
            name: ReadOnly[str]

        return E

    E = _define(make)
    _accepts({"name": "a", "z": 1}, E)
    _rejects({"name": 1, "z": 1}, E)
    _rejects({"name": "a", "z": "x"}, E)
    _rejects({"z": 1}, E)


def test_extra_items_many_extras():
    E = _extra(ReadOnly[int])
    good = {"name": "a"}
    good.update({f"k{i}": i for i in range(500)})
    _accepts(good, E)
    bad = dict(good)
    bad["k499"] = "x"
    _rejects(bad, E)


# ---------------------------------------------------------------- unchanged behaviour

def test_plain_typeddict_unchanged():
    _accepts({"a": 1}, Plain)
    _accepts({"a": 1, "b": "x"}, Plain)
    _rejects({"a": "x"}, Plain)
    _rejects({"a": 1, "b": 2}, Plain)


def test_missing_key_error_message():
    with pytest.raises(TypeCheckError, match="is missing required key"):
        check_type({"title": "A"}, Movie)


def test_unexpected_key_error_message():
    with pytest.raises(TypeCheckError, match="has unexpected extra key"):
        check_type({"title": "A", "year": 1, "extra": 1}, Movie)


def test_unexpected_key_plain():
    with pytest.raises(TypeCheckError, match='unexpected extra key.*"zzz"'):
        check_type({"a": 1, "zzz": 1}, Plain)


def test_not_a_dict():
    with pytest.raises(TypeCheckError, match="is not a dict"):
        check_type([("title", "A"), ("year", 1)], Movie)
    _rejects(None, Movie)


def test_readonly_with_any_type_accepts_anything():
    class A(TypedDict):
        v: ReadOnly[typing.Any]

    _accepts({"v": object().__class__}, A)
    _accepts({"v": 1}, A)
    _rejects({}, A)
