# Dashboard and delivery design

For a weekly count that differs from Home, compare the selected business week, assignment at completion and current membership. Follow [the request sequence](diagrams/brief.md#drill-down-and-update) and use [FR-07](test-plan.md) to reproduce boundary cases.

[Product specification](operational-requirements.md) · [Diagrams](diagrams/brief.md) · [Architecture](architecture.md) · [Operations](operations.md) · [Acceptance plan](test-plan.md)

## Decisions

Reuse React, FastAPI, SQLAlchemy, PostgreSQL and Alembic. This preserves the existing boards, keyboard interactions, Astra, optimistic edits, account verification and deployment pipeline. Firebase Hosting fronts Cloud Run in production. Cloud Tasks wakes the API and a scheduler handles missed work. The Linux demo has a separate worker process using the web image, workstation authentication, PostgreSQL and a Mailpit SMTP inbox. No production credentials are passed to the demo.

The browser sends the session cookie and X-Karya header. The API checks same-origin request metadata, session revocation and account state. Access to work requires current membership. A project manager chooses the workflow in Team. Independent mode limits managerial task overrides and decouples parent and child closure. Explicit prerequisite dependencies still apply. The server checks versions, operation receipts and roles before committing. Sensitive operations require recent authentication.

## Reporting

The React query key includes account, role, workspace revision and URL. The server constructs each card and its drill-down from the same query in insights.py. Each list has deterministic ordering and a 25-row window. Weekly queries group by task ID and select the last completion in the period. New status changes write a Completion snapshot in the same transaction as the task, including bulk changes. The original activity feed remains available. Legacy status Done events use the owner at migration because the original event did not store the assignee. Older generic bulk events lack enough information to reconstruct completion. Calendar reports use KARYA_TIMEZONE. Existing personal calendars and editors follow the browser clock.

## Mail lifecycle

The primary key of mail_jobs is the deduplication token. Independent automatic tokens encode task, recipient and deadline revision. Manual tokens have a different namespace. A due-date edit increments the revision even when changing back to a previous date. The worker locks due rows with SKIP LOCKED and persists a 90-second lease before I/O. It checks the task, project, recipient, deadline revision and membership while claiming. A changed lease prevents an older worker from recording a new result.

A send moves from Pending to Sending, then Sent, Retry scheduled or Failed. Failures wait five minutes, doubling to a one-hour cap. An admin retry resets the consecutive failure count and retains prior attempts. The worker checks eligibility again. PostgreSQL cancels obsolete jobs in the task transaction via cancel_stale_mail. SQLite fixtures use the application path. An already submitted message cannot be recalled. If transport accepts and the process dies before recording success, the lease can expire and cause another submission. Resend receives the same idempotency key. SMTP may deliver twice. Inspect the provider receipt or Mailpit message before manually retrying an ambiguous failure.

## Operations

1. Check /api/ready for a schema-backed database read. Inspect Delivery desk → Worker, then Failed or Retry scheduled. Open History to see times and sanitized outcomes. Correct transport configuration before retrying.
2. For the demo restart only the worker with `tools/demo.sh restart worker`. The demo database is temporary. Stopping the database discards its fixture. For persistent data use [deployment and recovery](deployment.md) and [backup instructions](operations.md).
3. Before promotion take a backup, migrate to af2401100011 and apply runtime grants via provision_db.py. Release only the verified image digest. Roll back code first, leaving the additive schema installed. A schema downgrade drops new history. Preserve it before any downgrade. The previous binary cannot capture new completion snapshots or enforce independent mode, so pause writes during recovery.
4. The hosted recovery schedule change needs a separate infrastructure rollout. The first deployment should verify all three roles, real transport receipts and worker freshness. A pull request runs acceptance and security checks. Production stays restricted to the existing approved main workflow.
