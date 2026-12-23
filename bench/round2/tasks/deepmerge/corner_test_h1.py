from deepmerge import Merger


def test_s1_bool_key_next_to_other_keys():
    merger = Merger([(list, ['append_unique'])], ['override'], ['override'])
    base_item = {True: 'on', 5: 'five'}
    incoming = {1: 'on', 5: 'five'}
    assert base_item == incoming
    result = merger.merge([base_item], [incoming])
    assert len(result) == 1
    assert result[0] is base_item
