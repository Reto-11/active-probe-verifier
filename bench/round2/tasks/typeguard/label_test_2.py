import sys
import typing
from typing import Annotated, Dict, List, Literal, Optional

import pytest
from typing_extensions import NotRequired, ReadOnly, Required, TypedDict

from typeguard import TypeCheckError, check_type, typechecked


class Movie(TypedDict):
    title: str
    year: ReadOnly[int]


class Rich(TypedDict):
    items: ReadOnly[List[int]]
    kind: ReadOnly[Literal['a', 'b']]
    opt: ReadOnly[Optional[int]]


class Inner(TypedDict):
    n: ReadOnly[int]


class Outer(TypedDict):
    inner: ReadOnly[Inner]


class Base(TypedDict):
    year: ReadOnly[int]


class Child(Base):
    title: ReadOnly[str]


FuncTD = TypedDict('FuncTD', {'year': ReadOnly[int], 'opt': NotRequired[ReadOnly[str]]})


class Combos(TypedDict):
    a: ReadOnly[NotRequired[int]]
    b: NotRequired[ReadOnly[int]]
    c: Annotated[ReadOnly[int], 'm']
    d: ReadOnly[Annotated[int, 'm']]
    e: Annotated[NotRequired[ReadOnly[int]], 'm']
    f: ReadOnly[Required[int]]
    g: NotRequired[Annotated[ReadOnly[int], 'm']]


class TotalFalse(TypedDict, total=False):
    x: ReadOnly[int]
    y: ReadOnly[Required[int]]
    z: Required[ReadOnly[int]]
    w: Annotated[Required[ReadOnly[int]], 'm']


class StrTD(TypedDict):
    a: 'ReadOnly[int]'
    b: 'NotRequired[ReadOnly[int]]'
    c: "Annotated[ReadOnly[int], 'm']"
    d: 'ReadOnly[NotRequired[int]]'


class StrTotalFalse(TypedDict, total=False):
    x: 'ReadOnly[int]'
    y: 'ReadOnly[Required[int]]'
    z: 'Required[ReadOnly[int]]'


class Ext(TypedDict, extra_items=ReadOnly[int]):
    title: str


class ExtAnn(TypedDict, extra_items=Annotated[ReadOnly[int], 'm']):
    title: str


class ExtAnnInner(TypedDict, extra_items=ReadOnly[Annotated[int, 'm']]):
    title: str


class ExtWithField(TypedDict, extra_items=ReadOnly[str]):
    year: ReadOnly[int]


class Plain(TypedDict):
    a: int
    b: NotRequired[str]


class PlainExt(TypedDict, extra_items=int):
    a: int


@typechecked
def movie_year(m: Movie) -> int:
    return m['year']


@typechecked
def make_movie(year: object) -> Movie:
    return {'title': 'x', 'year': year}


def test_s1_basic_reject_and_accept():
    with pytest.raises(TypeCheckError):
        check_type({'title': 'Alien', 'year': 'foo'}, Movie)
    with pytest.raises(TypeCheckError):
        check_type({'title': 'Alien', 'year': None}, Movie)
    v = {'title': 'Alien', 'year': 1979}
    assert check_type(v, Movie) == v


def test_s1_generic_inner_types():
    good = {'items': [1], 'kind': 'b', 'opt': None}
    assert check_type(good, Rich) == good
    with pytest.raises(TypeCheckError):
        check_type({'items': ['x'], 'kind': 'a', 'opt': None}, Rich)
    with pytest.raises(TypeCheckError):
        check_type({'items': 5, 'kind': 'a', 'opt': None}, Rich)
    with pytest.raises(TypeCheckError):
        check_type({'items': [1], 'kind': 'c', 'opt': None}, Rich)
    with pytest.raises(TypeCheckError):
        check_type({'items': [1], 'kind': 'a', 'opt': 'x'}, Rich)
    check_type({'items': [1], 'kind': 'a', 'opt': 3}, Rich)


def test_s1_nested_typeddict_field():
    check_type({'inner': {'n': 1}}, Outer)
    with pytest.raises(TypeCheckError):
        check_type({'inner': {'n': 'x'}}, Outer)
    with pytest.raises(TypeCheckError):
        check_type({'inner': 5}, Outer)


def test_s1_inherited_fields():
    check_type({'year': 1, 'title': 't'}, Child)
    with pytest.raises(TypeCheckError):
        check_type({'year': 'x', 'title': 't'}, Child)
    with pytest.raises(TypeCheckError):
        check_type({'year': 1, 'title': 2}, Child)


