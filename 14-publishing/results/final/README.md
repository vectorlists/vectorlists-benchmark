# The final test

25 December 2026. New lists and new questions (`unseen_lists.py`, second draw), the settings fixed beforehand, the extension frozen at commit `2ed23e2`. 38 lists and 760 questions on arXiv, 32 lists and 640 questions on the reviews.

| File | What it holds |
|---|---|
| `arxiv/`, `reviews/` | The test: 10 answers, 100 answers, several clients, changes, and lists after changes |
| `groups.txt` | Every group of list sizes, inside and outside questions, with intervals |
| `lists-below.txt` | The same list by list |
| `arxiv-again/` | arXiv timed again, see below |
| `load-*.txt` | Loading both servers: times and sizes |
| `not-valid/` | A run with a wrong query, kept as a record |

## What went wrong, and what was done

1. **Qdrant's speed depends on the build.** The arXiv build used here ended with 4 segments. The run after the changes was about 22% faster for Qdrant and no faster for us, so I timed arXiv again. The same script and settings then gave a build
   with 3 segments that was about 25% faster. Against it, the lowest group is 1.52 times instead of 2.12, and all questions together 3.4 to 3.9 times instead of 4.9 to 6.3. **The whole test was therefore repeated on newly built Qdrant data for
   both sets, in [`../final-rebuilt`](../final-rebuilt). For each comparison the paper reports the run that is less favourable to us.**
2. **The exact query inside PostgreSQL was not exact.** The planner answered it from the graph. This spoiled the rows "exact" and "tuned" of the comparison with pgvector, not the comparison with Qdrant. Fixed and run again; see `not-valid/`.

No setting of ours or of Qdrant's was changed after seeing these lists.

## Both runs side by side

Qdrant's time divided by ours at equal accuracy: over all questions (lowest and highest of our settings), and the lowest in any range of list sizes for inside or outside questions. **Bold** is the run the paper uses, the one on which we did worse on average.

| | First build, all | lowest | Second build, all | lowest |
|---|---|---|---|---|
| arXiv, 10 answers | 4.9 to 6.3 | 2.12 | **3.6 to 3.9** | **1.64** |
| arXiv, 100 answers | 2.8 to 4.2 | 1.79 | **2.1 to 2.9** | **1.27** |
| arXiv, after changes | 4.2 to 4.7 | 2.00 | **3.9 to 4.6** | **1.74** |
| Reviews, 10 answers | **3.0 to 3.8** | **1.30** | 2.8 to 4.0 | 1.50 |
| Reviews, 100 answers | **2.4 to 3.0** | **1.95** | 2.5 to 3.3 | 1.72 |
| Reviews, after changes | 3.2 to 3.6 | 1.54 | **3.1 to 3.5** | **1.42** |

**The target of 25 December holds:** no group below 1 time, and more than 1.5 times overall. **The older target does not:** not every group reaches 2 times.

Some ratios for short lists are upper limits, because Qdrant finds every right row there and packed lists find slightly fewer: on arXiv 0.995 at the most careful setting for ten answers, and at least 0.9995 for a hundred.
