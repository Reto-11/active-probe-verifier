import numpy as np

from skbase.utils.deep_equals import deep_equals


class Money:
    def __init__(self, amount, currency):
        self.amount = amount
        self.currency = currency

    def __eq__(self, other):
        return isinstance(other, Money) and self.amount == other.amount

    __hash__ = None


def money_plugin(x, y, return_msg=False):
    if not isinstance(x, Money):
        return None
    eq = x.amount == y.amount and x.currency == y.currency
    if return_msg:
        return eq, "" if eq else ".money"
    return eq


def test_s2_plugin_overrides_element_eq():
    a = Money(1, "EUR")
    b = Money(1, "USD")
    assert not deep_equals(a, b, plugins=[money_plugin])
    x = np.empty(2, dtype=object)
    x[0] = 0
    x[1] = a
    y = np.empty(2, dtype=object)
    y[0] = 0
    y[1] = b
    assert not deep_equals(x, y, plugins=[money_plugin])
    res = deep_equals(x, y, return_msg=True, plugins=[money_plugin])
    assert not res[0]
    assert res[1].startswith("[1]")
