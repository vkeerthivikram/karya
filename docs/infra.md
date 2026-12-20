# Infrastructure and ownership

[README](../README.md) · [Application architecture](architecture.md) · [Deployment steps](deployment.md)

This is a map of the configuration in the repository. Compare it with the target environment before a release. Terraform state, provider settings and the current Cloud Run revision can change independently of Git.

![React uses Firebase Auth and Hosting. Cloud Run handles API calls and reminder callbacks, stores data in Neon and calls Resend and the configured AI provider.](diagrams/architecture.png)

[Full-size image](diagrams/architecture.png) · [Editable Excalidraw file](diagrams/architecture.excalidraw)

## Local and hosted equivalents

| Concern | Workstation | Hosted service |
| --- | --- | --- |
| Entry point | Uvicorn at `127.0.0.1:8177` serves the built client and API | Firebase Hosting serves `dist` and rewrites `/api/**` to Cloud Run |
| Identity | Local password, TOTP and recovery codes | Firebase Authentication plus the Karya session exchange |
| Database | Docker PostgreSQL 17 on `127.0.0.1:55498` | Dedicated Neon PostgreSQL with a restricted runtime login |
| Reminder wake-up | In-process worker scans roughly every three seconds | Cloud Tasks dispatches callbacks and Scheduler runs a recovery scan |
| Mail | Real Resend when configured, temporary SMTP sink in integration tests | Resend with the server key from Secret Manager |
| Provider settings | Private server environment and encrypted local vault | Secret Manager versions and application configuration |
| Build | [Launcher](../karya) and [local stack](../local_stack.py) | [Dockerfile](../Dockerfile) for the API and a separate frontend build |

The [browser fixture](../tools/ui_character_smoke.py) is a third, disposable option with SQLite, synthetic identities and disabled delivery. Keep it on loopback. It has no authentication boundary suitable for shared access.

## Which tool owns each resource?

| Owner | Resources and lifecycle |
| --- | --- |
| [Bootstrap Terraform](../infra/bootstrap) | Google project, APIs, budget alert, Artifact Registry, Firebase web app, Hosting site and domain association, auth configuration, initial secret containers and GitHub federation |
| [Service Terraform](../infra/main.tf) | Cloud Run service and image input, runtime and worker accounts, queue, recovery job, secret access and AI secret |
| [Release permissions](../infra/release.tf) | Rights for the deployment identity to update the existing service and use the runtime account |
| [GitHub workflow](../.github/workflows/ci.yml) | Builds the image, verifies the registry digest, runs provisioning, updates Cloud Run and publishes the Hosting target |
| [Database provisioner](../provision_db.py) | Alembic upgrades, runtime role and grants, initial runtime connection secret and requested mail credential publication |
| Operator | Billing, DNS records, Neon backup and restore, Firebase bootstrap user and providers, Resend verification, environment reviews and secret rotation |

Keep both Terraform states and `.local/project-id` private and recoverable. The bootstrap state supplies project and web configuration to the service launcher. If state is missing, recover it and compare resource identities before applying. A new bootstrap can create a second billable project. For an existing service, feed Terraform the currently deployed image digest unless the release explicitly changes it.

## Requests and identities

1. [Firebase rewrites](../firebase.json) route API requests before the SPA fallback. A direct visit to `/tasks/42` must load the client. A request to `/api/state` must reach FastAPI. Keeping them on one origin preserves cookie behavior.
2. The Cloud Run service is publicly invokable. Karya checks sessions and application permissions. The API identity `karya-api` can read required secret versions, inspect Firebase users and enqueue work. It can add versions of the AI secret.
3. The queue and scheduler call `POST /internal/tick` directly on Cloud Run. FastAPI verifies the Google token, expected service audience and verified worker email against `WORKER`. The worker identity is distinct from an administrator in the app.
4. The GitHub deployer obtains short-lived Google credentials through federation. The upstream repository, actor, workflow, branch and environment restrictions are deliberate. A fork needs its own [trust configuration](../infra/bootstrap/github.tf) and matching launcher and workflow checks.
5. The database owner runs migrations. Cloud Run receives a restricted login. The role needs access to stage totals because the trigger runs with the writer’s privileges. A successful read can coexist with a failed write when grants drift.

## Capacity and recovery

The service definition targets `us-central1`, zero to two instances, one CPU and 512 MiB per instance, with request concurrency eight per instance. These are configuration limits. Cold starts, database connections, query time and provider latency determine effective throughput. A budget alert cannot cap spending.

The `karya-mail` queue permits one concurrent dispatch and one dispatch per second. A callback may process multiple rows. Long delays are split into wake-ups at most 27 days apart. The `karya-recover` job runs at minute 17 of each hour to find missed work. An outage can delay reminders. See [delivery semantics](architecture.md#what-happens-after-a-deadline).

| Sensitive material | Where it belongs |
| --- | --- |
| Direct migration URL | Protected production environment as `NEON_MIGRATION_URL`, outside Cloud Run |
| Application DB connection | `karya-db` → runtime `DATABASE_URL` |
| Sending-only mail key | `karya-mail` → runtime `RESEND_KEY` |
| AI provider key | `karya-ai` versions referenced by server configuration |
| Optional signed receipt secret | Separately configured `RESEND_WEBHOOK_SECRET`. The base service template does not inject it. |
| Local passwords, vault and backups | `.local/workspace` with restricted access. Keep a protected copy of the vault key separate from backup files. |

With the local database running, `.venv/bin/python local_backup.py` writes an encrypted session-free snapshot, restores it to a temporary database and checks counts. The launcher also runs this drill before upgrading an existing versioned workspace when its revision differs from head. This covers the workstation only. Test a separate Neon restore before hosted migrations.

## Diagnose by symptom

| Symptom | First checks |
| --- | --- |
| A task link returns a Hosting error | Check the Hosting target, SPA fallback and custom-domain TLS. Compare with the default site. |
| HTML arrives at an API URL | Check rewrite order, service name and region in `firebase.json`. |
| Sign-in works but access is missing | Compare Firebase UID, application role, active membership and pending requests. |
| Task updates fail immediately after release | Compare Alembic head and runtime grants on totals, events, receipts and sequences. |
| Reminders run late | Check task state and deadline, queue backlog, last scheduler invocation, worker audience and failed mail events. |
| Provider accepted mail but nobody saw it | Check address, spam folder and provider delivery events. Signed receipts require separate configuration. |

Use the admin audit log and `Server-Timing` first. [Operations](operations.md) describes optional tracing and signed receipts. Keep session headers, provider payloads and connection strings out of diagnostic reports.
