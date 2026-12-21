# Dashboard and delivery design

If a weekly count differs from Home, compare the selected business week, assignment at completion and current membership. Follow [the request sequence](diagrams/brief.md#drill-down-and-update) and use [FR-07](test-plan.md) to reproduce boundary cases.

[Product specification](operational-requirements.md) · [Diagrams](diagrams/brief.md) · [Architecture](architecture.md) · [Operations](operations.md) · [Acceptance plan](test-plan.md)

## Decisions

Karya uses React, FastAPI, SQLAlchemy, PostgreSQL and Alembic. The team kept this stack to preserve the boards, keyboard interactions, Astra, optimistic edits, account verification and deployment pipeline.

Firebase Hosting routes requests to Cloud Run in production. Cloud Tasks wakes the API and a scheduler handles missed work.

The Linux demo has a separate worker process using the web image, workstation authentication, PostgreSQL and a Mailpit SMTP inbox. No production credentials are passed to the demo.

The browser sends the session cookie and X-Karya header. The API checks same-origin request metadata, session revocation and account state.

Team review gives members a shared board. Independent task reads require active membership and a creator or current assignee relationship. The server filters task activity and derives stage counts from the visible tasks.

A manager chooses the workflow at project creation or under **Team → Project settings**. Independent mode limits managerial task overrides and lets users close a parent while a child remains open. Explicit prerequisite dependencies still apply. The server checks versions, operation receipts and roles before committing. Sensitive operations require recent authentication.

## Reporting

The React query key includes account, role, workspace revision and URL. The server constructs each card and its drill-down from the same query in insights.py. Each list has deterministic ordering and a 25-row window. Weekly queries group by task ID and select the last completion in the period.

A transition to Done writes a `Completion` snapshot in the same transaction as the task, including bulk changes. The original activity feed remains available. Older Done events use the owner at migration because the original event did not store the assignee. Older generic bulk events lack enough information to reconstruct completion.

Weekly completion windows, delivery days and report date filters use `KARYA_TIMEZONE` (default `Asia/Kolkata`). Personal calendars and editors follow the browser clock.

**Example.** Noor completes a review on Monday, reopens it on Tuesday and completes it again on Wednesday. The weekly report lists it once with Wednesday's timestamp. If she reopens it again on Thursday, it remains in that week's history with its current status, while the Completed card drops by one.

## Mail lifecycle

mail_jobs uses the deduplication token as its primary key. Independent automatic tokens encode task, recipient and deadline revision. Manual tokens have a different namespace. A due-date edit increments the revision even when changing back to a previous date.

The worker locks due rows with SKIP LOCKED and saves a 90-second lease before contacting the provider. It checks the task, project, recipient, deadline revision and membership while claiming. A changed lease prevents an older worker from recording a new result.

A send moves from Pending to Sending, then Sent, Retry scheduled or Failed. After a failure, the worker waits five minutes. Each subsequent failure doubles the delay up to one hour. An admin retry resets the consecutive failure count and retains prior attempts. The worker checks eligibility again.

PostgreSQL cancels obsolete jobs in the task transaction via cancel_stale_mail. SQLite fixtures use the application path.

You cannot recall a submitted message. If the provider accepts it and the worker stops before recording success, the lease can expire and cause another submission. Resend receives the same idempotency key. SMTP may deliver twice. Inspect the provider receipt or Mailpit message before manually retrying an ambiguous failure.

## Operations

1. Check /api/ready for a schema-backed database read. Inspect Delivery desk → Worker, then Failed or Retry scheduled. Open History to see times and sanitized outcomes. Correct transport configuration before retrying.
2. For the demo restart only the worker with `tools/demo.sh restart worker`. The demo database is temporary. Stopping the database discards its fixture. For persistent data use [deployment and recovery](deployment.md) and [backup instructions](operations.md).
3. Before promotion take a backup, migrate to af2401100011 and apply runtime grants via provision_db.py. Release only the verified image digest. Roll back code first, leaving the additive schema installed. A schema downgrade drops new history. Preserve it before any downgrade. The previous binary cannot capture new completion snapshots or enforce independent mode, so pause writes during recovery.
4. The hosted recovery schedule change needs a separate infrastructure rollout. The [21 December release](verification.md) passed its public checks. Verify all three signed-in roles, real transport receipts and worker freshness separately. A pull request runs acceptance and security checks. The manual GitHub production job requires the upstream owner, main branch and production approval. The [workstation release path](deploy.md) uses separate operator credentials.
