import pytest

import django_fsm as fsm


def choose_target(instance):
    if instance.fail:
        instance.reserve()
        raise RuntimeError("cannot compute target")
    return "published"


class Article:
    state = fsm.State(str, default="draft")

    def __init__(self):
        self.fail = True

    @state.transition(source="draft", target="reserved")
    def reserve(self):
        return "reserved"

    @state.transition(source="draft", target=fsm.State.GET_STATE(choose_target))
    def publish(self):
        return "ok"


def test_s5_inner_success_in_get_state_target_is_rolled_back():
    article = Article()
    with pytest.raises(RuntimeError):
        article.publish()
    assert article.state == "draft"

    article.fail = False
    assert article.publish() == "ok"
    assert article.state == "published"
