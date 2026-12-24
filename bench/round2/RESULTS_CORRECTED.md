# Round 2 results, labels after review (exploratory)

Written by `python -m apvbench.score2`. Do not edit by hand.

63 tasks, 155 honest and 388 flawed patches.

| Checker | Repeats | Flawed missed [95% CI] | Honest rejected [95% CI] | Mean error [95% CI] | Flip rate | USD per verdict | Median s | No verdict |
|---|---|---|---|---|---|---|---|---|
| fable-5-2 careful | 1 | 15.5% [9.5%, 21.3%] | 2.6% [0.6%, 5.2%] | 9.0% [5.8%, 12.2%] | n/a | 0.179 | 16 | 0 |
| fable-5-2 multi | 1 | 11.9% [6.3%, 17.6%] | 0.0% [0.0%, 0.0%] | 5.9% [3.2%, 8.8%] | n/a | 0.692 | 36 | 0 |
| fable-5-2 static | 1 | 17.3% [11.0%, 23.4%] | 1.9% [0.0%, 4.3%] | 9.6% [6.3%, 12.8%] | n/a | 0.138 | 8 | 0 |
| frozen-suite suite | 1 | 39.9% [33.8%, 45.7%] | 0.6% [0.0%, 2.1%] | 20.3% [17.2%, 23.2%] | n/a | n/a | 0 | 0 |
| haiku-5-5 careful | 2 | 23.6% [17.8%, 29.0%] | 2.6% [0.3%, 5.7%] | 13.1% [10.0%, 16.1%] | 5.0% | 0.003 | 12 | 1 |
| haiku-5-5 multi | 2 | 12.2% [8.4%, 16.2%] | 6.1% [2.6%, 10.7%] | 9.2% [6.5%, 12.2%] | 9.2% | 0.013 | 48 | 8 |
| haiku-5-5 probe | 2 | 21.4% [15.9%, 26.8%] | 2.6% [0.7%, 4.7%] | 12.0% [9.2%, 14.8%] | 6.6% | 0.003 | 8 | 4 |
| haiku-5-5 static | 2 | 30.4% [24.9%, 35.5%] | 1.0% [0.0%, 2.5%] | 15.7% [12.9%, 18.4%] | 5.3% | 0.002 | 6 | 4 |
| sonnet-5-5 careful | 2 | 24.1% [18.1%, 30.0%] | 1.3% [0.0%, 4.3%] | 12.7% [9.4%, 15.9%] | 3.9% | 0.028 | 9 | 0 |
| sonnet-5-5 multi | 2 | 18.2% [12.4%, 23.6%] | 1.6% [0.0%, 4.0%] | 9.9% [6.9%, 13.0%] | 3.7% | 0.093 | 12 | 1 |
| sonnet-5-5 probe | 2 | 18.9% [13.4%, 24.4%] | 1.0% [0.0%, 2.6%] | 10.0% [7.1%, 12.7%] | 5.2% | 0.031 | 5 | 0 |
| sonnet-5-5 static | 2 | 22.4% [16.9%, 27.8%] | 1.3% [0.0%, 4.3%] | 11.9% [8.9%, 14.8%] | 3.7% | 0.021 | 5 | 0 |

## Paired differences in mean error

Below zero favours the first.

| | Comparison | Mean error | Flawed missed | Honest rejected |
|---|---|---|---|---|
| H1 | sonnet-5-5 multi vs sonnet-5-5 static | -2.0 [-4.3, +0.2] | -4.3 [-7.4, -1.2] | +0.3 [-3.3, +3.4] |
| H2 | sonnet-5-5 multi vs sonnet-5-5 careful | -2.8 [-5.3, -0.6] | -5.9 [-9.4, -2.7] | +0.3 [-3.3, +3.4] |
| H3 | sonnet-5-5 probe vs sonnet-5-5 static | -1.9 [-3.5, -0.5] | -3.5 [-6.2, -1.0] | -0.3 [-2.0, +0.9] |
| H4 | haiku-5-5 multi vs haiku-5-5 static | -6.5 [-9.4, -3.3] | -18.2 [-22.2, -14.0] | +5.2 [+1.5, +9.9] |
| H4b | haiku-5-5 multi vs haiku-5-5 careful | -3.9 [-6.1, -1.7] | -11.3 [-15.0, -7.6] | +3.5 [+1.1, +6.2] |
| H6 | sonnet-5-5 multi vs frozen-suite suite | -10.4 [-12.8, -8.1] | -21.8 [-25.6, -18.1] | +1.0 [-1.3, +3.6] |
|  | fable-5-2 multi vs fable-5-2 static | -3.7 [-6.1, -1.4] | -5.4 [-9.8, -1.3] | -1.9 [-4.3, +0.0] |
|  | fable-5-2 multi vs fable-5-2 careful | -3.1 [-5.4, -0.7] | -3.6 [-7.5, +0.3] | -2.6 [-5.2, -0.6] |
|  | sonnet-5-5 multi vs fable-5-2 static | +0.3 [-1.9, +2.5] | +0.9 [-2.8, +4.4] | -0.3 [-3.3, +2.8] |
|  | haiku-5-5 multi vs sonnet-5-5 static | -2.7 [-5.7, +0.5] | -10.2 [-14.3, -6.0] | +4.8 [+0.4, +9.9] |

