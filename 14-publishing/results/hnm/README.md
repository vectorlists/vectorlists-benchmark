# H&M: product pictures, filtered by real product attributes

100,100 products of 2,048 dimensions, cosine. The lists are the shop's own attributes (product group, colour, department and so on), so nothing about them is made up: 250 for tuning, 249 for the test, 72 of each asked.
Rules and dates: [wider-comparison.md](../../wider-comparison.md). Machine: 4 cores, 16 GB, noisy.

**Result: it passes the rule on all three of Qdrant's builds,** 2.7 to 4.4 times as fast over all questions and at least 1.73 times in every group. Every group reaches 0.99 found.

**How far this is an unseen result.** The test was run twice. The first run showed a bug in our extension, which was then repaired, so the lists of the second run were no longer unseen. There are no others to draw, since every attribute is used. **The first run's first build is the unseen result:** its index was fresh, so the bug could not show in its 10- and 100-answer lines.

| Qdrant's time divided by ours, 0.95 / 0.99 found | Default build | 64 links, depth 800 | The same, one segment asked for |
|---|---|---|---|
| **After the repair** (`test/`) | | | |
| 10 answers, all questions | 2.94 / 3.04 | 2.73 / 2.79 | 3.52 / 3.52 |
| lowest group | 2.30 | 1.88 | 1.73 |
| 100 answers, all questions | 3.55 / 3.55 | 4.05 / 4.05 | 4.41 / 4.41 |
| lowest group | 2.90 | 2.76 | 2.63 |
| After changing the lists, all questions | 2.64 / 2.64 | 3.59 / 3.59 | 2.72 / 2.72 |
| lowest group | 2.24 | 2.76 | 1.92 |
| **First run, with the bug** (`test-before-repair/`) | | | |
| 10 answers, all questions | 2.90 / 3.02 (unseen) | 2.82 / 2.44 | 2.85 / 2.43 |
| lowest group | 2.63 (unseen) | 1.52 | **0.00: only Qdrant reached 0.99**; next 1.05 |
| 100 answers, all questions | 3.52 / 3.52 (unseen) | 3.67 / 3.51 | 4.07 / 3.87 |
| lowest group | 2.99 (unseen) | 2.52 | 2.42 |
| After changing the lists, all questions | 2.86 / 2.86 | 3.45 / 3.45 | 3.50 / 3.50 |
| lowest group | 2.39 | 2.90 | 2.38 |

The machine was slower during the second run: on the later builds both systems took 1.2 to 1.8 times as long as in the first. They take turns within a run, so the ratios are fair, but differences between the two runs of a few tenths are noise.

**After the changes, the lower of two readings is given** for the repaired version. Qdrant was still reorganising its data in the first passes, which slowed it, so the table takes the lower ratio of all five passes and of the last three alone (`checks/settled.py`; all five gave 2.80, 4.03 and 3.03, lowest group 2.36). The first run's lines are from all five.

**Beyond the rule, above 0.99.** On lists over 30% with questions about something else, our settings stop at 0.990 for 10 answers, while Qdrant goes on to 0.999 in 3.5 to 5.5 ms. Deeper settings of ours were not asked.

## The bug the first run showed

Between the builds the lists are changed and changed back. Members that had left a list kept their codes in it until the list was packed anew, and took places among a search's candidates. When a question was near just those rows, they pushed out the valid answers.

| Our setting 2,000 : 100 : 3, 10 answers | Build 1 (fresh index) | Build 2 (after one round of changes) | Build 3 (after two) |
|---|---|---|---|
| Found, with the bug | 0.9987 | 0.9849 | 0.9824 |
| Questions, of 1,440, that got none of their ten | 0 | 8 | 10 |
| Found, repaired | 0.9987 | 0.9987 | 0.9986 |
| Questions that got none | 0 | 0 | 0 |

A row that was not on the list was never returned. The regression test is `extension/test/sql/leaving.sql`.

## Several clients

| Questions per second (repaired) | Found | 1 client | 4 clients | 8 clients |
|---|---|---|---|---|
| Ours, 2,000 : 100 : 3 | 0.999 | 1,558 to 1,866 | 5,188 to 6,327 | 5,205 to 6,986 |
| Ours, 8,000 : 300 : 3 | 1.000 | 1,356 to 1,607 | 4,798 to 6,971 | 4,475 to 6,636 |
| Qdrant 256 | 0.999 to 1.000 | 424 to 478 | 1,053 to 1,574 | 1,248 to 2,295 |
| Qdrant 512 | 0.999 to 1.000 | 307 to 413 | 889 to 1,218 | 1,083 to 1,788 |

The test program runs on the same four cores, so 8 clients say little more than 4.

## How it got there

**As first tuned, Qdrant won** (`before-change/`, tuning lists): 0.81 times over everything at 0.95 found, and 0.37 in the lowest group. Three causes, all ours: codes that were not rotated, blocks of codes too long for a page, and vectors stored outside their rows. All three were changed for every data set, before a test list was asked. On the tuning lists that gave 2.70 at 0.95 and 2.91 at 0.99, lowest group 2.48.

**Building:** ours 60 s for 1.09 million memberships, 437 MB beside the table (399 the lists alone). Qdrant 102 s (default), 265 s and 298 s; its folder, which holds the vectors as well, is 1.27 to 1.31 GB.

**What limits this result:** few lists hold more than 30% of the rows (3 for tuning, 2 in the test), so that group says little. Different attributes can name nearly the same rows, so a test list can resemble a tuning list. The table is small, and the machine is noisy.