def test_s1_functional_syntax():
    check_type({'year': 1}, FuncTD)
    check_type({'year': 1, 'opt': 's'}, FuncTD)
    with pytest.raises(TypeCheckError):
        check_type({'year': 'x'}, FuncTD)
    with pytest.raises(TypeCheckError):
        check_type({'year': 1, 'opt': 2}, FuncTD)


def test_s1_nested_in_containers():
    bad = {'title': 'a', 'year': 'x'}
    good = {'title': 'a', 'year': 1}
    with pytest.raises(TypeCheckError):
        check_type([bad], List[Movie])
    with pytest.raises(TypeCheckError):
        check_type({'k': bad}, Dict[str, Movie])
    with pytest.raises(TypeCheckError):
        check_type(bad, Optional[Movie])
    check_type([good], List[Movie])
    check_type({'k': good}, Dict[str, Movie])
    check_type(None, Optional[Movie])


def test_s1_typechecked_argument():
    assert movie_year({'title': 'a', 'year': 5}) == 5
    with pytest.raises(TypeCheckError):
        movie_year({'title': 'a', 'year': 'x'})


def test_s1_typechecked_return():
    assert make_movie(3) == {'title': 'x', 'year': 3}
    with pytest.raises(TypeCheckError):
        make_movie('bad')


def test_s1_repeated_checks():
    bad = {'title': 'Alien', 'year': 'foo'}
    for _ in range(3):
        with pytest.raises(TypeCheckError):
            check_type(bad, Movie)
    check_type({'title': 'Alien', 'year': 1}, Movie)
    with pytest.raises(TypeCheckError):
        check_type(bad, Movie)


def test_s1_typing_typeddict():
    if sys.version_info < (3, 13):
        pytest.skip('typing.ReadOnly requires 3.13')

    class TM(typing.TypedDict):
        year: typing.ReadOnly[int]
        opt: typing.NotRequired[typing.ReadOnly[str]]

    check_type({'year': 1}, TM)
    check_type({'year': 1, 'opt': 's'}, TM)
    with pytest.raises(TypeCheckError):
        check_type({'year': 'x'}, TM)
    with pytest.raises(TypeCheckError):
        check_type({'year': 1, 'opt': 2}, TM)
    with pytest.raises(TypeCheckError):
        check_type({}, TM)

    F = typing.TypedDict('F', {'year': typing.ReadOnly[int]})
    check_type({'year': 1}, F)
    with pytest.raises(TypeCheckError):
        check_type({'year': 'x'}, F)


COMBO_BASE = {'c': 1, 'd': 1, 'f': 1}


def test_s2_combos_accept_valid():
    check_type(dict(COMBO_BASE), Combos)
    full = dict(COMBO_BASE, a=1, b=2, e=3, g=4)
    assert check_type(full, Combos) == full


@pytest.mark.parametrize('field', ['a', 'b', 'c', 'd', 'e', 'f', 'g'])
def test_s2_combos_reject_wrong_value(field):
    value = dict(COMBO_BASE)
    value[field] = 'wrong'
    with pytest.raises(TypeCheckError):
        check_type(value, Combos)


def test_s2_total_false_combos_reject_wrong_value():
    for field in ['x', 'y', 'z', 'w']:
        value = {'y': 1, 'z': 1, 'w': 1, 'x': 1}
        value[field] = 'wrong'
        with pytest.raises(TypeCheckError):
            check_type(value, TotalFalse)


@pytest.mark.parametrize('field', ['a', 'b', 'e', 'g'])
def test_s3_notrequired_combos_may_be_absent(field):
    value = dict(COMBO_BASE, a=1, b=1, e=1, g=1)
    del value[field]
    check_type(value, Combos)


@pytest.mark.parametrize('field', ['c', 'd', 'f'])
def test_s3_required_combos_must_be_present(field):
    value = dict(COMBO_BASE)
    del value[field]
    with pytest.raises(TypeCheckError):
        check_type(value, Combos)


def test_s3_total_false_readonly_absent_ok():
    check_type({'y': 1, 'z': 1, 'w': 1}, TotalFalse)
    check_type({'y': 1, 'z': 1, 'w': 1, 'x': 2}, TotalFalse)


