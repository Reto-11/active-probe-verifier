import pytest
from typing_extensions import ReadOnly, TypedDict

from typeguard import TypeCheckError, check_type


class Movie(TypedDict):
    title: str
    year: ReadOnly[int]


def test_readonly_field_accepts_matching_value():
    value = {'title': 'Alien', 'year': 1979}
    assert check_type(value, Movie) == value


def test_readonly_field_rejects_wrong_type():
    with pytest.raises(TypeCheckError):
        check_type({'title': 'Alien', 'year': 'foo'}, Movie)
