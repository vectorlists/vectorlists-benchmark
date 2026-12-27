# Wider comparison with Qdrant: other types of data

Asked for by the authors on 25 December 2026, to follow if the reviews hold up. **Written before any of these sets was downloaded, loaded or timed**, so that the choice of sets and the pass rule
cannot follow the results. Later changes go under "Changes" with a reason.

## Why these sets

So far both sets are English text, 384 and 768 dimensions, cosine distance. Each new set changes something that could break our design.

| Set | What it is | Rows × width | Distance | Lists | What it tests | Where we may lose |
|---|---|---|---|---|---|---|
| **YFCC** (Big-ANN 2023) | Photos, CLIP embeddings | 2M of 10M × 192; all 10M on a larger machine | Euclidean | **Real tags**, public questions with one or two tags | Real lists, many of them, heavy overlap | Two tags at once; narrow codes |
| **H&M** (Qdrant's own benchmark collection) | Product photos | 105,000 × 2,048 | Cosine | **Real product attributes** | Very wide vectors; a small table | Rows too wide for one page; Qdrant is strong on small tables |
| **Text-to-image** (Yandex, Big-ANN 2021) | Images, asked with text | 1M × 200 | Inner product | Made up | Questions unlike the rows; lengths that matter | Groups are trained on rows, not on questions |
| **DBpedia, OpenAI embeddings** | Encyclopedia entries | 1M × 1,536 | Cosine | Made up | The width many applications use | Space per membership |
| **GloVe** (ANN-Benchmarks) | Word vectors | 1.2M × 100 | Cosine | Made up | A classic hard set, very narrow | **Most likely loss:** 100 bits say little about a word |

Made-up lists follow one recipe for all sets: rows at random, one folder of similar rows, several folders, and all but one folder, from 0.1% to 80% of the rows.
Sizes checked on 25 December without downloading: 1.8 GB + 0.9 GB, 0.9 GB, 0.8 GB, about 6 GB, 0.5 GB.

## Rules

1. **Qdrant is tuned again for every set.** At least: no copy, 8-bit copy and its narrower copies, one and default segments, ACORN on and off. Its best setting at each accuracy counts. Its best on text need not be its best here.
2. **Ours gets no new code per set.** Only budget, pool and margin are tuned, with no more settings than Qdrant gets.
3. **Half of the lists and questions are for tuning, the other half is asked once.**
4. **The same scenarios everywhere:** 10 and 100 answers, inside and outside questions, four sizes of list, 1, 4 and 8 clients, and changed lists.
5. **Space, build time and processor time are reported beside speed.** Being faster with five times the space is not a plain win.
6. **Every set is reported, also where we lose.**

**Pass rule, per set:** at equal accuracy, at 0.95 and 0.99 found, ours takes at most half of Qdrant's time in every band of list size and on both sides. Anything less is reported as "faster, not twice" or "slower".
**For the claim "generally at least twice as fast":** all seven sets must pass. If some fail, the paper names the condition, such as a width.

## Filters that are not stored lists

Qdrant answers any combination of conditions. We answer lists that were packed beforehand. Two cases are tested so that the comparison does not hide this:

- **Two lists at once (A and B).** Not possible in the extension today. To be added: search the shorter list and check the other while ranking.
- **A price or date range nobody packed.** Stays out of reach. The fallback is pgvector, and it is measured as such.

## Order

1. Finish the review runs and the final test on unseen lists. If either fails the target, fix that first.
2. GloVe and Text-to-image: small, quick, and the most likely to break the design.
3. H&M, then DBpedia, then YFCC with 2M rows.
4. YFCC with all 10M rows on the larger machine. This one has 17 GB of disk free.

## Changes

**25 December, about 14:20 UTC: the pass rule was lowered by the authors, in order to ship.** New rule, per set, at equal accuracy (0.95 and 0.99 found):

- **no group below 1 time:** in no range of list sizes, and for neither inside nor outside questions, is ours slower than Qdrant;
- **more than 1.5 times overall:** the mean over all questions of a set.

What was known at that moment: the development results on both text sets (lowest group 2.15 times), and the first ten-answer run on unseen arXiv lists,
where lists of up to 1% of the rows were level with Qdrant and all others 2.1 times as fast or more. None of the five sets here had been loaded or timed.
The old rule (2 times in every group) is still reported next to the new one for every set, so a reader sees both. The paper states the measured ratios and
never "twice as fast" as a general claim unless the old rule holds as well.

**25 December, about 17:25 UTC, before any of the five sets was loaded or timed:**

- **Qdrant is built twice for the test, and the faster build counts.** On arXiv one build was about 25% faster than another made by the same script.
- **Two lists at once now exists** in the extension (`search_both`), written before this comparison. It is tested on YFCC's two-tag questions.
- **Our settings:** 24 for 10 answers and 16 for 100, the same grid for every set (`package/wide_ours.sh`). Qdrant gets 55 (`package/wide_tune.sh`).

**25 December, about 19:23 UTC, when three of Qdrant's five tuning builds on GloVe had been timed and none of our own settings:** how settings get from tuning to the test, for every set.

- **Ours:** for 10 and for 100 answers, the fastest tuned setting that finds 0.90, 0.95, 0.975 and 0.99 over all tuning questions. If none reaches a level, the most accurate one stands in. At most four settings each (`checks/wide_tuned.py`).
- **Qdrant:** the build that needs the least time at 0.95, and the one that needs the least at the highest level any build reaches. If they are the same, it is built twice. Each is asked at eight search depths for 10 answers and five for 100 (`package/wide_test.sh`).
- **What counts:** both runs are reported. The one on which we did worse on average is the result.
- **If Qdrant's second way of walking the graph (ACORN) is its fastest in any group on the tuning lists,** it is added to the test.

**25 December, about 19:50 UTC, after tuning GloVe and before its test lists were asked:**

- **Deeper settings for both sides.** Neither grid reached 0.99 on GloVe, so both got more: 8 settings of ours and 4 of Qdrant's for 10 answers, 4 and 3 for 100.
- **A denser graph for Qdrant.** Hard sets often gain from more links, so Qdrant also gets a build with 32 links and a construction depth of 400, beside its usual 16 and 200.
- **ACORN was Qdrant's fastest in one group** (lists of 10 to 30%, outside questions, at 0.90), so it is in the test, as the rule says.
- **Denser again (20:18 UTC):** 32 links beat 16 on GloVe, and 64 beat 32. At 0.95 found Qdrant went from 4.15 to 3.41 to about 2.7 ms. Two more are tried, 128 links and 64 with a construction depth of 800. The fastest form goes to the test, and the two text sets are checked again with denser graphs, since there we had only tried 16 links.
- With the denser graphs ACORN is no longer fastest in any group, so it is not in the test.

**25 December, 20:50 UTC, before GloVe's test lists were asked.** Tuning of Qdrant on GloVe is closed. Its time in ms at the same accuracy, all tuning questions, 8-bit copy, one segment asked for:

| Links, construction depth | 0.90 | 0.95 | 0.98 |
|---|---|---|---|
| 16, 200 | 1.95 | 3.46 | not reached by 512 |
| 32, 400 | 1.74 | 3.10 | 5.95 |
| 64, 400 | 1.60 | 2.70 | 5.67 |
| 128, 400 | 1.88 | 3.27 | 6.48 |
| **64, 800** | **1.51** | **2.54** | **4.83** |

- **The two test builds** are 64 links with depth 800, and 64 links with depth 1,600. The rule said to build the best form twice. The second is made deeper instead, because depth was still helping, and a further gain for Qdrant should show. Both are reported and the one worse for us counts.
- **The two text sets are asked again** with 16 links in one segment and with 64 links at depth 800, on the lists of the final test, with one client and with several. If Qdrant is faster there than in the paper, the paper changes.

**25 December, 21:40 UTC, after GloVe's first test build was timed and before the second was.** The first build got about 25% faster within half an hour (search depth 128: 2.97 ms straight after the build, 2.38 ms later). I took the cause to be Linux still moving Qdrant's memory into large pages, at about 16 MB every 10 seconds, while PostgreSQL has its large pages from the start. **That explanation did not hold:** the second build had 99% of its memory in large pages before it was timed, and was slow at first (2.87 ms) and later (3.08 ms). Why one run of the first build was faster is not known. The two measures below stay, since neither can hurt Qdrant:

- the kernel does this move much faster (`khugepaged`: 65,536 pages every 200 ms instead of 4,096 every 10 s);
- the text sets are timed twice on each build, straight after it and again after the load test.

All runs of both builds are reported. The lowest ratio over all of them is what counts against the pass rule.

**25 December, 22:55 UTC, after GloVe's test.** One group fell to an upper limit of 0.99: lists of about 1% of the rows, 100 answers, at 0.9996 found ([result](results/glove/README.md)). To try next, on the **tuning** lists:

- the 8-bit copy the extension can already keep for short lists (`copy_upto`), for lists of up to 25,000 and up to 130,000 members. No new code. Qdrant had nine builds here, so three of ours is fair;
- if it helps, the setting is fixed and **new lists and questions are drawn** for a second test. The first test's result stays in the report, since it is what the fixed settings gave.

**26 December, 00:20 UTC, before any other set was loaded:**

- **GloVe is closed.** It passes the rule above, with one loss at an accuracy beyond it. The 8-bit copy did not repair that loss, so nothing was changed and no second test is needed.
- **From here on ours is also chosen for a fifth level, 0.995,** because on GloVe's test lists the setting chosen for 0.99 fell just short. The grid gets the pools 4,000 and 8,000 that GloVe needed (30 settings for 10 answers).
- **Qdrant is tuned on five builds per set:** its default form with an 8-bit copy, the same without a copy, one segment, one segment with 64 links and depth 800, and the default number of segments with 64 links and depth 800. That is 57 settings for 10 answers.

**26 December, 01:39 UTC, after text-to-image's tuning and before its test lists were used:**

- **On the tuning lists Qdrant won at 0.99 found:** 0.59 times on lists of 1–10% of the rows and 0.84 on 10–30%, both for questions about the list. At 0.95 found it won on lists over 30% (0.78). Overall we were 1.05 times as fast at 0.99.
- **Cause, in our code:** for inner product the index stored no row lengths, so there was no error bound. A search ranked every candidate in its pool exactly. The two other measures stop early.
- **Change to the extension:** the length is stored (the space was there, filled with zeros) and the bound is used for inner product too. The estimate itself is the same.
- **Then:** the same grid on the same tuning lists. Settings are fixed from that, and the unseen lists are asked once. The results from before the change stay as `results/t2i/before-bound/`.

**26 December, 01:52 UTC, still on the tuning lists only:**

- **The bound was not enough.** Our settings got up to 23% faster (0.993 found: 3.49 to 2.68 ms), and Qdrant still wins some groups at 0.99.
- **Next cause: the codes are too short.** One bit per dimension gives 200 bits here and 100 on GloVe. A simulation ([code-length.txt](../15-faster/results/code-length.txt)) says twice the length cuts the rows to rank exactly by 3 to 4 times, and four times the length by 10 to 15.
- **Change to the extension:** vectors of fewer than 384 dimensions get a longer code, 512 bits here. They are filled up with zeros and rotated before the signs are taken, as the RaBitQ paper describes. From 384 dimensions on nothing changes, so the results on arXiv and the reviews stand.
- **To be timed on the tuning lists of both sets,** same grids: 512 bits. On text-to-image also 256 and 1,024, to see whether 512 is a sensible default.
- **If GloVe gets faster, it is tested again on newly drawn lists and questions.** The first test stays in its report.

**26 December, 02:42 UTC, settings fixed for both tests, before either is run:**

| On the tuning lists, all questions | 0.95 found | 0.99 found | Index |
|---|---|---|---|
| Text-to-image, 200 bits, as first tuned | 1.91 times | 1.05 | 1.0 GB, the lists alone |
| 256 bits | 2.00 | 1.85 | 1.3 GB |
| **512 bits, the new default** | **2.66** | **3.04** | 1.7 GB |
| 1,024 bits | 2.09 | 3.21 | 4.9 GB |
| GloVe, 100 bits, as tested before | 2.95 | 4.10 | 0.8 GB, the lists alone |
| **512 bits** | **5.53** | **11.8** | 2.0 GB |

- **One group is still level with Qdrant on the tuning lists,** at 512 bits: text-to-image, lists of 1–10% of the rows, questions about the list, 0.99 found (0.98 times, over 59 questions). 1,024 bits would lift it to 1.53. It is not the default because it costs three times the space and gains nothing overall.
- **Our settings.** Text-to-image: `lists:8000:300:2 lists:8000:1000:3 lists:16000:2000:3 lists:32000:4000:3` for 10 answers, `lists:16000:1000:2 lists:16000:3000:2 lists:64000:6000:3` for 100. GloVe: `lists:8000:300:2 lists:16000:300:3 lists:32000:1000:3 lists:64000:300:3` and `lists:16000:1000:2 lists:32000:1000:2 lists:64000:1000:2 lists:128000:3000:2 lists:128000:3000:3`. Several clients and changed lists use the second and the last.
- **Text-to-image, Qdrant's builds:** three, because three forms were each the fastest somewhere: the default form, one segment, and 64 links with depth 800. Each is compared on its own, since a user has one. The lowest ratio counts.
- **GloVe, second test:** 26 new lists numbered from 2001 and questions no earlier run has used (`made_up_lists.py ... test2`), on the same two builds of Qdrant as the first test (depth 800 and 1,600).

**26 December, 04:58 UTC, after text-to-image's test on three builds and while GloVe's second test ran. Two departures from the rules above:**

- **Rule 2 ("no new code per set") was broken on purpose.** Text-to-image showed two weaknesses, and the authors wants the extension to beat Qdrant generally, so it was improved. The change is not for one set: it applies to every inner-product index and to every vector of fewer than 384 dimensions. It was tuned on the tuning lists only. Sets measured before it (arXiv, reviews) are not touched by it, since they have 384 and 768 dimensions and cosine distance.
- **ACORN was forgotten in text-to-image's test.** It was Qdrant's fastest in three groups on the tuning lists, so by the rule it belongs in the test. All three builds are made again and asked with ACORN at five depths, beside the usual settings and ours. Both runs are reported and the lower ratio counts. On GloVe ACORN was never the fastest, so its test stands.

**26 December, 05:27 UTC, before H&M is downloaded:** its lists are the values of its product attributes that at least 100 rows have (`package/real_lists.py`). Values naming the same rows count once. Values are split between tuning and test within each range of size. All are loaded, and up to 30 per range are asked. The grids are the same as for text-to-image. If ACORN is Qdrant's fastest in any group, it is in the test from the start.

**26 December, 06:45 UTC, ACORN added to text-to-image's test:** it still passes. The lower of the two runs counts: 1.7 to 3.2 times over everything, lowest group 1.28. The runs after changes to the lists are still to be repeated with ACORN, because the lowest ratio of all (1.06) is there.
**H&M:** 100,100 products of 2,048 dimensions; 250 lists for tuning and 249 for the test, 72 of each asked. Only 3 and 2 of them hold more than 30% of the rows, so that group says little. Different attributes can name nearly the same rows (`product_group_name = Accessories`, `garment_group_name = Accessories`), so a test list can resemble a tuning list. The questions never repeat.
**Fixed before that repeat runs:** the same changes to the lists (same seed), Qdrant's usual walk at depths 32 to 1,024 and ACORN at 16 to 256. Ours is asked with 8,000 : 1,000 : 3 and 32,000 : 4,000 : 3 as before, plus 16,000 : 2,000 : 3, one of the four settings fixed for 10 answers. The lower ratio of the two runs counts at 0.95 and 0.99 found.

**26 December, about 07:30 UTC, after H&M's tuning and before its test:**

- **As first tuned, Qdrant won clearly** (`results/hnm/before-change/`): over all questions we took 1 / 0.81 of its time at 0.95 found, and on lists of 10–30% of the rows 1 / 0.37. Three causes, all ours:
  1. **The codes were not rotated.** RaBitQ rotates every vector at random before taking the signs; we had left that out from 384 dimensions on, because it made no difference on text. H&M's vectors have a few dominant dimensions. There the estimates were off 2.2 times as much as the error bound allows, and 10% of the errors lay beyond 3 deviations instead of 0.1% (`../15-faster/results/code-rotation.txt`). Searches stopped too early and found at most 0.990.
  2. **32 codes of 2,048 bits do not fit one page,** so Postgres moved them to its side storage. Fetching them from there took 72% of a search on long lists.
  3. **Vectors over 2 kB also go to side storage,** so every exact comparison needed an extra look-up.
- **What changed, for every data set and not only this one:** every code is rotated; a block that is too long for one page goes on in further rows, which stay in their pages; and the loading script keeps vectors of 2 to 8 kB in their rows (`SET STORAGE PLAIN`, an ordinary Postgres setting that pgvector's documentation shows). This is again new code after seeing a set's tuning lists. No test list was asked.
- **Our grid gets smaller budgets** (1,000, 2,000 and 4,000 members) because this table is a tenth the size of the others. Qdrant's grid already went down to its shallowest search.
- **arXiv and the reviews are affected this time,** since their codes are now rotated too. The simulation shows the same error there with and without. Both are built again with this version and timed against the old one, and if a time or an accuracy differs by more than the noise, their tests are run again.

**26 December, 08:01 UTC, H&M's settings, fixed before its test:**

- **On the tuning lists, with the changed extension:** 2.70 times as fast as Qdrant over all questions at 0.95 found and 2.91 at 0.99, lowest group 2.48. Before the changes 0.81 and 0.37.
- **Ours, 10 answers:** 1,000 : 100 : 2, 2,000 : 100 : 3, 4,000 : 100 : 3, 8,000 : 300 : 3. **100 answers:** 2,000 : 300 : 2, 4,000 : 1,000 : 3, 8,000 : 1,000 : 3, 16,000 : 3,000 : 3. After changes and with several clients: 2,000 : 100 : 3 and 8,000 : 300 : 3.
- **Qdrant:** its three fastest builds: default, 64 links with depth 800, and that with one segment asked for. ACORN was not the fastest in any group, so it is not asked.

**26 December, 08:21 UTC, old against new version on arXiv and the reviews** (`results/versions/`, `checks/two_versions.py`): same rows, lists and questions, 7 rounds, the versions taking turns.

| Setting | arXiv: time, new / old | arXiv: found, old and new | Reviews: time, new / old | Reviews: found, old and new |
|---|---|---|---|---|
| 8,000 : 200 : 2 | 0.89 | 0.983, 0.987 | 0.86 | 0.942, 0.948 |
| 16,000 : 300 : 3 | 0.90 | 0.993, 0.996 | 0.88 | 0.973, 0.977 |
| 24,000 : 300 : 3 | 0.95 | 0.994, 0.997 | 0.89 | 0.981, 0.984 |

- The new version is 5 to 15% faster and finds slightly more. On arXiv's lists up to 1% it takes between 0.96 and 1.05 of the old time.
- **This comparison was not fair to the old version (found two hours later, see the entry on members that left).** The old databases had been through the change tests, the new ones were freshly built. arXiv's old index found 0.987 when it was fresh, the same as the new one. So the gain in accuracy is not the new version's, and how much of the time saved is, is not known.
- That is more than the noise, so by the rule above **both tests are run again with the new version**. The runs so far stay on record as the old version's. They are the more cautious ones for us.
- **When:** after DBpedia and YFCC, once the extension no longer changes. Same lists, questions, settings and Qdrant builds as before, nothing tuned again.

**26 December, 08:23 UTC, a gap in how the rule was applied** (`checks/not_reached.py`):

- `checks/wide_levels.py` compared a group at 0.99 only where both sides reached 0.99. It counted the others without naming them. In some of them **Qdrant did reach 0.99 and ours, at the settings asked, did not**: lists over 30% of the rows on GloVe, text-to-image and the reviews, and by a hair those of 10–30% on text-to-image for 100 answers. arXiv has none.
- At the accuracy ours reached there it was faster in every case (1.13 to 11 times), but "passes at 0.99" was too much to say. The two reports are corrected.
- **The rule from now on:** where Qdrant reaches a level, ours must have been asked at a setting that reaches it too. If none does, the group counts as lost.
- **The choice of settings changes with it:** besides the fastest settings for all questions together, the fastest one that reaches 0.99 in *every* group of the tuning lists goes to the test (`checks/wide_tuned.py`).
- **Repeats, with settings from the tuning lists:** text-to-image and GloVe in full, on the same test lists and new Qdrant builds, with ACORN on text-to-image. Added for 10 answers: 64,000 : 4,000 : 3 and 128,000 : 8,000 : 3 (text-to-image), 64,000 : 1,000 : 3, 128,000 : 4,000 : 3 and 256,000 : 8,000 : 3 (GloVe). For 100 answers: 128,000 : 12,000 : 3 and 256,000 : 24,000 : 3 (text-to-image), 256,000 : 12,000 : 3 and 256,000 : 24,000 : 3 (GloVe). The reviews get deeper settings in their coming rerun.

**26 December, 09:40 UTC, H&M's first test, and a bug it showed** (`results/hnm/test-before-repair/`):

- **Against the first two builds of Qdrant's data H&M passed:** 2.44 to 3.67 times as fast over all questions, lowest group 1.52. Against the third, 2.43 to 4.07 over all questions, but one group is lost by the rule: lists over 30%, questions about something else, 10 answers at 0.99. Ours stopped at 0.985.
- **The cause was ours.** The same setting found 0.999, 0.985 and 0.982 with the three builds, on what should have been the same index. Between the builds the lists are changed and changed back. Members that had left a list kept their codes in it until the list was packed anew, and a search dropped them only at the very end. Until then they took places among its candidates. When a question is near just those rows, they pushed out every valid answer: 8 of 1,440 questions got none of their ten.
- **This is not a corner case.** Someone loses access to a subject and then asks about it. The answers returned were always allowed ones, but good ones were missing. It lasted until the list was packed anew, by default after a fifth of it has changed.
- **It affected every test after the first change test on the same index,** always to our disadvantage: arXiv 0.987, 0.984, 0.983 found with its builds.
- **The repair:** a member that left, or that is ranked exactly anyway, or whose code is out of date because its vector changed, no longer takes a place. A new test (`extension/test/sql/leaving.sql`) fails with the old version and passes with the new one. All tests pass on PostgreSQL 14 to 18.
- **What follows:** H&M is tested again in full with the repaired version, same lists and settings. This repair was found on its test lists, and there are no other lists to draw: every product attribute is used. The first build above was asked on a fresh index, before the bug could show, and stands as the unseen result. Text-to-image and GloVe follow with the deeper settings, then the reruns of arXiv and the reviews.

**26 December, 10:59 UTC, H&M again with the repaired version** (`results/hnm/README.md`): it passes the rule on all three builds. Over all questions 2.73 to 4.41 times as fast, lowest group 1.73, and every group reaches 0.99. Accuracy is now the same on each build (0.9987, 0.9987, 0.9986), where it fell to 0.982 before. The only unseen part is the first run's first build: 2.90 / 3.02 over all questions, lowest group 2.63.

**26 December, 11:00 UTC, DBpedia is cut to 500,000 rows, decided before it was fetched.** With 1 million rows of 1,536 dimensions Qdrant would need about 7.8 GB (6.1 of vectors, 1.5 of 8-bit copies, the graph) and Postgres about 6.2 GB (4.1 of rows, 2.1 of packed lists). The machine has 16 GB, and both must be in memory to take turns. The 500,000 are drawn at random from the million, and 10,000 others are the questions. Lists, settings and Qdrant's builds as for GloVe and text-to-image.

**26 December, 12:56 UTC, an interruption.** The machine restarted at 12:52 while text-to-image's third build was being timed. Its first two builds were complete. The database had come through without a wrong entry (`check` 0, the same 9,968,693 memberships), the memory settings were set again as before, and the third build of Qdrant's data is made anew and asked from the start. Nothing of the interrupted run is used.

**26 December, 14:36 UTC, text-to-image with deeper settings and the repaired version** (`results/t2i/README.md`): it passes the rule on all three builds, at 0.95 and at 0.99 in every group. Over all questions 1.62 to 3.62 times as fast (not counting one reading of 8), lowest group 1.15.

**A fault in how the lists after changes were timed** (`checks/settled.py`): the timing started at once, and in 11 of the runs so far Qdrant was still reorganising its data, seen from answers that changed between the passes. That slows Qdrant most. The runs are kept, and for each the lower ratio of all passes and of the last three alone is reported. No group falls below 1 by it; H&M's third build falls most, from 3.03 to 2.72. From GloVe's repeat on, the timing waits until Qdrant reports that it is done (`package/change_lists.py`).

**26 December, 17:01 UTC, GloVe with deeper settings and the repaired version** (`results/glove/README.md`): it passes the rule on both builds. Over all questions 8.1 to 10.1 times as fast at 0.95 found, lowest group 3.06. Ours reaches 0.99 in every group, Qdrant in five of eight. This was the set we had named as our most likely loss; it became one of the clearest wins only after the codes for few dimensions were made longer. After the changes to the lists Qdrant needed 220 to 520 s to settle, which shows what the earlier timings had left out.

**26 December, 17:13 UTC, the order changes and the final rerun is fixed.** the authors wants to publish on 27 December. So arXiv and the reviews are rerun now, before DBpedia and YFCC, with the version of the extension that is published:

- the same lists, questions and settings as in the final test, and the same four forms of Qdrant's data (its default form twice, one segment asked for, and that with 64 links and depth 800);
- on the reviews two more settings of ours for 10 answers, 128,000 : 1,000 : 3 and 256,000 : 2,000 : 3. They continue the series and were not tuned. Without them ours was not asked at 0.99 on lists over 30%;
- after the changes to the lists, the timing waits until Qdrant is done.

The earlier runs stay on record. What is not finished in time is published as not finished.

**26 December, 17:47 UTC, the final rerun is started again (and stopped once more, see the next entry).** It had run for a quarter of an hour when a review of the extension by a second AI reviewer, which had not written the code, reported 13 faults, among them two security holes and three ways to lose a change when two sessions work at once. The rerun was stopped, and nothing measured in it is used. All are repaired: twelve with a test that fails on the old version, the thirteenth was a wrong sentence in the README (`extension/test/sql/guard.sql`, `extension/test/specs/`), and all tests pass on PostgreSQL 14 to 18. The rerun starts from the beginning with that version, commit `94d61b2`: same lists, questions, settings and forms of Qdrant's data as fixed at 17:13. The way a search finds its answers was not changed, only what it checks before and during the read. **GloVe, text-to-image and H&M were measured with the version before this repair.**

**26 December, 18:06 UTC, third start of the final rerun.** The same reviewer then read the repairs. Two could still be got round: a revoke of so many rows that the same transaction folds them in, and a grant of a row that is just getting its first vector. Four smaller points came with them. The rerun was stopped before it had measured anything. All six are repaired and tested, and a new test, `extension/test/collisions.sh`, lets sessions get in each other's way on purpose. It finds the fault in the version of 17:47 and none in this one, in a dozen rounds on PostgreSQL 14 to 18. What it did show is a limit that the README names: vectors changed in `REPEATABLE READ` transactions. Only the SQL that keeps lists up to date has changed since 17:47; the C code that searches has not. Everything else is as fixed at 17:13.

**26 December, 20:00 UTC, one more check of Qdrant is queued.** Qdrant also offers copies of 1 and 2 bits (TurboQuant). We had tried only 8 bits, and 4 bits once. After the final rerun both are built on arXiv and the reviews and asked in the same passes as
8 bits and ours, on the final lists, with 2, 4 and 8 times as many candidates to score again. Rule, fixed before the run: where a copy makes Qdrant faster at our accuracy than the worst build shown so far, the paper shows that copy. DBpedia waits until this is done.

**26 December, 23:27 UTC, the final rerun is complete, and one short run is added.** `checks/levels_text.py` compares arXiv and the reviews at fixed accuracies, by the rule used for the other sets, over all four builds (`results/final-repaired/levels.txt`). At 0.95 and 0.99 found no group is below 1.
At 0.995 two things stand out. On lists of over 30% of the reviews, questions about the list, the two systems are level (1.03 times, 66 questions). And in three groups only Qdrant reaches 0.995, because our grid ended too early there: arXiv after changes, lists of 10–30% and over 30%, and the reviews
with a hundred answers, lists of 10–30%. Those two tests are asked once more, with deeper settings for both systems (`results/final-deeper`). Nothing in the extension changes. If we lose there, the paper says so. The value of 1.03 is not touched: a setting made for that group now would be tuned on the test.

**27 December, 00:40 UTC, the smaller copies are done** (`results/qdrant-copies/README.md`). Neither 2 bits nor 1 bit makes Qdrant faster at equal accuracy, so the paper keeps the 8-bit copy. The 8-bit build made for this check was faster than the earlier ones and is counted. The lowest values are now 2.1 over all questions, 1.14 in a group at 0.95 found,
1.22 at 0.99 and 1.03 at 0.995.

**27 December, 01:05 UTC, the deeper settings are done** (`results/final-deeper/README.md`). All three open groups are won at 0.995, by 2.0 to 5.0 times. A new one is lost: a hundred answers, questions about lists of over 30% of the reviews, where Qdrant's deepest setting finds 0.9955 and ours 0.9947, in less than half the time. The rule (no group below 1 at 0.95 and 0.99) holds.
One choice made after seeing the numbers: the run on the reviews is left out at 0.95, because our cheaper settings were not asked in it. The paper says so and gives the number (1.7).
