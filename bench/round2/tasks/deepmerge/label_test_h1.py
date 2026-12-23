from deepmerge import Merger


class CaseInsensitiveDict(dict):
    __hash__ = None

    def __eq__(self, other):
        if not isinstance(other, dict):
            return NotImplemented
        mine = {str(k).lower(): v for k, v in self.items()}
        theirs = {str(k).lower(): v for k, v in other.items()}
        return mine == theirs

    def __ne__(self, other):
        result = self.__eq__(other)
        if result is NotImplemented:
            return result
        return not result


def test_s2_dict_subclass_custom_equality():
    merger = Merger([(list, ['append_unique'])], ['override'], ['override'])
    a = CaseInsensitiveDict({'Name': 'x'})
    b = CaseInsensitiveDict({'name': 'x'})
    assert a == b and b == a
    result = merger.merge([a], [b])
    assert len(result) == 1
    assert result[0] is a
