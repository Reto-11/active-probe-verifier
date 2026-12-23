import pytest

import django_fsm as fsm


class Job:
    state = fsm.State(str, default="a")

    @state.transition(source="a", target="b")
    def step(self):
        return None

    @state.transition(source="a", target=fsm.State.RETURN_VALUE("c"))
    def pick(self):
        self.step()
        return "z"


def test_s5_nested_success_then_invalid_return_value_restores():
    job = Job()
    with pytest.raises(fsm.TransitionNotAllowed):
        job.pick()
    assert job.state == "a"
