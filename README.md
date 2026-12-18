# Karya

A project workspace with approval-based access, separately assigned subtasks, overdue reminders and AI-assisted planning.

[GitHub Actions deployment](docs/github.md) · [Latest local sweep](docs/local-sweep.md) · [Test record](docs/verification.md) · [Before and after benchmarks](docs/performance.md) · [Architecture and operations](docs/operations.md)

## Start an empty workspace

Use Python 3.14, Node 24 and Docker. From the repository root run

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-local.txt pytest playwright
npm ci
# Optional server keys. Skip this command if .env already exists.
test -e .env || install -m 600 .env.example .env
./karya local
```

Open http://127.0.0.1:8177 on the same machine. Set up the first administrator with your own work email and a unique password of at least 12 characters. Scan the QR code and enter the current code to activate the account. The browser renders the QR locally. Keep your password and authenticator setup key private.

After the first MFA sign-in, refreshing the page restores the session. Active sessions renew for seven days. Sensitive admin changes prompt for another MFA sign-in after five minutes. Sign out on shared devices.

There are no default accounts, projects or tasks. Once the administrator is active, new users must verify their email, enrol their authenticator and receive admin approval. Use Settings → Approvals to review requests and Settings → Users to appoint a project manager. Only designated managers can create projects.

For local email delivery, use the verified krya-mail.vkvikram.com domain in Resend and create a sending-only key scoped to that domain. As admin, open Settings → Email. Enter the key and select Send test and save. Karya sends one test to the signed-in admin. Resend acceptance enables registration codes and reminders. Confirm receipt separately. The encrypted key and its local vault stay in .local/workspace. Protect that directory. The server environment RESEND_KEY overrides the local key. The only sending address is reminders@krya-mail.vkvikram.com. AI requires an admin-configured key. Neither service supplies simulated results. The local server is for one trusted computer only. See [deployment guide](docs/deploy.md) for Firebase and Google Cloud.

## Navigation

Bookmark /dashboard, /my-tasks, /projects, /calendar, /inbox or /settings. Project views use /projects/{id}/board, /list, /calendar, /analytics, /team and /assistant under the same project prefix. Search, assignee, priority, due date, selected day and month are stored in the URL. Avoid sensitive search terms in shared URLs or browser history.

Task links use /tasks/{id}. Back closes a drawer opened from the workspace. Opening a link in a fresh tab and closing the drawer takes you to its project board. Older /?task={id} reminders still work. Private routes resume after sign-in. Project and task visibility comes from the authenticated API response. Admin routes under /admin require an administrator. The local server and Firebase Hosting both serve the React entry point for browser navigation.

## Local features

- Settings → Account offers profile, capacity, inbox preferences, device sign-out and local single-use recovery codes. Generate and store codes privately before losing a factor.
- Team → Project settings lets the manager edit dates, milestones and workflow stages or archive a project. Timeline shows task durations. Analytics shows open load, deadline risks and recent completions.
- Task details supports comments, replies, selected teammate mentions and downloadable attachments. Attachments are limited to ten per task, up to 1 MiB each. They have no malware scanner. Treat downloads as untrusted.
- Task editing supports bold and inline code, comma-separated labels, free-form custom fields, one blocking dependency and repeat intervals of 1, 7, 14 or 30 days. Completion creates the next future occurrence. A template is an existing task whose fields can be copied. Archive and Delete are reversible through Archive. Subtasks have one level of nesting.
- Use List for atomic bulk operations, Inbox for notifications and the bookmark icon for local favourites. A saved view stores its URL on this device. Project visibility still depends on membership.
- The assistant requires an admin key. Plan offers an editable review step for up to 30 titles, a shared assignee and deadline. No model action is applied without user review.

## Verify

Use .venv/bin/python -m pytest -q for isolated API tests. With the local stack running, install Chromium using .venv/bin/playwright install chromium and run .venv/bin/python verify_local.py. This creates a disposable database and temporary SMTP sink for tests, then removes them. The tests do not populate the workspace.

## Source map

- main.py handles authentication, authorisation and transactional commands. models.py defines persistent entities. migrations contains the PostgreSQL schema.
- delivery.py calculates the next reminder, retries and dispatches. ai.py implements provider adapters and limits.
- src contains the React workspace and account setup. npm run build type-checks before bundling.
- infra, firebase.json, Dockerfile and .github/workflows/ci.yml cover packaging, hosting and deployment. See the operations guide for required external configuration.
