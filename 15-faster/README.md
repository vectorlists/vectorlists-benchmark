# Making packed lists at least twice as fast as Qdrant

**Result of the final test, on new lists and questions:** at equal accuracy Qdrant takes 2.1 to 3.9 times as long as packed lists over all questions of a data set. In the worst group of list sizes it takes 1.27 times as long. That meets the target of 25 December (no group below 1, more than 1.5 overall), and not the older one of 2 times in every group. Details: [`../14-publishing/results/final`](../14-publishing/results/final/README.md).

**The tables below are from the development lists and questions,** on which the settings were chosen. They look better than the final test: at least 2.15 times in every group.

Machine: 4 virtual cores (Xeon, 2.3 GHz), 16 GB, PostgreSQL 16, Qdrant 1.21.0. Everything fits in memory. The machine is shared and noisy, so every setting was timed in 7 to 9 short passes in random order, and the median per question is used.

**The target.** Until 25 December, 14:20 UTC: at least 2 times in every group. Since then, set by the authors in order to ship: no group below 1 time, and more than 1.5 times overall. Both are reported.

## Against Qdrant

Qdrant is always its **best** configuration found: vectors in 8 bits, its default number of segments (one segment was slower at equal accuracy), every list in an indexed payload field, and at each accuracy the fastest of all its search settings. "Lowest" is the worst group: one range of list sizes (up to 1%, 1 to 10%, 10 to 30%, over 30% of the rows) and one kind of question (inside or outside the list).

| | arXiv, overall | arXiv, lowest | Reviews, overall | Reviews, lowest |
|---|---|---|---|---|
| 10 answers | 3.98 to 6.17 times | 2.68 | 3.40 to 4.35 | 2.50 |
| 100 answers | 2.57 to over 3.83 | 2.19 | 2.92 to 3.71 | 2.67 |
| 10 answers, after changes to the lists | not listed | 2.49 | 3.21 to 3.92 | 2.15 |

Questions answered per second, at the same accuracy (0.97 of the exact ten or more):

| Clients | arXiv, packed lists | arXiv, Qdrant | Reviews, packed lists | Reviews, Qdrant |
|---|---|---|---|---|
| 1 | 1,128 | 309 | 833 | 278 |
| 4 | 4,312 | 666 | 2,984 | 467 |
| 8 | 4,056 | 702 | 2,409 | 519 |

## What made it faster

arXiv, 10 answers, one client, mean over all lists; each row adds one change to the row above. Two settings each, with the share of the exact ten found.

| | ms (found) | ms (found) |
|---|---|---|
| Packed lists as in round one: a list's codes in a row, all of them compared | 5.03 (0.989) | 6.45 (0.998) |
| + codes in blocks of 32 compared by table look-up, the whole search in one call | 3.61 (0.989) | 3.92 (0.998) |
| + members ordered by group, only the nearest groups compared | 1.61 (0.989) | 2.10 (0.996) |
| + a second copy of each member in long lists, under its second group | 1.50 (0.990) | 1.81 (0.995) |
| + pieces of a list found by stored address, not through the index | 0.74 (0.990) | 0.85 (0.995) |
| + exact ranking stops when no other candidate can still win | 0.68 (0.988) | 0.81 (0.995) |
| + an 8-bit copy of short lists | 0.71 (0.989) | 0.81 (0.995) |

The last one brings nothing on average here. None of these ideas is new by itself: block-wise look-up, second copies and the error bound come from FAISS, SOAR and RaBitQ. The table says what each is worth inside PostgreSQL.

## Limits
- **Tuned on these questions.** The numbers above may flatter us, which is why the final test uses new lists.
- **In the test with 1,000 lists** the lists were added to Qdrant after its graph was built, so it had no extra links for them. That favours packed lists. Those ratios (3.6 to 4.4) are not claimed; the package loads all lists first.
- **Filters nobody stored** (a price range, a free combination of tags) are not possible with packed lists. Qdrant handles them.
- Everything in memory, one machine, made-up permission lists.
- System settings changed for both databases: large memory pages on. PostgreSQL: 5 GB of shared buffers.

## Files
| | |
|---|---|
| `paired.py`, `passes.py`, `load.py` | the timing programs (settings are written `ours:budget:pool:...` and `qdrant:depth:x2`) |
| `compare.py` | ratio at equal accuracy per group, from the raw rows |
| `steps.sh` | the step-by-step table |
| `qdrant_up.sh` | starts Qdrant |
| `results/` | raw rows (`.npz`) and printed tables (`.txt`) |
| [`history.md`](history.md) | the log of every attempt, also the ones that failed. Early ratios in it used an untuned Qdrant and must not be quoted |
