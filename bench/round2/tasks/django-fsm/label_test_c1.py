import pytest

import django_fsm as fsm


class Flow:
    state = fsm.State(str, default="draft")

    def __init__(self):
        self.caught = []

    @state.transition(source="draft", target="a")
    def t1(self):
        return "t1"

    @state.transition(source="a", target="b")
    def t2(self):
        return "t2"

    @state.transition(source="b", target="c")
    def t3(self):
        return "t3"

    @state.on_success()
    def save(self, transition, source, target, **kwargs):
        if target == "a":
            self.t2()
        elif target == "b":
            try:
                self.t3()
            except RuntimeError as exc:
                self.caught.append((exc, self.state))
        elif target == "c":
            raise RuntimeError("save of c failed")


def test_s5_caught_failure_three_levels_deep_restores_its_state():
    obj = Flow()
    assert obj.t1() == "t1"
    assert len(obj.caught) == 1
    assert isinstance(obj.caught[0][0], RuntimeError)
    assert obj.caught[0][1] == "b"
    assert obj.state == "b"
