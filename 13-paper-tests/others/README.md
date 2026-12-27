# Other systems on our two data sets

Step 3 of the [test plan](../README.md), 24 December 2026. Same rows, same lists, same questions and same marking as [round one](../round-one/README.md).
One client, one question at a time, one system on the machine at a time.

## The answer

**Over all lists together, only Qdrant is faster than our best design. On short lists no other system is. On long lists most are.**

- **All lists together:** Qdrant needs 2.0 ms on arXiv and our packed runs plus graph 3.0. On the reviews they are level (3.7 and 4.2). Milvus, OpenSearch, Vespa and Weaviate take 1.4 to 2.4 times as long as ours, ParadeDB 4 to 7 times.
- **Lists under 10% of the rows: ours leads.** Qdrant is level on arXiv and takes 1.5 times as long on the reviews. Every other system takes at least 2.5 times as long. No system finds more there than ours by over 0.01.
- **Lists of 10% and more: ours trails.** We take 2.5 times as long as Qdrant on arXiv and 1.8 times on the reviews, where Qdrant also finds more (0.939 against 0.894). Milvus is faster than ours there too, and so are Weaviate on arXiv and Vespa on the reviews.
- **0.95 on every single list:** ours is first on arXiv. On the reviews our fastest design never gets there; Qdrant, Milvus and our packed runs without a graph do, at about 8 ms each.
- **The problem this project started from is not only pgvector's.** Vespa with its default settings, OpenSearch without an optional setting, and Weaviate's default walk also miss rows when the question comes from outside the list.

Claim 3 of the plan (within a factor of two of the best engine) holds over all lists: 1.5 and 1.1. It does **not** hold for lists of 10% and more on arXiv, where it is 2.5. Load is not tested yet.

## Speed at equal accuracy

Each system at its own fastest setting that finds 0.95 of the exact ten. Milliseconds, mean over all questions; processor time in brackets.

| System | List given as | arXiv, on average | Reviews, on average | arXiv, every list | Reviews, every list |
|---|---|---|---|---|---|
| Qdrant 1.21 | copied | **2.0** (2.8) | **3.7** (7.6) | 4.1 (6.1) | **8.1** (20.6) |
| **Packed runs plus graph, ours** | packed list | 3.0 (2.8) | 4.2 (3.9) | **3.0** (2.8) | not reached |
| **Packed runs, ours** | packed list | 4.4 (4.2) | 8.4 (8.2) | 4.7 (4.6) | 8.6 (8.4) |
| OpenSearch 3.10 | joined | 4.8 (4.5) | 7.2 (7.2) | 12.8 (12.9) | 16.3 (15.7) |
| Milvus 3.0 | copied | 5.5 (9.1) | 6.0 (13.5) | 6.5 (11.7) | 8.4 (20.6) |
| Vespa 8.806 | copied | 5.7 (6.7), 14 of 574 answers short | 6.5 (7.9) | 22.0 (28.3) | not reached |
| Weaviate 1.41 | copied | 7.3 (7.1) | 8.8 (9.5) | 8.7 (8.0) | 14.3 (13.8) |
| **Codes once per parent, plus graph, ours** | joined | 18.6 (18.0) | 10.2 (9.8) | not reached | not reached |
| ParadeDB 0.28.3 | joined | 22.5 (21.9) | 17.5 (16.7) | 31.5 (30.9) | 26.5 (26.2) |

- **Copied:** the numbers of the lists a row is on are written into the row.
- **Joined:** the list is kept once, in its own table, index or parent row, and the system looks it up.
- **Packed list:** ours. Each list holds the short codes of its rows, in a Postgres table next to the data. That is a copy too, on the side of the list.

Intervals, 95th percentiles and settings: [`table-arxiv.md`](results/table-arxiv.md), [`table-reviews.md`](results/table-reviews.md).

### By size of the list

Same settings as in "on average" above. Milliseconds, by share of all rows the list allows.

