# Pilot: movie reviews, with the filter on the movie

24 December 2026. Step 0 of the [test plan](../README.md): do the results from arXiv hold on a second data set, where the filter really
lives in another table?

**Answer: the winner holds, several other results do not.**

- **Among the Postgres designs, packed runs win again.** With the normal graph for very long lists they take 4.1 ms, and every returned row is within 2% of the right
  distance. Stock pgvector with a size rule takes 10.5 ms, at 0.996.
- **At equal recall the gap to stock is about four times.** Finding 95% of the exact ten on every list costs 10.2 ms with packed runs and 44.0 ms with stock.
- **Stock pgvector does much better here than on arXiv.** No short answers with a list, 0.987 within 2%.
- **The 12-byte codes lose accuracy:** 0.970 within 2%, against 0.993 on arXiv.
- **The design that needs only pgvector is no longer clearly faster than stock:** 9.6 ms against 10.5 ms.

**Against Qdrant it depends on where the permissions live.** With every user's permission copied into each review, Qdrant is 1.5 to 1.9 times faster than our
best at equal recall, using about two cores per question to our one. With the permissions left in Postgres and the list sent along, ours is 2.9
times faster on average, and nearly all of that gain comes from lists over 6% of the reviews.

## What was tested

| | |
|---|---|
| Data | MoReVec, medium pack: 1,496,493 reviews of 99,560 movies, 768 dimensions, stored in half precision |
| Filters | 23 lists. The filter is always about the **movie**; the search is over its **reviews**. 13 use the movie's genre, year, rating or votes. 10 are made-up permission lists: scattered movies, or whole folders of similar movies. They allow 0.02% to 94% of the reviews |
| Questions | 411 pairs of a question and a list, from the data set's own 2,000 questions: half are review texts, half are movie summaries. 181 lie inside the list, 230 outside |
| Settings | Frozen from the arXiv run. Nothing was tuned here unless a table says so |
| Check | Our exact answers match the published ones in 1,400 of 1,400 cases |

One connection, everything in memory, all designs asked in random order for each question.

## Result with the frozen settings

"Within 2%" is the share of returned rows at most 2% farther than the true tenth. "Below 0.8" counts questions where that share is under 0.8.

| Design | Mean ms | 95th | Exact ten | Within 2% | Below 0.8 | Size for the 23 lists |
|---|---|---|---|---|---|---|
| Stock HNSW, `ef_search` 40 | 9.7 | 39.7 | 0.793 | 0.963 | 24 | 2,922 MB index |
| Stock HNSW, 200 | 11.9 | 41.8 | 0.859 | 0.987 | 9 | same |
| Stock with a size rule: exact up to 50,000 rows | 10.5 | 33.4 | 0.908 | 0.996 | 2 | same |
| Exact join and sort | 175.9 | 720.5 | 1 | 1 | 0 | none |
| (a) 12-byte code in its own table | 83.5 | 231.5 | 0.807 | 0.987 | 2 of 83 | 410 MB |
| (b) 12-byte code in a list column, nearest clusters | 6.7 | 10.0 | 0.800 | 0.970 | 23 | 437 MB |
| (c) 12-byte code inside the id, nearest clusters | 6.4 | 9.5 | 0.800 | 0.970 | 23 | 482 MB |
| (b2) 1-bit code in a list column | 42.0 | 172.3 | 0.953 | 1.000 | 0 | 1,323 MB |
| (d) Packed runs per list | 7.8 | 31.8 | 0.953 | 1.000 | 0 | 484 MB |
| (e) 1-bit code kept with the movie | 66.0 | 237.4 | 0.953 | 1.000 | 0 | 401 MB |
| (f) Packed runs per movie | 25.3 | 79.7 | 0.952 | 1.000 | 0 | **157 MB** |
| (b2) up to 200,000 rows, HNSW above | 9.6 | 27.7 | 0.939 | 1.000 | 0 | with the index |
| **(d) up to 300,000 rows, HNSW above** | **4.1** | **8.2** | 0.939 | 1.000 | 0 | with the index |
| (f) up to 300,000 rows, HNSW above | 9.4 | 32.7 | 0.939 | 1.000 | 0 | with the index |

Resampling the lists first and then their questions gives these 95% intervals for the time ratio: stock with a size rule against (d) with HNSW, 2.6
(1.7 to 3.8); the same against (b2) with HNSW, **1.1 (0.7 to 1.7), so no clear difference**.

## Reaching 95% of the exact ten

Review texts sit close together, so near-ties are common and 300 re-checked rows are not enough for the strict measure. Here each family was
given its cheapest setting that reaches the target. All were tuned on these same questions, so read this as a fair comparison, not as a test.

| | 0.95 on average | 0.95 on every list |
|---|---|---|
| Stock pgvector: exact join up to a size, HNSW above | 17.3 ms | 44.0 ms |
| (f) Packed runs per movie, HNSW above a size | 9.4 ms | 25.5 ms |
| **(d) Packed runs per list, HNSW above a size** | **4.9 ms** | **10.2 ms** |

