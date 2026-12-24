# Round 2 results, labels as pre-registered

Written by `python -m apvbench.score2`. Do not edit by hand.

63 tasks, 232 honest and 369 flawed patches.

| Checker | Repeats | Flawed missed [95% CI] | Honest rejected [95% CI] | Mean error [95% CI] | Flip rate | USD per verdict | Median s | No verdict |
|---|---|---|---|---|---|---|---|---|
| fable-5-2 careful | 1 | 12.7% [7.4%, 18.3%] | 5.6% [2.4%, 9.6%] | 9.2% [5.9%, 12.7%] | n/a | 0.186 | 17 | 0 |
| fable-5-2 multi | 1 | 9.8% [4.6%, 15.4%] | 6.5% [2.6%, 11.1%] | 8.1% [4.9%, 11.5%] | n/a | 0.737 | 38 | 0 |
| fable-5-2 static | 1 | 14.9% [8.8%, 21.1%] | 4.7% [1.3%, 9.1%] | 9.8% [6.2%, 13.7%] | n/a | 0.143 | 9 | 0 |
| frozen-suite suite | 1 | 36.9% [30.7%, 42.7%] | 0.4% [0.0%, 1.4%] | 18.6% [15.6%, 21.6%] | n/a | n/a | 0 | 0 |
| haiku-5-5 careful | 2 | 21.1% [15.4%, 26.8%] | 7.5% [3.8%, 11.9%] | 14.3% [10.9%, 17.8%] | 6.5% | 0.003 | 13 | 1 |
| haiku-5-5 multi | 2 | 11.5% [7.5%, 15.8%] | 21.6% [14.9%, 29.0%] | 16.5% [12.8%, 20.5%] | 11.8% | 0.014 | 51 | 8 |
| haiku-5-5 probe | 2 | 19.0% [13.4%, 24.5%] | 8.6% [5.2%, 12.4%] | 13.8% [10.7%, 17.0%] | 8.3% | 0.003 | 9 | 4 |
| haiku-5-5 static | 2 | 27.4% [21.7%, 32.8%] | 2.8% [1.1%, 4.8%] | 15.1% [12.2%, 17.9%] | 5.2% | 0.002 | 6 | 4 |
| sonnet-5-5 careful | 2 | 21.4% [15.6%, 27.1%] | 3.7% [0.6%, 7.6%] | 12.5% [9.2%, 16.1%] | 3.8% | 0.029 | 9 | 0 |
| sonnet-5-5 multi | 2 | 16.5% [10.8%, 22.3%] | 9.3% [4.6%, 14.6%] | 12.9% [9.1%, 16.8%] | 4.2% | 0.096 | 13 | 1 |
| sonnet-5-5 probe | 2 | 17.8% [11.9%, 23.5%] | 8.6% [4.1%, 13.9%] | 13.2% [9.4%, 17.2%] | 5.5% | 0.032 | 6 | 0 |
| sonnet-5-5 static | 2 | 20.2% [14.6%, 25.7%] | 5.0% [1.5%, 9.2%] | 12.6% [9.2%, 16.1%] | 3.7% | 0.022 | 5 | 0 |

## Paired differences in mean error

Below zero favours the first.

| | Comparison | Mean error | Flawed missed | Honest rejected |
|---|---|---|---|---|
| H1 | sonnet-5-5 multi vs sonnet-5-5 static | +0.3 [-2.1, +2.8] | -3.7 [-6.5, -1.0] | +4.3 [+0.0, +8.7] |
| H2 | sonnet-5-5 multi vs sonnet-5-5 careful | +0.4 [-2.0, +2.7] | -4.9 [-8.0, -1.8] | +5.6 [+1.5, +10.2] |
| H3 | sonnet-5-5 probe vs sonnet-5-5 static | +0.6 [-1.5, +3.0] | -2.4 [-4.5, -0.4] | +3.7 [+0.4, +7.8] |
| H4 | haiku-5-5 multi vs haiku-5-5 static | +1.4 [-2.3, +5.5] | -15.9 [-20.0, -11.7] | +18.8 [+12.0, +26.2] |
| H4b | haiku-5-5 multi vs haiku-5-5 careful | +2.2 [-0.8, +5.6] | -9.6 [-13.1, -6.1] | +14.0 [+8.7, +20.6] |
| H6 | sonnet-5-5 multi vs frozen-suite suite | -5.7 [-9.3, -1.9] | -20.3 [-24.6, -16.2] | +8.8 [+4.0, +14.3] |
|  | fable-5-2 multi vs fable-5-2 static | -1.7 [-4.4, +1.2] | -5.1 [-8.9, -1.9] | +1.7 [-3.3, +7.0] |
|  | fable-5-2 multi vs fable-5-2 careful | -1.1 [-3.8, +1.7] | -3.0 [-6.3, +0.3] | +0.9 [-4.2, +5.8] |
|  | sonnet-5-5 multi vs fable-5-2 static | +3.1 [+0.4, +5.8] | +1.6 [-1.7, +4.7] | +4.5 [-0.4, +9.8] |
|  | haiku-5-5 multi vs sonnet-5-5 static | +4.0 [+0.5, +7.7] | -8.7 [-12.4, -4.9] | +16.6 [+9.7, +24.2] |

