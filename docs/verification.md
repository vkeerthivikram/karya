# Karya verification record

## 21 December 2026 · Independent workflow release

| Environment | What passed |
| --- | --- |
| Local regression | 73 Python tests, 11 client checks, browser workflows, disposable PostgreSQL and captured mail. The repaired checks covered startup, clearing Board filters and restoring the last Archive item in a 6,004-task workspace. |
| Recovery rehearsal | Restored an encrypted production backup into isolated PostgreSQL 18. User, project, membership, task and event counts matched before and after the upgrade. Restricted reads and a rolled-back status change succeeded. |
| [GitHub Actions](https://github.com/vkeerthivikram/karya/actions/runs/50726865008) | Acceptance, security checks, image publication, migration from `cc3d9927ad32` to `af2401100011`, Cloud Run rollout and Firebase Hosting publication passed for [c21c164](https://github.com/vkeerthivikram/karya/commit/c21c164). |
| Hosted checks | At rollout, `karya-00007-cr2` received 100% of traffic. Both domains returned readiness, the intended project configuration, HTTP 401 for anonymous state reads and three scripts matching the local build. |

Signed-in production drill-downs, real inbox delivery and live provider responses were outside this release check. See the [acceptance plan](test-plan.md) for follow-up.

## Product tour

The [7:47 walkthrough](demo.md#tour-chapters) shows local workflows. The repository export is 1440 × 900 at 25 fps. The smaller upload is 1280 × 800 at 12 fps. Both have 15 chapters and 58 English subtitle cues.

We checked that both MP4 files decode, play audio and show matching chapters and subtitles. We also checked that the recording hides the sender in Mailpit. The AI planning response was prepared for the demonstration.

On 21 December 2026, anonymous requests for the [GitHub upload](https://github.com/user-attachments/assets/bbc5fb4d-49ad-4e7b-8f1c-a17a3e789891) returned HTTP 404. Check the [embedded player](../README.md#product-tour) and the repository MP4 in a signed-out browser after publication. Local playback alone cannot establish public availability.

## 18 December 2026 · Local baseline

The TypeScript and Vite build and all fifteen API tests passed. Starlette's HTTP test client issued a deprecation warning. The PostgreSQL smoke test applied the migrations through d8b441cf0201, exercised the production API with isolated provider adapters and verified that the database rejected event deletion. We restored an encrypted pre-upgrade snapshot into a temporary database.

The [benchmark report](performance.md) covers retry, conflict, cursor, database lock and load checks. The container build and isolated API import passed. Python and npm production dependency audits reported no known vulnerabilities in this run.

## Browser checks

The Chromium suite used temporary accounts in a disposable PostgreSQL database. Mailpit captured registration and reminder mail locally. The test removed the temporary database and mail service after the run.

All of these browser checks passed.

- Sliding renewal, separate MFA freshness, cancellation and session rotation
- Quick open, empty results, keyboard navigation, clear filters and narrow layout
- First-admin lock, QR sizing and empty workspace navigation
- Email verification, invalid TOTP rejection, login and pending state
- Mail settings access control and credential redaction
- Browser approvals, project creation, membership, assignee and backdated deadline
- Task ID lookup, details and mobile assignee layout
- History, reload, filtered list, direct task link, legacy URL, 403 and 404
- Background SMTP reminder, escalation and duplicate suppression
- Confirmed board move, drawer motion, day filtering and reduced motion
- Custom stage, create, labels, mention, attachment round trip, archive, restore and timeline
- Template, dependency, recurrence, completion, duplicate, trash, restore, analytics and service status
- Cross-user mentions, read state, bulk edit, favourites, subtask promotion and profile
- Recovery, replacement TOTP, revoked old session and rejected reused recovery code
- Two distinct browser sessions, selective remote revocation and surviving current session
- Departing manager suspension, automatic admin takeover and session revocation
- Reload and browser logout
- Rejection of an expired session
- Cooldown, transfer, access revocation and logout

## Scope

This run excluded cloud hosting, public DNS, live email delivery and paid AI services. Tests used signed local receipt events and simulated provider responses. The results leave production capacity and independent security review open.

Use synthetic accounts and tasks for signed-in demo captures. Keep credentials and authenticator setup off screen.

## Reproduction

Run the following from the project root with local dependencies installed and the local server running.

```sh
npm run build
.venv/bin/python -m pytest -q
.venv/bin/python verify_local.py
```
