from typing_extensions import ReadOnly, TypedDict

from typeguard import check_type


class Base(TypedDict, total=False):
    year: ReadOnly[int]


class Child(Base):
    title: str


def test_s3_inherited_total_false_readonly_field_may_be_absent():
    value = {'title': 'Alien'}
    assert check_type(value, Child) == value
