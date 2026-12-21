# Dashboard, Assistant and task detail

[Measurement history](index.md#performance-and-regression-history) · [Related study](visibility-performance.md) · [Release checks](verification.md)

21 December 2026 · Local PostgreSQL 17.12 · Playwright Chromium · [Previous retest](visibility-performance.md) · [Benchmark script](../tools/benchmark.py)

We compared shared projects before and after this change. Dashboard fell from 50.15 to 45.65 ms, Assistant from 36.75 to 34.80 ms and task detail from 42.95 to 39.90 ms.

Against [159ff5d](https://github.com/vkeerthivikram/karya/commit/159ff5d), Assistant and task detail were 0.80 and 1.40 ms faster. Dashboard was 0.30 ms slower, within the observed variation.

Independent Dashboard was 0.90 ms slower than before this pass and Assistant was essentially unchanged.

## Time until usable content in milliseconds

| Route | 159ff5d shared | Shared before | Shared after | Independent before | Independent after |
|---|---:|---:|---:|---:|---:|
| projects/1/board | 39.40 | 41.00 | 38.10 | 41.55 | 40.15 |
| dashboard | 45.35 | 50.15 | 45.65 | 47.90 | 48.80 |
| my-tasks | 29.05 | 30.00 | 27.50 | 30.20 | 30.20 |
| projects | 24.50 | 24.55 | 23.50 | 23.95 | 23.50 |
| calendar | 35.70 | 36.60 | 34.05 | 39.80 | 37.40 |
| inbox | 24.55 | 24.30 | 22.70 | 24.90 | 24.90 |
| settings | 25.55 | 27.90 | 26.60 | 27.65 | 27.75 |
| projects/1/list | 27.70 | 31.25 | 29.10 | 32.95 | 33.60 |
| projects/1/calendar | 35.60 | 37.20 | 34.30 | 37.70 | 36.50 |
| projects/1/timeline | 36.15 | 37.30 | 35.80 | 40.85 | 37.60 |
| projects/1/analytics | 41.65 | 43.70 | 39.70 | 44.95 | 47.05 |
| projects/1/team | 24.60 | 24.15 | 23.60 | 24.80 | 26.00 |
| projects/1/archive | 26.95 | 27.50 | 26.95 | 30.40 | 30.70 |
| projects/1/assistant | 35.60 | 36.75 | 34.80 | 38.90 | 38.85 |
| tasks/1500 | 41.30 | 42.95 | 39.90 | 44.80 | 42.45 |
| Sum of medians | 493.65 | 515.30 | 482.25 | 531.30 | 525.45 |

Each build used 1,500 synthetic tasks. Two rounds measured 40 visits per shared route per build and 20 per independent route per build, totaling 2,400 visits after warm-up. Each visit made one workspace state request.

The manager owned all benchmark tasks. Separate PostgreSQL tests used multiple users with different task visibility. The original release had no equivalent independent mode.

Using the [previous fixture setup](visibility-performance.md), run `.venv/bin/python -m tools.benchmark --visits 10` twice per shared build per round and use `--visits 5` with the separately seeded independent fixture. The visit count alone does not change project policy.

Shared round one ran release, before, after and then the reverse. Round two ran after, release, before and then the reverse. Independent rounds alternated which build went first.

The second round included the reminder validation fix. Neither timed route opened reminder history. Earlier experimental builds are excluded.

| Sum of route medians | 159ff5d shared | Shared before | Shared after | Independent before | Independent after |
|---|---:|---:|---:|---:|---:|
| Round one | 496.10 | 480.80 | 478.85 | 530.75 | 519.50 |
| Round two | 489.95 | 582.75 | 487.45 | 533.30 | 532.80 |

The pooled 6.4% shared improvement is sensitive to a broadly slower before build in round two. Settings varied from a 5.65 ms slowdown to a 5.00 ms improvement between rounds. These are local direct navigations. Hosted performance, concurrent load, AI generation time and write latency remain unmeasured.

## Changes and checks

- Dashboard reuses weekday formatting and one PostgreSQL set of blocked task IDs for risks, counts and personal work.
- Assistant reads scalar columns through the same authorized connection, keeping the visibility listener and membership checks. It builds the native selection list in one pass.
- Direct task links render the visible board behind the drawer and restore offscreen rows on close. Reminder history subscribes when opened. A dedicated validator accepts valid history pages and rejects malformed data. The generic task validator had rejected even empty history.
- Production build, 73 Python tests, 11 client checks, PostgreSQL visibility and continuation tests, responsive layouts, reduced motion, role workflows and Compose sign-in and Mailpit checks passed.
- The 6,000-task browser test exercised Assistant pagination.
- With 1,500 tasks the drawer test reopened reminder history twice and confirmed that the mounted card count returned from 12 to 21 on close with all 1,500 tasks still counted.