| | arXiv: 0–1% | 1–10% | 10–30% | over 30% | Reviews: 0–1% | 1–10% | 10–30% | over 30% |
|---|---|---|---|---|---|---|---|---|
| **Packed runs plus graph, ours** | 1.2 | 2.0 | 4.8 | 4.9 | 1.2 | 2.9 | 8.3 | 8.5 |
| **Packed runs, ours** | **0.8** | **1.6** | 4.3 | 13.1 | **1.0** | **2.7** | 6.8 | 32.0 |
| Qdrant, copied | 1.3 | 2.1 | **2.1** | **1.8** | 2.1 | 4.2 | **4.7** | 4.6 |
| Milvus, copied | 3.4 | 7.2 | 3.7 | 3.1 | 4.0 | 8.3 | 6.7 | 4.6 |
| Vespa, copied | 2.7 | 6.6 | 6.6 | 3.4 | 3.8 | 10.7 | 6.1 | **4.1** |
| OpenSearch, joined | 2.0 | 5.5 | 5.2 | 3.2 | 2.9 | 12.4 | 6.1 | 6.1 |
| Weaviate, copied | 2.4 | 11.0 | 3.4 | 2.2 | 3.6 | 15.6 | 8.4 | 5.8 |

Milvus, OpenSearch, Vespa and Weaviate are slowest between 1% and 10%: too many rows to compare one by one, too few for a graph. Packed runs do well there.
Above 10% we read a long list or fall back on pgvector's graph, and both are slower than the graphs of Qdrant and Milvus. I noticed the split at 10% in these results, so it needs checking on the test questions.

## Questions from outside the list

The case we started from: the list lines up with the text, and the question is about something else. Lists between 1% and 30% of the rows; share found of the exact ten.

| System and setting | arXiv: inside | arXiv: **outside** | Reviews: inside | Reviews: **outside** |
|---|---|---|---|---|
| pgvector, untouched | 0.911 | **0.610**, 38 of 210 answers short | 0.763 | **0.520** |
| Vespa, its defaults | 0.980 | **0.741**, 36 of 210 short | 0.881 | **0.721**, 5 of 100 short |
| Vespa, filter-first route off | 0.994 | 0.996 | 0.946 | 0.934 |
| OpenSearch, exact-search setting off (its default), depth 256 | 0.981 | **0.856** | 0.908 | **0.645** |
| The same, depth 1,024 | 0.998 | **0.842** | 0.968 | **0.815** |
| OpenSearch, lists up to 160,000 rows searched exactly, depth 256 | 0.996 | 0.987 | 0.991 | 0.969 |
| Weaviate, default walk, depth 128 | 0.980 | **0.911** | 0.922 | **0.804** |
| Weaviate, its `sweeping` walk, depth 128 | 0.996 | 0.999 | 0.969 | 0.967 |
| Milvus, depth 64 | 0.994 | 0.982 | 0.973 | 0.971 |
| Qdrant, depth 128 | 0.997 | 0.983 | 0.989 | 0.968 |
| **Packed runs, ours** | 0.998 | 0.977 | 1.000 | 0.989 |

