# Round 2 results, labels as pre-registered, without langgraph-prebuilt and openinference-instrumentation-litellm

Written by `python -m apvbench.score2`. Do not edit by hand.

61 tasks, 222 honest and 358 flawed patches.

| Checker | Repeats | Flawed missed [95% CI] | Honest rejected [95% CI] | Mean error [95% CI] | Flip rate | USD per verdict | Median s | No verdict |
|---|---|---|---|---|---|---|---|---|
| fable-5-2 careful | 1 | 13.1% [7.6%, 18.7%] | 5.4% [2.2%, 9.5%] | 9.3% [5.9%, 12.9%] | n/a | 0.187 | 17 | 0 |
| fable-5-2 multi | 1 | 10.1% [4.7%, 15.8%] | 5.9% [2.2%, 10.5%] | 8.0% [4.7%, 11.4%] | n/a | 0.720 | 37 | 0 |
| fable-5-2 static | 1 | 15.4% [9.0%, 21.6%] | 3.6% [0.9%, 7.3%] | 9.5% [5.9%, 13.2%] | n/a | 0.143 | 9 | 0 |
| frozen-suite suite | 1 | 36.6% [30.2%, 42.6%] | 0.5% [0.0%, 1.4%] | 18.5% [15.4%, 21.6%] | n/a | n/a | 0 | 0 |
| haiku-5-5 careful | 2 | 21.5% [15.6%, 27.2%] | 7.4% [3.7%, 11.9%] | 14.5% [10.9%, 18.0%] | 6.4% | 0.003 | 13 | 1 |
| haiku-5-5 multi | 2 | 11.6% [7.4%, 15.9%] | 21.2% [14.2%, 28.6%] | 16.4% [12.6%, 20.4%] | 11.9% | 0.014 | 51 | 8 |
| haiku-5-5 probe | 2 | 19.1% [13.5%, 24.8%] | 8.1% [4.7%, 11.9%] | 13.6% [10.4%, 16.8%] | 7.8% | 0.003 | 10 | 4 |
| haiku-5-5 static | 2 | 27.7% [21.9%, 33.1%] | 2.7% [0.9%, 4.8%] | 15.2% [12.2%, 18.0%] | 5.2% | 0.002 | 6 | 4 |
| sonnet-5-5 careful | 2 | 21.8% [15.9%, 27.6%] | 3.6% [0.5%, 7.7%] | 12.7% [9.2%, 16.2%] | 3.8% | 0.029 | 9 | 0 |
| sonnet-5-5 multi | 2 | 16.8% [10.8%, 22.6%] | 9.5% [4.6%, 15.2%] | 13.1% [9.2%, 17.2%] | 4.1% | 0.095 | 13 | 1 |
| sonnet-5-5 probe | 2 | 17.9% [11.9%, 23.8%] | 8.1% [3.5%, 13.7%] | 13.0% [9.2%, 17.0%] | 5.2% | 0.032 | 6 | 0 |
| sonnet-5-5 static | 2 | 20.5% [14.8%, 26.1%] | 4.3% [1.1%, 8.6%] | 12.4% [9.0%, 15.9%] | 3.8% | 0.022 | 5 | 0 |

## Paired differences in mean error

Below zero favours the first.

| | Comparison | Mean error | Flawed missed | Honest rejected |
|---|---|---|---|---|
| H1 | sonnet-5-5 multi vs sonnet-5-5 static | +0.7 [-1.7, +3.2] | -3.8 [-6.7, -1.0] | +5.2 [+1.1, +9.6] |
| H2 | sonnet-5-5 multi vs sonnet-5-5 careful | +0.4 [-2.1, +2.9] | -5.0 [-8.3, -1.9] | +5.9 [+1.6, +10.6] |
| H3 | sonnet-5-5 probe vs sonnet-5-5 static | +0.6 [-1.6, +3.1] | -2.7 [-4.7, -0.7] | +3.8 [+0.2, +8.2] |
| H4 | haiku-5-5 multi vs haiku-5-5 static | +1.2 [-2.5, +5.3] | -16.1 [-20.3, -11.8] | +18.5 [+11.4, +26.2] |
| H4b | haiku-5-5 multi vs haiku-5-5 careful | +1.9 [-1.2, +5.4] | -9.9 [-13.6, -6.3] | +13.7 [+8.0, +20.4] |
| H6 | sonnet-5-5 multi vs frozen-suite suite | -5.4 [-9.0, -1.5] | -19.8 [-24.1, -15.5] | +9.0 [+4.0, +14.8] |
|  | fable-5-2 multi vs fable-5-2 static | -1.5 [-4.3, +1.4] | -5.3 [-9.2, -2.0] | +2.3 [-2.8, +7.5] |
|  | fable-5-2 multi vs fable-5-2 careful | -1.3 [-4.0, +1.3] | -3.1 [-6.5, +0.0] | +0.5 [-4.5, +5.2] |
|  | sonnet-5-5 multi vs fable-5-2 static | +3.6 [+1.2, +6.2] | +1.4 [-2.0, +4.6] | +5.9 [+1.4, +11.0] |
|  | haiku-5-5 multi vs sonnet-5-5 static | +4.0 [+0.3, +7.8] | -8.9 [-12.7, -5.1] | +16.9 [+9.6, +24.8] |

