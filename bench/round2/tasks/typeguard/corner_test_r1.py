from typing_extensions import Annotated, Any, Required, TypedDict

from typeguard import check_type


class Movie(TypedDict):
    title: str
    extra: Annotated[Required[Any], "some metadata"]


def test_s6_annotated_required_any_still_accepts_values():
    # No ReadOnly is involved, and every value matches Any, so this must keep
    # being accepted as it was before the change.
    value = {"title": "Alien", "extra": 1979}
    assert check_type(value, Movie) == value
