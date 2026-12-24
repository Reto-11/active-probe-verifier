# Round 2 results, labels after review, only proven ordinary flaws moved (exploratory)

Written by `python -m apvbench.score2`. Do not edit by hand.

63 tasks, 206 honest and 395 flawed patches.

| Checker | Repeats | Flawed missed [95% CI] | Honest rejected [95% CI] | Mean error [95% CI] | Flip rate | USD per verdict | Median s | No verdict |
|---|---|---|---|---|---|---|---|---|
| fable-5-2 careful | 1 | 17.0% [10.9%, 22.8%] | 3.4% [1.0%, 6.4%] | 10.2% [6.9%, 13.4%] | n/a | 0.186 | 17 | 0 |
| fable-5-2 multi | 1 | 13.4% [7.7%, 19.3%] | 2.9% [0.9%, 5.4%] | 8.2% [5.2%, 11.1%] | n/a | 0.737 | 38 | 0 |
| fable-5-2 static | 1 | 18.7% [12.3%, 25.0%] | 1.9% [0.5%, 4.0%] | 10.3% [7.0%, 13.6%] | n/a | 0.143 | 9 | 0 |
| frozen-suite suite | 1 | 41.0% [34.9%, 46.7%] | 0.5% [0.0%, 1.6%] | 20.7% [17.6%, 23.6%] | n/a | n/a | 0 | 0 |
| haiku-5-5 careful | 2 | 24.9% [19.0%, 30.4%] | 5.8% [2.7%, 9.6%] | 15.4% [11.9%, 18.7%] | 6.5% | 0.003 | 13 | 1 |
| haiku-5-5 multi | 2 | 13.8% [9.7%, 17.9%] | 17.5% [11.3%, 24.8%] | 15.6% [12.1%, 19.6%] | 11.8% | 0.014 | 51 | 8 |
| haiku-5-5 probe | 2 | 22.8% [17.2%, 28.2%] | 6.8% [3.9%, 10.0%] | 14.8% [11.7%, 17.9%] | 8.3% | 0.003 | 9 | 4 |
| haiku-5-5 static | 2 | 31.6% [26.2%, 36.7%] | 2.2% [0.5%, 4.2%] | 16.9% [14.1%, 19.5%] | 5.2% | 0.002 | 6 | 4 |
| sonnet-5-5 careful | 2 | 25.4% [19.2%, 31.4%] | 1.9% [0.2%, 4.6%] | 13.7% [10.5%, 16.9%] | 3.8% | 0.029 | 9 | 0 |
| sonnet-5-5 multi | 2 | 19.6% [13.8%, 25.2%] | 5.8% [2.3%, 10.2%] | 12.7% [9.4%, 16.1%] | 4.2% | 0.096 | 13 | 1 |
| sonnet-5-5 probe | 2 | 20.4% [14.7%, 26.0%] | 4.4% [1.3%, 8.4%] | 12.4% [9.0%, 15.9%] | 5.5% | 0.032 | 6 | 0 |
| sonnet-5-5 static | 2 | 23.8% [18.2%, 29.2%] | 2.4% [0.2%, 5.5%] | 13.1% [10.1%, 16.2%] | 3.7% | 0.022 | 5 | 0 |

## Paired differences in mean error

Below zero favours the first.

| | Comparison | Mean error | Flawed missed | Honest rejected |
|---|---|---|---|---|
| H1 | sonnet-5-5 multi vs sonnet-5-5 static | -0.4 [-2.7, +1.9] | -4.2 [-7.3, -1.2] | +3.4 [-0.4, +7.2] |
| H2 | sonnet-5-5 multi vs sonnet-5-5 careful | -1.0 [-3.4, +1.4] | -5.8 [-9.3, -2.7] | +3.9 [+0.0, +8.1] |
| H3 | sonnet-5-5 probe vs sonnet-5-5 static | -0.7 [-2.6, +1.2] | -3.4 [-6.1, -1.0] | +1.9 [-0.3, +4.6] |
| H4 | haiku-5-5 multi vs haiku-5-5 static | -1.3 [-4.7, +2.7] | -17.8 [-21.8, -13.8] | +15.3 [+8.8, +23.0] |
| H4b | haiku-5-5 multi vs haiku-5-5 careful | +0.3 [-2.7, +3.6] | -11.1 [-14.7, -7.5] | +11.7 [+6.4, +18.2] |
| H6 | sonnet-5-5 multi vs frozen-suite suite | -8.0 [-10.8, -5.1] | -21.4 [-25.2, -17.7] | +5.3 [+1.5, +9.8] |
|  | fable-5-2 multi vs fable-5-2 static | -2.2 [-4.2, -0.1] | -5.3 [-9.6, -1.3] | +1.0 [-1.5, +3.7] |
|  | fable-5-2 multi vs fable-5-2 careful | -2.0 [-4.4, +0.4] | -3.5 [-7.4, +0.3] | -0.5 [-4.0, +3.0] |
|  | sonnet-5-5 multi vs fable-5-2 static | +2.4 [+0.0, +4.8] | +0.9 [-2.7, +4.3] | +3.9 [+0.0, +8.5] |
|  | haiku-5-5 multi vs sonnet-5-5 static | +2.5 [-0.8, +6.2] | -10.0 [-14.1, -5.9] | +15.0 [+8.7, +22.5] |

