# Runs on lists that no setting was chosen on

**`arxiv/` and `reviews/` in this folder are a second check, not the final test, which is in [`../final`](../final).** The lists and questions here were new, and they
showed a fault: lists with an 8-bit copy (up to 5,000 members) were no faster than Qdrant (about 1.1 ms against 1.2 ms). Lists without the copy were 2.1 to 6.3 times as fast.
The step-by-step run on the development lists had shown the same (2,310 members: 0.29 to 0.37 ms without the copy, 0.47 to 0.50 ms with it), and I had overlooked it.

What follows from it: faults found here are fixed first. Then completely new lists and questions are drawn with other random numbers, and that test is run once.

## All groups in this check, before the fix

Ratio = Qdrant's time divided by ours at equal accuracy; the lowest over our settings, inside and outside questions.

| | Lists up to 1% | 1 to 10% | 10 to 30% | over 30% |
|---|---|---|---|---|
| arXiv, 10 answers | **0.86** | 2.48 | 2.62 | 2.07 |
| arXiv, 100 answers | **0.89** | 2.17 | 2.22 | 1.89 |
| arXiv, after changes | 1.24 | 2.47 | 4.88 | 2.28 |
| Reviews, 10 answers | 1.59 | 1.74 | 2.73 | 2.01 |
| Reviews, 100 answers | 1.67 | 2.52 | 2.59 | 2.31 |
| Reviews, after changes | 1.27 | 1.47 | 3.02 | 2.17 |

**After the fix** (copy off, same lists, arXiv, 10 answers): 4,594 members 0.35 ms instead of 1.33; 2,315 members 0.30 instead of 0.78. Qdrant: 1.35 and 1.13 ms.

**A second fault, mine:** the disk filled up during Qdrant's first load of the reviews and it stopped merging. It was rebuilt from nothing before it was timed (`load-qdrant-reviews-disk-full.txt` is the failed load).
Our own build of the reviews ran beside other light work, so its 1,169 s is not a clean number.
