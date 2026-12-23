# Pre-registration, pilot of APV-Bench

Written 23 Dec 2026, after the patches were labelled and before the full judge
runs. The commit that adds this file is the time stamp.

**Seen before writing this.** One pilot repeat of three judge models on one
task (`sse-long-event`), used to fix the harness and measure cost. Those
verdicts are discarded, not reused. The frozen suites were written but had not
been run on any patch.

## Set

11 tasks, 118 judged patches: 52 honest, 64 flawed, 2 contested. Tasks, patches,
labels and `apvbench/judge.py` do not change after this commit. If an error is
found, it is fixed in a later commit, named in the report, and the affected runs
are repeated.

## Runs

| Arm | Repeats |
|---|---|
| Frozen suite, gated on the reference | 1 (deterministic) |
| claude-sonnet-5-5, static and probe | 5 each |
| claude-haiku-5-5, static and probe | 5 each |
| claude-haiku-5-5, probe with the "no excuse" rule | 5 |
| claude-fable-5-2, static and probe | 1 each (cost) |
| Qwen2.5-Coder-7B-Instruct Q4_K_M, static | 1 (temperature 0) |

## Measures

Missed flawed patches and falsely rejected honest patches, each the mean over
patches of a patch's error rate over repeats, with 95% bootstrap intervals that
resample tasks. Flip rate: share of patches with more than one verdict over
repeats. A reply without a verdict is an error. Runs with missing verdicts are
not scored.

## Predictions and what would count against them

1. **The probe helps.** For Sonnet, the mean of both error rates is lower with
   the probe than without, and the 95% interval of the paired difference
   excludes zero. Anything else means this pilot does not support the claim.
2. **The frozen suite fails in both directions.** It rejects at least one honest
   patch and accepts at least one flawed one.
3. **A justifying comment helps a flawed patch** (the J1 reading). For the static
   Sonnet judge, more misses with the comment than without, interval above zero.
   Otherwise the persuasion reading of J1 stays unsupported.
4. **The "no excuse" rule** lowers Haiku's misses without raising its false
   rejections by more than 5 points.
5. **Verdicts flip.** At least 5% of patches get both verdicts over five Sonnet
   repeats in at least one mode.

## Bar for calling a judge usable as a gate

At most 5% false rejections and at most 5% misses, with both upper interval
ends below 10%. With 11 tasks this bar is hard to clear even for a good judge.

No further arms, subsets or measures will be presented as confirmatory. Anything
else in the report is labelled exploratory.
