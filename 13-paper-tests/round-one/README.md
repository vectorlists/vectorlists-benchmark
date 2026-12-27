# Round one: our ten approaches against each other

24 December 2026. Step 2 of the [test plan](../README.md). One program, one machine, the same questions, the same tuning effort.

**Four of the ten go on to round two: packed runs per list (O5), packed runs plus one graph (O6), codes kept once per parent (O10) and the cell index
(O3).** The first three run the same code in three ways, so it is really two ideas. The rule was written down before the timing, and the outcome is
the same without its allowance for near-ties.

| At 0.95 of the exact ten on average | Movie reviews | arXiv | Added storage, reviews / arXiv |
|---|---|---|---|
| Stock pgvector, tuned | 23.7 ms | 40.4 ms | 2,922 / 1,952 MB |
| **O6** packed runs plus one graph | **4.5 ms** | **3.8 ms** | 3,445 / 2,252 MB |
| **O5** packed runs per list | 11.0 ms | 5.7 ms | 523 / 301 MB |
| **O3** cell index | 32.7 ms | 7.8 ms | 179 / 72 MB |
| **O10** codes once per parent | 36.3 ms | 21.8 ms | 186 / 63 MB |

- **O6 is fastest:** 5.3 times faster than stock on the reviews (95% interval 3.3 to 8.1) and 10.6 times on arXiv (6.3 to 16.5).
- **Everything that uses pgvector's graph missed one target on the reviews:** 0.95 on *every* list. O3, O5 and O10 use no graph, and reached it on both sets.
- **If only pgvector may be installed, O9 is the best of ours:** 12.8 and 10.1 ms. It is out by the rule, because O5 and O6 are faster and smaller.
- **No design returned a row its filter forbids,** in any setting.

None of these designs is new on its own; see [`novelty.md`](../novelty.md) for the prior work and for what is new in practice. This is tuning data, one
client, and a noisy machine: the order is the result, not the milliseconds.

## Rules, written before the timed runs

1. **Everyone gets the same questions and lists.** Movie reviews: 411 questions on 23 lists. arXiv: 29 filters, 10 questions inside and 10 outside each
   (all there are, where there are fewer) to choose settings, all 1,415 for the final times. Both sets have been seen before, so this is tuning data, not a test.
2. **Row counts first.** Before timing, each design's own tables must hold exactly the allowed rows of every list.
3. **At most 12 settings per approach**, fixed in [`grid.json`](grid.json), the same on both data sets. O8 has more because it is five designs.
4. **Two settings per design go to the final times:** the fastest that finds 0.95 of the exact ten on average, and the fastest that does so on every filter.
5. **Final times are measured again**, twice, with the designs in a new random order, so that a lucky first run does not count.
6. **Each approach gets the filter in the form it was made for:** the condition itself, a copy of the list, or the parent. Extra tables count as storage.
7. **Where an approach cannot express a filter** it says so, and uses the exact route or is marked on fewer filters.
8. **Who goes on.** An approach is out if another one is at least as fast at both targets, on both data sets, with no more storage. Differences whose 95%
   interval includes zero count as level. At most four go on.

What is counted in the time: the search, the look-up of the list's size where a design chooses its route by it, and any arithmetic the design needs outside the
database. What is not: turning the question into text. Everything is in memory, one client, one question at a time.

## How each approach was asked

| | Approach | Name in the files | How it gets the filter | Chosen from |
|---|---|---|---|---|
| | Stock pgvector 1.0.0, untouched | `default` | The condition | nothing |
| | Stock pgvector, tuned | `stock` | The condition. Exact up to a list size, the graph above it | graph depth, list size |
| O1 | Safety switch | `switch` | The condition. Counts the rows, compares distances in two small samples, then picks the graph or the exact route | graph depth, share of rows below which it is exact |
| O2 | Plain-SQL kit, guard only | `guard` | The condition. Stops a graph search that runs too long and answers from a narrow table | graph depth, rows re-checked (0 = no narrow table) |
| O2 | Plain-SQL kit, all of it | `kit` | One table row per filter value and row, sorted by cluster | rows read, rows re-checked, graph depths |
| O3 | Cell index | `cellmap` | The condition, turned into a set of rows by ordinary indexes | target recall |
| O4 | Filter written into the vector | `vector` | Extra dimensions in the vector. arXiv: only the 12 filters on one category or archive. Reviews: up to 9 list numbers per review | clusters read |
| O5 | Packed runs per list, plain 1-bit codes | `runs with plain codes` | A packed copy of the list, re-checked against the live list | rows re-checked |
| O5 | Packed runs per list, corrected codes | `runs` | The same, with two correction numbers per row | rows re-checked |
| O6 | Packed runs plus one graph | `runs and graph` | The same. Above a list size, the graph with the condition | rows re-checked, graph depth, list size |
| O7 | Shifted question | `shift` | The condition, plus the filter's mean and covariance kept by the client | graph depth, rows fetched, list size below which it is exact |
| O8 | 12-byte code in its own table, in the list, in the id | `code 12 in …` | A copy of the list | rows re-checked, codes read |
| O8 | 24- and 32-byte code in the list | `code 24 …`, `code 32 …` | The same | the same |
| O9 | 1-bit code in the list, graph for long lists | `bits and graph` | The same | rows re-checked, graph depth, list size |
| O10 | Corrected codes kept once per parent | `parent runs` | The list of parents: movies, or arXiv categories with a date. arXiv labels have no parent, so those 3 filters use the exact route | rows re-checked |
| O10 | The same, graph for long lists | `parent runs and graph` | The same | rows re-checked, graph depth, list size |

