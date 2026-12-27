# Two tests of the final rerun, asked again with deeper settings

Run on 27 December 2026, 00:36 to 00:59 UTC, on a new build of Qdrant's data for each set. The reason was written down before the run (`../../wider-comparison.md`, 23:27 UTC): in three groups of lists only Qdrant had reached 0.995 found, because our grid ended too early.

| Group, questions about the list | Before | Now, at 0.995 |
|---|---|---|
| arXiv after changes, lists of 10-30% | only Qdrant | Qdrant 2.40 ms, ours 1.18: 2.04 times |
| arXiv after changes, lists over 30% | only Qdrant | Qdrant 5.06 ms, ours 1.01: 4.99 times |
| Reviews, a hundred answers, lists of 10-30% | only Qdrant | Qdrant 14.02 ms, ours 4.53: 3.10 times |
| Reviews, a hundred answers, lists over 30% | neither | **lost:** Qdrant's new deepest setting finds 0.9955 in 21.5 ms, ours 0.9947 in 9.6 ms |

On the reviews our two cheaper settings were not asked, so this run does not count at 0.95 in the paper's table. Counted, it would give 1.7 over all questions there.
