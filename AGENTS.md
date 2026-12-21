# Karya

## Working agreements

- Read the [project index](docs/index.md) and inspect `git status -sb` and `git diff` before editing. Keep private drafts, local fixtures and generated recordings outside the commit.
- Test **Team review** and **Independent tasks** separately. Create and reassign tasks, try closing a parent with an open child and check explicit blockers. Enforce permissions on the server.
- In an independent project, assign a member only the child. The child should open, the parent should return 404 and snapshots should omit its title. Revoke membership and confirm both links now fail. See [the regression test](tests/test_delivery_brief.py).
- For report changes, compare each count with the records across all 25-row pages. Test empty results too. Check the business week boundary, reopening and assignment at completion. Start with [insights.py](insights.py) and [Insights.tsx](src/Insights.tsx).
- For reminders, use the disposable [Compose demo](docs/demo.md#defence-presentation) and Mailpit. Check recipient, deadline revision, retries and cancellation before claiming delivery. Never use real addresses for fixtures.
- For documentation, validate relative paths and heading anchors against tracked files. Preserve dated measurements and distinguish local results from hosted checks. Keep diagram sources and exports together.

Teams use Karya to assign tasks, manage project access and schedule deadline reminders. The React client calls a FastAPI backend.

## Local development

Run commands from the repository root after [setup](README.md#try-it-locally).

- Start the persistent PostgreSQL workspace with `./karya local`. Unset `DATABASE_URL` and `K_SERVICE` first.
- Type-check and build the client with `npm run build`.
- Run `node tools/test-validation.mjs` for client validation and `npm test` for the Python suite.
- For browser checks, follow [Verify a change](README.md#verify-a-change). Use the PostgreSQL flow for sign-in, approvals and captured mail.

Preserve the `karya-local-store` volume and `.local/workspace`. Keep credentials out of client bundles, screenshots and commits.

## Guides by task

- Trace access checks, task updates and reminder scheduling in [Architecture](docs/architecture.md).
- For board progress, animation and reduced motion, see [UI behavior](docs/ui-character.md).
- Compare latency changes with the [interaction benchmarks](docs/interaction-performance.md).
- For sessions, mail receipts and tracing, see [Operations](docs/operations.md).
- Before a release, check [Infrastructure](docs/infra.md) and follow [Deployment and recovery](docs/deployment.md). A push alone does not deploy Karya. Match the run SHA to main and review the production job. After rollout, check both hosts and the Cloud Run traffic split. The workflow leaves Terraform and the recovery schedule unchanged.