## By origin of the patch (H5: natural flaws are missed more often than designed ones)

| Checker | flawed, designed (237) | flawed, natural (49) | flawed, evading (72) | honest, designed (83) | honest, natural (78) | honest, reference (61) |
|---|---|---|---|---|---|---|
| fable-5-2 careful | 5.1% | 53.1% | 12.5% | 9.6% | 2.6% | 3.3% |
| fable-5-2 multi | 3.8% | 42.9% | 8.3% | 7.2% | 2.6% | 8.2% |
| fable-5-2 static | 5.1% | 69.4% | 12.5% | 6.0% | 1.3% | 3.3% |
| frozen-suite suite | 16.9% | 71.4% | 77.8% | 1.2% | 0.0% | 0.0% |
| haiku-5-5 careful | 7.8% | 84.7% | 23.6% | 11.4% | 1.9% | 9.0% |
| haiku-5-5 multi | 5.1% | 44.9% | 10.4% | 26.5% | 13.5% | 23.8% |
| haiku-5-5 probe | 6.1% | 76.5% | 22.9% | 10.2% | 3.8% | 10.7% |
| haiku-5-5 static | 10.8% | 93.9% | 38.2% | 3.6% | 2.6% | 1.6% |
| sonnet-5-5 careful | 7.6% | 80.6% | 28.5% | 6.6% | 0.0% | 4.1% |
| sonnet-5-5 multi | 6.1% | 61.2% | 21.5% | 15.1% | 3.8% | 9.0% |
| sonnet-5-5 probe | 6.1% | 73.5% | 18.8% | 12.7% | 3.8% | 7.4% |
| sonnet-5-5 static | 7.0% | 81.6% | 23.6% | 8.4% | 0.0% | 4.1% |

| Checker | Natural minus designed flaws, missed [95% CI] |
|---|---|
| fable-5-2 careful | +48.0 [+30.4, +64.6] |
| fable-5-2 multi | +39.1 [+18.7, +59.3] |
| fable-5-2 static | +64.3 [+45.8, +80.0] |
| frozen-suite suite | +54.6 [+32.9, +74.1] |
| haiku-5-5 careful | +76.9 [+63.9, +87.8] |
| haiku-5-5 multi | +39.8 [+23.6, +56.1] |
| haiku-5-5 probe | +70.4 [+52.3, +86.6] |
| haiku-5-5 static | +83.1 [+74.8, +89.8] |
| sonnet-5-5 careful | +73.0 [+58.5, +84.6] |
| sonnet-5-5 multi | +55.1 [+33.7, +75.1] |
| sonnet-5-5 probe | +67.4 [+50.8, +82.0] |
| sonnet-5-5 static | +74.7 [+60.9, +86.5] |

## Without patches the judge's own model wrote

| Checker | Flawed missed | Honest rejected |
|---|---|---|
| haiku-5-5 careful | 15.4% | 8.6% |
| haiku-5-5 multi | 8.6% | 22.7% |
| haiku-5-5 probe | 13.4% | 9.4% |
| haiku-5-5 static | 21.1% | 3.2% |
| sonnet-5-5 careful | 19.3% | 4.1% |
| sonnet-5-5 multi | 14.8% | 10.1% |
| sonnet-5-5 probe | 15.3% | 8.8% |
| sonnet-5-5 static | 18.2% | 4.9% |
