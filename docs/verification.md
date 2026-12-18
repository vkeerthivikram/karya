# Karya · Local verification · 18 December 2026

The TypeScript and Vite build completed. Fifteen API tests passed, with a deprecation warning from Starlette's HTTP test client. The PostgreSQL smoke test applied the migrations through d8b441cf0201, exercised the production API with isolated provider adapters and verified that the database rejected event deletion. An encrypted pre-upgrade snapshot restored successfully into a temporary database.

The [benchmark report](performance.md) covers retry, conflict, cursor, database lock and load checks. The container build and isolated API import passed. Python and npm production dependency audits reported no known vulnerabilities in this run.

## Browser checks

The Chromium suite used temporary accounts in a disposable PostgreSQL database. Mailpit captured registration and reminder mail locally. The test removed the temporary database and mail service at the end.

- Sliding renewal, separate MFA freshness, cancellation and session rotation passed
- Quick open, empty results, keyboard navigation, clear filters and narrow layout passed
- First-admin lock, QR sizing and empty workspace navigation passed
- Email verification, invalid TOTP rejection, login and pending state passed
- Mail settings access control and credential redaction passed
- Browser approvals, project creation, membership, assignee and backdated deadline passed
- Task ID lookup, details and mobile assignee layout passed
- History, reload, filtered list, direct task link, legacy URL, 403 and 404 passed
- Background SMTP reminder, escalation and duplicate suppression passed
- Confirmed board move, drawer motion, day filtering and reduced motion passed
- Custom stage, create, labels, mention, attachment round trip, archive, restore and timeline passed
- Template, dependency, recurrence, completion, duplicate, trash, restore, analytics and service status passed
- Cross-user mentions, read state, bulk edit, favourites, subtask promotion and profile passed
- Recovery, replacement TOTP, revoked old session and rejected reused recovery code passed
- Two distinct browser sessions, selective remote revocation and surviving current session passed
- Departing manager suspension, automatic admin takeover and session revocation passed
- Reload and browser logout passed
- Expired session rejected
- Cooldown, transfer, access revocation and logout passed

## Scope

Cloud hosting, public DNS, live email delivery and responses from paid AI services are outside this run. Tests used signed local receipt events and simulated provider responses. There is no independent security certification or production load claim. The local screenshots show the sign-in flow. Use approved real work for signed-in demo captures.

## Reproduction

Run the following from the project root with local dependencies installed and the local server running.

```sh
npm run build
.venv/bin/python -m pytest -q
.venv/bin/python verify_local.py
```
