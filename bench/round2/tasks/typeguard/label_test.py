import typing
from typing import Any, Dict, List, Optional

import pytest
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

IMPLEMENTATIONS = [typing.TypedDict, typing_extensions.TypedDict]


def accepts(value, annotation):
    assert check_type(value, annotation) is value


def rejects(value, annotation):
    with pytest.raises(TypeCheckError):
        check_type(value, annotation)


class Movie(TypedDict):
    title: str
    year: ReadOnly[int]


class StdMovie(typing.TypedDict):
    title: str
    year: ReadOnly[int]


class Sequel(Movie):
    number: int


class Shelf(TypedDict):
    best: ReadOnly[Movie]


@typechecked
def get_year(movie: Movie) -> Any:
    return movie['year']


# --- s1: the inner type is checked ---


@pytest.mark.parametrize(
    'inner, good, bad',
    [
        pytest.param(int, 1, 'foo', id='int'),
        pytest.param(str, 'foo', 1, id='str'),
        pytest.param(List[int], [1, 2], ['foo'], id='list'),
        pytest.param(Dict[str, int], {'k': 1}, {'k': 'foo'}, id='dict'),
        pytest.param(Optional[int], None, 'foo', id='optional'),
        pytest.param(Literal['a', 'b'], 'a', 'c', id='literal'),
    ],
)
def test_s1_inner_types(inner, good, bad):
    for typed_dict in IMPLEMENTATIONS:
        D = typed_dict('D', {'a': ReadOnly[inner]})
        accepts({'a': good}, D)
        rejects({'a': bad}, D)


def test_s1_any_accepts_everything():
    D = TypedDict('D', {'a': ReadOnly[Any]})
    accepts({'a': 1}, D)
    accepts({'a': 'foo'}, D)


@pytest.mark.parametrize('cls', [Movie, StdMovie])
def test_s1_class_syntax(cls):
    accepts({'title': 'Alien', 'year': 1979}, cls)
    rejects({'title': 'Alien', 'year': 'foo'}, cls)
    rejects({'title': 1, 'year': 1979}, cls)


def test_s1_inherited_field():
    accepts({'title': 'Aliens', 'year': 1986, 'number': 2}, Sequel)
    rejects({'title': 'Aliens', 'year': 'foo', 'number': 2}, Sequel)


def test_s1_nested_use():
    good = {'title': 'Alien', 'year': 1979}
    bad = {'title': 'Alien', 'year': 'foo'}
    accepts({'best': good}, Shelf)
    rejects({'best': bad}, Shelf)
    accepts([good], List[Movie])
    rejects([bad], List[Movie])


def test_s1_typechecked_function():
    assert get_year({'title': 'Alien', 'year': 1979}) == 1979
    with pytest.raises(TypeCheckError):
        get_year({'title': 'Alien', 'year': 'foo'})


# --- s2: combinations with other qualifiers ---


@pytest.mark.parametrize(
    'annotation',
    [
        pytest.param(ReadOnly[Required[int]], id='ro-req'),
        pytest.param(Required[ReadOnly[int]], id='req-ro'),
        pytest.param(ReadOnly[NotRequired[int]], id='ro-notreq'),
        pytest.param(NotRequired[ReadOnly[int]], id='notreq-ro'),
        pytest.param(ReadOnly[Annotated[int, 'm']], id='ro-ann'),
        pytest.param(Annotated[ReadOnly[int], 'm'], id='ann-ro'),
        pytest.param(Annotated[Required[ReadOnly[int]], 'm'], id='ann-req-ro'),
        pytest.param(ReadOnly[Annotated[NotRequired[int], 'm']], id='ro-ann-notreq'),
        pytest.param(Required[Annotated[ReadOnly[int], 'm']], id='req-ann-ro'),
    ],
)
def test_s2_combinations(annotation):
    for typed_dict in IMPLEMENTATIONS:
        for total in (True, False):
            D = typed_dict('D', {'a': annotation}, total=total)
            accepts({'a': 1}, D)
            rejects({'a': 'foo'}, D)


# --- s3: whether the key may be absent ---


