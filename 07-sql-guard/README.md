# 07. Filtered vector search on stock pgvector, in plain SQL

Two PL/pgSQL functions for people who cannot install an extension. Both need only pgvector (0.8 or later). Nothing here changes pgvector.

| File | What it is |
|---|---|
| `guard.sql` | `knn_guard`: the ordinary pgvector query, with a bounded fallback so it never comes back short without saying so. No schema change. |
| `cells.sql` | `knn_cells`: filtered search that reads only allowed rows in the nearest cells, through a B-tree on (filter value, cell). Needs a side table. |
| `cells.sql` (third function) | `knn_routed`: the entry point. Routes by the share of allowed rows around the question (E66). |
| `cells.sql` (second function) | `knn_filtered`: the earlier entry point, routed by the planner's estimate (E64, E65). Kept for the record. |
| `sql_only_build.sql` | The whole kit built in SQL, with a random sample of rows as centres. Same speed, 0.0006 less within-2% quality (E68). |
| `router_setup.sql` | The cell sizes and the by-cell counter index that `knn_routed` reads. |
| `rls.sql` | The kit under row-level security: policies on the main and kit tables, the wrapper `knn_for_me`, and the permissions test (E67). |
| `held_out.sql`, `fresh_sample.py` | The held-out test on the data set authors' own questions, and the script that drew the fresh sample. |
| `more_keys.sql` | Two more kinds of key: a date range read by 30-day bucket, and an array column with one row per label. |
| `writes.sql` | A trigger that keeps the kit in step with the table, and a test of inserts, moves, changed vectors and deletes. |
| `build_cells.py` | Centres and a cell number per row for `knn_cells` (k-means in numpy; written for the arXiv test table). |
| `bench.sql` | One runner for both functions, stock pgvector, `cellmap` and ParadeDB, in the same loop. |
| `results/` | Raw per-question results (`ef-1m.csv` and `ef-2m.csv` are the whole benchmark; `all-*`, `walk-2m`, `kit-*`, `kita-*` are earlier steps; `guard-1m-under-load.csv` is a first run on a loaded machine, kept for the record). |

## Where it stands (E66: held-out test, then E65: the whole benchmark)

The entry point is `knn_routed`. It reads, from the kit's own counters, how common the allowed rows are around the question. Where they
are common it runs one round of pgvector's index walk; elsewhere it reads the nearest cells. "Within 2%" is the share of returned rows no
more than 2% farther than the true 10th row.

| 10 results per question | Held-out 300, 1M: mean | 95th pct | Within 2% | Benchmark 1,415, 1M: mean | Within 2% (worst filter) | Benchmark, 2.1M: mean | Within 2% (worst filter) | Needs |
|---|---|---|---|---|---|---|---|---|
| Stock pgvector 1.0 | 21.5 ms, 35 short | 88.1 | 0.877 | 18.0 ms, 102 short | 0.897 (0.236) | not run | | pgvector |
| **`knn_routed`** | 8.6 ms | 11.7 | 0.998 | 9.4 ms | 0.9995 (0.988) | 11.0 ms | 0.999 (0.976) | pgvector |
| ParadeDB 0.28, 100 probes | 9.4 ms | 14.3 | 1.000 | 6.7 ms | 0.990 (0.900) | 8.5 ms | 0.989 (0.876) | pg_search |
| ParadeDB 0.28, 200 probes | 13.3 ms | 21.1 | 1.000 | 10.8 ms | 0.998 (0.964) | 11.9 ms | 0.997 (0.960) | pg_search |
| `cellmap` 0.2, target 0.9 | 9.7 ms | 26.5 | 1.000 | 9.2 ms | 0.999 (0.988) | 14.5 ms | 0.999 (0.950) | cellmap |

The held-out column is 300 questions written by the data set's authors, run once after the settings were frozen. Read the table as: level
with ParadeDB, with no extension beyond pgvector. It is not better: on the held-out questions ParadeDB's low setting returned every row
within 2% and the kit did not (0.998). The cost is space and set-up: the kit's tables add 0.9 GB at 1M on top of the HNSW index, and every
kind of filter needs its own key table. Details and limits: `../05-cellmap/record/experiments.md`, E62 to E66.

## Results in short

1M and 2.1M arXiv title vectors (384 dimensions), real metadata filters, 10 nearest. "Within 2%" is the share of returned rows no more than 2%
farther than the true 10th row. Every strategy ran in the same loop on a quiet machine. Experiments E62 and E63 in
`../05-cellmap/record/experiments.md` have the full tables.

**All 1,415 questions at 1M rows: the guard.**

| | Short or empty answers | Mean | 95th percentile | Within 2% |
|---|---|---|---|---|
| Stock pgvector 1.0 | 102 | 18.0 ms | 77.6 ms | 0.897 |
| `knn_guard` | 0 | 18.5 ms | 81.8 ms | 0.962 |
| `knn_guard` with a table of 1-bit codes | 0 | 12.4 ms | 44.0 ms | 0.967 |

**The 1,015 questions whose filter is on a key column (category, archive, folder list, folder and date): the cell kit.**

