# 08. Packed code runs: a prototype

"Roll call": do not try to avoid reading the allowed rows. Read every one of their 1-bit codes, and make reading one cost almost nothing.
Pattern 11 of `../05-cellmap/record/patterns.md`; measured in E70 of `../05-cellmap/record/experiments.md`.

**Status: a prototype.** It answers questions, accepts writes from one writer, serves a folder tree and nested allow / deny rules, and
passed a row-level-security test (E74 to E77). It was later run with several
writers at once (E80), and on 10M rows of a second data set, read only (E82, E83).

| File | What it is |
|---|---|
| `coderuns.c` | One aggregate, `hamtop`, about 150 lines of C. Reads packed runs, keeps the ids of the R nearest codes. Plus `cellmask`. |
| `coderuns--0.1.sql`, `coderuns.control`, `Makefile` | The extension. `make && make install`, then `CREATE EXTENSION coderuns`. |
| `runs.sql` | Builds `T_runs` and `T_runs_n` from the kit's tables (`../07-sql-guard`). `psql -v t=arxiv -f runs.sql` |
| `direct.sql` | Builds the same runs straight from the main table, with no kit (11 s for 268,000 rows and four key columns). |
| `knn_runs.sql` | `knn_runs`: the query function. `loose => true` also reads rows written since the last fold. |
| `tree.sql` | Folder tree: path-keyed leaf runs, `knn_subtree` (a subtree is one key range), `path_leaves` (nested allow / deny rules to leaves). |
| `tree_bench.sql` | The tree and nested-rule test of E74. |
| `writes.sql` | Write path: the loose table `T_runs_new`, the trigger `runs_sync`, `runs_fold`, `runs_repack`. |
| `writes_test.sql`, `writes_run.sh` | The write test of E75. |
| `rls.sql` | The row-level-security test of E77. Switches row-level security off again at the end. |
| `results/` | Raw per-question rows of E70 and E74 to E77, and the C micro-benchmark. |

The benchmark strategy `runs@RERANK[#SMALL_MAX#FLAT_MAX]` was added to `../07-sql-guard/bench.sql` and `held_out.sql`.

## How it works

1. `T_runs` has one row per filter value and chunk of 128 table rows. The ids, 1-bit codes, one integer attribute and cell numbers of
   those rows are packed bytes, stored in the page itself (`STORAGE PLAIN`), so one page read brings 128 codes.
2. A question reads the runs of the wanted values through the primary key and hands them to `hamtop`, which compares every code
   (6 to 9 ns each) and keeps the best 300.
3. Those 300 are re-ranked by true distance from the main table.
4. Above 300,000 allowed rows the router of `knn_routed` may send the question to pgvector's HNSW index instead. (E70 used 100,000, and a
   nearest-cells path above 300,000. E76 showed that was too eager; the nearest-cells path is now off by default.)
5. Writes: a row trigger puts each new or changed row's code into a small loose table. Searches with `loose => true` read the packed runs
   and the loose rows together, and re-check the filter on the main table when re-ranking, so a moved or deleted row can never be
   returned under its old value. `runs_fold` appends the loose rows to the runs; `runs_repack` rebuilds the runs of one value.
6. Folder trees: runs are kept for leaves only, keyed by the full path. A subtree is one key range. A nested allow / deny rule is
   resolved to its leaves first (longest matching stamp wins).

Postgres does storage, visibility and permissions. The C code is only the inner loop.

## Results (within-session comparisons; "within 2%" = share of returned rows no more than 2% farther than the true tenth row)

| Test | Packed runs | ParadeDB, 100 probes | ParadeDB, 200 probes | Stock pgvector 1.0 |
|---|---|---|---|---|
| Benchmark, 1M rows, 1,415 questions (E76) | 4.7 ms, 0.9999 | 6.8 ms, 0.9902 | 10.2 ms, 0.9978 | 18.0 ms, 0.897 (E65) |
| Benchmark, 2.1M rows (E76) | 7.0 ms, 0.9994 | 8.9 ms, 0.9886 | 12.6 ms, 0.9970 | not run |
| 300 fresh held-out questions, run once (E76) | 4.9 ms, 0.9997 | 9.0 ms, 0.9990 | 12.2 ms, 0.9997 | 23.8 ms, 0.869, 34 short |
| Six nested allow / deny rules (E74, E76) | 7.6 ms, 0.9992 (8.0 ms, 1.0000 reading every code) | 14.5 ms, 0.960 | 15.6 ms, 0.986 | 15.4 ms, 0.942 |
| Row-level security, 300 searches (E77) | 5.3 ms, 1.000, no leak | 6.5 ms, 0.997, no leak | 10.6 ms, 1.000 (400 probes) | 34.9 ms, 0.802, 56 short |
| After 20,000 inserts, 2,000 moves, 2,000 deletes (E75) | 0.9999, no leak, no short answer | not run | not run | not run |

Write costs (E75): +0.16 ms on a 3.7 ms insert, +0.06 ms on a move, fold of 93,000 rows in 0.6 s.

## What is ours, and how it differs from ParadeDB

- **The idea is published.** Comparing the compressed codes of all allowed rows: Rii (2018), and the flat indexes of several vector
  databases. See `../05-cellmap/record/patterns.md`.
- **Its use beside pgvector was not found.** The nearest thing in Postgres is ParadeDB's own path for filters that match few rows.
- **The filing is the difference.** ParadeDB files each row's code by meaning (its cluster) and decides once, at planning, whether to
  score all matches or to read the nearest clusters under a budget. Here the codes are filed by filter value, so the codes of a folder
  are one unbroken read, a subtree is one key range, and up to 300,000 allowed rows are all compared with no budget to tune.
- **Around it:** folder paths as keys, nested rules resolved to leaves, loose rows for writes, and a policy on the runs table are
  standard techniques. No search for prior work was made on the combination.
- **Where ParadeDB's design is stronger:** any filter on any field in its index, with no key column to choose and no second copy of the
  codes per key column; broad filters; keyword search in the same index; and its own tests at 28 and 113 million rows.

## Limits

- **Where it loses.** Simple filters covering 18 to 20% of the table (ParadeDB at 100 probes: 4.2 to 4.8 ms against 6.9 to 7.4); two
  rules covering about half the table (stock pgvector: 4.9 and 7.8 ms against 10.7 and 13.3); users holding 20 or more folders under row-level security; the 99th percentile
  at 2.1M; the exact top ten against ParadeDB at 200 probes (0.978 against 0.997 on fresh questions).
- **Not tested:** 100 results per question; writes to runs sorted by neighbourhood (the 10M-row version of E82).
- The routing threshold (300,000 allowed rows) was read off the benchmark and moves with table size.
- With `loose => true` a `walk_pred` is required, and it must state the same filter as the key values. Without the re-check, moved
  rows leak (193 in E75).
- Under a folder policy only the category runs are readable; other key columns mix folders.
- Needs a C extension, so not for managed Postgres that forbids them. The plain-SQL kit covers that case.
- `walk_pred` is SQL text. Never build it from user input.
- The idea is published outside Postgres (Rii 2018, Cosmos DB, Weaviate, KuroANN 2026). See `patterns.md`.
