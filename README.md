# Karya

Each task and subtask in Karya has its own assignee and deadline. When someone leaves a project, the manager takes over their open work. The deadlines stay the same.

## Product tour

https://github.com/user-attachments/assets/bbc5fb4d-49ad-4e7b-8f1c-a17a3e789891

[Full-resolution MP4 (7:47 · 27.6 MB)](docs/media/karya-full-tour.mp4) · [Tour chapters](docs/demo.md#tour-chapters) · [Try the sample board](docs/demo.md#rehearse-with-sample-data) · [Workflow diagrams](docs/flows.md) · [Browse the docs](docs/index.md)

Ravi finishes his slides while Noor's research is overdue. In a second project, Noor reviews the release notes and hands off the last launch task. The tour uses test accounts, local email capture and a prepared AI response.

## Choose a workflow

| Decision | Team review (default) | Independent tasks |
| --- | --- | --- |
| Who sees a task? | Project members share the board. | Only members who created the task or are currently assigned to it see its details. |
| Closing a parent task | Finish the subtasks first, then review the parent. | Close the parent even if subtasks remain open. Explicit blockers still apply. |
| Reminders | Configure advance warnings, recurring overdue notices and escalation to the manager. | Send one overdue notice per task, assignee and deadline revision. |

Open **My work** for your assignments or **Work I manage** for tasks you created. Select a weekly count to see which tasks contributed to it. Administrators can check reminder attempts, failures and worker health in **Delivery desk**.

## Try it locally

For a persistent workspace, install Python 3.14 and Node.js 24 with npm, then start Docker. Run these commands from the repository root.

```sh
unset DATABASE_URL K_SERVICE
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements-local.txt pytest playwright
npm ci
./karya local
```

The launcher builds the React client, starts PostgreSQL 17 and runs migrations. Open [Karya](http://127.0.0.1:8177) on the same computer.

1. The first account becomes the administrator. Use a unique password of at least 12 characters and enrol an authenticator. Store the recovery codes from **Settings → Account** privately.
2. [Configure Resend](docs/deploy.md#local-integration-without-cloud-access) under **Settings → Email** before teammates register. The test sends real email. Once teammates verify their email and enrol an authenticator, assign their [roles and permissions](docs/rbac.md) under **Settings → Approvals**.
3. A manager creates a project and requests access for a teammate under **Team**. An administrator approves that request separately. The team can then assign work on the board.

AI is optional. Administrators can configure a provider under **Settings → Reminders & AI**. Use only project content approved for that provider.

Stop the server with Ctrl+C and restart with `./karya local`. Preserve the Docker volume `karya-local-store` and the private `.local/workspace` directory. They hold the database, credentials and backup keys.

## Verify a change

```sh
npm run build
node tools/test-validation.mjs
npm test
.venv/bin/playwright install chromium
.venv/bin/python -m tools.ui_character_smoke
```

The browser smoke test uses temporary SQLite data. To check sign-in, approvals and captured mail with PostgreSQL, leave `./karya local` running and run `.venv/bin/python verify_local.py` in another terminal.

[Architecture](docs/architecture.md) · [Deployment and recovery](docs/deployment.md) · [Verification record](docs/verification.md) · [Contributor guide](AGENTS.md)
