import pytest

import django_fsm as fsm


class Flag:
    state = fsm.State(object, default=0)

    @state.transition(source=0, target=False)
    def disable(self):
        return "ok"

    @state.on_success()
    def saved(self, transition, source, target, **kwargs):
        raise RuntimeError("save failed")


def test_s1_equal_but_different_target_value_is_restored():
    item = Flag()
    with pytest.raises(RuntimeError):
        item.disable()
    assert item.state == 0
    assert type(item.state) is int