- **Vespa** checks the filter before the distance when under 20% of the rows are allowed ([`filter-first-threshold`](https://docs.vespa.ai/en/reference/schemas/schemas.html), default 0.2). 35 of its 36 short answers on arXiv were
  completely empty, with status 200 and no error. Exploring more hardly helped: 31 were still short. Turning the route off did. Searching lists under 5% exactly was enough on the reviews, but left 14 short on arXiv. Its [2025 guide](https://blog.vespa.ai/tweaking-ann-parameters/) still gives 0.00 as the default, so an upgrade can bring this in.
  [A post of 5 December](https://queryquotient.com/blog/vespa-nearest-neighbor-filters) found empty answers too, for a filter unrelated to the text that allowed 2.1% of the rows. With lists that line up with the text we see them up to 17.6%.
- **OpenSearch** falls back to an exact search only when its walk [returns fewer than ten rows](https://docs.opensearch.org/latest/vector-search/filter-search-knn/efficient-knn-filtering/). Ten poor rows are enough to stop it, which fits what we see: no short answers, but wrong ones.
  Its setting `knn.advanced.filtered_exact_search_threshold` fixes it. It is off by default, and the right value depends on the data (40,000 to 330,000 rows here).
- **Milvus and Qdrant** have only a small gap, about 0.02 at most, like ours.
- **None of this is new as a mechanism** ([novelty note](../novelty.md#the-other-engines)). What we add is its size on such lists, on the same questions for five engines.

By size of list: `results/opensearch-misses-*.txt` and `results/vespa-misses-*.txt`. The table is made by `sides.py`.

## What each way of giving the list costs

Fastest setting that finds 0.95 on average, in ms. *Sent* means the application reads the list from Postgres and sends it along; the reading is included (37 ms a question on arXiv, 3 on the reviews).

| | arXiv: copied | joined | sent | Reviews: copied | joined | sent |
|---|---|---|---|---|---|---|
| Qdrant | 2.0 | – | 379 | 3.7 | – | 16.7 |
| OpenSearch | 5.1 | 4.8 | 45 | 10.7 | 7.2 | 15.3 |
| Milvus | 5.5 | – | 240 | 6.0 | – | 24.9 |
| Vespa | 5.7 | no parent rows | 139 | 6.5 | 7.6 | 20.2 |
| Weaviate | 7.3 | not tested | over 800 | 8.8 | not tested | 0.95 not reached |
| ParadeDB | not tested | 22.5 | 331 | not tested | 17.5 | not tested |

- **Sending is only for short lists.** On arXiv the list is the allowed rows, up to 888,395 of them. On the reviews it is the allowed movies, at most 94,582.
- **OpenSearch's look-up is as fast as a copy while the list is in its filter cache.** With the cache emptied before each question it took 19.9 ms instead of 6.1 on arXiv, and 9.5 instead of 5.9 on the reviews. Our runs ask the same few lists again and again, which hides this.
- **Vespa's look-up through the parent row costs about 1 ms.** It does the job of our "codes once per parent", and is faster (7.6 against 10.2 ms).
- **Weaviate, sent, on arXiv** was measured on 58 questions only, at 815 ms without the reading.

## Disk and loading

| | arXiv: MB | load, s | Reviews: MB | load, s |
|---|---|---|---|---|
| The vectors alone, 4 bytes a number | 1,465 | | 4,384 | |
| **Table with packed runs, ours** | 2,247 | | 2,893 | |
| **Table with packed runs and graph, ours** | 4,198 | | 5,814 | |
| Qdrant | 1,987 | 367 | 5,211 | 688 |
| Weaviate | 2,347 | 471 | 5,184 | 1,011 |
| OpenSearch | 3,118 | 305 | 9,031 | 799 |
| Vespa | 4,222 | 472 | 10,297 | 1,083 |
| Milvus | 4,810 | 587 | 14,415 | 972 |

Our reviews table keeps 2 bytes a number, the engines 4. Their own compression was not tested. The engines' figures are for their whole data folder.
Our build times are in [round one](../round-one/results/build-logs), with other graph settings, so they are not set beside these.

## System by system

- **Qdrant.** It [adds links to its graph for each indexed value](https://qdrant.tech/documentation/manage-data/indexing/), so every copied list gets links of its own. That is probably why copying works so well here, with 29 and 23 lists. Whether it holds with thousands is open. Its ACORN walk took 7 to 9 times as long as its normal one and found 0.01 to 0.03 more.
- **Milvus.** Two filter modes; the iterative one took 3 to 11 times as long at the same depth. It uses about twice as much processor time as waiting time. The first runs measured processor time on the wrong process and are kept in `results/earlier/`.
- **OpenSearch.** My first reviews run had no graph: the final merge had failed without a message, and every question was answered by brute force. It was caught by the engine's own counter of graph queries, thrown away, and run again. The loader now stops if this happens.
- **Vespa.** On the reviews no setting tried found 0.95 on every list (0.981 on average at best).
- **Weaviate.** Of its three walks, `pathseer` was fastest at 0.95 on both sets. [Its documentation advises against cross-references](https://docs.weaviate.io/weaviate/search/filters) where speed matters, so I did not test a join.

## ParadeDB 0.28.3, with the permission list in its own table

24 December 2026. **It can do it, at 22.5 ms on arXiv and 17.5 ms on the reviews** (0.95 of the exact ten on average). Packed runs per list take 4.1 and 8.1 ms in the same session.
This section has the single run of that session for our designs. The tables above use the mean of three runs, and O10 has since been run on arXiv too.

| | arXiv: on average | arXiv: every list | Reviews: on average | Reviews: every list |
|---|---|---|---|---|
| ParadeDB, join with the list | 22.5 ms | 31.5 ms | 17.5 ms | 26.5 ms |
| ParadeDB, list handed over as an array | 331 ms | 337 ms | not run | not run |
| O5 packed runs per list | 4.1 ms | 4.4 ms | 8.1 ms | 8.5 ms |
| O6 packed runs plus one graph | 2.8 ms | 2.8 ms | 3.8 ms | not reached |
| O10 codes once per parent | not run | not run | 27.6 ms | 27.6 ms |
| O10 with the graph | not run | not run | 11.2 ms | not reached |

Intervals and times by size of the list: [`paradedb-arxiv.txt`](results/paradedb-arxiv.txt), [`paradedb-reviews.txt`](results/paradedb-reviews.txt).

**What it needs.** An index on the vectors and one on the list. The join is used only if the condition has one of ParadeDB's operators, or
`paradedb.enable_custom_scan_without_operator` is on. Without either, a plain `IN (SELECT …)` read the whole table, 1.3 s on arXiv, and gave no warning.

**Under row-level security** ([`paradedb-policy-reviews.txt`](results/paradedb-policy-reviews.txt), two lists, one question each, so only the plan is the result):

| The rule is written as | Join used? | 317,263 reviews allowed | 40,520 allowed |
|---|---|---|---|
| Policy with `IN` or `EXISTS`, plain question | no, reads the whole table | about 3,500 ms | about 3,100 ms |
| The same policy, and the join in the question too | no | 3,423 ms | 3,292 ms |
| Policy with `= ANY (ARRAY(SELECT …))` | no, but the vector index is used | 42 ms | 15 ms |
| Policy with `EXISTS`, packed runs per parent in the question | (ours) | 68 ms | 11 ms |

**How it was run.** 12-setting limit: probe budgets 100, 300, 1,000 and 4,000, each with and without an exact route for lists up to 20,000 rows. One process per question, as for every system.
Built as one segment, which was its better form in our earlier tests. ParadeDB does not index half-precision vectors, so the reviews were copied at full precision. While our designs were timed,
its planner hook was off (`PGOPTIONS='-c paradedb.enable_custom_scan=off'`), or it takes over pgvector's part of O6.

**Mistakes on the way.** The first timing of our designs had that hook on and was thrown away. The array form first failed on lists over 262,144 ids and was rerun with a higher limit.
A first policy test on arXiv was lost to a typing error after its tables were gone, so it was done on the reviews.

## How it was run

- **Same build effort for all engines:** 16 links per row and 200 candidates at insert. pgvector's graph in our own designs has its default, 16 and 64, so any advantage in the build is theirs.
- **At most 12 settings** for each system *and way of giving the list*, as for each of our designs. An engine with three ways therefore got more than 12 in all. For OpenSearch and Vespa I first tried settings without the one that mattered (see above), added it, and ran everything again. The first runs are in `results/earlier/`.
- **Row counts first.** Before any timing, every engine reported exactly the right number of allowed rows for all 29 and 23 lists, for every way of giving the list. No system returned a row it should not have.
- **Warm:** up to 20 seconds of unscored questions before each way, 30 more before each setting. OpenSearch and Vespa run on Java and get faster in the first seconds.
- **Processor time** covers all processes of the engine, not the client.

## Limits

- **One client.** On the reviews Qdrant and Milvus use two to three cores for one question, Postgres one. Per question ours needs the least processor time on the reviews and as much as Qdrant on arXiv, so the order may change under load. That test is step 5 of the plan.
- **Few lists.** Each row carries the numbers of at most 29 lists here, and copying is at its best with so few. With thousands of users the rows get longer, and one change to a folder means an update of every row in it. Neither was measured.
- **Tuning data.** Our designs were partly developed on these two sets; the others saw them for the first time.
- **A shared, noisy machine** (4 cores). Repeats of the same setting differed by 7% (arXiv) and 13% (reviews) in the middle, 23% and 33% at most. Where a setting ran more than once, the tables use the mean. Qdrant, Vespa and Weaviate ran once, ours three times.

| File | What |
|---|---|
| `engines.py` | One client for Milvus, OpenSearch, Vespa, Qdrant and Weaviate: loads, checks the counts, asks, saves rows as `../round-one/run.py` does |
| `milvus.sh`, `opensearch.sh`, `vespa.sh`, `qdrant.sh`, `weaviate.sh` | Start one engine fresh, load, ask, stop it, delete its files |
| `table.py`, `beside.py` | Systems side by side at equal accuracy, with intervals |
| `where.py`, `sides.py` | Where a system misses rows: by size of the list, and inside against outside questions |
| `lookup.py` | Time for Postgres to hand over a list, which every "sent" route needs first |
| `paradedb.sql`, `paradedb.py`, `paradedb_policy.py` | ParadeDB: build, questions, row-level security |
| `results/` | Ids and times of every question and setting; `again/` our repeats, `earlier/` replaced runs, `sample/` the small Weaviate run, `logs/` what the engines printed |
