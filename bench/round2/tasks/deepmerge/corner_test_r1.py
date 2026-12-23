import sys

from deepmerge import Merger


def make_merger():
    return Merger([(list, ['append_unique'])], ['override'], ['override'])


def test_s3_same_deeply_nested_object_is_duplicate():
    deep = []
    current = deep
    for _ in range(sys.getrecursionlimit() * 3):
        child = []
        current.append(child)
        current = child
    base = [deep]
    result = make_merger().merge(base, [deep])
    assert len(result) == 1
    assert result[0] is deep