| | 1M: mean | 1M: within 2% | 2.1M: mean | 2.1M: within 2% | Extension needed |
|---|---|---|---|---|---|
| Stock pgvector 1.0 | 20.0 ms | 0.875 (86 short) | not rerun | | pgvector |
| `knn_filtered` (HNSW walk for broad filters, else cells) | 7.7 ms | 0.996 | 8.7 ms | 0.992 | pgvector |
| `knn_cells` alone, budget 10,000 | 10.1 ms | 0.995 | 12.2 ms | 0.992 | pgvector (types only) |
| `cellmap` 0.2, target 0.9 | 7.7 ms | 0.999 | 13.1 ms | 0.998 | cellmap |
| ParadeDB 0.28, 200 probes | 8.9 ms | 0.997 | 11.2 ms | 0.996 | pg_search |

- Against stock pgvector the kit is better on every count we measured: no short answers, twice as fast on average, three times at the 95th
  percentile (23.6 against 77.6 ms), and its tables and indexes take 323 MB where the HNSW index takes 1,951 MB.
- With the single entry point, plain SQL is level with ParadeDB on these filters and ahead of `cellmap` at 2.1M (E64). `knn_cells` on its
  own is about 1.25 times behind ParadeDB at equal quality.
- `knn_cells`' time grew 21% when the table doubled (`cellmap` 70%, ParadeDB about 30%).
- Writes work by trigger: an insert adds 0.31 ms, moving a row to another filter value 0.063 ms (E64, single session).

## How `knn_cells` works

1. Offline: k-means centres (about 2·√rows). Each row gets the number of its nearest centre and its sign bits (`binary_quantize`).
2. A narrow table holds id, filter columns, cell and bits, with a B-tree on (filter column, cell) that includes the rest. A small table
   counts rows per (filter value, cell).
3. A query ranks the cells that hold rows of the wanted values by centre distance and takes cells until they hold `budget` allowed rows.
4. It reads only those ranges, ranks the rows by Hamming distance on the bits, fetches the best `rerank` rows and sorts them by true distance.

The fixed row budget is the stopping rule. E61 found that no rule we built beats a fixed budget of allowed rows, and that 10,000 carries over
from text to image vectors.

## What is ours and what is not

- **Not ours:** the design. Reading row lists by (filter value, cluster) until enough rows are seen is the ranking cube (Xin et al., VLDB 2006)
  and the per-keyword index of Chen et al. (PVLDB 2013); Airbnb and Facebook describe the cluster id as an ordinary filter. Sign bits with a
  rerank are in pgvector's own README. The hand-written "short answer, then exact scan" guard exists in at least four projects
  (`../05-cellmap/record/discovery/round2/03-practice-and-adoption.md`).
- **Ours:** the pairing with a fixed row budget that E61 justifies, the break-even bound in the guard, the plain-SQL packaging, and the
  measurements against stock pgvector and two extensions on the same questions. Two searches did not find this recipe written up for
  Postgres; that is weak evidence, not proof.

## Limits

- `knn_cells` only reads by a filter column that has a (column, cell) index: equality or a list of values, with other conditions applied to
  the rows read. Date-only and label filters are not covered (400 of the 1,415 questions); `knn_guard` handles those.
- Long value lists are slow in `knn_cells`: 17 ms at 1M and 21 ms at 2.1M for folder lists, against 6 to 9 ms for one value. `knn_filtered`
  sends the broad ones to the HNSW walk, which needs the HNSW index to stay (so the size advantage goes).
- The row budget needed for the same quality grew about 1.5 times when the table doubled (10,000 at 1M gives 0.995; 15,000 at 2.1M gives 0.994).
- Writes are a worked example for one table (`writes.sql`), tested in a single session. There is no general installer, and the counters
  are rows that concurrent writers of the same (value, cell) must lock.
- Under row-level security it works and stays fast (11.4 ms, no leaks, E67), but only with `policy_key => true`, which is unsafe without a
  matching policy on the kit table.
- Not tested: concurrency, more than 10 results, more than 2.1M rows, a second embedding model.
- `knn_guard` cannot repair answers that the index returns in full but out of order: those average 0.957 within 2%.
- Answers marked `codes` or `cells` are ranked through 1-bit codes before the exact sort, so they are not guaranteed exact.
- The `pred` and `extra` arguments are SQL text. Never build them from user input.

## Use

```sql
\i guard.sql
SELECT * FROM knn_guard('arxiv', 'id', 'emb', '<=>', :q, $$archive = 'cs'$$, 10);

\i cells.sql   -- after building arxiv_cells, arxiv_kit and arxiv_kit_n as in E63
SELECT * FROM knn_routed('arxiv', :q, 10, 'archive', '{cs}');          -- the entry point
SELECT * FROM knn_cells('arxiv', :q, 10, 'archive', '{cs}');
SELECT * FROM knn_cells('arxiv', :q, 10, 'cat', '{cs.DB,cs.IR}', 'ts >= 1567555200', budget => 10000, rerank => 300);
```