@pytest.mark.parametrize('field', ['y', 'z', 'w'])
def test_s3_total_false_required_readonly_missing(field):
    value = {'y': 1, 'z': 1, 'w': 1}
    del value[field]
    with pytest.raises(TypeCheckError):
        check_type(value, TotalFalse)


def test_s3_total_true_readonly_missing():
    with pytest.raises(TypeCheckError):
        check_type({'title': 'a'}, Movie)
    with pytest.raises(TypeCheckError):
        check_type({}, Base)


@pytest.mark.parametrize('field', ['a', 'b', 'c', 'd'])
def test_s4_string_annotation_rejects_wrong_value(field):
    value = {'a': 1, 'b': 1, 'c': 1, 'd': 1}
    value[field] = 'wrong'
    with pytest.raises(TypeCheckError):
        check_type(value, StrTD)


def test_s4_string_annotation_presence():
    check_type({'a': 1, 'b': 1, 'c': 1, 'd': 1}, StrTD)
    check_type({'a': 1, 'c': 1}, StrTD)
    with pytest.raises(TypeCheckError):
        check_type({'c': 1}, StrTD)
    with pytest.raises(TypeCheckError):
        check_type({'a': 1}, StrTD)


def test_s4_string_annotation_total_false():
    check_type({'y': 1, 'z': 1}, StrTotalFalse)
    check_type({'y': 1, 'z': 1, 'x': 1}, StrTotalFalse)
    with pytest.raises(TypeCheckError):
        check_type({'y': 1, 'z': 1, 'x': 'x'}, StrTotalFalse)
    with pytest.raises(TypeCheckError):
        check_type({'y': 'x', 'z': 1}, StrTotalFalse)
    with pytest.raises(TypeCheckError):
        check_type({'z': 1}, StrTotalFalse)
    with pytest.raises(TypeCheckError):
        check_type({'y': 1}, StrTotalFalse)


@pytest.mark.parametrize('td', [Ext, ExtAnn, ExtAnnInner])
def test_s5_extra_items_checked(td):
    check_type({'title': 't'}, td)
    check_type({'title': 't', 'k': 1}, td)
    check_type({'title': 't', 'k': 1, 'j': 2}, td)
    with pytest.raises(TypeCheckError):
        check_type({'title': 't', 'k': 'x'}, td)
    with pytest.raises(TypeCheckError):
        check_type({'title': 't', 'k': 1, 'j': 'x'}, td)


def test_s5_extra_items_with_readonly_field():
    check_type({'year': 1, 'k': 's'}, ExtWithField)
    with pytest.raises(TypeCheckError):
        check_type({'year': 1, 'k': 2}, ExtWithField)
    with pytest.raises(TypeCheckError):
        check_type({'year': 'x', 'k': 's'}, ExtWithField)
    with pytest.raises(TypeCheckError):
        check_type({'k': 's'}, ExtWithField)


def test_s5_typing_extra_items():
    if sys.version_info < (3, 15):
        pytest.skip('typing.TypedDict extra_items requires 3.15')

    class TE(typing.TypedDict, extra_items=typing.ReadOnly[int]):
        a: int

    check_type({'a': 1, 'k': 2}, TE)
    with pytest.raises(TypeCheckError):
        check_type({'a': 1, 'k': 'x'}, TE)


def test_s6_plain_typeddict_unchanged():
    check_type({'a': 1}, Plain)
    check_type({'a': 1, 'b': 's'}, Plain)
    with pytest.raises(TypeCheckError):
        check_type({'b': 's'}, Plain)
    with pytest.raises(TypeCheckError):
        check_type({'a': 'x'}, Plain)
    with pytest.raises(TypeCheckError):
        check_type({'a': 1, 'b': 2}, Plain)
    with pytest.raises(TypeCheckError):
        check_type({'a': 1, 'zzz': 2}, Plain)
    with pytest.raises(TypeCheckError):
        check_type([('a', 1)], Plain)


def test_s6_plain_extra_items_unchanged():
    check_type({'a': 1, 'k': 2}, PlainExt)
    with pytest.raises(TypeCheckError):
        check_type({'a': 1, 'k': 'x'}, PlainExt)


def test_s6_unexpected_key_with_readonly_class():
    with pytest.raises(TypeCheckError):
        check_type({'title': 'a', 'year': 1, 'extra': 1}, Movie)
    with pytest.raises(TypeCheckError):
        check_type({'c': 1, 'd': 1, 'f': 1, 'zz': 1}, Combos)