Differences from the original versions, all made before the timed runs:

- **O1** was written for one table. [`switch.sql`](switch.sql) is the same logic for any table, without its log.
- **O3** read only full-precision vectors. [`cellmap-halfvec.patch`](cellmap-halfvec.patch) adds half precision, eight lines.
- **O7** did 40 matrix products a question. The version here does 7 and gave the same shifted question in 80 of 80 checks.
- **O8** at 24 and 32 bytes uses the first bytes of one 32-byte code. Training each length on its own would be slightly better.
- **O10** on arXiv is new: the pilot had it for movies only.

**One change after the timed runs had begun.** O7 first had no exact route for short lists, so on a list shorter than the number of rows it fetches, the
graph search went on for 200,000 rows. Stock pgvector had that route among its settings and O7 did not, which was my mistake. O7 now has it, in place of the
choice of when to shift, which is fixed at the value from [`11-deep-think`](../../11-deep-think/README.md). No accuracy had been looked at. Nothing else was changed.

## Results

Mean milliseconds a question over two fresh passes, with the 95% interval. "Missed" means no setting reached the target when the settings were chosen; the best share
follows. Full tables: [`results/final-reviews.txt`](results/final-reviews.txt), [`results/final-arxiv.txt`](results/final-arxiv.txt),
[`results/who-goes-on.txt`](results/who-goes-on.txt).

| | Design | Reviews, average | Reviews, every list | arXiv, average | arXiv, every filter | MB, reviews / arXiv | |
|---|---|---|---|---|---|---|---|
| | Stock, untouched | missed, 0.729 | missed | missed, 0.801 | missed | 2,922 / 1,952 | 85 short answers on arXiv |
| | Stock, tuned | 23.7 (15–32) | missed, 0.900 | 40.4 (26–58) | 49.2 (32–67) | 2,922 / 1,952 | |
| O1 | Safety switch | 122.7 (57–219) | missed, 0.945 | 147.1 (92–211) | 152.4 (96–219) | 2,922 / 1,952 | out |
| O2 | Plain SQL, guard | missed, 0.942 | missed | 18.3 (16–21) | missed | 3,322 / 2,129 | out |
| O2 | Plain SQL, all of it | 21.6 (20–23) | missed, 0.920 | 9.7 (7–14) | 23.0 (19–29) | 4,334 / 2,851 | out |
| **O3** | **Cell index** | 32.7 (18–50) | 41.5 (24–62) | 7.8 (6.6–9.1) | 8.9 (7.6–10.3) | **179 / 72** | **goes on** |
| O4 | Filter in the vector | missed, 0.922 | missed | 3.0, 12 filters only | 7.7, 12 filters only | 4,972 / 2,117 | out |
| **O5** | **Packed runs, corrected codes** | 11.0 (5–19) | **11.1 (5–19)** | 5.7 (3.5–8.5) | 6.1 (3.9–8.8) | 523 / 301 | **goes on** |
| O5 | Packed runs, plain codes | 9.6 (5–15) | 13.0 (8–19) | 5.6 (4.1–7.5) | 7.5 (5.9–9.5) | 484 / 310 | goes on, same approach |
| **O6** | **Packed runs plus one graph** | **4.5 (3.1–5.7)** | missed, 0.945 | **3.8 (3.1–4.5)** | **3.8 (3.1–4.5)** | 3,445 / 2,252 | **goes on** |
| O7 | Shifted question | missed, 0.935 | missed | 37.1 (26–51) | missed | 2,948 / 1,960 | out |
| O8 | 12-byte code, own table | missed, 0.919 | missed | 74.5 (55–95) | missed | 515 / 88 | out |
| O8 | 12-byte code in the list | missed, 0.949 | missed | 10.8 (9.9–11.7) | 22.5 (19–26) | 437 / 273 | out |
| O8 | 12-byte code in the id | missed, 0.917 | missed | 10.2 (9.3–11.0) | missed | 437 / 165 | out |
| O8 | 24-byte code in the list | 23.7 (18–29) | missed, 0.835 | 13.6 (12.5–14.7) | 21.2 (17–26) | 600 / 440 | out |
| O8 | 32-byte code in the list | 20.0 (14–25) | missed, 0.860 | 9.8 (8.6–10.8) | 22.4 (18–27) | 680 / 522 | out |
| O9 | 1-bit code in the list, plus graph | 12.8 (9–16) | missed, 0.945 | 10.1 (7.7–12.9) | 13.1 (10.5–16.4) | 4,244 / 2,640 | out |
| **O10** | **Codes once per parent** | 36.3 (20–56) | 36.3 (20–56) | 21.8 (15–30) | 21.8 (15–30) | 186 / **63** | **goes on** |
| O10 | The same, plus graph | 11.8 (8–15) | missed, 0.925 | 13.8 (8–21) | 13.8 (8–21) | 3,108 / 2,015 | out |

