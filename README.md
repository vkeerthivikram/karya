# Karya

Karya lets teams assign tasks and subtasks to different people, each with their own deadline. A manager requests project access for a teammate, and an administrator approves it. Team review escalates unresolved delays to the manager. Independent tasks send one scheduled overdue notice per assignee and deadline revision.

[**Original MP4 (4 min 12 sec)**](docs/media/karya-tour.mp4) · [23-second preview](docs/media/karya.webm) · [Run a live demo](docs/demo.md) · [Architecture](docs/architecture.md) · [Infrastructure](docs/infra.md) · [Deployment](docs/deployment.md)

https://github.com/user-attachments/assets/d6b33b2f-c248-4382-a8d4-7546bd908f0b

In the tour, Drew joins the project, Asha splits the work and Noor closes an overdue review. When Jess approves Drew's removal, Drew tries the saved link again and Asha checks who inherited the unfinished task.

<details>
<summary>Preview the board and browse tour chapters</summary>

[![Play the narrated Karya tour. The Pilot launch board shows two completed tasks and an overdue release review.](docs/media/pilot-launch.png)](docs/media/karya-tour.mp4)

| Time | Chapter | What to look for |
| --- | --- | --- |
| 0:00 | Pilot launch | Dashboard, My tasks and the project board |
| 0:28 | Access | Account approval, project creation and the separate membership request |
| 1:14 | Assignment | Priority, schedule, labels, a separately assigned subtask, comments and Inbox |
| 1:56 | Review | Overdue filtering, parent review, completion and reload |
| 2:21 | Planning | List search, Calendar, Timeline and Analytics |
| 2:49 | Reminders | Timing settings, a backdated test task and two captured messages |
| 3:15 | Astra | Edit a sample plan and create only the reviewed tasks |
| 3:37 | Handover | Approved removal, denied access and reassignment with the original deadline |

</details>

The MP4 includes synthetic English narration, on-screen captions and chapter markers. If the player doesn't load, open the [original MP4](docs/media/karya-tour.mp4) and download it. The [silent preview](docs/media/karya.webm) focuses on the overdue review and its effect on Analytics.

Both recordings use the built React app and local API with disposable SQLite data and test accounts. They skip sign-in and MFA. The longer tour captures real reminder jobs before they leave the local system. It uses a prepared Astra response so you can see how to review a plan. Neither recording calls a live AI service or sends mail to an external inbox.

[Documentation index](docs/index.md) · [Release evidence](docs/verification.md) · [Contributor guide](AGENTS.md)

## Independent tasks and reporting

Open **Dashboard → My work** for your assignments, **Work I manage** for items you created or **Delivery desk** for administrator operations. Choose **Independent tasks** when creating a project or in **Team → Project settings** to close tasks separately and send one overdue notice per deadline revision and assignee. Team review retains the original approval and escalation behavior.

