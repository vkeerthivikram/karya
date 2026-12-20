# Karya · Local verification · 18 December 2026

The TypeScript and Vite build succeeded. All fifteen API tests passed. Starlette's HTTP test client issued a deprecation warning.
 The PostgreSQL smoke test applied the migrations through d8b441cf0201, exercised the production API with isolated provider adapters and verified that the database rejected event deletion. We restored an encrypted pre-upgrade snapshot into a temporary database.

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

This run excluded cloud hosting, public DNS, live email delivery and paid AI services. Tests used signed local receipt events and simulated provider responses. These tests cannot establish production capacity or certify security independently. The local screenshots show the sign-in flow. Use approved real work for signed-in demo captures.

## Reproduction

Run the following from the project root with local dependencies installed and the local server running.

```sh
npm run build
.venv/bin/python -m pytest -q
.venv/bin/python verify_local.py
```
