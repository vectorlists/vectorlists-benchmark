# Not valid: kept as a record

`inside-*.txt` and `.npz`: the first run of the comparison inside PostgreSQL, 25 December 2026. The query meant to be exact let PostgreSQL's planner answer from the graph index, so it found 0.766 (arXiv) and 0.640
(reviews) instead of 1. Tuned pgvector uses that query for short lists, so its rows are wrong too, and too low. The query was fixed, the timing script now stops if the exact query misses a row, and the comparison was run
again with the same settings: `../arxiv/inside.txt` and `../reviews/inside.txt`. The rows for untouched pgvector and for packed lists did not use that query. The comparison with Qdrant did not use it either.