[Operational requirements](docs/operational-requirements.md) · [Design](docs/design.md) · [Mermaid diagrams](docs/diagrams/brief.md) · [Test plan](docs/test-plan.md) · [Defence presentation demo](docs/demo.md#defence-presentation)

## Try it locally

Use the [two-minute sample board](docs/demo.md#rehearse-with-sample-data) to try Karya without keeping the data. For a persistent workspace, use Python 3.14, Node.js 24 with npm, and a running Docker daemon. Run these commands from the repository root in a shell without `DATABASE_URL` or `K_SERVICE` overrides.

```sh
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements-local.txt pytest playwright
npm ci
./karya local
```

The launcher type-checks and builds the frontend. It starts or reuses PostgreSQL 17 on loopback port 55498, runs Alembic and serves [Karya on port 8177](http://127.0.0.1:8177). Open the link on the same computer and keep the server private.

1. On first launch, enter your own email and a unique password of at least 12 characters. Scan the locally generated QR code and enter the current authenticator code. The first account becomes administrator. There are no default credentials or sample projects.
2. Sign in and save recovery codes privately under **Settings → Account**. Sessions normally last seven days with renewal during use. Sensitive changes can require a new MFA sign-in after five minutes.
3. For additional users, configure mail first. Have each teammate register, verify their email and enrol an authenticator. Under **Settings → Approvals** approve one as manager and another as member. You can change roles later under **Users**.
4. As manager, create a project. Open **Team → Request access** for the member. As admin, accept the request. The teammate can now open the project. Account approval alone does not add them.
5. On **Board**, choose **New task**, set the assignee and deadline, then **Save task**. Open it and add a subtask for another teammate. Complete the child and return to the parent for review.

Stop the foreground server with Ctrl+C. Docker retains the database in `karya-local-store`. To stop the database too, run `docker stop karya-local-postgres` after the server exits. Restart with `./karya local`. Preserve both the volume and `.local/workspace`, which contains credentials, the vault key and encrypted backups.

### Mail and optional AI

- **Local email** uses Resend. Verify `krya-mail.vkvikram.com`, scope a sending key to that domain and open **Settings → Email → Send test and save**. This sends a real test to the administrator from `reminders@krya-mail.vkvikram.com`. Check the inbox separately. An environment `RESEND_KEY` overrides the saved local key.
- **Astra** uses an administrator-selected model under **Reminders & AI**. Try Summary or Risks before Plan. Review the proposed titles, shared assignee and deadline before creating tasks. Use only project content approved for the selected provider.
- To set local environment variables, run `test -e .env || install -m 600 .env.example .env`, edit the private file and restart. The launcher reads an allowlist of server variables. Shell variables override file values. Keep keys out of the bundle, screenshots and commits. The core board works without an AI provider.

## Find the right view

| Goal | Where to go | What to check |
| --- | --- | --- |
| Plan the day | `/dashboard`, `/my-tasks`, `/calendar` | Personal work, deadlines and upcoming commitments |
| Review assignments and weekly completions | `/dashboard?scope=mine` | Current owner for open work, owner at completion for history |
| Follow tasks you created | `/dashboard?scope=managed` | Compare the total with each page of matching records |
| Investigate delivery | `/dashboard?scope=operations` | Administrators can inspect attempts, failures and worker health |
| Compare projects | `/projects` | Projects visible to the signed-in user |
| Move work forward | `/projects/{id}/board` | Stage, assignee, priority, due date and child progress |
| Update a group | List | Select rows for an atomic bulk change |
| Investigate a delay | Timeline, Calendar, Analytics | Durations, blockers, workload, overdue work and recent completions |
| Coordinate | Task drawer, `/inbox` | Replies, mentions, attachments and notifications |
| Change access | Team, `/admin/approvals` | Request, approval and transfer of unfinished work on removal |
| Recover work | Archive | Restore archived or deleted items |

Share `/tasks/{id}` to link directly to a task. If you opened the drawer from the workspace, Back closes it. If you followed a direct link, closing the drawer takes you to the project board. Legacy `/?task={id}` links also work. Sign-in resumes private routes and the server checks access. Filters can appear in the URL, so keep sensitive search terms out of shared links. Favourites and saved views are device-local.

Tasks support labels, custom fields, one blocking dependency, one level of subtasks and repeat intervals of 1, 7, 14 or 30 days. Completion schedules the next future occurrence. Attachments are limited to ten per task and 1 MiB each. Treat downloads as untrusted because there is no malware scanner.

## How Karya works

Firebase Hosting serves the React workspace and forwards API requests to Cloud Run. The same FastAPI application handles task changes and reminder callbacks. PostgreSQL keeps the task and its next reminder together.

![React uses Firebase Auth and Hosting. Cloud Run handles API calls and reminder callbacks, stores data in Neon and calls Resend and the configured AI provider.](docs/diagrams/architecture.png)

[Full-size image](docs/diagrams/architecture.png) · [Editable Excalidraw file](docs/diagrams/architecture.excalidraw)

<details>
<summary>What happens when Noor closes a task?</summary>

![Noor closes a task. FastAPI checks its version and operation key, then commits, replays a saved result or rejects a conflict. Reloading fetches visible work.](docs/diagrams/task-update.png)

[Full-size image](docs/diagrams/task-update.png) · [Editable Excalidraw file](docs/diagrams/task-update.excalidraw)

</details>

<details>
<summary>How does a release reach production?</summary>

![Verify stops after checks. Prepare and deploy both migrate Neon. Prepare supplies a digest for initial provisioning. Deploy updates Cloud Run and Firebase Hosting.](docs/diagrams/deployment.png)

[Full-size image](docs/diagrams/deployment.png) · [Editable Excalidraw file](docs/diagrams/deployment.excalidraw)

</details>

To edit a diagram, download its source file and open it in [Excalidraw](https://excalidraw.com/). Save the updated drawing and export a PNG with the same base name in [docs/diagrams](docs/diagrams/). The guides reuse these images.

## Verify a change

Run from the repository root with the dependencies above.

```sh
npm run build
node tools/test-validation.mjs
.venv/bin/python -m pytest -q
.venv/bin/playwright install chromium
.venv/bin/python -m tools.ui_character_smoke
```

The browser smoke test uses the built client and a temporary SQLite database. To test sign-in, approvals and captured mail with PostgreSQL, leave `./karya local` running and run `.venv/bin/python verify_local.py` in another terminal. It uses a disposable database and temporary SMTP sink. Keep cloud database overrides unset. See the [verification record](docs/verification.md), [local sweep](docs/local-sweep.md) and [workflow benchmarks](docs/workflow-performance.md) for scope and limitations.

## Where to go next

- [Product requirements](docs/prd.md) defines who can do what and how to check each workflow.
- [Development and release history](docs/sdlc.md) traces the original brief through production, including fixes, test evidence and open checks.
- [Architecture](docs/architecture.md) traces a status change from the drawer through authorization, concurrency checks and reminders.
- [Infrastructure](docs/infra.md) maps local and cloud resources, identities, private state and failure symptoms.
- [Deployment](docs/deployment.md) distinguishes first provisioning, subsequent releases, verification and recovery. A push alone does not deploy Karya.
- [Demo guide](docs/demo.md) gives you a rehearsal, a timed three-role walkthrough and fallback checks.
- [Operations](docs/operations.md) covers sessions, recovery, mail receipts and tracing. [PostgreSQL benchmarks](docs/postgres-performance.md) and [interaction measurements](docs/interaction-performance.md) describe specific test environments.
