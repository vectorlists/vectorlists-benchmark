# The final test with the published version

Run on 26 December 2026, 18:05 to 23:24 UTC, on lists and questions no setting was chosen on. They had been asked once before, with the version before the repairs (`../final/`).

- `first`, `second`: Qdrant's default form, built twice. `one-segment`, `one-segment-dense`: one segment asked for, the second with 64 links per row.
- In each: `arxiv/` and `reviews/` with ten answers, a hundred answers, several clients, and after changes (the first two only). `*-later`: asked again in the hour after the build.
- `levels.txt`: both systems at 0.95, 0.99 and 0.995 found, the lowest ratio of all builds, with those of `../qdrant-copies` and `../final-deeper`. Made by `python checks/levels_text.py results`.
