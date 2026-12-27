# filtervec: the filter written into the vector

**Status: a narrow tool, not a general answer.** Read the verdict first.

## Verdict

| Question | Answer | Evidence |
|---|---|---|
| Is the idea right? | Yes. A full scan of the coded vectors returns the exact filtered answer for equals, AND, IN lists, tags and ranges | E39, E46 step 1 |
| Does it work on pgvector's HNSW? | No. The graph splits into one island per value | E40 |
| Does it work for one or two equality columns on a partition index? | Yes. Unmodified VectorChord: 0.98 recall, no empty or short answer, 2.6 to 3.6 ms, against 0.73 and 29 ms with the filter in a WHERE clause | E41, E44, E45 |
| Is it a general filtered index? | No. One index for six filter shapes: 0.76 recall and 32 ms, against 0.995 and 11 ms for `cellmap` | E46 |
| What does a moved document cost? | One index entry, about 0.24 ms. Nothing is rebuilt. A moved folder is one update per document in it | E47 |

Experiment numbers refer to `../05-cellmap/record/experiments.md`. The arguments are in `../05-cellmap/record/theory.md`, sections 3 to 6.
Prior work (FCVI, FusedANN, HQANN and others) is in `../05-cellmap/record/related-work.md` and `reading-notes.md`.

## What it is

Each filterable column adds a block of coordinates to every row's vector. A question carries weights in the blocks its filter mentions.
Rows that pass are then nearer than rows that fail, by a fixed amount per failed condition, so a plain nearest-neighbour search returns
the filtered answer and no WHERE clause is needed.

| Block | Function | Coordinates | Filters |
|---|---|---|---|
| Hashed label | `fv_code`, `fv_row`, `fv_ask` | 32 per column | column = value |
| One-hot | `fv_onehot`, `fv_ask_in`, `fv_ask_not_in` | one per value | =, IN, NOT IN |
| Multi-hot | `fv_tags`, `fv_ask_tags` | one per tag, plus one | array column contains a tag |
| Thermometer | `fv_range`, `fv_ask_range` | one per bucket edge | >=, <, BETWEEN on bucket edges |

It cannot express OR over tags that can occur together, text matching, or arbitrary expressions (`theory.md` section 4), and exact lists,
tags and ranges cannot be had for fewer coordinates (`theory.md` section 6).

## The one case that worked

```sql
\i filtervec.sql
CREATE INDEX docs_fv ON docs USING vchordrq (((fv_row(emb, 32, 1.5::real, archive, cat))::vector(448)) vector_l2_ops)
  WITH (options = $$ residual_quantization = true
[build.internal]
lists = [2000] $$);

-- the 10 nearest documents under archive 'cs', any category
SELECT id FROM docs
ORDER BY (fv_row(emb, 32, 1.5::real, archive, cat))::vector(448) <-> fv_ask(:q, 32, 1.5::real, 'cs', NULL)
LIMIT 10;
```

pgvector's own `ivfflat` also works (no empty or short answers, 0.94 recall at 30 probes and 5.7 ms, E41). `hnsw` does not.

## Files

| Path | What |
|---|---|
| `filtervec.sql` | The functions. Plain SQL, immutable, usable in an expression index |
| `bench/fvbench.sql` | Two hashed columns on an expression index (E45) |
| `bench/gbench.sql` | One index for six filter shapes, and the full-scan check (E46) |
| `results/` | Raw rows of both |

The earlier runs with a stored coded column (E39 to E44) are in `../05-cellmap/bench/treecode.sql` and `../05-cellmap/bench/results/treecode-*.csv`.

## Limits

One data set (1M arXiv titles, 384 dimensions), one build of each index, everything in memory, one query at a time. Questions with no
filter get worse on a coded index (0.913 against 0.976 recall, E42). Not tested at 2.1M rows.
