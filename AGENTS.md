# Karya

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
- Before a release, check [Infrastructure](docs/infra.md) and follow [Deployment and recovery](docs/deployment.md). A push alone does not deploy Karya.
