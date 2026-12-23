# Contract: django-fsm

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. If on_success raises in a synchronous transition, the state returns to the exact value it had just before the call, for every way of declaring source and target and for any state value, including 0 and None.
- S2. This holds for any kind of exception, including non-Exception BaseExceptions and the TypeError for an async callback on a synchronous transition, and an exception raised by the callback reaches the caller as the same object.
- S3. After such a failure the same call can be made again under the usual rules, and it completes normally if the callback now succeeds.
- S4. States stored through custom setter()/getter() functions are rolled back in that storage too.
- S5. With nested transitions, each failing call returns to the state from just before that call, even if inner transitions succeeded; an inner failure that is caught lets the outer transition carry on.
- S6. Only the affected state field is put back, and existing behaviour stays: callback timing and arguments, return values, rollback on method body failure without running the callback, and async rollback.

Left open (no label may depend on these):
- O1. What happens if the custom setter itself raises while the state is being put back.
- O2. How many times a custom setter is called during a failed transition.
- O3. How failures in Django signal receivers, such as post_transition, affect a model field's state.
- O4. Whether other threads can observe the target state before the rollback.