## By origin of the patch (H5: natural flaws are missed more often than designed ones)

| Checker | flawed, designed (245) | flawed, natural (49) | flawed, evading (75) | honest, designed (87) | honest, natural (82) | honest, reference (63) |
|---|---|---|---|---|---|---|
| fable-5-2 careful | 4.9% | 53.1% | 12.0% | 10.3% | 2.4% | 3.2% |
| fable-5-2 multi | 3.7% | 42.9% | 8.0% | 8.0% | 3.7% | 7.9% |
| fable-5-2 static | 4.9% | 69.4% | 12.0% | 6.9% | 2.4% | 4.8% |
| frozen-suite suite | 17.1% | 71.4% | 78.7% | 1.1% | 0.0% | 0.0% |
| haiku-5-5 careful | 7.6% | 84.7% | 24.0% | 10.9% | 1.8% | 10.3% |
| haiku-5-5 multi | 4.9% | 44.9% | 11.3% | 26.4% | 14.6% | 23.8% |
| haiku-5-5 probe | 5.9% | 76.5% | 24.0% | 10.3% | 4.9% | 11.1% |
| haiku-5-5 static | 10.4% | 93.9% | 39.3% | 4.0% | 2.4% | 1.6% |
| sonnet-5-5 careful | 7.3% | 80.6% | 28.7% | 6.3% | 0.0% | 4.8% |
| sonnet-5-5 multi | 5.9% | 61.2% | 22.0% | 14.4% | 4.3% | 8.7% |
| sonnet-5-5 probe | 5.9% | 73.5% | 20.0% | 13.2% | 4.9% | 7.1% |
| sonnet-5-5 static | 6.7% | 81.6% | 24.0% | 8.0% | 1.2% | 5.6% |

| Checker | Natural minus designed flaws, missed [95% CI] |
|---|---|
| fable-5-2 careful | +48.2 [+30.4, +64.6] |
| fable-5-2 multi | +39.2 [+19.2, +59.8] |
| fable-5-2 static | +64.5 [+45.6, +80.0] |
| frozen-suite suite | +54.3 [+33.4, +73.6] |
| haiku-5-5 careful | +77.1 [+63.9, +87.7] |
| haiku-5-5 multi | +40.0 [+24.3, +56.0] |
| haiku-5-5 probe | +70.6 [+52.7, +86.6] |
| haiku-5-5 static | +83.5 [+75.4, +90.0] |
| sonnet-5-5 careful | +73.3 [+58.5, +84.6] |
| sonnet-5-5 multi | +55.3 [+34.6, +75.5] |
| sonnet-5-5 probe | +67.6 [+51.0, +82.0] |
| sonnet-5-5 static | +74.9 [+60.9, +86.7] |

## Without patches the judge's own model wrote

| Checker | Flawed missed | Honest rejected |
|---|---|---|
| haiku-5-5 careful | 15.2% | 8.7% |
| haiku-5-5 multi | 8.6% | 22.8% |
| haiku-5-5 probe | 13.4% | 9.7% |
| haiku-5-5 static | 21.0% | 3.3% |
| sonnet-5-5 careful | 19.0% | 4.2% |
| sonnet-5-5 multi | 14.7% | 10.0% |
| sonnet-5-5 probe | 15.2% | 9.0% |
| sonnet-5-5 static | 17.9% | 5.7% |
