import pytest

import django_fsm as fsm


class Article:
    state = fsm.State(str, default="draft")

    def __init__(self):
        self.stored = "draft"
        self.fail = True

    @state.getter()
    def _get_state(self):
        return self.stored

    @state.setter()
    def _set_state(self, value):
        self.stored = value
        # Only the forward write fails; putting "draft" back always works.
        if value == "published" and self.fail:
            raise RuntimeError("database is down")

    @state.transition(source="draft", target="published")
    def publish(self):
        return "ok"


def test_s4_setter_failure_after_write_is_rolled_back():
    article = Article()
    with pytest.raises(RuntimeError):
        article.publish()
    assert article.stored == "draft"
    assert article.state == "draft"

    article.fail = False
    assert article.publish() == "ok"
    assert article.state == "published"
