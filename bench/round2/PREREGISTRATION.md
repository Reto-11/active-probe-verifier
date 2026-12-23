# Pre-registration, round 2 of APV-Bench

Written 23 Dec 2026. The commit that adds this file, `labels.json` and the frozen
suites is the time stamp; no judge had seen any round-2 patch before it.

## What changed since the pilot, and why

The pilot found no gain from one probe, had little room left for Sonnet on
designed flaws, and had label errors that the judges themselves exposed. So:

- **New bugs only.** 63 tasks from releases since 1 Nov 2026, picked by a
  mechanical rule (`apvbench/select_tasks.py`; one of the 64 picked could not be
  built, see `dropped.json`) from 697 screened releases.
  The pilot set was used to develop the new judge prompts and is not scored here.
- **Labels attacked before any judge runs.** Two authors write one label suite
  each; each vetoes the other's unfair tests. A model then tries to evade the
  tests, and two models try to break every patch that is still labelled honest,
  the reference included. A break counts only if a test shows it and the other
  model upholds it. What the author of a designed flaw says it breaks is tested
  the same way. Breaks that need far-fetched use make a patch `corner`: left out.
- **More natural patches.** Plain attempts at the issue by three models, whose
  mistakes were not designed by anyone.
- **Two new judge modes** (below).

No person took part, and no judge model wrote a task, a test or a label. Sonnet
5.5 did rate the mined releases for suitability, and Sonnet and Haiku wrote
natural attempts; results are also given without a judge's own patches. All
models come from one vendor.

**Seen before writing this.** The new modes on the pilot set (2 repeats): Sonnet
multi missed 2.3% and falsely rejected 2.1%, against 2.5% and 6.2% for static.
The prompts were fixed there. The labels of this set, but no verdict on it.

## Set

601 patches, 232 honest and 369 flawed, chosen by rule from 1,210 candidates
(`apvbench/sample.py`): 63 references, 332 designed, 131 natural (49 flawed, 82
honest), and 75 that had passed the label tests until the evasion step added a
test for them. Label errors found while building, before this commit: 15 of 63
reference fixes had a proven hole and were repaired; 38 designed patches that
the label tests had not marked flawed were caught by testing their author's claim; 21 of 248
other honest-looking patches were broken by the attack step. In the last of three
evasion rounds, 20 of 63 tasks still had an ordinary hole in their tests, now
closed. So some holes surely remain, and some honest labels may be wrong.

Tasks, patches, labels, suites and `apvbench/judge.py` do not change after this
commit.

## Arms

| Mode | What the judge may do |
|---|---|
| static | reads the bundle and answers (as in the pilot) |
| probe | may first run one script (as in the pilot) |
| careful | static, with a checklist of ways to be incomplete and room to reason |
| multi | the same checklist; must run one script and may run up to four |
| frozen suite | one test suite written by Sonnet from the issue, gated on the reference |

Sonnet 5.5 and Haiku 5.5 run every mode twice. Fable 5.2 runs static, careful
and multi once. If the plan's usage cap (80% of the week) stops the runs, Fable
is cut first, and whatever is incomplete is not scored.

## Measures

As in the pilot. *Mean error* is the mean of the missed-flaw rate and the
false-rejection rate. Intervals: 95% bootstrap over tasks, paired for differences.

## Predictions

Primary:

- **H1.** Sonnet multi has a lower mean error than Sonnet static, interval below zero.
- **H2.** Running code is what helps: Sonnet multi has a lower mean error than
  Sonnet careful, interval below zero. If H1 holds and H2 does not, the gain
  may come from the checklist and not from execution.

Secondary:

- **H3.** One probe again does not help Sonnet: the interval of probe minus static
  includes zero.
- **H4.** Haiku multi has a lower mean error than Haiku static, interval below zero.
- **H5.** Sonnet static misses natural flaws more often than designed ones,
  interval above zero (49 natural flaws).
- **H6.** Sonnet multi has a lower mean error than the frozen suite, interval
  below zero.

**Bar for use as a gate**, as before: at most 5% missed and at most 5% falsely
rejected, both upper interval ends below 10%.

## Objections to labels

After the runs, objections to honest patches that at least half of the verdicts
of any arm reject, and flawed patches that every arm mostly passes, are checked
by execution. Changes are listed in `corrections.json` and reported as a separate,
exploratory table, because they come from the judges and so favour them. The
registered numbers stay the main result.

Everything not named here is exploratory.
