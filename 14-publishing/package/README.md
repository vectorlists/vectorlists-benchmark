# Benchmark package

Programs and raw results behind the paper on vector search under stored permission lists. No data are included; the steps below fetch them.

| File | What it does |
|---|---|
| `prepare_arxiv.py`, `prepare_reviews.py` | From the public downloads to prepared folders, with the development lists |
| `unseen_lists.py` | Draws new lists and questions that no setting was chosen on |
| `common.py` | The data folder, exact answers, scoring, and how each system is asked |
| `load_postgres.py`, `load_qdrant.py` | Load the two servers |
| `time_passes.py`, `time_load.py`, `change_lists.py` | Time one client, several clients, and lists that changed |
| `final_load.sh`, `final_time.sh`, `run_inside.sh` | The whole final test: load, time against Qdrant (`run_all.sh`), time inside PostgreSQL |
| `../checks/final_groups.py`, `../checks/final_lists.py` | The result for every group of list sizes, and for every list |
| `../paper/make_tables.py` | Every table of the paper, from the raw rows |
| `fetch_wider.py`, `made_up_lists.py`, `join_lists.py`, `wide_tune.sh` | The comparison on other types of data |

## What you need

- 16 GB of memory and 60 GB of disk. The paper's machine: 4 virtual cores (Intel Xeon, 2.3 GHz) with AVX2.
- PostgreSQL 16 with pgvector 1.0 and the extension `vectorlists`. The Qdrant 1.21 server program.
- Python 3.11 or newer with the packages in `requirements.txt`.
- For both servers: large memory pages, and enough memory that all data stay cached. We used `vm.nr_hugepages = 2750`, transparent huge pages on, and for PostgreSQL `shared_buffers = 5GB` and `huge_pages = on`.

## Steps

The usual variables `PGHOST`, `PGPORT` and `PGUSER` say where PostgreSQL is. `R` is a folder for prepared data, `F` one for the final test, `O` one for results.

```
python -I prepare_arxiv.py   <unpacked archive>  $R/arxiv
python -I prepare_reviews.py <MoReVec folder>    $R/reviews
python unseen_lists.py arxiv   $R/arxiv   $R/arxiv/attributes.csv           first/arxiv
python unseen_lists.py arxiv   $R/arxiv   $R/arxiv/attributes.csv           $F/arxiv    first/arxiv
python unseen_lists.py reviews $R/reviews $R/reviews/movies-attributes.npz  first/reviews
python unseen_lists.py reviews $R/reviews $R/reviews/movies-attributes.npz  $F/reviews  first/reviews
sh final_load.sh $F $O <qdrant program> <folder for Qdrant's files>
sh final_time.sh $F $O <qdrant program> <folder for Qdrant's files>
sh run_inside.sh $F $O
python ../checks/final_groups.py $O
```

Loading took about 70 minutes and timing about 50 on our machine. **Build Qdrant's collections at least twice and time each:** with the same script its builds end with different numbers of segments, and one was about 25% faster than another.
Run nothing else at the same time.

## How results are scored

A returned row counts as right when it is at least as near as the exact tenth (or hundredth). Systems return identifiers only; the distances are computed here from the vector file.
Every timing file holds one row per question, system and pass.

## Data and licences

| Data | Source | Terms |
|---|---|---|
| arXiv titles with embeddings | [Qdrant's public benchmark sets](https://github.com/qdrant/ann-filtering-benchmark-datasets); address and checksum in `prepare_arxiv.py` | No licence is stated where the set is published. arXiv releases its metadata, titles included, under CC0. We link to the set and do not pass it on |
| MoReVec, medium pack | linked from arXiv 2602.11443 | CC BY-NC 4.0: credit required, no commercial use |

We pass on neither. HoneyBee's code has no licence, so none of it is here.
