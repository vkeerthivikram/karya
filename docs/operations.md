# Operate and recover Karya

[Release procedure](deployment.md) · [Delivery and recovery](#delivery-and-recovery) · [Local recovery](#local-recovery-and-operations) · [Current checks](verification.md)

![React uses Firebase Auth and Hosting. Cloud Run handles API calls and reminder callbacks, stores data in Neon and calls Resend and the configured AI provider.](diagrams/architecture.png)

[Full-size image](diagrams/architecture.png) · [Editable Excalidraw file](diagrams/architecture.excalidraw)

## Boundaries

The React client uses scoped GET /api/state, GET /api/boards/{pid}/lane, GET and PATCH /api/tasks/{tid} and operation-specific POST routes under /api/do.

PATCH requires the task version and an Idempotency-Key. The web client also supplies a key for POST commands. The server stores per-user receipts for application changes except provider settings, provider tests and AI calls.

Production sign-in exchanges a recent Firebase ID token with verified email and TOTP evidence at POST /api/session. The Firebase client signs out after the exchange. Local sign-in verifies the password and authenticator directly.

Each flow creates a random session token. PostgreSQL stores only its SHA-256 digest. The host-only cookie uses the [Firebase Hosting session name](https://firebase.google.com/docs/hosting/manage-cache#using_cookies), Secure, HttpOnly, SameSite Strict and path /api.

Serve the frontend and API on one origin. Browsers must use that origin for API requests and include X-Karya. Keep cross-origin credential access disabled.

Sessions expire after seven days. Requests renew the cookie and server expiry at most once per hour. Browser interaction triggers a renewal check after an hour of activity without a request.

Local active tabs wait for changes through authenticated long polling. The cloud client checks the revision once a minute while visible. Version checks alone do not extend a login.

Sign in within five minutes of changing access, roles, reminder settings, email or AI configuration. The same rule applies to handovers and provider tests. Renewing the session does not reset that timer. After a 428 response, the client prompts you to sign in with MFA on the same account and retries once.

Signing out deletes the session. Suspension invalidates all of that user's sessions in the same transaction. The next authenticated request rejects revoked access. Cloud requests also check Firebase account status and token revocation. The server cannot remove data already rendered on a disconnected device.

Make a backup and test the restore. Before starting this API, run `alembic upgrade head` through `af2401100011`. The reporting migration adds `completions`, `mail_attempts`, deadline revisions and delivery state. Earlier migrations add the active List index, rewrite `tasks.details` as JSONB, build date, link and activity indexes, then keep per-stage totals in the task transaction. Allow for a table lock, disk space and the initial scan during migration. Test the upgrade with a copy of existing data, especially older `blocked` and `start` values that must fit signed 32-bit integers.

Rerun `provision_db.py` for runtime grants on `task_stage_totals` (SELECT, INSERT and UPDATE), `notes`, `completions` and `mail_attempts` (SELECT and INSERT), `command_receipts`, `mail_jobs` and sequences. The trigger runs with the writer's privileges.

Only the workstation uses the recovery table. The cloud runtime role cannot access it.

Existing restricted runtime roles need SELECT, INSERT, UPDATE and DELETE on web_sessions. The provisioning script grants those privileges. Users with older bearer-only sessions must sign in again after the upgrade.

Do not log Cookie, Set-Cookie or Authorization headers. The frontend never receives a model key from storage. The Firebase web configuration is public by design. Restrict the web key to the required Firebase APIs and authorised origins.

| Actor | Access |
|---|---|
| Pending user | Own pending status only |
| Active member | Create tasks in joined projects. Team review shares the board. Independent projects show the member's own creations and assignments. |
| Assignee | Update progress. Team review gates parent completion on children. Independent tasks allow separate closure |
| Creator | Edit, reassign and remind for own items while a member. Parent creator may detach children |
| Project manager | Create projects. Request membership changes. Independent projects require a task relationship for edits |
| Admin | Approve users and membership, manage settings and take temporary ownership through recorded handover |

Account approval and project membership are separate.

Only admins can complete a manager handover. When suspending a manager from Users, confirm the transfer to the acting administrator. Karya blocks suspension until the administrator takes over the manager's projects.

Add the designated successor as an approved member, then transfer management. The outgoing owner leaves that project. Membership remains active until removal is approved.

The parent creator can add or detach a subtask. Team review also allows the project manager to do so.

Karya identifies the bootstrap admin by the exact Firebase UID supplied during provisioning.

## Provisioning checklist

Follow the [new project deployment guide](deploy.md). It covers the two Terraform states, migrations, restricted runtime credentials, DNS, Firebase authentication, BYOK and live verification.

For later releases, configure the GitHub production environment with required review, workload identity federation and WIF_PROVIDER, DEPLOYER and PROJECT variables. The manual **deploy** job migrates the database and updates the existing service and Hosting site. Rehearse compatible migrations before approving the job. Keep the deployed image consistent with Terraform.

## Delivery and recovery

1. For one task, open **Reminder history**. The creator, assignee and, in Team review, the project manager can inspect the history while they have project access. Compare the task ID, deadline, recipient and job state.
2. As an administrator, open **Dashboard → Delivery desk → Worker**. A missing heartbeat means no scan has been recorded. A heartbeat older than five minutes displays **Check overdue**. Compare the last successful scan with delayed checks, queue activity and the [deployed recovery schedule](infra.md#capacity-and-recovery).
3. Open a job state and expand **History**. Daily bars count outcomes, so retries can appear on multiple days. **Sent** records transport acceptance. Check the provider receipt or mailbox for actual delivery.
4. Resolve the underlying problem before selecting **Retry delivery** on a Failed job. `POST /api/retry-mail` requires a recently authenticated administrator. It moves the job to Pending and resets consecutive failures. Attempt history remains available and the worker checks eligibility again before sending.

Karya saves the next check time with the task and queues the check after the transaction commits. Every callback claims due rows with PostgreSQL row locks and skips rows another worker is processing. Repeating a callback after success finds no due work. Long delays use intermediate wake-ups.

Terraform specifies a recovery scan every minute. The 21 December production check recorded an hourly scan at minute 17. The application release workflow does not change Scheduler. See the [delivery design](design.md) for job states, attempts and retry operations.

Karya saves a mail job for each manual or scheduled reminder before sending it. Workers lease jobs for 90 seconds and check membership, assignee, deadline and completion again before sending. Workers contact the provider after the transaction closes.

Workers wait five minutes before the first retry. The delay grows to one hour, and retries stop after eight consecutive failures.

If the worker crashes after sending but before recording success, a provider without deduplication may deliver the message twice. Scheduled and manual delivery use provider idempotency keys. Provider acceptance does not prove inbox delivery.

Keep encrypted backups and test restore on an isolated branch. During an incident, pause scheduler and queue dispatch, disable affected keys, revoke sessions, and preserve audit evidence.

Restore data into a new branch, compare tasks, ownership and delivery history, then switch the database secret and deploy a revision. Roll back code with Cloud Run traffic control and Firebase Hosting release history. Reconcile reminders before resuming dispatch to prevent duplicate mail. Never run the initial migration downgrade on live data.

## Verification and remaining risks

See [21 December verification](verification.md) for production results. The following local checks describe the earlier baseline.

- The local build passed TypeScript, Vite, 15 API tests, Terraform validation, a Docker build, and a browser walkthrough at desktop and mobile widths. PostgreSQL 17 accepted the migration and a backup restored into a second disposable database. The production API smoke test mocked Firebase, Resend, queue dispatch, secrets and four model providers. npm audit and pip-audit reported no known issues at test time.
- The local run did not verify real accounts, both MFA flows, billing headroom, DNS and TLS, Secret Manager IAM, Neon pooling, queue retries during outages, cloud restore, email delivery, provider responses, CI execution and real-world load. No external security audit or certification has occurred.
- The AI cap limits requests. Costs depend on token usage and model prices. The assistant sends up to 250 unarchived tasks ordered by deadline, plus project workload counts and the user's prompt. Use a provider budget and approve the processing terms for employee data. Model output is advisory.
- The application records changes and applies basic rate limits. A PostgreSQL trigger rejects updates, deletes and truncation of activity records. A privileged database owner can disable triggers, so this is not an independent forensic record. Keep the [CI secret scan](../.github/workflows/security.yml) enabled. Add central abuse protection, tamper-resistant audit export and alerts before broader use. Validate the custom provider network policy against DNS changes and isolate outbound traffic.
- Board lanes load 32 cards at a time, ordered by rank and ID. Lists load 50 rows per page. Timeline and Archive start with 128 rows. Dashboard and Analytics load summaries plus up to 128 rows per deadline list and links for risks or recent activity. Calendar starts with up to 64 tasks per visible day. Later windows recheck access and revision. Opening a task can load its full description, related tasks and discussion on demand.
- Filtered project views can narrow the catalog by title, task ID, labels, custom fields, assignee and priority. The browser applies the final literal match. Catalog batches use up to 2,000 tasks on every page. Older compact requests default to 500 and full requests to 150. Quick Open returns up to 60 matching tasks. Search results and editor choices are scoped to the signed-in user.
- After an API command, the workstation client rechecks the session before fetching updates. A 30-second fallback catches missed changes. Offline displays cannot be remotely erased. See [workflow timings and verification](workflow-performance.md) and [failure tests](performance.md#failure-paths).
- Treat US$2 per month as a target. Track database active hours, Cloud Run requests, image storage, egress, active secret versions, messages and AI tokens. Review service quotas and cap nonessential work before exceeding budget.

## Local recovery and operations

Before each schema upgrade, local_stack.py creates an encrypted PostgreSQL dump and restores it into a temporary database. It compares counts for users, tasks, projects and activity, then removes that temporary database. If verification fails, startup stops before the upgrade. Run .venv/bin/python local_backup.py for the same drill on demand.

The encryption key is .local/workspace/vault. Store the key separately from the encrypted dumps in a protected backup system. Keep the separately encrypted mail configuration safe too. Never distribute .local. Snapshots omit session data. Keep a separate backup off the workstation in case you lose the machine.

Settings → Account generates eight single-use codes after a recent MFA challenge. Karya stores only the code digests. For local password reset, enter a recovery code with a current authenticator code. For authenticator replacement, enter the password and one recovery code, then prove possession of a newly enrolled authenticator within five minutes.

Both recovery methods invalidate other sessions. Losing both factors requires operator assistance. Cloud accounts follow Firebase recovery procedures. KARYA_SESSION_DAYS accepts 1–30 whole days and defaults to 7. The local password minimum remains 12 characters.

Settings → Audit log includes active sessions, failed mail events, account lockouts and delayed checks. The counters omit message bodies.

A service operator can enable signed receipts with RESEND_WEBHOOK_SECRET and the HTTPS path /api/webhooks/resend. Use the Resend webhook signing secret, separate from the sending key. Subscribe to delivered, bounced, complained and failed events. Configure the cloud secret separately. Never expose the local workstation publicly.

The receiver checks the signature and timestamp, then matches each receipt to a recorded provider message ID. It ignores duplicates and unmatched receipts. Compare failures with the provider's records before relying on the audit log for delivery status.

## Tracing and contract checks

API responses carry Server-Timing. Set OTEL_EXPORTER_OTLP_ENDPOINT only for a trusted OTLP HTTP collector to enable server route and SQLAlchemy traces. Restrict collector access and retention. Leave it unset to disable export. No external collector was tested locally.

Run npm ci --prefix tools/contracts and then python tools/generate_contracts.py after changing API schemas. CI checks the generated src/api.generated.ts for drift.