Stock HNSW alone, at its largest search width (1,000), reaches 0.95 on 12 of 23 lists and takes 31.7 ms.

## What carried over from arXiv

| | arXiv titles | Movie reviews | Holds? |
|---|---|---|---|
| Packed runs with HNSW above 300,000 rows | 3.3 ms, 0.999 | 4.1 ms, 1.000 | Yes |
| Code in the id against code in a column | 0.92 of the time, same answers | 0.97 of the time, same answers | Yes: where in the row does not matter |
| Code in its own table | Slowest coded design | Slowest coded design | Yes |
| 12-byte code, nearest clusters | 6.0 to 6.5 ms, 0.993 | 6.4 to 6.7 ms, 0.970 | **No**: 12 bytes are too few for these vectors |
| 1-bit code in a column with HNSW, against stock with a size rule | 3.1 times faster | 1.1 times faster | **No** |
| Stock HNSW, 200 | 0.922, 83 of 1,415 short | 0.987, none short | **No** |

**Why stock does better.** An index that knows nothing about the filter must read every row that is closer than the tenth allowed one. For questions
outside a list that allows under 2% of the rows, that is:

| | Rows to read, median | Compared with allowed rows spread evenly |
|---|---|---|
| arXiv titles | 21,886 | 18.0 times deeper |
| Movie reviews | 9,444 | 1.6 times deeper |

A paper's category says a lot about its title. A movie's year or rating says little about what a review sounds like, so allowed rows turn up
everywhere. Both cases are real. The paper needs both, and must report this depth for each data set.

## Codes kept with the movie: (e) and (f)

These two are additions to the plan. The permission list stays as the application has it, one entry per movie, and the codes are stored once,
next to the movie, for all users.

- **Storage does not grow with the number of users.** (d) needs about 103 bytes for every review on every list. With 10,000 users who may each read
  100,000 reviews, that is about 100 GB. (f) stays at 157 MB.
- **Any condition on the movie works, with nothing prepared.** `WHERE genre = 'Horror' AND year BETWEEN 1990 AND 1999` takes the same path as a list. Over
  the 13 movie filters this took 24.7 ms with everything within 2%; stock pgvector took 14.8 ms at 0.973, with one short answer.
- **It is only fast for small shares.** (f) against stock HNSW 200: 3.7 ms against 22.1 at 0.5 to 2% of the reviews, 9.9 against 21.0 at 2 to 6%, but 31.6
  against 9.1 at 6 to 12%. The switch to HNSW should come near 6%, not at 300,000 rows.
- **Is it new?** I make no such claim. Covering indexes, 1-bit codes and re-checking are all standard. Two searches found no published test of this
  layout for filters on a parent table, which is thin evidence.

## Changes

| | Time | Log written |
|---|---|---|
| Grant one movie (15 reviews on average): list per movie only, (e) and (f) | 0.16 ms | 185 bytes |
| The same with per-review lists, (a) to (d) | 0.28 to 0.32 ms | 2.4 to 7.8 KB |
| Take it back | 0.16 to 0.30 ms | 0.1 to 1.0 KB |
| New review: the row and its HNSW entry | 3.0 ms | 2.0 KB |
| New review: the codes on top, any design | 0.18 to 0.21 ms | 0.4 to 1.9 KB |

After every checked change the next search was right: 1,200 of 1,200. These costs do not separate the designs, because a movie is on only 3 lists here. A
document that thousands of users may read would (scenario G in the plan).

## Qdrant on the same questions

Qdrant 1.21 with its own defaults, holding the same vectors, alone on the machine. For all 23 lists it allows exactly the same number of rows as our
truth, both ways of giving it the filter.

- **Copied:** each review carries the numbers of all lists it is on.
- **Sent:** the application first reads the allowed movies from Postgres, then sends their ids with the question. The look-up is included.

| | Waiting, mean | 95th | Exact ten | Lists at 0.95 |
|---|---|---|---|---|
| **Around 0.96 exact** | | | | |
| Qdrant, copied, defaults | **3.3 ms** | 5.3 | 0.964 | 17 of 23 |
| Packed runs per list: 600 rows re-checked, HNSW above 300,000 | 4.9 ms | 8.4 | 0.955 | 18 of 23 |
| Packed runs per movie: 1,000 rows, HNSW above 100,000 | 9.4 ms | 15.3 | 0.955 | 15 of 23 |
| Qdrant, sent, defaults | 14.4 ms | 62.6 | 0.964 | 17 of 23 |
| Stock pgvector: exact to 100,000, HNSW above | 17.3 ms | 53.9 | 0.958 | 15 of 23 |
| **Around 0.99 exact** | | | | |
| Qdrant, copied, search width 256 | **5.5 ms** | 9.5 | 0.989 | 22 of 23 |
| Packed runs per list: 1,000 rows, HNSW above 800,000 | 10.2 ms | 30.2 | 0.990 | 23 of 23 |
| Qdrant, sent, search width 256 | 16.2 ms | 60.5 | 0.989 | 22 of 23 |