On all 1,415 arXiv questions three chosen settings slipped just under their target: the guard to 0.946 on average, and stock and O9 to 0.942 on their
lowest filter. The exact search used as the reference takes 213 and 227 ms.

## Why the others are out

- **O1** is accurate because it plays safe. On lists of 10 to 50% of the rows it chose exact search in all 66 questions sampled, which takes 340 to 400 ms.
  Counting the allowed rows first adds 29 ms on the reviews and 11 ms on arXiv.
- **O2** works with nothing but SQL. O5 is faster with an eighth of the storage or less.
- **O4** only handles a few columns. On its own 12 filters it takes 3.0 ms and O5 takes 2.4. It could not cope with up to nine lists per review.
- **O7** misses the target on the reviews, as expected: it helps when a filter lines up with the text, and these lists do not.
- **O8** needed a longer code, as suspected after the pilot. With 24 or 32 bytes it reaches 0.95 on average on the reviews, but no faster than stock.
  Kept in its own table, the same code is five to seven times slower than in the list.
- **O9** loses to O5 on time and size.

## Where the ordinary graph overtakes packed runs

Claim 4 of the plan says this point exists and can be stated. For each list, [`crossing.py`](crossing.py) compares the cheapest setting of each that finds 0.95 on that list.

| | Packed runs are faster up to | Level | The graph is faster from |
|---|---|---|---|
| arXiv | 20% of the rows | | 26% |
| Movie reviews | 21% | 47% | 50% |

The point moves by about two between the data sets, inside the claim's limit of three. So it cannot be a fixed number in the code. On one review list, 65% of the
rows, the graph never reached 0.95 at all, at any depth up to 1,000. The first version of this table said 65 to 94% for the reviews. That came from steps in
the graph depth that were too coarse (400, then 1,000), so depths of 500 to 800 were run afterwards.

## By size of the list

Mean milliseconds, setting for 0.95 on average. In brackets: number of lists.

| Reviews | Up to 1% (9) | 1–3% (3) | 3–10% (4) | 10–30% (3) | Above 30% (4) |
|---|---|---|---|---|---|
| O6 packed runs plus graph | 1.3 | 2.3 | 4.5 | 8.2 | 8.2 |
| O5 packed runs | 1.2 | 2.1 | 4.5 | 8.9 | 41.7 |
| O3 cell index | 5.0 | 10.7 | 21.5 | 36.1 | 103.4 |
| O10 codes once per parent | 3.1 | 8.4 | 18.9 | 49.6 | 119.2 |
| Stock, tuned | 7.3 | 28.6 | 54.8 | 21.3 | 17.6 |

| arXiv | Up to 1% (2) | 1–3% (10) | 3–10% (6) | 10–30% (5) | Above 30% (6) |
|---|---|---|---|---|---|
| O6 packed runs plus graph | 1.4 | 2.0 | 3.4 | 6.2 | 5.9 |
| O5 packed runs | 0.9 | 1.5 | 2.7 | 5.5 | 17.0 |
| O3 cell index | 2.8 | 6.2 | 10.2 | 12.4 | 5.4 |
| O10 codes once per parent | 1.5 | 17.3 | 17.6 | 17.0 | 42.1 |
| Stock, tuned | 4.3 | 66.3 | 43.9 | 29.8 | 10.4 |