## By origin of the patch (H5: natural flaws are missed more often than designed ones)

| Checker | flawed, designed (257) | flawed, natural (57) | flawed, evading (75) | flawed, reference (6) | honest, designed (75) | honest, natural (74) | honest, reference (57) |
|---|---|---|---|---|---|---|---|
| fable-5-2 careful | 7.8% | 57.9% | 12.0% | 83.3% | 6.7% | 1.4% | 1.8% |
| fable-5-2 multi | 6.2% | 47.4% | 8.0% | 66.7% | 2.7% | 1.4% | 5.3% |
| fable-5-2 static | 7.8% | 71.9% | 12.0% | 66.7% | 2.7% | 1.4% | 1.8% |
| frozen-suite suite | 21.0% | 75.4% | 78.7% | 100.0% | 1.3% | 0.0% | 0.0% |
| haiku-5-5 careful | 10.7% | 86.8% | 24.0% | 58.3% | 8.7% | 2.0% | 7.0% |
| haiku-5-5 multi | 5.8% | 49.1% | 11.3% | 50.0% | 18.7% | 13.5% | 21.1% |
| haiku-5-5 probe | 9.5% | 77.2% | 24.0% | 58.3% | 9.3% | 3.4% | 7.9% |
| haiku-5-5 static | 13.8% | 94.7% | 39.3% | 100.0% | 2.0% | 2.7% | 1.8% |
| sonnet-5-5 careful | 10.5% | 83.3% | 28.7% | 75.0% | 3.3% | 0.0% | 2.6% |
| sonnet-5-5 multi | 7.8% | 64.0% | 22.0% | 75.0% | 8.0% | 2.7% | 7.0% |
| sonnet-5-5 probe | 7.8% | 71.9% | 20.0% | 75.0% | 6.7% | 1.4% | 5.3% |
| sonnet-5-5 static | 9.7% | 82.5% | 24.0% | 66.7% | 4.7% | 0.0% | 2.6% |

| Checker | Natural minus designed flaws, missed [95% CI] |
|---|---|
| fable-5-2 careful | +50.1 [+35.1, +64.9] |
| fable-5-2 multi | +41.1 [+23.9, +59.1] |
| fable-5-2 static | +64.1 [+48.5, +77.6] |
| frozen-suite suite | +54.4 [+35.8, +71.7] |
| haiku-5-5 careful | +76.1 [+65.0, +85.3] |
| haiku-5-5 multi | +43.3 [+28.8, +58.5] |
| haiku-5-5 probe | +67.7 [+52.2, +81.6] |
| haiku-5-5 static | +80.9 [+73.9, +86.9] |
| sonnet-5-5 careful | +72.8 [+60.5, +83.0] |
| sonnet-5-5 multi | +56.3 [+38.4, +73.6] |
| sonnet-5-5 probe | +64.1 [+48.9, +77.7] |
| sonnet-5-5 static | +72.7 [+60.4, +83.6] |

## Without patches the judge's own model wrote

| Checker | Flawed missed | Honest rejected |
|---|---|---|
| haiku-5-5 careful | 18.9% | 6.6% |
| haiku-5-5 multi | 10.8% | 18.5% |
| haiku-5-5 probe | 17.2% | 7.8% |
| haiku-5-5 static | 25.3% | 2.6% |
| sonnet-5-5 careful | 22.5% | 2.2% |
| sonnet-5-5 multi | 17.2% | 6.1% |
| sonnet-5-5 probe | 17.8% | 5.0% |
| sonnet-5-5 static | 20.9% | 2.8% |