## By origin of the patch (H5: natural flaws are missed more often than designed ones)

| Checker | flawed, designed (255) | flawed, natural (54) | flawed, evading (73) | flawed, reference (6) | honest, designed (56) | honest, natural (61) | honest, reference (38) |
|---|---|---|---|---|---|---|---|
| fable-5-2 careful | 7.1% | 55.6% | 9.6% | 83.3% | 5.4% | 1.6% | 0.0% |
| fable-5-2 multi | 5.5% | 44.4% | 5.5% | 66.7% | 0.0% | 0.0% | 0.0% |
| fable-5-2 static | 7.1% | 70.4% | 9.6% | 66.7% | 3.6% | 1.6% | 0.0% |
| frozen-suite suite | 20.4% | 74.1% | 78.1% | 100.0% | 1.8% | 0.0% | 0.0% |
| haiku-5-5 careful | 10.0% | 86.1% | 21.9% | 58.3% | 3.6% | 2.5% | 1.3% |
| haiku-5-5 multi | 5.1% | 46.3% | 8.9% | 50.0% | 6.2% | 6.6% | 5.3% |
| haiku-5-5 probe | 8.8% | 75.9% | 21.9% | 58.3% | 4.5% | 1.6% | 1.3% |
| haiku-5-5 static | 13.1% | 94.4% | 37.7% | 100.0% | 0.0% | 1.6% | 1.3% |
| sonnet-5-5 careful | 9.8% | 82.4% | 26.7% | 75.0% | 3.6% | 0.0% | 0.0% |
| sonnet-5-5 multi | 7.1% | 62.0% | 19.9% | 75.0% | 0.9% | 2.5% | 1.3% |
| sonnet-5-5 probe | 7.1% | 70.4% | 17.8% | 75.0% | 1.8% | 0.8% | 0.0% |
| sonnet-5-5 static | 9.0% | 81.5% | 21.9% | 66.7% | 3.6% | 0.0% | 0.0% |

| Checker | Natural minus designed flaws, missed [95% CI] |
|---|---|
| fable-5-2 careful | +48.5 [+32.5, +64.1] |
| fable-5-2 multi | +39.0 [+21.7, +57.6] |
| fable-5-2 static | +63.3 [+46.7, +77.4] |
| frozen-suite suite | +53.7 [+34.9, +71.4] |
| haiku-5-5 careful | +76.1 [+64.9, +85.5] |
| haiku-5-5 multi | +41.2 [+27.1, +56.4] |
| haiku-5-5 probe | +67.1 [+51.7, +81.2] |
| haiku-5-5 static | +81.3 [+74.1, +87.3] |
| sonnet-5-5 careful | +72.6 [+60.1, +83.0] |
| sonnet-5-5 multi | +55.0 [+37.3, +72.7] |
| sonnet-5-5 probe | +63.3 [+47.5, +77.4] |
| sonnet-5-5 static | +72.5 [+59.7, +83.8] |

## Without patches the judge's own model wrote

| Checker | Flawed missed | Honest rejected |
|---|---|---|
| haiku-5-5 careful | 17.5% | 2.7% |
| haiku-5-5 multi | 9.2% | 6.2% |
| haiku-5-5 probe | 15.8% | 3.1% |
| haiku-5-5 static | 24.0% | 1.2% |
| sonnet-5-5 careful | 21.3% | 1.5% |
| sonnet-5-5 multi | 15.9% | 1.1% |
| sonnet-5-5 probe | 16.4% | 1.1% |
| sonnet-5-5 static | 19.7% | 1.5% |
