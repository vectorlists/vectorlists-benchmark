# Vector search under stored permission lists: programs and raw results

This package accompanies the paper *Where should the codes live? Vector search under stored permission lists in PostgreSQL* ([doi.org/10.5281/zenodo.25686149](https://doi.org/10.5281/zenodo.25686149)). It holds every program, every raw result row and the script that makes every table. The extension it measures is in its own repository, [`vectorlists`](https://github.com/vectorlists/vectorlists).

## Make the paper's tables from the stored results (a minute)

```
python -m pip install -r 14-publishing/package/requirements.txt
python 14-publishing/paper/make_tables.py <development data> <final test data>
```

Both data folders are made by the steps in [`14-publishing/package/README.md`](14-publishing/package/README.md). No data set is included, because we may not pass them on.

## Where everything is

| Paper | Folder |
|---|---|
| Final test against Qdrant, with the published version of the extension | `14-publishing/results/final-repaired` |
| Qdrant's 1-bit and 2-bit copies, and two tests asked again with deeper settings | `14-publishing/results/qdrant-copies`, `14-publishing/results/final-deeper` |
| The same test with an earlier version, and the runs of stock pgvector | `14-publishing/results/final`, `14-publishing/results/final-rebuilt` |
| Three other types of data | `14-publishing/results/glove`, `t2i` and `hnm`; `dbpedia` is unfinished |
| What was decided when, before and after each run | `14-publishing/wider-comparison.md` |
| The first draw of new lists, which showed a fault | `14-publishing/results/check` |
| Programs for the final test | `14-publishing/package` |
| Ten designs inside PostgreSQL | `13-paper-tests/round-one`, with the designs in `05-cellmap`, `06-filter-codes`, `07-sql-guard`, `08-coderuns`, `11-deep-think/study/ids` |
| Five other engines | `13-paper-tests/others` |
| Many lists | `14-publishing/results/many` |
| Step-by-step table, and the notes on what was tried and dropped | `15-faster` |

The folder numbers are the order in which the work was done. Failed and invalid runs are kept and marked as such. The scripts in `15-faster` are development notes: they name
folders of the test machine as `$WORK` and `<repository>`, which you would have to fill in. The programs in `14-publishing/package` take every path as an argument.

## Licence

Code: the PostgreSQL licence. Result files: CC BY 4.0.

The extension was called `packedlists` while it was measured, so result files and older folders use that name for `vectorlists`.
