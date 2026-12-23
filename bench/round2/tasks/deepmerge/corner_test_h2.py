from deepmerge import Merger


class Tag:
    def __init__(self, name):
        self.name = name

    def __eq__(self, other):
        return isinstance(other, Tag) and self.name == other.name

    __hash__ = object.__hash__


def test_s2_hashable_custom_equality_is_duplicate():
    merger = Merger([(list, ['append_unique'])], ['override'], ['override'])
    base = Tag('a')
    other = Tag('a')
    assert base == other
    result = merger.merge([base], [other])
    assert len(result) == 1
    assert result[0] is base
