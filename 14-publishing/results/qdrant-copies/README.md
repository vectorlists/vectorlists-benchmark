# Qdrant with smaller compressed copies: 2 bits and 1 bit per number

Run on 26 and 27 December 2026, on the lists and questions of the final test, ten answers, one client. Qdrant 1.21.0 in its default form, built once with each copy. Ours was asked in the same passes with two settings.
Time in ms at which Qdrant finds a given share, and in brackets that time divided by the mean of our two settings in the same run, which takes out the drift of the machine:

| | arXiv, 0.95 | arXiv, 0.98 | reviews, 0.95 | reviews, 0.98 |
|---|---|---|---|---|
| 8 bits (used in the paper) | **1.91** (2.24) | **2.87** (3.36) | **2.32** (1.80) | **3.79** (2.94) |
| 2 bits | 2.29 (2.76) | 3.73 (4.50) | 2.53 (1.90) | 4.03 (3.02) |
| 1 bit | 2.28 (3.02) | not reached | 3.03 (2.33) | 6.86 (5.26) |

- **No smaller copy makes Qdrant faster at equal accuracy.** On lists of up to 1% of the reviews the 1-bit and the 8-bit build are about equal, near 1.2 ms.
- **The new 8-bit build was faster than the ones before.** It is the same form as in the first two runs. So it counts in the paper's table at fixed accuracies, and lowers it: over all questions at 0.95 found from 2.8 to 2.2 on arXiv and from 3.0 to 2.1 on the reviews. A part of that is ours: the cheapest settings (8,000 and 16,000 members) were not asked here.
