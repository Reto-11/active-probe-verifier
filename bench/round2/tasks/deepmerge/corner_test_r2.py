from deepmerge import Merger


def test_s3_same_deeply_nested_object_is_dropped():
    deep = []
    for _ in range(5000):
        deep = [deep]

    merger = Merger([(list, ['append_unique'])], ['override'], ['override'])
    try:
        result = merger.merge([deep], [deep])
    except RecursionError:
        result = None

    merged = result is not None
    assert merged, 'merging the very same object raised RecursionError'
    count = len(result)
    assert count == 1
    same = result[0] is deep
    assert same
