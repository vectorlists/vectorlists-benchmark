# Text-to-image: pictures searched with written questions

One million picture vectors of 200 dimensions and questions made from text (Yandex, public), compared by inner product. The questions do not look like the rows, which makes this set harder than the others.
Rules and dates: [wider-comparison.md](../../wider-comparison.md). Machine: 4 cores, 16 GB, noisy.

**Result: it passes the rule on all three of Qdrant's builds,** 1.6 to 3.6 times as fast over all questions, and in no group below 1.15 times. Both 0.95 and 0.99 found are reached in every group.

**How far this is an unseen result.** No setting was ever chosen on these lists. They were asked twice, though: the first test (below) showed that our settings stopped short of 0.99 on the longest lists, so deeper ones were taken from the tuning lists, and in between a bug found on H&M was repaired. The second test is the one that counts.

| Qdrant's time divided by ours, 0.95 / 0.99 found (`deeper/`) | Default build | One segment asked for | 64 links, depth 800 |
|---|---|---|---|
| 10 answers, all questions | 2.57 / 3.45 | 2.12 / 2.84 | 2.57 / 3.62 |
| lowest group | 1.39 | 1.34 | 1.78 |
| 100 answers, all questions | 2.06 / 2.01 | 1.88 / 2.10 | 2.90 / 2.30 |
| lowest group | 1.15 | 1.19 | 1.47 |
| After changing 26 lists, all questions | 2.08 / not reached | 1.62 / 8.13 | 2.06 / 4.21 |
| lowest group | 1.25 | 1.15 | 1.56 |

"Not reached": Qdrant's deepest setting found less than 0.99 over all questions. The 8.13 is that same setting just reaching it, and says little about normal use. Groups are lists up to 1%, 1–10%, 10–30% and over 30% of the rows, with questions about the list and about something else.

**After the changes, the lower of two readings is given.** Qdrant sometimes reorganises its data for a while after many changes. On the third build its answers still changed between the passes, and the first two were slower for both sides. The table therefore takes the lower ratio of all five passes and of the last three alone (`checks/settled.py`). In later tests the timing waits until Qdrant is done.

**Beyond the rule, above 0.99.** At 0.995 found we were level with Qdrant (1.01 times) on lists over 30% with questions about the list, on the default build. Our settings stop at 0.997 there, and two builds of Qdrant went further, in 7 and 23 ms. Deeper settings of ours were not asked.

## Several clients

| Questions per second, 4 clients | Found | Questions |
|---|---|---|
| Ours, 8,000 : 1,000 : 3 | 0.976 to 0.977 | 2,964 to 4,243 |
| Ours, 16,000 : 2,000 : 3 | 0.991 | 2,268 to 3,038 |
| Ours, 32,000 : 4,000 : 3 | 0.997 | 1,608 to 2,033 |
| Qdrant 256, by build | 0.980, 0.982, 0.992 | 974, 959, 545 |
| Qdrant 512, by build | 0.990, 0.992, 0.995 | 657, 729, 371 |

## The first test (`test/`)

It passed at 0.95 found (all questions 1.72 to 2.20 times, lowest group 1.28, after changes 1.06) and was incomplete at 0.99: on lists over 30% of the rows, and by a hair for 100 answers on those of 10–30%, Qdrant reached 0.99 and none of the settings we asked did. Ours stopped at 0.983 to 0.990, where it was 1.13 to 3.7 times as fast.
An earlier version of this page did not say so. It was also asked with Qdrant's second way of walking its graph (ACORN), which had been left out by mistake (`test/acorn-*`); the second test asks it everywhere except with several clients.

After the changes there was one loss beyond the rule: on lists of 1–10% with questions about the list, our most careful setting found every answer in 1.78 ms and Qdrant's one-segment build in 1.55 ms (0.87 times). The next setting, not asked there, would have been faster. In the second test it was asked, and no such loss remains.

## How it got there

**As first tuned, Qdrant won some groups** (`before-bound/`, tuning lists): 0.59 times on lists of 1–10% at 0.99 found, and 1.05 over everything. Two causes, both in our extension:

1. The index stored no row lengths for inner product, so searches had no error bound and could not stop early.
2. One bit per dimension is too little for 200 dimensions. Vectors under 384 dimensions now get codes of up to 512 bits: filled up with zeros and rotated, as the RaBitQ paper describes.

| On the tuning lists | 0.95 found | 0.99 found | Index |
|---|---|---|---|
| As first tuned, 200 bits | 1.91 | 1.05 | 1.0 GB, the lists alone |
| 256 bits | 2.00 | 1.85 | 1.3 GB in all |
| **512 bits (used)** | 2.66 | 3.04 | 1.7 GB in all, 1.6 the lists alone |
| 1,024 bits | 2.09 | 3.21 | 4.9 GB in all |

**Building:** ours 136 s for 10.0 million memberships. Qdrant 295 s (default), 349 s (one segment) and 1,204 s (64 links, depth 800).

**What limits this result:** 26 lists, 520 questions, made-up lists, one noisy machine that was slower during the third build. The first two builds ran before a restart of the machine and the third after it, on the same database.
