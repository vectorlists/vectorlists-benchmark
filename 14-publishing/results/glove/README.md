# GloVe: word vectors, 1.18 million rows, 100 dimensions

The first of the five other types of data ([rules](../../wider-comparison.md)). Chosen as our most likely loss.

**Result: it passes the rule on both of Qdrant's builds,** 8 to 10 times as fast over all questions at 0.95 found, and at least 3.06 times in every group. Ours reaches 0.99 in every group. Qdrant's deepest setting misses it in three of the eight.

**How far this is an unseen result.** No setting was ever chosen on these lists. They were asked twice, since the first time (`second/`, below) our settings stopped short of 0.99 on the longest lists. The deeper ones come from the tuning lists.

| Qdrant's time divided by ours, 0.95 / 0.99 found (`deeper/`) | First build (depth 800) | Second build (depth 1,600) |
|---|---|---|
| 10 answers, all questions | 8.2 / not reached | 9.0 / 24.3 |
| lowest group | 3.06 | 3.49 |
| 100 answers, all questions | 9.4 / not reached | 10.1 / not reached |
| lowest group | 3.59 | 3.57 |
| 10 answers after changes, all questions | 8.1 / not reached | 9.1 / not reached |
| lowest group | 3.19 | 3.34 |

"Not reached": Qdrant's deepest setting found less than 0.99 over all questions. The 24.3 is that same setting just reaching it.
After the changes the timing waited until Qdrant had finished reorganising its data (244 and 332 s), and the lower of two readings is given (`checks/settled.py`).

- **Four clients:** ours 3,168 to 3,892 questions per second at 0.971 found and 1,836 to 2,329 at 0.992. Qdrant 403 to 425 at 0.954 and 263 to 284 at 0.971. The machine was slower than in the run before.
- **Building this time:** ours 194 s, Qdrant 1,313 and 1,944 s.

## The same lists, asked the first time (`second/`)

At 0.95 it was 7.1 to 8.1 times as fast (after changes 5.5 and 6.6), lowest group 2.69. At 0.99 it was incomplete: on lists over 30% of the rows Qdrant's deepest settings reached 0.99, in 13 to 34 ms, and none of ours did. They stopped at 0.960 to 0.990, in 1.5 to 3.6 ms, where they were 5.9 to 11 times as fast. An earlier version of this page did not say so.

- **Price:** the packed lists take 1.89 GB for 11.6 million memberships, against 0.80 GB for 11.5 million with the short codes. Building took 146 s instead of 129 s in the same hours; Qdrant 640 s and 1,263 s.
- **Why there was a second test:** the first one (below) showed one group just behind Qdrant. The cause, codes of only 100 bits, was repaired in the extension, tuned on the tuning lists, and tested on 26 new lists and questions no run had used. The first test stays as it was.

# The first test, with codes of 100 bits

**Result on the test lists, asked with settings fixed beforehand:** packed lists are 2.5 to 6.2 times as fast as Qdrant over all questions at equal accuracy. **By the pass rule written beforehand it passes:** at 0.95 and at 0.99 found, no group is below 1.46 times, wherever both sides reach that accuracy (`levels.txt`).
**Above that accuracy there is one loss:** lists of about 1% of the rows, 100 answers, at 0.9996 found.

| Qdrant's time divided by ours | First build, all | lowest group | Second build, all | lowest group |
|---|---|---|---|---|
| 10 answers | 3.2 to 5.1 | <1.42 | 3.3 to 6.1 | <1.23 |
| 100 answers | 2.5 to 3.4 | <1.10 | 2.9 to 3.6 | **<0.99** |
| 10 answers, after changes to the lists | 2.9 to 3.8 | 1.28 | 4.2 to 6.2 | 1.46 |

A group is one range of list sizes and one kind of question (inside or outside the list). `<`: Qdrant found slightly more there than ours, so the figure is an upper limit. All groups: `test-1/groups.txt`, `test-2/groups.txt`.

## Where it is lost

Lists of about 11,800 rows, 100 answers, outside questions (second build):

| Setting (budget : pool : margin) | Found, short lists | Ours on these lists | Qdrant |
|---|---|---|---|
| 16,000 : 3,000 : 2 | 0.991 | **1.2 to 1.3 ms** | 1.75 to 1.85 ms |
| 64,000 : 6,000 : 3 | 0.9996 | 2.0 to 2.2 ms | **1.75 to 1.85 ms** |
| 128,000 : 12,000 : 3 | 0.9996 | 2.1 to 2.5 ms | **1.75 to 1.85 ms** |

One bit per dimension says little about a vector of only 100 dimensions, so many candidates have to be ranked exactly: half the list or all of it. Qdrant simply compares the question with its 8-bit copy of every member.
**Tried, on the tuning lists: the 8-bit copy the extension can keep for short lists** (`copy_upto`). It does not repair this. 100 answers, budget 64,000, pool 6,000:

| Lists | Without copy | Copy up to 25,000 rows |
|---|---|---|
| About 1,200 rows | 0.56 ms | **0.31 ms** |
| About 11,800 rows | 1.93 ms | 1.61 ms, about what Qdrant takes |
| The same, pool 3,000 | **1.08 ms** | 1.53 ms |

A copy for lists up to 130,000 rows made even the fastest setting take 2 ms. The copy of a list is read whole, which costs more than it saves. So the copy stays off, the settings stay as tested, and there is no second test.
A copy that is read in parts might do better. That would be new code, for a later version.

## A hole in the test, filled afterwards

On the test lists our most careful setting for 10 answers stopped at 0.987, so 0.99 over all questions could not be judged. The next deeper setting from the tuning grid was asked later, on the same lists (`test-deeper.txt`).
It was not chosen beforehand, and its times are from a quieter hour (the settings asked both times were 10 to 13% faster).

| Setting | Found | Time | Against the first build | Against the second |
|---|---|---|---|---|
| 128,000 : 8,000 : 3 | 0.996 | 2.67 ms | 8.5 times, lowest group <1.48 | 8.2 times, lowest group <1.34 |

For 100 answers, 256,000 : 24,000 : 3 finds 0.995 in 6.2 ms.

## Questions per second

| | Found | 1 client | 4 | 8 |
|---|---|---|---|---|
| Packed lists 64,000 / 2,000 | 0.971 | 749 | 2,953 | 2,836 |
| Qdrant 256, first build | 0.969 | 243 | 622 | 796 |
| Qdrant 256, second build | 0.964 | 187 | 722 | 933 |
| Packed lists 128,000 / 4,000 | 0.987 | 497 | 1,964 | 1,861 |
| Qdrant 512, first build | 0.982 | 141 | 412 | 562 |
| Qdrant 512, second build | 0.977 | 121 | 461 | 601 |

Our rows are from the run with the first build. In the run with the second they were 1 to 14% lower.

## Build time, changes and space

| | Packed lists | Qdrant, 64 links, depth 800 | depth 1,600 |
|---|---|---|---|
| Build | 129 s | 695 s with loading | 1,246 s with loading |
| One change | 0.02 to 0.10 ms | 0.32 to 0.36 ms | 0.33 to 0.35 ms |

11.5 million memberships take 871 MB in packed lists. The rows take 539 MB.

## Qdrant was tuned hard here

Nine builds. More links and a deeper construction than in the tests on text made it 27% faster at 0.95 found ([table](../../wider-comparison.md)). So the two text sets are being asked again with this form.
