# Karya architecture and release guide

![Architecture](architecture.svg)

## Boundaries

The React client uses scoped GET /api/state, GET /api/boards/{pid}/lane, GET and PATCH /api/tasks/{tid} and operation-specific POST routes under /api/do. PATCH requires the task version and an Idempotency-Key. The web client also supplies a key for POST commands. The server stores per-user receipts for application changes except provider settings, provider tests and AI calls. Production sign-in exchanges a recent Firebase ID token with verified email and TOTP evidence at POST /api/session. The Firebase client signs out after the exchange. Local sign-in verifies the password and authenticator directly. Each flow creates a random session token. Only its SHA-256 digest is stored in PostgreSQL. The host-only cookie uses the [Firebase Hosting session name](https://firebase.google.com/docs/hosting/manage-cache#using_cookies), Secure, HttpOnly, SameSite Strict and path /api. Keep the frontend and API on one origin. API requests must send X-Karya and browsers must use same-origin requests. Keep cross-origin credential access disabled.

Sessions expire after seven days. Requests renew the cookie and server expiry at most once per hour. Browser interaction triggers a renewal check after an hour of activity without a request. Local active tabs wait for changes through authenticated long polling. The cloud client checks the revision once a minute while visible. Version checks alone do not extend a login. A fresh login within five minutes is required for access and role changes, handovers, reminder settings, email configuration and AI configuration or provider testing. Renewal leaves this timestamp alone. A 428 response prompts for a new MFA sign-in to the same account and retries the action once. Signing out deletes the session. Suspension invalidates all of that user's sessions in the same transaction. The next authenticated request rejects revoked access. Cloud requests also check Firebase account status and token revocation. The server cannot remove data already rendered on a disconnected device.

Upgrade through d8b441cf0201 before starting the current API. Rerun provisioning grants for notes, command_receipts, mail_jobs and sequences. The recovery table is workstation-only and deliberately inaccessible to the cloud runtime role. Existing restricted runtime roles need SELECT, INSERT, UPDATE and DELETE on web_sessions. The provisioning script grants those privileges. Sessions created by the earlier bearer-only version cannot be restored. Users sign in once after upgrading. Do not log Cookie, Set-Cookie or Authorization headers. The frontend never receives a model key from storage. The Firebase web configuration is public by design. Restrict the web key to the required Firebase APIs and authorised origins.

| Actor | Access |
|---|---|
| Pending user | Own pending status only |
| Active member | View joined projects and create work there |
| Assignee | Update assigned progress and review a parent after its children finish |
| Creator | Edit, reassign and remind for own items while a member. Parent creator may detach children |
| Project manager | Create projects. Manage work and request membership changes in owned projects |
| Admin | Approve users and membership, manage settings and take temporary ownership through recorded handover |

Project approval and membership are separate. Only admins can complete a manager handover. When suspending a manager from Users, confirm the transfer to the acting administrator. Without that explicit takeover, suspension is blocked while they own projects. Add the designated successor as an approved member, then transfer management. The outgoing owner leaves that project. Membership remains active until removal is approved. Only the parent creator or project manager can add or detach a subtask. The bootstrap admin is selected by an exact pre-provisioned Firebase UID.

## Provisioning checklist

Follow the [new project deployment guide](deploy.md). It covers the two Terraform states, migrations, restricted runtime credentials, DNS, Firebase authentication, BYOK and live verification.

For later releases, configure the GitHub production environment with required review, workload identity federation and WIF_PROVIDER, DEPLOYER and PROJECT variables. The manual main-branch job updates an existing service and hosting. Apply compatible migrations first. Keep the deployed image consistent with Terraform.

## Delivery and recovery

A task update persists the next wake time with the task. Queue dispatch occurs after commit. Every callback claims due rows with PostgreSQL row locks and skips rows another worker is processing. Repeating a callback after success finds no due work. Long delays use intermediate wake-ups. An authenticated hourly scan catches missed dispatches, so outages can delay reminders. Manual and scheduled reminders persist mail jobs before transport. Workers lease jobs for 90 seconds and check membership, assignee, deadline and completion again before sending. Transport runs after the transaction closes. Failed jobs back off from five minutes to one hour, stopping after eight attempts. A crash after sending but before acknowledgement may repeat a message on transports without deduplication. Scheduled and manual delivery use provider idempotency keys. Provider acceptance does not prove inbox delivery.

Keep encrypted backups and test restore on an isolated branch. During an incident pause scheduler and queue dispatch, disable affected keys, revoke sessions, and preserve audit evidence. Restore data into a new branch, compare tasks, ownership and delivery history, then switch the database secret and deploy a revision. Roll back code with Cloud Run traffic control and Firebase Hosting release history. Reconcile reminders before resuming dispatch to prevent duplicate mail. Never run the initial migration downgrade on live data.

## Verification and remaining risks

- The local build passed TypeScript, Vite, 15 API tests, Terraform validation, a Docker build, and a browser walkthrough at desktop and mobile widths. PostgreSQL 17 accepted the migration and a backup restored into a second disposable database. The production API smoke test mocked Firebase, Resend, queue dispatch, secrets and four model providers. npm audit and pip-audit reported no known issues at test time.
- Still to verify are real accounts, both MFA flows, billing headroom, DNS and TLS, Secret Manager IAM, Neon pooling, queue retries during outages, cloud restore, email delivery, provider responses, CI execution and real-world load. No external security audit or certification has occurred.
- The AI request cap is a count, not a currency limit. Model token prices vary. The assistant sends up to 250 unarchived tasks ordered by deadline, plus project workload counts and the user's prompt. Use a provider budget and approve the processing terms for employee data. Model output is advisory.
- The application records changes and applies basic rate limits. A PostgreSQL trigger rejects updates, deletes and truncation of activity records. A privileged database owner can disable triggers, so this is not an independent forensic record. Add central abuse protection, secret scanning, tamper-resistant audit export and alerts before broader use. Validate the custom provider network policy against DNS changes and isolate outbound traffic.
- Board lanes page by rank and ID in groups of 32. The browser requests up to 2,000 compact tasks on the first catalog read. Continuations and legacy compact reads return up to 500, with full task details fetched on demand. Direct visits to Projects and Settings request a summary without tasks. The legacy full response uses 150. Lists display 50 items per page. See [performance and failure tests](performance.md). Workstation updates wake after API commands and recheck the session before fetching state. A 30-second fallback catches missed changes. Offline displays cannot be remotely erased. Consider project-scoped aggregates and server-side search before growing the workspace.
- Treat US$2 per month as a target. Distinct cost drivers include database active hours, Cloud Run requests, image storage, egress, active secret versions, messages and AI tokens. Review service quotas and cap nonessential work before exceeding budget.



## Local recovery and operations

Before each schema upgrade, local_stack.py creates an encrypted PostgreSQL dump and restores it into a temporary database. It compares counts for users, tasks, projects and activity, then removes that temporary database. If verification fails, startup stops before the upgrade. Run .venv/bin/python local_backup.py for the same drill on demand. The encryption key is .local/workspace/vault. Store the key separately from the encrypted dumps in a protected backup system. Keep the separately encrypted mail configuration safe too. Never distribute .local. Snapshots intentionally omit session data. The backup is local and does not protect against loss of the workstation.

Settings → Account generates eight single-use codes after a recent MFA challenge. Only digests are stored. For local password reset, enter a recovery code with a current authenticator code. For authenticator replacement, enter the password and one recovery code, then prove possession of a newly enrolled authenticator within five minutes. Either recovery invalidates other sessions. Losing both factors requires operator assistance. Cloud accounts follow Firebase recovery procedures. KARYA_SESSION_DAYS accepts 1–30 whole days and defaults to 7. The local password minimum remains 12 characters.

Settings → Audit log includes active sessions, failed mail events, account lockouts and delayed checks. The counters reveal no message bodies. A service operator can enable signed receipts with RESEND_WEBHOOK_SECRET and the HTTPS path /api/webhooks/resend. Use the Resend webhook signing secret, separate from the sending key. Subscribe to delivered, bounced, complained and failed events. Set up the secret separately in the eventual cloud deployment. Never expose the local workstation publicly. The receiver checks signature and timestamp, links receipts to recorded provider message IDs and deduplicates repeats. Unmatched receipts are ignored. Monitor failures and reconcile through the provider before relying on it for every delivery.

## Tracing and contract checks

API responses carry Server-Timing. Set OTEL_EXPORTER_OTLP_ENDPOINT only for a trusted OTLP HTTP collector to enable server route and SQLAlchemy traces. Restrict collector access and retention. Leave it unset to disable export. No external collector was tested locally.

Run npm ci --prefix tools/contracts and then python tools/generate_contracts.py after changing API schemas. CI checks the generated src/api.generated.ts for drift.
