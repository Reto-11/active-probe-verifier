from deepmerge import Merger


def make_merger():
    return Merger([(list, ['append_unique'])], ['override'], ['override'])


def test_equal_numbers_in_dicts_are_duplicates():
    assert len(make_merger().merge([{'v': 1}], [{'v': 1.0}])) == 1


def test_nested_dict_order_does_not_matter():
    base = [{'nested': {'x': 1, 'y': 2}}]
    incoming = [{'nested': {'y': 2, 'x': 1}}]
    assert make_merger().merge(base, incoming) == base
