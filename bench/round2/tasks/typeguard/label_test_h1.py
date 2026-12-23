from typing_extensions import TypedDict

from typeguard import check_type


class Base(TypedDict, total=False):
    year: int


class Child(Base):
    title: str


def test_s6_inherited_total_false_field_stays_optional():
    value = {'title': 'Alien'}
    assert check_type(value, Child) == value