**Waiting time is only half of it.** Qdrant spreads one search over several cores. With one client that helps; with many it cannot. A separate run measured
both:

| | Waiting | Processor time in the server | Cores in use |
|---|---|---|---|
| Qdrant, copied, defaults (0.964) | 2.9 ms | 5.4 ms | 1.9 |
| Packed runs per list, 600 rows (0.955) | 4.2 ms | **4.1 ms** | 1.0 |
| Qdrant, copied, 256 (0.989) | 4.2 ms | 9.5 ms | 2.3 |
| Packed runs per list, 1,000 rows (0.990) | 9.3 ms | **9.2 ms** | 1.0 |
| Packed runs per movie (0.955) | 8.9 ms | 8.7 ms | 1.0 |
| Qdrant, sent (0.964), without the look-up | 10.8 ms | 18.7 ms | 1.7 |
| Stock pgvector (0.958) | 17.4 ms | 17.1 ms | 1.0 |

Per second of processor time, Qdrant and packed runs are about level. So they should serve about as many questions per second when busy. **That was not
tested**; it is scenario F.

- **Sending the list is cheap when it is short.** Mean time by share of reviews allowed, look-up included:

  | | under 0.5% | to 2% | to 6% | to 12% | to 30% | over 30% |
  |---|---|---|---|---|---|---|
  | Qdrant, sent | 1.4 | 3.4 | 5.7 | 10.5 | 17.2 | 51.1 |
  | Packed runs per list (0.955) | 1.7 | 3.3 | 4.9 | 7.3 | 9.4 | 7.3 |
  | Packed runs per movie (0.955) | 2.3 | 5.8 | 12.4 | 15.0 | 14.0 | 12.7 |

  Packed runs per list also hold a copy per review and user, inside Postgres. Packed runs per movie copy nothing, like "sent", and there Qdrant is faster up
  to 12%.
- **A permission change** takes 1.8 ms in Qdrant when permissions are copied (15 reviews to update), against 0.16 to 0.32 ms in Postgres. It also has to be kept
  in step with the database that owns the permissions.
- **Not tuned:** only the search width was varied. Compressed vectors and its extra filter walk were not tried. Loading and indexing took 556 s; pgvector's graph took 299 s
  in one build and 442 s in another.

## What this changes in the plan

1. **Claim 1 is narrower.** Stock pgvector fails when the filter lines up with the text, not for every filter in another table. Depth says when.
2. **Report processor time beside waiting time.** One client hides how many cores a server uses.
3. **Compare at equal recall,** each design tuned the same way. Frozen settings hid a gap of four times behind "0.99 against 1.00".
4. **The 12-byte codes** get a longer version (24 or 32 bytes) in round one, or drop out.
5. **Packed runs per list and per movie** both go on: one is fastest, the other does not grow with users.
6. **Every data set needs lists that line up with the text** as well as lists that do not.

## Limits

- One connection, one machine with 4 shared cores, everything in memory, timed once per question.
- The permission lists are made up. MoReVec has no real ones.
- The questions come from the data set itself, so each has a very close match somewhere.
- (a) was timed on every fifth question only.
- **Built twice.** The whole database was rebuilt from the scripts here. On 59 questions every coded design gave identical answers, with times within 6%.
  Stock HNSW gave different answers on 17 to 24 of the 59, because its graph comes out differently each time. Its averages over all 411 questions hardly
  moved: 0.881 exact in both builds at width 200, 0.939 and 0.940 at 1,000 (`results/curves-second-build.txt`).
- Autovacuum was off while timing. Its snapshots had stopped a clean-up from finishing, which would have slowed the designs that read only an index.

## Files

| File | What it does |
|---|---|
| `convert.py`, `questions.py` | From the download to arrays; filters, questions, exact answers and the check against the published ones |
| `load.py`, `designs.sql`, `build.sh` | Load Postgres and build every design. The 12-byte codes come from `../../11-deep-think/study/ids/id_codes.py` |
| `time_designs.py`, `summarise.py` | The timing run and its tables |
| `curves.py`, `reach.py` | More rows re-checked or a wider search; the cheapest setting that reaches 0.95 |
| `depth.py` | How deep the tenth allowed row sits |
| `time_changes.py`, `undo_changes.sql` | Cost of changes, and removing what that test leaves behind |
| `engine_qdrant.py`, `beside_qdrant.py` | The same questions on Qdrant, and its rows beside ours |
| `cpu.py` | Waiting time and processor time per question, for both servers |
| `results/` | One row per question for every run, and the printed tables |

The data are not in this repository. MoReVec is licensed CC BY-NC 4.0 ([paper](https://arxiv.org/abs/2602.11443)). Where it came from is in
[`03-benchmark/downloads.md`](../../03-benchmark/downloads.md).
