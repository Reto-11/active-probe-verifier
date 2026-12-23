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


class D(TypedDict, extra_items=ReadOnly[Annotated[int, 'positive']]):
    name: str


def test_s5_readonly_extra_items_checked_against_annotated_type():
    checker_lookup_functions.insert(0, _lookup)
    try:
        value = {'name': 'x', 'k': 1}
        assert check_type(value, D) == value
        with pytest.raises(TypeCheckError):
            check_type({'name': 'x', 'k': -1}, D)
    finally:
        checker_lookup_functions.remove(_lookup)
