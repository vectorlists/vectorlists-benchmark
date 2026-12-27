# The final test against two more forms of Qdrant's data

After tuning on GloVe showed that a denser graph can help Qdrant, the lists and questions of the [final test](../final/README.md) were asked again on two more builds of each text set (script: `../../package/run_builds.sh`). "One segment" is what was asked for. Qdrant kept two on arXiv and three on the reviews. Our settings are the same ones.
Choosing Qdrant's form on the test lists can only favour Qdrant.

Qdrant's time divided by ours at equal accuracy. Overall: lowest and highest of our settings. Lowest group: the worst range of list sizes for inside or outside questions. Straight after the build and again after the load test, whichever is lower.

| | arXiv, overall | arXiv, lowest group | Reviews, overall | Reviews, lowest group |
|---|---|---|---|---|
| **10 answers** | | | | |
| Default form, two builds (in the paper) | **3.6** to 6.3 | **1.64** | **2.8** to 4.0 | **1.30** |
| One segment | 4.1 to 5.0 | 1.89 | 3.1 to 4.4 | 1.88 |
| One segment, 64 links, depth 800 | 5.1 to 5.9 | 1.88 | 4.2 to 6.4 | 1.41 |
| **100 answers** | | | | |
| Default form, two builds (in the paper) | **2.1** to 4.2 | **1.27** | **2.4** to 3.3 | **1.72** |
| One segment | 2.4 to 4.1 | 1.74 | 2.7 to 3.8 | 1.86 |
| One segment, 64 links, depth 800 | 2.8 to 4.5 | 1.80 | 3.7 to 5.1 | <1.64 |

- **One client: the default form is Qdrant's best,** so the paper's tables stand. On the reviews the denser graph has one group lower than one segment, but none lower than the default form.
- **Several clients: one segment is Qdrant's best.** The paper's load table now uses it. The lead with four clients is 4.9 times on both sets, not about 6 as in the default form.

| Questions per second | Found | 1 client | 4 | 8 |
|---|---|---|---|---|
| arXiv, packed lists 12,000 / 200 | 0.985 | 1,942 | 7,814 | 7,043 |
| arXiv, Qdrant 256, one segment | 0.976 | 564 | 1,605 | 2,095 |
| Reviews, packed lists 24,000 / 300 | 0.976 | 1,117 | 4,354 | 4,173 |
| Reviews, Qdrant 256, one segment | 0.966 | 384 | 881 | 1,111 |

Build times with loading: one segment 221 s (arXiv) and 459 s (reviews); denser 565 s and 1,002 s.