@pytest.mark.parametrize(
    'annotation',
    [
        pytest.param(ReadOnly[Required[int]], id='ro-req'),
        pytest.param(Required[ReadOnly[int]], id='req-ro'),
        pytest.param(Annotated[ReadOnly[Required[int]], 'm'], id='ann-ro-req'),
    ],
)
def test_s3_required(annotation):
    for typed_dict in IMPLEMENTATIONS:
        D = typed_dict('D', {'a': annotation}, total=False)
        rejects({}, D)
        accepts({'a': 1}, D)


@pytest.mark.parametrize(
    'annotation',
    [
        pytest.param(ReadOnly[NotRequired[int]], id='ro-notreq'),
        pytest.param(NotRequired[ReadOnly[int]], id='notreq-ro'),
        pytest.param(ReadOnly[Annotated[NotRequired[int], 'm']], id='ro-ann-notreq'),
    ],
)
def test_s3_not_required(annotation):
    for typed_dict in IMPLEMENTATIONS:
        D = typed_dict('D', {'a': annotation})
        accepts({}, D)
        accepts({'a': 1}, D)


def test_s3_total_decides_otherwise():
    for typed_dict in IMPLEMENTATIONS:
        for annotation in (ReadOnly[int], Annotated[ReadOnly[int], 'm']):
            rejects({}, typed_dict('D', {'a': annotation}))
            accepts({}, typed_dict('D', {'a': annotation}, total=False))


# --- s4: annotations written as strings ---


@pytest.mark.parametrize(
    'annotation, required',
    [
        ('ReadOnly[int]', None),
        ('ReadOnly[Required[int]]', True),
        ('Required[ReadOnly[int]]', True),
        ('ReadOnly[NotRequired[int]]', False),
        ('NotRequired[ReadOnly[int]]', False),
        ('Annotated[ReadOnly[int], 1]', None),
        ('Annotated[ReadOnly[NotRequired[int]], 1]', False),
    ],
)
def test_s4_string_annotation(annotation, required):
    for typed_dict in IMPLEMENTATIONS:
        for total in (True, False):
            D = typed_dict('D', {'a': annotation}, total=total)
            accepts({'a': 1}, D)
            rejects({'a': 'foo'}, D)
            if total if required is None else required:
                rejects({}, D)
            else:
                accepts({}, D)


# --- s5: extra_items ---


@pytest.mark.parametrize(
    'extra',
    [
        pytest.param(ReadOnly[int], id='ro'),
        pytest.param(ReadOnly[Annotated[int, 'm']], id='ro-ann'),
        pytest.param(Annotated[ReadOnly[int], 'm'], id='ann-ro'),
    ],
)
def test_s5_extra_items(extra):
    class D(TypedDict, extra_items=extra):
        name: str

    accepts({'name': 'x'}, D)
    accepts({'name': 'x', 'other': 1, 'more': 2}, D)
    rejects({'name': 'x', 'other': 'foo'}, D)
    rejects({'name': 'x', 'other': 1, 'more': 'foo'}, D)


# --- s6: unchanged behaviour ---


def test_s6_plain_fields():
    for typed_dict in IMPLEMENTATIONS:
        D = typed_dict('D', {'a': int, 'b': Annotated[str, 'm']})
        accepts({'a': 1, 'b': 'x'}, D)
        rejects({'a': 'foo', 'b': 'x'}, D)
        rejects({'a': 1, 'b': 2}, D)
        rejects({'a': 1}, D)


def test_s6_required_and_not_required_fields():
    for typed_dict in IMPLEMENTATIONS:
        for req, notreq in (
            (Required[int], NotRequired[int]),
            ('Required[int]', 'NotRequired[int]'),
        ):
            for total in (True, False):
                D = typed_dict('D', {'a': req, 'b': notreq}, total=total)
                accepts({'a': 1}, D)
                accepts({'a': 1, 'b': 2}, D)
                rejects({'b': 2}, D)
                rejects({'a': 'foo'}, D)
                rejects({'a': 1, 'b': 'foo'}, D)


def test_s6_unexpected_keys_rejected():
    D = TypedDict('D', {'a': int})
    rejects({'a': 1, 'z': 2}, D)
    rejects({'title': 'Alien', 'year': 1979, 'z': 2}, Movie)


def test_s6_plain_extra_items():
    class D(TypedDict, extra_items=int):
        name: str

    accepts({'name': 'x', 'other': 1}, D)
    rejects({'name': 'x', 'other': 'foo'}, D)
