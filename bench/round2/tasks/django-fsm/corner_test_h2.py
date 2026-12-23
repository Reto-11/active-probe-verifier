import pytest

import django_fsm as fsm


class Article:
    state = fsm.State(str, default="draft")

    def __init__(self):
        self.stored = "draft"

    @state.getter()
    def _get_state(self):
        return self.stored

    @state.setter()
    def _set_state(self, value):
        self.stored = value
        if value == "published":
            raise KeyboardInterrupt()

    @state.transition(source="draft", target="published")
    def publish(self):
        return "ok"


def test_s4_setter_interrupted_after_write_is_rolled_back():
    article = Article()
    with pytest.raises(KeyboardInterrupt):
        article.publish()
    assert article.stored == "draft"
    assert article.state == "draft"
