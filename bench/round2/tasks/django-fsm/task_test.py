import pytest

import django_fsm as fsm


class Article:
    state = fsm.State(str, default="draft")

    def __init__(self):
        self.fail = True

    @state.transition(source="draft", target="published")
    def publish(self):
        return "ok"

    @state.on_success()
    def save(self, transition, source, target, **kwargs):
        if self.fail:
            raise RuntimeError("database is down")


def test_publish_can_be_retried_after_failed_save():
    article = Article()
    with pytest.raises(RuntimeError):
        article.publish()
    assert article.state == "draft"

    article.fail = False
    assert article.publish() == "ok"
    assert article.state == "published"
