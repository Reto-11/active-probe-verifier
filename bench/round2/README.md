# APV-Bench, round 2

Can a checker tell a real fix from a flawed one when both pass the visible test?
63 bugs from public Python packages, all fixed since 1 Nov 2026, 601 patches,
12 checkers and 11,419 model verdicts. The set, labels and predictions were
committed before any judge saw a patch ([PREREGISTRATION.md](PREREGISTRATION.md)).
No person checked anything here; see [Limits](#limits).

## In short

- **Letting a judge run scripts catches more flaws.** Up to four scripts cut missed
  flaws for all three models, by 3.7 (Sonnet), 5.1 (Fable) and 15.9 points (Haiku).
- **It also rejects more honest patches, and by the registered labels that cancels
  the gain.** The main prediction, a lower mean error for Sonnet, failed.
- **Many of those rejections were right.** Of 232 patches labelled honest, 26 turned
  out to be flawed in ordinary use, among them 6 of our 63 reference fixes. The
  labels, not only the judges, limit what this set can show.
- **Flaws nobody designed are far harder.** Judges miss 43% to 94% of them, against 4%
  to 10% of the flaws written on purpose.
- **No checker is good enough to be a gate.** The best misses 9.8%.

## Registered result

Mean over patches; 95% intervals resample tasks. Full tables: [RESULTS.md](RESULTS.md).

| Checker | Flawed missed | Honest rejected | Mean error | USD per verdict |
|---|---|---|---|---|
| Fable 5.2, multi | 9.8% [4.6, 15.4] | 6.5% [2.6, 11.1] | 8.1% [4.9, 11.5] | 0.737 |
| Fable 5.2, careful | 12.7% [7.4, 18.3] | 5.6% [2.4, 9.6] | 9.2% [5.9, 12.7] | 0.186 |
| Fable 5.2, static | 14.9% [8.8, 21.1] | 4.7% [1.3, 9.1] | 9.8% [6.2, 13.7] | 0.143 |
| Sonnet 5.5, careful | 21.4% [15.6, 27.1] | 3.7% [0.6, 7.6] | 12.5% [9.2, 16.1] | 0.029 |
| Sonnet 5.5, static | 20.2% [14.6, 25.7] | 5.0% [1.5, 9.2] | 12.6% [9.2, 16.1] | 0.022 |
| Sonnet 5.5, multi | 16.5% [10.8, 22.3] | 9.3% [4.6, 14.6] | 12.9% [9.1, 16.8] | 0.096 |
| Sonnet 5.5, probe | 17.8% [11.9, 23.5] | 8.6% [4.1, 13.9] | 13.2% [9.4, 17.2] | 0.032 |
| Haiku 5.5, probe | 19.0% [13.4, 24.5] | 8.6% [5.2, 12.4] | 13.8% [10.7, 17.0] | 0.003 |
| Haiku 5.5, careful | 21.1% [15.4, 26.8] | 7.5% [3.8, 11.9] | 14.3% [10.9, 17.8] | 0.003 |
| Haiku 5.5, static | 27.4% [21.7, 32.8] | 2.8% [1.1, 4.8] | 15.1% [12.2, 17.9] | 0.002 |
| Haiku 5.5, multi | 11.5% [7.5, 15.8] | 21.6% [14.9, 29.0] | 16.5% [12.8, 20.5] | 0.014 |
| Frozen suite | 36.9% [30.7, 42.7] | 0.4% [0.0, 1.4] | 18.6% [15.6, 21.6] | n/a |

*static* reads the patch and answers. *careful* adds a checklist and room to reason.
*probe* may run one script. *multi* gets the same checklist as careful and must run
one script, up to four. *Frozen suite* is one test suite per bug, written by Sonnet
from the issue beforehand.

| Prediction | Outcome |
|---|---|
| **H1** (primary). Sonnet multi beats static on mean error | **Failed.** +0.3 points [-2.1, +2.8] |
| **H2** (primary). Running code is what helps: multi beats careful | **Failed.** +0.4 [-2.0, +2.7] |
| H3. One script does not help Sonnet | Held. +0.6 [-1.5, +3.0] |
| H4. Haiku multi beats static | **Failed.** +1.4 [-2.3, +5.5] |
| H5. Sonnet static misses natural flaws more than designed ones | Held. 81.6% against 6.7%, +74.9 [+60.9, +86.7] |
| H6. Sonnet multi beats the frozen suite | Held. -5.7 [-9.3, -1.9] |
| Gate bar (both rates at most 5%, both upper ends under 10%) | No checker meets it |

"No difference" in H1, H2 and H4 is the sum of two real effects in opposite directions:
fewer missed flaws, more rejected honest patches.

## When the judges were right and the labels wrong (exploratory)

As registered, objections to honest patches were checked by execution
(`apvbench/adjudicate.py`). For the 91 patches that some judge rejected in at least
half of its verdicts, two models that are not judges turned the objections into 118 tests.
Each test ran on every honest patch of that task. Both models then ruled, from the
issue text alone, whether the failure counts.

| Finding for the 232 "honest" patches | Patches |
|---|---|
| Flawed: both rulers agree, in ordinary use | 26, in 7 tasks |
| Corner: both agree, but only in far-fetched use | 38 |
| Contested: the rulers disagree | 13 |
| Label stands, or nobody objected | 155 |

An example: `deepmerge` says an incoming item is a duplicate exactly when it equals an
item *of the base list*. The reference and two other patches still turn `[1]` plus
`[2, 2]` into `[1, 2]`. Neither label suite had tried it.

The same check of the 15 flawed patches that every judge mostly passed left 8 flawed,
6 corner and 1 contested.

How much this changes depends on how much of it one accepts:

| Mean error, difference | Registered | Only the 26 moved | All corrections |
|---|---|---|---|
| Sonnet, multi minus static | +0.3 [-2.1, +2.8] | -0.4 [-2.7, +1.9] | -2.0 [-4.3, +0.2] |
| Haiku, multi minus static | +1.4 [-2.3, +5.5] | -1.3 [-4.7, +2.7] | -6.5 [-9.4, -3.3] |
| Fable, multi minus static | -1.7 [-4.4, +1.2] | -2.2 [-4.2, -0.1] | -3.7 [-6.1, -1.4] |

**Do not read the last column as proof that scripts help.** The corrections start from
the judges' own objections, so they favour the judges, and most of all the ones that
object most. What holds in every column is that scripts cut missed flaws. What they
cost in false rejections cannot be settled with these labels.
Tables: [RESULTS_CORRECTED.md](RESULTS_CORRECTED.md),
[RESULTS_CORRECTED_STRICT.md](RESULTS_CORRECTED_STRICT.md). Findings and tests:
[review/adjudication.json](review/adjudication.json). A first version of the check let
the rulers see the benchmark's contract, which the judges never see. It dismissed
objections the issue supports and ruled differently on the same behaviour in sister
patches, so it was replaced; its output is kept in
[review/adjudication-with-contract.json](review/adjudication-with-contract.json).

## Why judges that run code still miss flaws (exploratory)

A model that is not a judge classified the 121 misses of Sonnet multi
([review/misses-sonnet-multi.json](review/misses-sonnet-multi.json)):

| What happened | Misses |
|---|---|
| A script came near the failing case but did not hit it | 92 |
| The judge saw or described the flaw and excused it | 16 |
| A script showed it and the judge did not notice | 7 |
| Nothing close was tried | 6 |

So the usual failure is a test of the neighbouring case that passes and reassures. The
second row is the "J1" failure of the earlier experiments: "the issue does not
settle that case", when it did.

## How the set was made

8,000 widely used packages were scanned, 697 releases screened, 64 bugs picked by rule and
63 built. Two authors (Claude Opus 5.6 and 5.5, neither a judge) each wrote a label
suite and vetoed the other's unfair tests; asked to find 12 planted unfair tests, the
audit found all 12 and accused no sound one. Models then attacked the labels: 15 of 63
references had proven holes and were repaired, and three rounds of evasion found
ordinary holes in 33, 26 and 20 of 63 tasks. All 369 flawed labels were confirmed by a
second run. The 49 natural flaws are plain attempts at the issue that went wrong by
themselves.

Even so, the judges found 6 more broken references. Hardening labels with models
helps, and it does not finish.

## Limits

- **No person checked an issue, label or ruling.** Models wrote and judged all of it, all
  from one vendor. The authors of the labels also ruled on the objections to them.
- **The honest labels are unreliable**, as shown above. False-rejection rates in the
  registered table are too high by an unknown amount. Patches nobody objected to were not
  examined again.
- **Natural flaws are few and hard by selection**: 49 patches from 20 tasks, and 27 of them
  fail only tests that were added while hardening the labels. The gap in H5 is
  real for this set, but its size should not be generalised.
- In `langgraph-prebuilt` and `openinference-instrumentation-litellm` some imports a judge would
  try do not work in the sandbox. Without them the outcome of H1 to H6 is
  the same ([RESULTS_WITHOUT_BROKEN_IMPORTS.md](RESULTS_WITHOUT_BROKEN_IMPORTS.md)).
- The machine was heavily loaded during part of the runs. Between 3% and 4% of the scripts
  in the multi mode hit the 60-second limit.
- Sonnet wrote the frozen suites, and Sonnet and Haiku wrote some natural attempts. The
  results file also gives rates without a judge's own patches.
- Fable ran once per patch. Costs are list prices from the command line tool. The runs
  were made on a subscription, not through a paid API.
- Everything is public and will leak into training data.

## Run it

From `bench/`: `./run.sh round2 setup`, then `labels`, `suite`, `judge MODEL` or `score`
in the same way (`./run.sh round2 score` rebuilds every table from the stored verdicts).

Quoted source keeps its own licence: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
