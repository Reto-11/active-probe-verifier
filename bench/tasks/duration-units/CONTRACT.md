# Contract: duration-units

Written before any candidate patch existed, except the reference fix.

Settled by the issue (the label tests check these and nothing else):
- S1. When the two-decimal rounding reaches the unit limit (1000 for ns, us, ms; 60 for seconds; 60 for minutes) the next unit is used, at every step.
- S2. The seconds part of a minutes or hours form is never printed as 60.00; the carry reaches minutes and hours.
- S3. Durations not near a limit print as before.

Left open (no label may depend on these):
- O1. Values where two correct ways of rounding to two decimals differ in the last digit.
- O2. Negative, infinite or NaN durations.