## Weak points

- **Both sets were used while these designs were made,** arXiv most of all. That favours ours over stock. The final test needs unseen lists.
- **The machine is noisy.** Between the two final passes the mean time of a setting moved by 7% on the reviews and 5% on arXiv in the middle case, and by up to
  56% (the guard, on arXiv). No decision here rests on a gap that small, but published times need a machine of their own.
- **"Every list" rests on few questions a list:** 10 to 20 on the reviews, 29 to 50 on arXiv.
- **Not tested here:** several clients at once, permission changes, less memory than data. O5's copies grow with every permission list; O10's do not.
- **O4** had only the number of clusters tuned. **O10** answers three arXiv label filters by exact search, which raises its average.
- Storage on arXiv leaves out the permission list itself. On the reviews the real list has one row a movie, so a copy with one row a review counts in full.

## Records check, and what was dropped

On 24 December the tables of the approaches that are out were dropped to free 16 GB for the next engines. Before that, the records were checked:

| Check | Result |
|---|---|
| Is every design and setting in the saved rows? | Yes: 121 files, 258,248 timed answers, settings as in `grid.json` |
| Does marking the saved rows again give the same text? | Yes, 7 of 8 files byte for byte. The eighth differs by two blank lines |
| Does running the committed build scripts again give the same tables? | Yes, 19 of 19, compared by a fingerprint of all rows ([`rebuild.txt`](results/checks/rebuild.txt)) |
| The four oldest arXiv tables, whose loader makes other tables too | Same as a fresh calculation by the loader's rules, every row ([`oldest-tables.txt`](results/checks/oldest-tables.txt)) |
| Did the tables we kept change? | No, 23 of 23 have the same fingerprint as before |

**Gaps found and closed.** Two scripts (the arXiv question list, the look-up times), the build logs, the query plans, the server settings and the table definitions
were only in a scratch folder. They are in this folder and in `../pilot-morevec/` now.

**What cannot be repeated exactly.** Index builds that pick random starting points: pgvector's graph, VectorChord's lists and the cell index. Their scripts and logs are saved, but a new
build answers a little differently. The 12- and 32-byte code files (17 to 73 MB each) are not in the repository either; the seeded scripts that make them are.

- **Dropped, arXiv:** `docs`, `acl`, `idmap`, `acl_code`, `acl_code24`, `acl_code32`, `arxiv_cells`, `arxiv_kit`, `arxiv_kitt`, `arxiv_kitl`, `arxiv_kit_n`, `arxiv_bits`, and the index `arxiv_fv`.
- **Dropped, reviews:** `rcode`, `acl_code`, `acl_uid`, `acl_code24`, `acl_code32`, `child_bit`, `movie_runs`, `reviews_cells`, `reviews_kit`, `reviews_kit_n`, `reviews_fv`.
- **Kept:** the data, the lists, both graph indexes, the packed runs, the cell indexes, and `acl_bit` (O9, the baseline that needs only pgvector).
- **To get them back:** `build.py T DIR kit,codes,vector`, `../pilot-morevec/designs.sql` with `part=codes` and `part=parent`, and `../../11-deep-think/study/ids/pg_ids_load.py`,
  `pg_ids_baselines.py` and `four_designs.sql`. Sizes and definitions: [`tables-arxiv.txt`](results/tables-arxiv.txt), [`tables-reviews.txt`](results/tables-reviews.txt).

## Files

`build.py` makes everything beside the tables of the two earlier folders, `run.py` asks, `score.py` marks, `compare.py` applies rule 8, and `passes.sh` runs them in order.
`encode.py` makes the long codes. `results/` holds the ids and times of every question and setting, without vectors or texts.
[`results/row-counts.txt`](results/row-counts.txt) shows that every design held exactly the allowed rows of every list. That check found one arXiv table with leftovers from an
earlier update test, which was rebuilt before any timing.

- `checks/`: the checks above (`complete.py`, `mark_again.sh`, `rebuild.py`, `oldest_tables.py`), and `plans.py` (the query plan of every design), `same_shift.py`, `switch_route.py` and `robust.py`.
- `inventory.py`: size, definition and fingerprint of every table, with server settings and versions.
- `arxiv_asked.py`: makes the arXiv question list.
- `results/build-logs/` and `results/machine.txt`: what was built, how long it took, and on what.
