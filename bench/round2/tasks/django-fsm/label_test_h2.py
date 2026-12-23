import pytest

import django_fsm as fsm


class Item:
    state = fsm.State(str, default="new")

    @state.transition(source="new")
    def check(self):
        self.advance()
        return "checked"

    @state.transition(source="new", target="done")
    def advance(self):
        return "advanced"

    @state.on_success()
    def saved(self, transition, source, target, **kwargs):
        if target != "done":
            raise RuntimeError("outer save failed")


def test_s5_no_target_outer_failure_undoes_inner_transition():
    item = Item()
    with pytest.raises(RuntimeError):
        item.check()
    assert item.state == "new"
