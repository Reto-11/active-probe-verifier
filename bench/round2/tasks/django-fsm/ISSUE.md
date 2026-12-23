# State stays changed when an `on_success` callback raises

I save my object in the `on_success` callback of a `State`. When the save fails, the exception reaches my code as expected, but the object is left in the target state, as if the transition had gone through. I can't call the transition again, because it is no longer allowed from the current state.

```python
import django_fsm as fsm

class Article:
    state = fsm.State(str, default="draft")

    @state.transition(source="draft", target="published")
    def publish(self):
        return "ok"

    @state.on_success()
    def save(self, transition, source, target, **kwargs):
        raise RuntimeError("database is down")

article = Article()
try:
    article.publish()
except RuntimeError:
    pass
article.state      # "published", expected "draft"
article.publish()  # TransitionNotAllowed, expected a normal retry
```

A synchronous transition call should either complete or leave the state alone. If the call ends in an exception of any kind (`KeyboardInterrupt` and other non-`Exception` types included, as well as the `TypeError` for an `async` callback on a synchronous transition), the state must be the value it had just before that call, whatever that value is (`0` and `None` are states too) and however the transition declares its source and target. The original exception must reach the caller, and the same call can then be made again under the usual rules.

This also applies to states kept in custom storage through `setter()` / `getter()`, and to transitions called from inside another transition or its callback: each failing call goes back to the state from just before that call, even if inner transitions had succeeded in between. If the outer code catches an inner failure, the outer transition carries on normally.

Only that state field is put back. Other attributes and other state fields keep whatever the method or callback wrote. The rest should stay as it is: the callback still runs after the method, sees the new state, and receives the source, the target and the call's keyword arguments; a successful call returns the method's result; a failure in the method body restores the state without running the callback; and async transitions already roll back correctly.
