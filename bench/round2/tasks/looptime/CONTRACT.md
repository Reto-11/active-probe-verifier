# Contract: looptime

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. S1: When looptime is not in effect for a synchronous test (unmarked, disabled by a marker, or disabled on the command line), looptime creates no event loop, in strict or auto mode and also with a project-provided event_loop_policy fixture.
- S2. S2: When looptime is in effect for a synchronous test (marker at function, class or module level, or --looptime), the test runs normally even if warnings are errors, wherever that filter is configured.
- S3. S3: On Python 3.12 and 3.13, a synchronous test with looptime in effect finds a current event loop available, both with default filters and with warnings turned into errors.
- S4. S4: Looptime does not cause the 'no current event loop' warning to appear in the report for synchronous tests, whether looptime is on or off.
- S5. S5: DeprecationWarnings issued by the test's own code still obey the user's filters: they are reported, or fail the test, as configured.
- S6. S6: Existing behaviour is kept: a synchronous test sees the event loop that was already set, and async tests have fast-forwarded time (including start) when looptime is on and real time when it is off.

Left open (no label may depend on these):
- O1. Whether the loop made available to a looptime-enabled synchronous test has fast-forwarded time when the test drives it directly.
- O2. Who closes the event loop that was made available to a looptime-enabled synchronous test, and when.
- O3. Whether --no-looptime should override an explicit @pytest.mark.looptime(True).
- O4. What happens to unrelated DeprecationWarnings issued by a custom event loop policy itself while it provides a loop.
