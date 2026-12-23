import pytest
from typing_extensions import Annotated, ReadOnly, TypedDict

from typeguard import TypeCheckError, check_type, checker_lookup_functions


def _check_positive(value, origin_type, args, memo):
    if value < 0:
        raise TypeCheckError('is negative')


def _lookup(origin_type, args, extras):
    if origin_type is int and 'positive' in extras:
        return _check_positive
    return None


class D(TypedDict):
    a: ReadOnly[Annotated[int, 'positive']]


def test_s1_readonly_field_checked_against_annotated_type():
    checker_lookup_functions.insert(0, _lookup)
    try:
        assert check_type({'a': 1}, D) == {'a': 1}
        with pytest.raises(TypeCheckError):
            check_type({'a': -1}, D)
    finally:
        checker_lookup_functions.remove(_lookup)
