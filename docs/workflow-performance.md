# Karya workflow timings and regression checks

[Measurement history](index.md#performance-and-regression-history) · [Related study](interaction-performance.md) · [Next study](visibility-performance.md)

19 December 2026 · Local PostgreSQL 17.12 · Production React bundle · Playwright Chromium · [Benchmark](../tools/benchmark.py) · [Previous comparison](interaction-performance.md)

Median time to usable content fell on all 15 routes. The sum of route medians fell from 627.3 to 509.3 ms (1.23×). At 15,000 tasks, Timeline content appeared in 49.65 ms, down from 277.95 ms (5.60×). Saving project settings took 23.5 ms, down from 234.4 ms (9.97×).

All five actions that slowed down in the previous report had lower medians on the matched retest. The slowest archive operation took longer at both batch sizes. The 300-task Board API also took longer.

## Previously slower actions

These five actions took longer in the [earlier report](interaction-performance.md#direct-visits-and-interactions). We tested that report's final build and this one on fresh fixtures. All times are milliseconds. The last column counts pairs in which the updated build had a lower run median. Pairs that tie do not count as faster.

| Action | Earlier report | Pooled medians | Pooled p95 | Pairs faster |
|---|---:|---:|---:|---:|
| Timeline, original timer | 64 → 70 | 62.5 → 51 | 83 → 73 | 7 / 8 |
| Team, original timer | 47 → 48 | 48.5 → 47.5 | 81 → 49 | 5 / 8 |
| Dependency save | 87 → 90 | 91 → 87 | 98 → 92 | 6 / 8 |
| List archive 50 | 102.4 → 103.6 | 107 → 98.65 | 124.1 → 223.5 | 10 / 12 |
| API archive 100 | 56.2 → 58.3 | 52.2 → 45.6 | 68.7 → 124.2 | 9 / 12 |

The independent check measured when content appeared. Timeline fell from 54 to 37.05 ms and Team from 29.45 to 25.85 ms. The save tests verify the result in the browser, API or database. A dependency edit went from 17 SQL statements to 7. The two archive tests went from 12 to 9 and 10 to 8, respectively.

At 12 trials the nearest-rank archive p95 is the single slowest observation per build. In one of the slower 50-task trials, the server took 173.93 ms of the 223.5 ms total. Two separate 100-task trials took 124.2 and 122.9 ms, beyond the earlier maximum of 68.7 ms. We included every sample. We don't know how often these spikes occur in production.

### Follow-up: bulk archive with wide task descriptions

PostgreSQL now locks only the task ID, creator and version during bulk archive or trash. The update returns the existing public task fields once, in the original request order, without first reading and materializing the full task records. Project membership, row and project locks, relationship and version checks, event ordering, receipts and List refill are unchanged. The query count and wire contract are unchanged. No migration is needed.

We called `POST /api/do/bulk` in process with FastAPI TestClient on a cloud development machine. PostgreSQL 17.12 ran on loopback. The test mocked Firebase account lookup and mail scheduling.
 Two projects had 15,000 synthetic tasks each with 200- or 3,840-character descriptions. Each case used 12 matched pairs with alternating before/after order after two warm-up pairs. Both versions archived the same task IDs with a committed reset between trials. The fixture checks ordered task/event IDs, full descriptions, incremented versions, cleared reminders and List refill. Only the bulk implementation changed. Both versions used the same database, server and other code.

| Batch | Body chars | Median before → after | Pairs faster |
|---|---:|---:|---:|
| 50, with List refill | 200 | 71.69 → 63.59 ms | 8 / 12 |
| 100, direct API | 200 | 73.63 → 71.61 ms | 8 / 12 |
| 50, with List refill | 3,840 | 65.93 → 57.64 ms | 9 / 12 |
| 100, direct API | 3,840 | 72.41 → 62.55 ms | 12 / 12 |

For a 100-task batch, the median fell 13.6% with long descriptions and changed little with short descriptions. This test covers one endpoint. It excludes browser and hosted timings, so it cannot establish production tail latency or a whole-app speedup.

To reproduce, run migrations into a new loopback database named `perf_archive`, set `DATABASE_URL` to that database, then run `PYTHONPATH=. .venv/bin/python tools/benchmark_archive.py`. The script writes fixture data and reports all measured samples. Drop the disposable database after the run.

## What changed

* Timeline reads up to 128 tasks at a time in deadline, rank and task ID order. The first window includes project totals, date bounds and child progress. Later pages recheck access and revision. Focused tasks still load their full details.
* Team can reuse a matching Board, List or schedule already held in memory. A direct visit reads the roster and current counts. Switching tabs on a 15,000-task Board now takes 0 workspace reads, down from 1. A project rename can update the open page without fetching every task.
* A write with an idempotency key checks its actor, receipt and rate limit before applying a versioned change. The merge base is read after taking the project lock. A normal status move can update the task, append its event and store its receipt together. Stale or replayed writes still refresh where needed.
* The browser keeps drafts and their original versions during background updates. Compatible saves merge confirmed fields, titles and counts. Opening an editor uses project titles and any needed templates. A complete Board can filter locally. Partial boards, Quick Open and off-page tasks still use authorized reads.
* Dashboard, Calendar, Analytics, Archive and the assistant request narrower data. Day windows use local midnight boundaries. The client checks for time-driven changes on resume even if there was no new activity.

We excluded early timings because the scratch checkout let Tailwind scan development dependencies. Rebuilding the unchanged reference with normal Git exclusions produced 51,316 bytes of CSS. The updated build scans only the UI and produces 51,345 bytes.

At gzip level 6 the initial JavaScript and stylesheet grew from a combined 152,406 to 154,245 bytes, excluding fonts and sign-in code.

At phone and desktop widths, limiting the scan left geometry and computed styles unchanged in 35 checks covering all routes, Quick Open, the editor and sign-in.

## Direct visits at 1,500 tasks

Each arrow goes from the previous build to the updated one. The table compares medians and 95th percentiles in milliseconds alongside decoded API bytes.

The baseline was the working tree saved immediately after the [interaction work](interaction-performance.md), including changes beyond `ac85e46`.

We alternated builds for 96 completed local runs. We discarded an interrupted editor run and repeated it on a fresh database. Each pair starts with separate databases, the same fixture and the migrations for that build. Earlier numbers were collected separately and differ from this retest.

* The original visit timer waits for a card or the route heading and then two animation frame callbacks. There are 24 samples per route per build, three from each of eight fresh databases. The sum of route medians fell from **862.5 to 767.5 ms (1.12×)**.
* The independent content observer requires usable content such as a Timeline task, a Team member and the project settings control, 50 List rows, or the correct task title and enabled status control. Four fresh databases contributed 12 visits each after one excluded round. The sum of content medians fell from **627.3 to 509.3 ms (1.23×)**. The second frame after content fell from **878 to 731.75 ms (1.20×)**. These are separate runs. An animation frame callback is an estimate of display timing.
* The p95 columns use the nearest rank from pooled observations. Treat them as diagnostics given the sample sizes. Bytes are decoded API bodies through the observation window, excluding the local update listener. The small metadata differences include the public sign-in configuration now returned with state.

| Route | Original timer | Original p95 | Content | Content p95 | Frame 2 | API bytes |
|---|---:|---:|---:|---:|---:|---:|
| Board | 65 → 65.5 | 77 → 76 | 45.1 → 43.9 | 55.6 → 52.7 | 61.1 → 57.35 | 41,810 → 41,823 |
| Dashboard | 72.5 → 62 | 97 → 116 | 52.9 → 41.4 | 73 → 66.6 | 65 → 49.7 | 317,210 → 12,399 |
| My tasks | 48 → 47.5 | 67 → 65 | 33.15 → 29.9 | 43.7 → 39.9 | 51.7 → 50.45 | 21,938 → 21,951 |
| Projects | 47 → 47 | 62 → 62 | 25.5 → 24.85 | 27.6 → 33.6 | 46.15 → 46.75 | 413 → 426 |
| All dates | 64 → 51.5 | 86 → 67 | 56.4 → 37 | 83.7 → 53.7 | 77.7 → 48.45 | 317,210 → 6,805 |
| Inbox | 47 → 47 | 63 → 63 | 26.35 → 25.95 | 34.5 → 32.7 | 46.9 → 46.45 | 413 → 426 |
| Settings | 48 → 48 | 63 → 64 | 28.9 → 27.45 | 39.4 → 40.5 | 47 → 46.9 | 551 → 564 |
| List | 59 → 50 | 67 → 68 | 38.45 → 29.95 | 52.3 → 38.2 | 63.65 → 49.05 | 21,938 → 21,951 |
| Calendar | 64 → 48 | 80 → 72 | 51.9 → 36.6 | 59.2 → 44 | 63.5 → 46.35 | 317,210 → 6,805 |
| Timeline | 62.5 → 51 | 83 → 73 | 54 → 37.05 | 95.8 → 45 | 66.2 → 47.6 | 317,210 → 12,057 |
| Analytics | 64 → 48 | 86 → 68 | 54.8 → 39.65 | 82.8 → 47.3 | 64 → 47.55 | 317,210 → 12,399 |
| Team | 48.5 → 47.5 | 81 → 49 | 29.45 → 25.85 | 48.6 → 34.8 | 49.2 → 46.35 | 458 → 471 |
| Archive | 47 → 47 | 57 → 60 | 30.6 → 28.9 | 42.5 → 36.2 | 47.25 → 46.9 | 425 → 482 |
| Project assistant | 67 → 49 | 81 → 65 | 52.75 → 36.55 | 70.8 → 46.5 | 71.45 → 52.95 | 317,210 → 83,236 |
| Task 1,500 | 59 → 58.5 | 65 → 64 | 47.05 → 44.3 | 64.9 → 55.1 | 57.2 → 48.95 | 42,243 → 42,254 |

The original timer had higher medians on Board (+0.5 ms). No content median increased. The second frame took longer on Projects (+0.6 ms). Projects took longer to reach that second frame in all four pairs. The content p95 also increased on Projects (27.6 to 33.6 ms) and Settings (39.4 to 40.5 ms). Faster medians do not rule out slower individual visits.

These totals weight all 15 routes equally. The earliest [PostgreSQL comparison](postgres-performance.md) recorded 3,775.5 ms, giving a historical ratio of 4.92×. The later [baseline](regression-performance.md) recorded 1,501.5 ms, giving 1.96×. These separate runs fell short of the 100× whole-app target. A 100× change from the earliest total would allow about 2.5 ms per visit, less than a single frame at 60 Hz.

## Board, drawer and status

The original drawer and status timers poll in pairs of frames and wait another pair on success. A separate profile with 48 observations per build checks the actual title and enabled control, then the same card in the requested lane with the drawer closed. It verifies the PATCH response, task ID, new status and incremented version. Server time ends at response headers for the first state read or PATCH. Opening an ordinary drawer can display existing data while discussion loads.

| Interaction | Original timer | Content | Content p95 | Frame 2 | Server |
|---|---:|---:|---:|---:|---:|
| Board 30 | 61.5 → 60 | 31.6 → 29.4 | 38 → 36.5 | 47.7 → 48.15 | 9.99 → 8.79 |
| Drawer 30 | 28.5 → 28 | 11.25 → 11.2 | 14.3 → 14.5 | 26.6 → 25.8 | — |
| Status 30 | 64 → 64.5 | 22.45 → 20.25 | 26.7 → 24.4 | 44.1 → 44 | 16.98 → 14.81 |
| Board 300 | 66.5 → 67 | 40.1 → 40.2 | 49.9 → 56.4 | 45.75 → 45.7 | 11.41 → 10.705 |
| Drawer 300 | 27 → 27.5 | 10.7 → 10.9 | 12.7 → 17.1 | 30 → 30 | — |
| Status 300 | 64 → 64 | 21.95 → 21.3 | 26.5 → 26.3 | 43.9 → 44.85 | 17.11 → 15.19 |
| Board 1,500 | 65 → 65.5 | 41.4 → 40.1 | 52.5 → 50.8 | 45.95 → 45.9 | 11.75 → 10.14 |
| Drawer 1,500 | 27 → 27 | 11.15 → 11.45 | 12.5 → 17.3 | 29.35 → 29.65 | — |
| Status 1,500 | 64 → 64 | 22.55 → 19.9 | 26.9 → 27.5 | 43.3 → 43.7 | 17.03 → 14.775 |

In the independent profile, content appeared 0.1 ms later on the 300-task Board, 0.2 ms later in its drawer and 0.3 ms later in the 1,500-task drawer. Their p95 increases were larger, at 6.5, 4.4 and 4.8 ms. The 300-task status update reached its second frame 0.95 ms later despite an earlier lane change.

An additional mouse test varied the delay before each click from 0 to 15 ms. There were 64 measured clicks per build and size for each case. On a fresh 1,500-task Board the time to a usable drawer rose from 11.6 to 11.7 ms and the time to its second frame fell from 24.1 to 22.85 ms. On repeated opens, these times changed from 7.25 to 7.4 ms and from 22.8 to 22.2 ms respectively. That test used the same Board and drawer logic before the final editor request change. Fractions of a millisecond are too small to infer a user-visible difference here.

## Save paths

The original dependency test changes task 1,500 to depend on task 1,498, then reads the title and dependency back. The polling time fell from **91 to 87 ms**. The remaining operations in this table start at 15,000 tasks. Each archive repetition gets a new database. The List time includes the replacement row and two frames. The 100-task completion test checks for 67 changed rows and 100 events. The reorder test moves tasks across a 5,000-card lane, separating initial normalization from later moves.

| Operation | Samples | Elapsed | Speedup | SQL |
|---|---:|---:|---:|---:|
| Dependency edit, 1,500 | 24 | 91 → 87 | 1.05× | 17 → 7 |
| Home to Board | 12 | 153.8 → 149.9 | 1.03× | — |
| List ready | 12 | 67.75 → 65.8 | 1.03× | — |
| List archive 50 | 12 | 107 → 98.65 | 1.08× | 12 → 9 |
| API archive 100 | 12 | 52.2 → 45.6 | 1.14× | 10 → 8 |
| Complete 100 | 2 | 258.8 → 77.85 | 3.32× | 275 → 8 |
| First reorder | 2 | 399.15 → 180.6 | 2.21× | 13 → 8 |
| Later reorders | 12 | 204.25 → 77.85 | 2.62× | 12 → 8 |

The dedicated editor test uses five measured writes per case on each of two fresh databases per build, after one warm-up. It checks every title, version and prerequisite in PostgreSQL. Editor time ends when all prerequisite options are present. Save content ends on return to Board with both drawer modes gone. The second frame is timed from submit. Server time covers the request through response headers. Leaf selects task 1, sparse selects task 2 which depends on 1, and chain selects the penultimate prerequisite in a long chain.

| Edit | Editor ready | Save content | Frame 2 | Server | SQL |
|---|---:|---:|---:|---:|---:|
| Plain 1,500 | 77.9 → 25.85 | 31.4 → 26.6 | 47.5 → 42.5 | 18.44 → 16.385 | 8 → 6 |
| Leaf 1,500 | 39.7 → 33.1 | 29.6 → 25 | 44.2 → 43.3 | 18.52 → 15.705 | 10 → 6 |
| Sparse 1,500 | 41.3 → 26.1 | 32.4 → 27.8 | 43.7 → 41.3 | 21.65 → 17.305 | 12 → 7 |
| Chain 1,500 | 40.4 → 29.15 | 38.15 → 27.55 | 44.4 → 42.35 | 26.85 → 19.225 | 17 → 7 |
| Plain 15,000 | 601.1 → 123.4 | 57.7 → 32.8 | 62.8 → 42.8 | 17.88 → 16.44 | 8 → 6 |
| Leaf 15,000 | 323.6 → 113.9 | 61.3 → 33.25 | 68.2 → 43.1 | 21.165 → 15.53 | 10 → 6 |
| Sparse 15,000 | 326.35 → 118.25 | 62.75 → 32.25 | 72.15 → 45 | 22.23 → 16.45 | 12 → 7 |
| Chain 15,000 | 346.1 → 116.7 | 95.85 → 53.55 | 103.45 → 71.05 | 55.705 → 36.3 | 17 → 7 |

A separate test isolates the final change to dependency validation. Each action has 16 measured saves per version on a 15,000-task project. With thousands of independent pairs, selecting one two-task chain went from 69.7 to 27.04 ms and from 14 to 7 SQL statements. With a wide tree of children and prerequisites, the same check went from 63.84 to 42.27 ms and from 11 to 7 statements. A single long chain went from 39.13 to 38.27 ms and used 7 statements in both builds. The test rejected a cycle and a missing prerequisite on a reachable branch, and accepted an edit with an unrelated broken link. The [unit suite](../test_karya.py) checks that restoring 100 independent branches still reads their leaves together.

## Large projects

Each test starts with 15,000 tasks and excludes the first visit to each view. The Team test adds 500 people to the workspace, half of them project members, and scrolls to the final entry. Board to Team and back measure in-app tab clicks. A tab can reuse a current authorized snapshot. For those two rows, bytes and reads cover workspace requests only. A dash means the fixture did not record a count.

| Workflow | Samples | Content | Frame 2 | Reads or writes | Bytes |
|---|---:|---:|---:|---:|---:|
| Timeline | 10 | 277.95 → 49.65 | 280.45 → 67.55 | — | 3,198,376 → 12,059 |
| Team, one person | 10 | 40.8 → 33.65 | 59.85 → 56.3 | — | 460 → 473 |
| Team, 501 people | 10 | 41.55 → 41.2 | 74 → 57.8 | — | 43,191 → 43,204 |
| Save project settings | 10 | 234.4 → 23.5 | 244.85 → 44.55 | — | 43,644 → 299 |
| Board to Team | 10 | 43.3 → 6.5 | 64 → 30.95 | 1 → 0 | 54,758 → 0 |
| Team to Board | 10 | 34.1 → 15.05 | 47.45 → 31.05 | 1 → 0 | 96,625 → 0 |
| Dashboard | 6 | 254.2 → 51.55 | 257.3 → 66.3 | 9 → 1 | 3,198,609 → 12,404 |
| Analytics | 6 | 303.25 → 56.6 | 306.75 → 69.25 | 9 → 1 | 3,198,609 → 12,404 |
| Calendar | 6 | 282.05 → 47.4 | 284.3 → 62.75 | 9 → 1 | 3,198,609 → 6,808 |
| Project assistant | 6 | 350.9 → 174.75 | 490.05 → 222.1 | 9 → 3 | 3,198,609 → 858,311 |
| New task editor | 6 | 357.2 → 115.7 | 362.95 → 134.95 | 8 → 4 | 3,199,382.5 → 578,341 |
| Create from template | 6 | 46.05 → 23.3 | 62.65 → 43.7 | 1 → 1 | 676 → 676 |
| Archive, 15,004 tasks | 6 | 266.9 → 39.5 | 270 → 53.9 | 9 → 1 | 3,305,382.5 → 13,326 |
| Quick Open final task | 8 | 284.6 → 56.5 | 292.25 → 70.45 | 10 → 2 | 3,199,057.5 → 521 |
| Dashboard day | 8 | 17.65 → 3.7 | 22.05 → 26.6 | 0 → 0 | 0 → 0 |
| Save from page two | 8 | 75.1 → 33.45 | 81.65 → 45.65 | 2 → 1 | 22,969.5 → 654 |
| Edit after rename | 8 | 571.7 → 47.1 | 576.1 → 122.05 | 8 → 0 | 3,199,288 → 0 |
| Filter Board by ID | 8 | 251.7 → 24.5 | 266.7 → 44.6 | 8 → 1 | 3,199,288 → 1,425 |
| Board with children | 8 | 74.1 → 40.5 | 78.85 → 50.9 | 2 → 1 | 352,356 → 23,239 |
| Calendar, 42 days | 8 | 294.95 → 90.25 | 303.35 → 100.9 | 9 → 1 | 3,200,321 → 267,086 |

For Team with 501 people, the pooled content median changed by only 0.35 ms. The two individual run medians both increased, with a median change of +2.5 ms, and the pooled content p95 rose from 55.5 to 62.3 ms. Both runs reached the second frame sooner. Ten samples per build leave the content result inconclusive.

Selecting a Dashboard day also gave mixed results. Content and the first frame were earlier (17.65 to 3.7 and 18.3 to 8.7 ms), but the second frame was later in both pairs (22.05 to 26.6 ms overall).

The navigation test checks the final task's full description, 10,000 pending tasks on the selected day, the persisted change to task 51 on List page two, the renamed choice in a subsequent editor and the exact match for a pasted ID. Archive restores the final row after four successful creates. The spread test uses 7,500 parent/child pairs, 2,400-character bodies and deadlines across all 42 calendar cells.

## Reads, history and short load test

Full snapshots use the original 150-row pages. The first six rows summarize eight run medians, each based on seven requests or complete page walks. The concurrent rows pool 20 samples per run from five clients. The history fixture adds 200,000 newer events from another project above 55 visible events. Warm requests check revision, visibility and the base of each status update. Its quiet task falls outside the reminder window so reminder retries cannot advance the expected revision during the trial.

| API or navigation | Samples | Elapsed | Reads | SQL | Bytes |
|---|---:|---:|---:|---:|---:|
| Full 30 | 8 | 8.5 → 8.55 | 1 → 1 | 3 → 2 | 13,227 → 13,227 |
| Board 30 | 8 | 8.95 → 8.2 | 1 → 1 | 3 → 2 | 13,374 → 13,374 |
| Full 300 | 8 | 23.1 → 22.85 | 2 → 2 | 5 → 4 | 130,038 → 130,038 |
| Board 300 | 8 | 8.7 → 11.3 | 1 → 1 | 3 → 2 | 42,104 → 42,104 |
| Full 1,500 | 8 | 130.2 → 115.25 | 10 → 10 | 21 → 20 | 649,600 → 649,600 |
| Board 1,500 | 8 | 13.05 → 10.15 | 1 → 1 | 3 → 2 | 42,474 → 42,474 |
| Full with five clients | 160 | 465.8 → 355.1 | — | — | — |
| Board with five clients | 160 | 34.5 → 21.3 | — | — | — |
| Dashboard, 15,000 | 6 | 312.3 → 78.55 | 8 → 1 | — | 3,198,307 → 12,404 |
| List page two to Board | 6 | 64.6 → 63.75 | 1 → 1 | — | 41,744 → 41,744 |
| Activity revision | 20 | 25.065 → 4.47 | — | 2 → 1 | — |
| Team with long history | 20 | 54.44 → 7.94 | — | 3 → 2 | — |
| Status with long history | 20 | 22.14 → 12.135 | — | 8 → 5 | — |

The 300-task Board API took longer in six of eight pairs. Its median rose from 8.7 to 11.3 ms, with a median increase of 1.2 ms across pairs. The browser content measurement for the same size rose by 0.1 ms. The full 30-task read also rose by 0.05 ms.

The Locust runs used five simulated users on one account, with a 100 ms pause and eight seconds per run. Across 8 runs per build, median throughput rose from 39.965 to 41.49 requests/s, and the median of the reported p95 values fell from 39.5 to 32.5 ms. Both builds reported zero failures in all runs. This short run includes client think time and cannot establish maximum throughput.

In a separate check with 300 visible events, the server returned the expected 200 event IDs in order for every request. Each full walk returned all task IDs exactly once. At 1,500 tasks and five concurrent clients, the median for Board fell from 37.12 to 28.48 ms, Team with 501 people fell from 40.15 to 25.06 ms and the full workspace fell from 317.87 to 276.07 ms. There were 110 observations for Board and Team and 50 complete page walks per build.

## Many projects

This test measures the Team endpoint as the manager's project history grows. One manager starts with a single project and gains 499 more. The last two cases use an administrator with the same memberships. An unrelated project stays private throughout. Each row pools 12 requests per build from two databases, after one warm-up per case. Each request checks the revision and the exact 200 IDs in order against an independent query.

| Activity on Team | Median | p95 | SQL |
|---|---:|---:|---:|
| One project, 300 events | 13.625 → 5.535 | 25.39 → 8.22 | 3 → 2 |
| One, then 30,000 hidden events | 18.68 → 7.555 | 21.87 → 16.88 | 3 → 2 |
| 500 projects, 499 empty | 553.525 → 11.2 | 571.28 → 13.53 | 3 → 2 |
| 100,000 interleaved events | 22.705 → 11.31 | 33.32 → 20.92 | 3 → 2 |
| 500 new edits in one project | 13.96 → 11.035 | 25.56 → 16.78 | 3 → 2 |
| Another 30,000 hidden events | 544.96 → 14.83 | 559.15 → 18.05 | 3 → 2 |
| 25 visible edits above the gap | 548.985 → 13.65 | 590.8 → 14.98 | 3 → 2 |
| Admin after the gap | 20.455 → 14.93 | 28.06 → 21.16 | 5 → 2 |
| Admin, 1,000 new visible events | 17.065 → 11.155 | 64.23 → 22.16 | 5 → 2 |

At five or more active memberships the server first looks within 512 event IDs below and including the visible revision. If the feed is still short, it finds the 200 most recent project heads below that range. There is no need to inspect a project whose newest event is older than all 200. Separate visibility rules still apply to global events and an administrator's approvals.

## Correctness and release notes

The updated build passed 66 Python tests, seven client tests, type checking, a production build and the [browser retry suite](../tools/retry_browser.py). The browser checks include failed saves and response loss after commit, preserving the draft on conflict, opening a task outside the first lane page, editing from List page two, Team member changes and a wrapping Timeline on phone and desktop. Two neighboring Timeline pages also recovered by keyboard after concurrent 503 responses. Following an edit committed from another connection, an outdated page returned 409 and a retry displayed the new title and body.

The [PostgreSQL smoke test](../verify_postgres.py) checks statement counts including authentication. It allows two for Team, Timeline or the next Timeline page, three for List, one for a revision check, five for an ordinary keyed status move, six for a title or leaf edit or Team rename, seven for the 1,498-prerequisite edit, nine for archiving 50 with a refill and eight for archiving 100 through the API. These are limits for the fixture. Other paths can require additional checks, for example recurrence or a change of assignee.

Additional local checks covered a restricted runtime role, 96 concurrent writes and 96 replays, a PostgreSQL dump and restore, and migration down to `d8b441cf0201` and back with all task details preserved. External providers were excluded or mocked.

With 500 projects, the last directory and sidebar links both supported Enter, browser Back and Ctrl-click in Chromium. Each Ctrl-click opened one new tab and kept the directory in the original tab. The same project opened at phone width.

Use the [migration and grants procedure](operations.md) before running this code against an older installation. Back up and test a restore. Allow time for the JSONB table rewrite and index builds.

The 19 December build used `cc3d9927ad32`. For the current checkout follow [database preparation](deployment.md#before-any-database-change) through `af2401100011`, including grants for completion history and delivery attempts. The stage-total triggers run as the writer.

The local comparison does not measure hosted latency, sign-in speed, live mail or AI providers, cold starts, full admin workflows or sustained multi-user production load.

## Reproduction

Use the [local setup](performance.md#how-to-reproduce), install the load-test environment and build each checkout. The 15-route sample predates the weekly and delivery views. Use [the acceptance checks](test-plan.md) to assess those workflows separately.

The benchmark creates and drops its own databases on the loopback stack. Run one instance at a time. Alternate versions in both orders with the same scenario and compare every sample. The benchmark and browser server are identical for both builds.

The previous working tree had no commit of its own. The local reference archive `.local/workflow-reference-2026-12-19.tar.gz` contains its source, build assets and the common benchmark tools. SHA-256 is `aebcaa517f4dc6ad6f0efc71253cd5c9a7069c881a7f620e3b52175e87e4b5b6`. The archive and numeric logs stay outside Git.

```sh
node tools/test-validation.mjs
.venv/bin/python -m pytest -q
.venv/bin/python -u verify_local.py
export PYTHONPATH=.
.venv/bin/python tools/retry_browser.py
.venv/bin/python tools/benchmark.py
.venv/bin/python tools/benchmark.py --profile 12
.venv/bin/python tools/benchmark.py --visits 12
.venv/bin/python tools/benchmark.py --bulk 15000
.venv/bin/python tools/benchmark.py --workflows 15000
.venv/bin/python tools/benchmark.py --edits 1500
.venv/bin/python tools/benchmark.py --edits 15000
.venv/bin/python tools/benchmark.py --reorder 15000
.venv/bin/python tools/benchmark.py --history 200000
.venv/bin/python tools/benchmark.py --multi-project
.venv/bin/python tools/benchmark.py --surfaces 15000
.venv/bin/python tools/benchmark.py --navigation 15000
.venv/bin/python tools/benchmark.py --spread 15000
.venv/bin/python tools/benchmark.py --catalog 15000
```
