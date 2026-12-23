import pytest

import django_fsm as fsm


class Article:
    state = fsm.State(str, default="draft")

    def __init__(self):
        self.title = "old"

    @state.transition(source="draft", target="published")
    def publish(self):
        self.title = "new"
        return "ok"

    @state.on_success()
    def save(self, transition, source, target, **kwargs):
        raise RuntimeError("database is down")


def test_s6_other_attributes_keep_method_writes():
    article = Article()
    with pytest.raises(RuntimeError):
        article.publish()
    assert article.state == "draft"
    assert article.title == "new"
