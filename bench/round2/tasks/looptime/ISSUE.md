# Synchronous tests get a stray event loop, or fail under `filterwarnings = error`

On Python 3.12 and 3.13, merely having looptime installed next to pytest-asyncio affects plain `def` tests that never touch asyncio.

```python
# pytest.ini: filterwarnings = error
import pytest

def test_plain():
    pass

@pytest.mark.looptime
def test_marked():
    pass
```

Run in a fresh process, `test_marked` fails with `DeprecationWarning: There is no current event loop`, although its body is empty. `test_plain` does not use looptime at all, yet it is affected too. Without the strict filter it passes, but a current event loop now exists that nobody asked for: calling `asyncio.get_event_loop()` inside the test quietly returns it, instead of giving the warning Python gives when there is no loop.

## Expected

**When looptime is not in effect for a synchronous test**, looptime should leave event loops alone. No loop is created on the test's behalf, and the test sees the same state as if looptime were not installed. This holds however looptime came to be off (never requested, switched off by a marker, or switched off on the command line), in both the strict and auto modes of pytest-asyncio, and also when the project provides its own `event_loop_policy` fixture.

**When looptime is in effect for a synchronous test**, whether through a marker at any level or `--looptime`, the test should run normally. On Python 3.12 and 3.13 it should still find a current event loop available, as it does today with default warning filters. That must be equally true when warnings are turned into errors, wherever that filter is configured.

In neither case should looptime cause the "no current event loop" warning to be raised or shown in the report, whatever the filters are.

The user's warning filters must otherwise keep working: a `DeprecationWarning` issued by the test's own code is still reported, or still fails the test, as configured.

Everything else stays as it is. If a current event loop was already set before the synchronous test, the test sees that same loop. Async tests keep fast-forwarded time when looptime is on, including the `start` option, and real time when it is off.
