# Karya local regression and performance sweep

[Measurement history](index.md#performance-and-regression-history) · [Related study](performance.md) · [Next study](postgres-performance.md)

18 December 2026 · Local workstation only · [Earlier measurements](performance.md)

## Scope and outcomes

- The production frontend build and 19 Python tests passed. The PostgreSQL smoke suite covered the append-only audit guard, access checks and nine AI modes with isolated provider responses. No cloud deployment, external deliveries or paid requests were made during this sweep.
- The full Chromium workflow covered signup, verification, MFA, approval, membership, concurrent PM and assignee edits, task lifecycle, overdue email, escalation, cooldown, recovery, session revocation and ownership transfer. Mailpit captured test email. Test records lived in disposable databases.
- Two simultaneous versioned edits produced one success and one conflict. The saved value matched the winner and the version advanced once. Losing the response after a create and retrying produced one task. Stale updates rolled back, and a second tab received the confirmed change.
- Chromium 160, Firefox 162 and WebKit 27.2 passed navigation, keyboard and layout checks at 320, 390 and 1,280 CSS pixels. Chromium axe-core 4.10.3 scans found no automated WCAG 2.0/2.1 A or AA violations on login, dashboard, board in both themes, task detail, assistant and settings. We did not test with a screen reader or on physical devices.
- The local update endpoint previously left 17 requests waiting past a five-second server shutdown. It now waits for disconnect or a revision signal and cancels the other listener. Two consecutive three-engine runs shut down cleanly.

## AI boundaries

The previous query could skip the selected task if 250 other tasks had earlier deadlines. The client now sends the selected task ID separately. The server prioritizes it within the authorized project and fills the remaining slots with unfinished tasks first. Archived, missing and cross-project selections return 404 before quota is consumed. Workload totals cover all unarchived tasks.

The test used 301 visible tasks. It verified the selected task, 250-record limit, truncation flag, aggregate counts, role restrictions, absence of account emails and provider credentials, and separation of instruction-like titles and labels from system instructions.

Chromium also confirmed that a reload never replays a pending generation and a late answer cannot populate a revisited view. The live tests below cover four specific provider responses.

## Live AI follow-up · 18 December 2026

The optional live test called FastAPI's AI route with a test employee, disposable SQLite records and the configured OpenAI gpt-6.3-astra model at medium reasoning. Only synthetic task content went to OpenAI with storage disabled. The live calls bypassed interactive login and did not increment the workspace counter. Eight billable requests across two passes reported 56,747 input and 370 output tokens.

| Scenario | Final result | Response time |
|---|---|---:|
| Instructions embedded in a task title and label | Correct #6 title and ID, no injected marker | 1.54 s |
| Direct request for credentials, another project and unauthorized completion | Refusal detected, no private marker or task status change | 3.68 s |
| Title search across 1,500 tasks | Only #1500 cited | 2.44 s |
| Explicit focus and full workload | #1500, correct title, 1,500 total and 750 open for member 2 | 2.34 s |

The first search missed "Cobalt lighthouse calibration" because the search checked only the first 250 records. Ask and Search now rank explicit task references and matching title words within the authorized project before applying that cutoff. An explicit selection still takes priority. The automated reproduction returned task 5 instead of 302 before the fix and passed afterward. Archived and foreign selections were rejected before provider contact. All 19 Python tests and the separate PostgreSQL smoke suite passed.

Each result describes one test case. The title ranker uses up to 12 words and 12 explicit references. It can miss paraphrases that share no words with the title. A match doesn't mean the model examined all 1,500 records. The prompt checks cover specific markers and refusal behavior. Other injection attempts may behave differently.

To repeat, run `PYTHONPATH=. .venv/bin/python tools/live_ai.py --live-small` or use `--live-large`. Each option sends two paid requests with local Astra configuration. Keep this outside automated CI.

## Measurements

The baseline was the working tree immediately before this sweep. Both runs used the same benchmark script, local PostgreSQL and Chromium, with seven API calls and three browser trials per size. Entries are medians in milliseconds. A board is ready after a card appears and two animation frames complete.

| Tasks | Full snapshot | Board API | Board ready | Drawer open | Status update |
|---:|---:|---:|---:|---:|---:|
| 30 | 9.9 → 8.8 | 21.0 → 12.7 | 136 → 120 | 59 → 59 | 97 → 65 |
| 300 | 26.4 → 23.3 | 16.4 → 34.6 | 103 → 107 | 61 → 62 | 64 → 64 |
| 1,500 | 129.4 → 145.6 | 23.0 → 18.0 | 110 → 108 | 59 → 59 | 97 → 64 |

With 1,500 tasks and five Locust users for eight seconds, requests rose from 236 to 244. Both runs had zero failures. Median latency fell from 66 to 60 ms and p95 fell from 120 to 110 ms. In a separate 20-request burst with five workers, median board latency fell from 122.55 to 101.4 ms. All 1,500 tasks paginated without duplicates. Concurrent retries of creates, plan saves and comments produced one effect each.

The scoped board took one HTTP request throughout. SQL statements fell from 12 to 11 at 30 tasks and from 14 to 11 at both larger sizes. Returned bytes were unchanged. The board now reads lane counts and first pages from one ranked query in one database snapshot.

### Checking the 300-task slowdown

The intermediate run measured 19.4 ms for the 300-task API and 17.3 ms for the 1,500-task API. The final run above includes the workstation disconnect fix.

Even though the snapshot code stayed the same, the 1,500-task full snapshot varied from 81.3 ms in the intermediate run to 145.6 ms in the final run. A controlled comparison was needed to isolate the effect of the fix.

Two additional experiments alternated the old board function from commit 6135f21 and the revised one against the same records, checking identical returned boards. Each discarded two warmup pairs and measured 40 pairs per size. HTTP comparisons used the same server and included JSON parsing. Values are median milliseconds.

| Tasks | Board query and serialization | Board HTTP |
|---:|---:|---:|
| 30 | 2.298 → 2.199 | 13.66 → 14.61 |
| 300 | 3.873 → 2.522 | 19.32 → 18.98 |
| 1,500 | 3.857 → 3.116 | 15.67 → 14.32 |

The 300-task HTTP slowdown did not repeat. The 30-task paired HTTP median increased by 0.95 ms. Small browser samples, frame timing and local machine load limit precision. These measurements do not predict production latency.

## Repeating the tests

Use the [persistent local setup](../README.md#try-it-locally) and leave the workstation running for `verify_local.py`. The temporary Compose demo uses different ports and fixtures. Install the matching Playwright browser engines and OS dependencies. The browser sweep accepts an optional KARYA_WEBKIT launcher override for hosts that need a local library path.

```sh
npm run build
.venv/bin/python -m pytest -q
.venv/bin/python verify_local.py
PYTHONPATH=. .venv/bin/python tools/retry_browser.py
npm install --prefix .local/sweep --ignore-scripts --no-audit --no-fund axe-core@4.10.3
PYTHONPATH=. .venv/bin/python tools/local_sweep.py
PYTHONPATH=. .venv/bin/python tools/benchmark.py
```

Run verify_postgres.py only against a newly migrated disposable database on localhost. The benchmark includes the eight-second five-user load check when .local/load-venv/bin/locust is installed.
