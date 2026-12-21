# Operational acceptance plan

Install the [local dependencies](../README.md#try-it-locally) and run from the repository root. Stop the persistent workstation before starting Compose. Both use port 8177. Use temporary data for all checks. Keep the persistent workspace and its credentials out of screenshots.

| Requirement | Executable evidence | Expected result |
|---|---|---|
| FR-01 | tests/test_delivery_brief.py, tools/brief_smoke.py | Card and bar totals reconcile with rows, including zero and a 28-task multi-page case. A status change refreshes the list and weekly count. |
| FR-02 | tools/dispatch_smoke.py, tools/brief_smoke.py | Open a filtered result and return to the same list. Test search, filters and denial. |
| FR-03 | test_http_pipeline.py, tools/brief_smoke.py | Session guard and three synthetic logins. Both work views share one account. |
| FR-04 | test_karya.py, tests/test_delivery_brief.py | Refuse early archive and stale changes. Preserve history and exclude archived work. |
| FR-05 | tests/test_delivery_brief.py, verify_postgres.py | Reject an unrelated change and preserve actor, version and retry receipts. |
| FR-06 | test_karya.py, tests/test_delivery_brief.py | Compare team review with independent completion. Preserve the two-child presentation example. |
| FR-07 | tests/test_delivery_brief.py | Compare exact week boundaries, latest timestamp after multiple completions and exclusive seven-day cutoff. |
| FR-08 | tests/test_delivery_brief.py, test_karya.py | Grant and revoke admin, reject self-demotion, transfer open work and deny operational reads after revocation. |
| FR-09 | tests/test_delivery_brief.py, verify_postgres.py, tools/brief_smoke.py | Check deadline equality, a changed deadline, duplicate suppression, concurrent workers, cooldown and the SMTP recipient and message. |
| FR-10 | tests/test_delivery_brief.py, test_karya.py | Check backoff, exhaustion, sanitized failure history, admin retry, cancellation and successful delivery. |

## Check visibility in both workflows

1. In Team review, create a parent and assign its child to another member. Verify both members can open both items. Keep the child open and confirm the parent cannot close.
2. Repeat in an independent project. The child assignee can see the parent ID but must receive 404 for the parent detail and focus endpoints. Verify that the board, list and task snapshot all omit the parent's title. The creator can close the parent while the child remains open. An unfinished explicit prerequisite still blocks closure.
3. Approve removal of the child assignee. Check that a saved child link no longer opens, the manager inherits the open work and the deadline stays fixed. Check the recorded completion separately.

## Run the local checks

```sh
unset DATABASE_URL K_SERVICE
npm run build
node tools/test-validation.mjs
npm test -- -q
.venv/bin/playwright install chromium
.venv/bin/python -m tools.ui_character_smoke
.venv/bin/python -m tools.dispatch_smoke
tools/demo.sh up
.venv/bin/python -m tools.brief_smoke
tools/demo.sh down
```

If a Compose step fails, run `tools/demo.sh down` before starting a fresh fixture. The browser check changes the seed data. See [the briefing](demo.md#defence-presentation) for port requirements and what to expect.

Follow [deployment checks](deployment.md#before-any-database-change) for migrations and verify_postgres.py against a separate empty localhost database. The Compose check uses a different PostgreSQL instance, Mailpit, web and worker.

The [acceptance workflow](../.github/workflows/acceptance.yml) runs on pull requests and is required by the [manual release](../.github/workflows/ci.yml). The release also waits for the security workflow. Check the Actions run summary, digest, readiness response and signed-out denial before recording a hosted release.

## Local and hosted evidence

20 December 2026, working tree based on 159ff5d. The production client built. Python and client tests passed. Chromium covered desktop and narrow views, keyboard navigation, reduced motion, offline recovery and role dashboards. Disposable PostgreSQL 17 passed migrations through af2401100011, concurrency and query budgets. The Linux Compose demo passed readiness, authenticated sessions, dashboard refresh and one captured SMTP message.

On 21 December, [CI and hosted promotion](verification.md) passed for c21c164. Repeat FR-01 and FR-03 with authorized hosted accounts and verify a controlled external inbox separately.
