# Karya performance after the regression fixes

[Measurement history](index.md#performance-and-regression-history) · [Related study](bulk-performance.md) · [Next study](interaction-performance.md)

See [the interaction and navigation follow-up](interaction-performance.md) for subsequent measurements and the two drawer and status rechecks.

19 December 2026 · [Original build ac85e46](https://github.com/vkeerthivikram/karya/commit/ac85e46d4af21e3daf806353c73c831abec5aceb) · [Benchmark](../tools/benchmark.py) · [Earlier pass](bulk-performance.md)

All 15 routes loaded faster on a 1,500-task project. The sum of medians fell from 1,501.5 to 961.5 ms, a **1.56×** speedup. The same routes totaled 1,041.5 ms before the List index. This spread includes normal run-to-run variation.

The [earlier pass](bulk-performance.md) recorded a drop from 1,484.5 to 1,457.5 ms. This retest used fresh runs of both builds and weighted each direct visit equally. It excludes login and hosted network time.

The app missed the overall target. A 100× improvement on this benchmark would allow 15.015 ms total, or 1.00 ms per visit. The timer waits for two animation-frame callbacks. At 60 Hz, the gap between them alone takes about 16.7 ms, longer than the entire target.

The archive API exceeded 100× on a large project. Archiving 100 tasks through the API at 15,000 tasks took 58.6 ms instead of 12,871.8 ms (219.66×).

## Direct browser visits and interactions

Times are in milliseconds. We tested three builds twice each, with three samples per run. The middle build includes the optimizations up to the List index but excludes the index itself. Speedup compares original and final medians. The first 15 rows make up the route comparison. The browser waits for a view heading, a card on Board, or an open drawer for a direct task URL, then two frames. Drawer and status actions poll readiness in pairs of frames. The 30-task series includes the first navigation. The edit starts at submission on a 1,498-link chain. Every save requires a successful server response.

| Visit or action | Original samples | Before index | Final samples | Original | Final | Speedup |
|---|---|---|---|---:|---:|---:|
| Board 1500 | 104, 103, 79, 116, 142, 97 | 69, 90, 74, 75, 69, 74 | 76, 74, 90, 62, 74, 75 | 103.5 | 74.5 | 1.39× |
| dashboard | 142, 132, 97, 122, 102, 97 | 102, 76, 64, 91, 76, 72 | 112, 72, 81, 100, 85, 64 | 112 | 83 | 1.35× |
| my-tasks | 98, 114, 97, 96, 98, 98 | 72, 58, 63, 48, 64, 67 | 70, 59, 49, 64, 47, 48 | 98 | 54 | 1.81× |
| projects | 84, 80, 75, 91, 73, 89 | 46, 63, 78, 64, 62, 63 | 58, 48, 62, 50, 63, 62 | 82 | 60 | 1.37× |
| calendar | 108, 84, 94, 103, 98, 98 | 71, 64, 64, 100, 91, 85 | 72, 64, 63, 97, 76, 66 | 98 | 69 | 1.42× |
| inbox | 87, 98, 98, 105, 97, 97 | 59, 64, 62, 57, 63, 63 | 60, 64, 63, 48, 63, 64 | 97.5 | 63 | 1.55× |
| settings | 80, 80, 80, 80, 81, 64 | 60, 59, 46, 53, 47, 48 | 50, 63, 79, 52, 64, 65 | 80 | 63.5 | 1.26× |
| projects/1/list | 81, 134, 93, 114, 128, 97 | 63, 46, 66, 76, 55, 68 | 69, 53, 60, 82, 62, 53 | 105.5 | 61 | 1.73× |
| projects/1/calendar | 83, 96, 97, 97, 97, 97 | 81, 82, 100, 75, 84, 78 | 65, 64, 64, 66, 77, 63 | 97 | 64.5 | 1.50× |
| projects/1/timeline | 102, 97, 98, 92, 98, 97 | 84, 64, 69, 97, 82, 81 | 73, 64, 64, 65, 65, 64 | 97.5 | 64.5 | 1.51× |
| projects/1/analytics | 104, 97, 97, 93, 97, 98 | 87, 81, 84, 61, 63, 87 | 56, 65, 94, 58, 98, 67 | 97 | 66 | 1.47× |
| projects/1/team | 100, 98, 97, 101, 98, 98 | 44, 65, 63, 58, 63, 48 | 70, 48, 46, 51, 48, 47 | 98 | 48 | 2.04× |
| projects/1/archive | 98, 81, 96, 98, 98, 114 | 43, 98, 62, 58, 98, 46 | 52, 48, 48, 60, 64, 63 | 98 | 56 | 1.75× |
| projects/1/assistant | 130, 132, 113, 115, 116, 100 | 76, 77, 77, 74, 72, 76 | 82, 81, 72, 76, 84, 75 | 115.5 | 78.5 | 1.47× |
| tasks/1500 | 108, 114, 114, 156, 131, 130 | 71, 67, 69, 55, 68, 59 | 51, 52, 61, 60, 65, 50 | 122 | 56 | 2.18× |
| Board 30 | 169, 141, 89, 172, 137, 97 | 158, 73, 76, 138, 60, 61 | 161, 83, 79, 139, 68, 106 | 139 | 94.5 | 1.47× |
| Drawer 30 | 64, 55, 61, 56, 61, 54 | 67, 70, 59, 57, 64, 59 | 52, 59, 64, 52, 60, 61 | 58.5 | 59.5 | 0.98× |
| Status 30 | 97, 64, 65, 96, 64, 65 | 64, 57, 65, 64, 65, 61 | 97, 64, 64, 98, 65, 65 | 65 | 65 | 1.00× |
| Board 300 | 100, 81, 91, 83, 110, 76 | 64, 79, 71, 76, 73, 72 | 72, 88, 56, 79, 72, 75 | 87 | 73.5 | 1.18× |
| Drawer 300 | 58, 56, 61, 58, 63, 62 | 54, 63, 61, 59, 65, 63 | 60, 59, 51, 60, 66, 54 | 59.5 | 59.5 | 1.00× |
| Status 300 | 64, 64, 65, 64, 64, 64 | 65, 97, 64, 96, 65, 98 | 65, 64, 64, 98, 98, 64 | 64 | 64.5 | 0.99× |
| Drawer 1500 | 59, 52, 58, 67, 64, 60 | 64, 63, 63, 58, 59, 57 | 58, 65, 60, 65, 53, 58 | 59.5 | 59 | 1.01× |
| Status 1500 | 64, 64, 64, 64, 65, 98 | 64, 64, 64, 64, 65, 64 | 64, 64, 64, 65, 64, 65 | 64 | 64 | 1.00× |
| Dependency edit | 92, 97, 89, 62, 86, 84 | 83, 91, 66, 99, 66, 95 | 96, 60, 102, 85, 62, 90 | 87.5 | 87.5 | 1.00× |

The final medians were 1 ms slower on Drawer 30 and 0.5 ms slower on Status 300. In the run before indexing, Status 300 measured 80.5 ms. Frame polling and six samples limit confidence in small differences. An earlier pass during development failed with a PostgreSQL deadlock. The results here use complete runs after fixing the conflict and adding a two-session regression test.

## Interaction recheck

After seeing the 80.5 ms status result before the List index, we ran four more pairs with `PYTHONPATH=. .venv/bin/python tools/benchmark.py --boards-only`. Each pass starts a new browser and database. Pair order alternated between original-first and final-first. The first two numeric columns show medians for the extra 12 samples per build. The last two pool those with the corresponding six pre-index trials. The direct-route score above is unchanged.

| View and task count | Extra original | Extra pre-index | Original 12 | Pre-index 12 | Original 18 | Pre-index 18 |
|---|---|---|---:|---:|---:|---:|
| Board 30 | 153, 137, 99, 173, 123, 84, 170, 137, 119, 161, 122, 117 | 143, 73, 62, 148, 61, 58, 153, 87, 97, 136, 76, 59 | 130 | 81.5 | 137 | 76 |
| Drawer 30 | 57, 63, 53, 54, 59, 55, 59, 61, 65, 64, 58, 52 | 60, 62, 62, 62, 61, 54, 60, 64, 66, 50, 59, 62 | 58.5 | 61.5 | 58.5 | 61.5 |
| Status 30 | 97, 64, 64, 98, 65, 65, 98, 64, 64, 97, 64, 65 | 65, 65, 65, 64, 64, 63, 98, 64, 64, 97, 65, 65 | 65 | 65 | 65 | 64.5 |
| Board 300 | 113, 99, 101, 128, 93, 108, 102, 119, 122, 95, 108, 97 | 66, 77, 72, 59, 71, 71, 79, 71, 70, 68, 85, 103 | 105 | 71 | 100.5 | 71.5 |
| Drawer 300 | 59, 56, 52, 66, 59, 61, 63, 66, 64, 59, 64, 59 | 51, 61, 59, 61, 63, 64, 50, 62, 63, 65, 60, 62 | 60 | 61.5 | 60 | 61.5 |
| Status 300 | 64, 65, 64, 63, 64, 65, 97, 97, 98, 64, 64, 97 | 64, 65, 65, 65, 64, 64, 64, 64, 64, 64, 95, 65 | 64.5 | 64 | 64 | 65 |
| Board 1500 | 94, 107, 108, 110, 112, 109, 76, 106, 127, 122, 105, 120 | 66, 71, 78, 68, 71, 56, 74, 88, 88, 56, 72, 88 | 108.5 | 71.5 | 107.5 | 73 |
| Drawer 1500 | 65, 66, 60, 61, 64, 58, 63, 60, 65, 66, 56, 65 | 59, 60, 62, 63, 58, 62, 63, 52, 58, 58, 62, 58 | 63.5 | 59.5 | 62 | 59.5 |
| Status 1500 | 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 97, 64 | 65, 64, 64, 64, 64, 64, 64, 65, 64, 65, 64, 64 | 64 | 64 | 64 | 64 |

On the 300-task board, four of 18 status updates exceeded 80 ms on each build. The pooled median rose by 1 ms. The drawer took 3 ms longer on the 30-task board and 1.5 ms longer on the 300-task board. The 1,500-task drawer improved by 2.5 ms. Direct DOM timings below give a separate check on how long the application takes to update before the browser timer samples it.

## Where the time goes

Before adding the List index, we ran a separate diagnostic. A DOM observer started before navigation and checked each view for the expected content. List requires 50 rows, the correct last title and the page count. Board requires all three lanes and a known card. Drawer requires the title and enabled status selector. Status timing requires a closed drawer and the card in its new lane. The test also checks that the server returned the incremented version.

Times below are medians of 12 trials per case after one excluded warm-up. Previous is the local build from the [first pass](bulk-performance.md). Frame 2 is the second animation callback following DOM readiness. Server time covers the state request or PATCH up to response headers and overlaps other work.

| View and task count | DOM original | DOM previous | DOM pre-index | Frame 2 original | Frame 2 pre-index | Server original | Server pre-index |
|---|---:|---:|---:|---:|---:|---:|---:|
| board 30 | 60.15 | 64.35 | 40.5 | 81.95 | 62.6 | 15.63 | 12.66 |
| drawer 30 | 11.1 | 11.05 | 10.65 | 27.5 | 21.05 | — | — |
| status 30 | 35.95 | 38.75 | 24.95 | 46.7 | 43.55 | 22.13 | 14.68 |
| board 300 | 72.1 | 73.15 | 42.95 | 81.05 | 47 | 15.19 | 11.95 |
| drawer 300 | 10.4 | 10.75 | 10.15 | 28.9 | 25.5 | — | — |
| status 300 | 35.6 | 36.05 | 27.05 | 52.25 | 45.7 | 22.45 | 17.03 |
| board 1500 | 75.2 | 70.65 | 47.5 | 83.4 | 61.9 | 18.84 | 13.09 |
| drawer 1500 | 10.6 | 10.85 | 10.75 | 28.4 | 29.65 | — | — |
| status 1500 | 36.1 | 34.85 | 26.35 | 45.3 | 45.3 | 22.03 | 16.5 |
| list 1500 | 75.85 | 71.6 | 37.35 | 97.25 | 63.85 | 27.73 | 15.09 |

## Archive and home

Each build used three fresh databases per project size. List measures submission, automatic confirmation, the committed response, task 51 replacing the first row and two frames. List server measures the same POST through response headers. The List POST went from 258 to 12 SQL statements and the API POST from 508 to 10. The API then archives the next 100 untouched tasks. Each run verifies all 150 changes and all 150 events in PostgreSQL.

The List request now returns its replacement page, saving a network round trip. On the 15,000-task project, the UI took 105.7 ms compared with 89 ms in the earlier local pass. That earlier build had already downloaded the entire task catalog when the timer started. The new List fetches only 50 tasks up front. A command replay returns a receipt and refreshes current data.

The first 15,000-task run on the final build included a three-hour pause. We kept all samples. Treat its 508.8 ms home result with caution. The final build also measured List navigation to 50 rows and two frames at 79.1, 64 and 62.3 ms at this size.

| Visit or action | Original samples | Before index | Final samples | Original | Final | Speedup |
|---|---|---|---|---:|---:|---:|
| Home to board 1500 | 200.5, 195.3, 200 | 160.9, 156.5, 138.9 | 136.7, 167.3, 147.3 | 200 | 147.3 | 1.36× |
| List archive 50 1500 | 743.7, 699.3, 746 | 98.4, 82.9, 94.7 | 124.2, 85, 97.1 | 743.7 | 97.1 | 7.66× |
| List server 1500 | 700.56, 641.83, 687.97 | 49.49, 41.67, 48.05 | 67.23, 42.37, 46.42 | 687.97 | 46.42 | 14.82× |
| API archive 100 1500 | 1240.7, 1264.9, 1322.3 | 76.3, 75, 39.4 | 44.6, 94.6, 59 | 1264.9 | 59 | 21.44× |
| Home to board 15000 | 812, 861.3, 683.5 | 144, 145.9, 149.1 | 508.8, 136, 138.5 | 812 | 138.5 | 5.86× |
| List archive 50 15000 | 6570.6, 6631.9, 7046.9 | 98.4, 122.2, 114.9 | 125.4, 94.6, 105.7 | 6631.9 | 105.7 | 62.74× |
| List server 15000 | 6522.38, 6577.73, 7003.52 | 57.57, 69.42, 61.61 | 69.76, 51.05, 53.3 | 6577.73 | 53.3 | 123.41× |
| API archive 100 15000 | 12867.7, 12871.8, 12928.5 | 54.8, 50.4, 57.4 | 42.2, 58.6, 69.2 | 12871.8 | 58.6 | 219.66× |

### Recheck against the previous optimization pass

The earlier 89 ms archive result excluded the cost of loading List. Before adding the List index, three more pairs on 15,000 tasks with `--bulk 15000` measured it separately. The previous build ran first, second and first respectively. List ready measures navigation through 50 rows and two frame callbacks. The submission timer still starts after selection, and neither timer includes the time a person spends choosing tasks.

| Action | Previous samples, ms | Pre-index samples, ms | Previous median | Pre-index median |
|---|---|---|---:|---:|
| List ready | 601.8, 721.6, 774.1 | 67.7, 72.6, 64.4 | 721.6 | 67.7 |
| List archive 50 | 114.7, 103.8, 98.9 | 132, 107.2, 114.1 | 103.8 | 114.1 |
| List server | 67.61, 53.74, 41.75 | 80.78, 56.96, 62.95 | 53.74 | 62.95 |
| API archive 100 | 73.5, 51.3, 69.2 | 69.4, 103.1, 90.2 | 69.2 | 90.2 |

List opened 653.9 ms sooner and the archive action took 10.3 ms longer. The API also took 21 ms longer in this recheck despite using two fewer queries. The three-sample medians varied between runs. The improvement against the original build is much larger than those differences.

The pre-index comparison prompted a check of two candidate indexes in disposable PostgreSQL databases after `ANALYZE tasks`. The current board index sorts by status before rank. A partial index on project, rank and ID for active tasks let the List page skip that sort across stages. The refill query took 17.55, 13.63 and 12.36 ms without either index and 5.84, 3.91 and 4.03 ms with only the List index. Adding a dependency index gave inconsistent results, so only the [List index](../migrations/versions/e93b521df081_active_list_order.py) is included. It costs storage and maintenance on writes. The full benchmark above uses normal migrations without a manual `ANALYZE`.

## Concurrent board reads

Five local clients shared one account. Each waited 100 ms between reads during each eight-second Locust pass. All requests succeeded. The manager board response still contains up to 32 cards per lane. It used three SQL statements including authentication, down from eight. These runs do not establish sustained capacity.

| Build | Requests in each run | Requests per second | Approximate p95, ms |
|---|---|---|---|
| Original | 276, 277 | 35.00, 35.42 | 79, 77 |
| Before index | 315, 313 | 39.93, 39.67 | 37, 38 |
| Final | 306, 317 | 38.95, 40.34 | 49, 39 |

## What changed and how to reproduce

- The browser preloads the UI while a small entry starts configuration and state reads. Hashed assets can be cached across visits. HTML and authenticated API responses stay private on the workstation. The initial JavaScript grew from 137.51 to 140.31 kB gzip across two files. Cloud login remains deferred.
- PostgreSQL groups workspace metadata and board reads. List and My tasks fetch 50 rows with global counts. Filtered searches still use the complete authorized catalog, as do editors that need relationships and templates. Team loads counts, Archive selects archived rows, and the activity feed resolves only referenced tasks.
- Bulk archive and trash validate under ordered locks, then update the selected IDs together. Project writers serialize without blocking foreign-key checks from reminder workers. The local server collects import-time garbage at startup. A diagnostic trace caught a 44–51 ms collection during early writes. This moves work to process startup, outside the browser timer. It does not disable garbage collection or change the hosted service's collector.
- Use the [benchmark setup and commands](bulk-performance.md#reproduce) for both checkouts. Copy the same updated benchmark script into the original checkout.
- The historical pre-index comparison used `d8b441cf0201` in a disposable checkout and database. The current benchmark upgrades to `head` and expects the reporting schema. To repeat the older comparison, use its matching historical source and migration chain in isolation. Keep the current migration files intact.
- Run the following once per build for the diagnostic table.

```sh
PYTHONPATH=. .venv/bin/python tools/benchmark.py --profile 12
```

All builds used the same timing code. The original ran first, followed by the pre-index and indexed builds. The benchmark now waits for a fresh TOTP window when less than one second remains during setup. An exploratory run hit an HTTP 401 during sign-in before any timed actions. Authentication rules and the timeouts for measured actions are unchanged.

The local environment used PostgreSQL 17.12, one server worker and headless Chromium. Each project had three initial stages and 200-character descriptions. The runs exclude live providers, hosted Firebase, Cloud Run and Neon, sustained multi-account load and the time to start the server. No production change was made.
