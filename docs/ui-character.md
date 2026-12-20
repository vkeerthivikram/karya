# Carbon & Rose in the workspace

As tasks move to Done, the sun rises over the rose mountains. Birds appear when the last task closes. An empty project never counts as complete. The board uses full project totals for the artwork, even when filters hide cards. A partial snapshot cannot set the progress. The task count stays visible. The artwork leaves project data, focus and keyboard navigation unchanged.

The Dashboard briefing, folded marks on headings and board lanes, navigation cues, paper-style empty states and Astra label use the same design. The changes preserve controls, routes, workflow stages, data and authentication. They add no fonts, images, packages, polling or server reads.

When progress changes, the artwork animates with CSS transforms and opacity. With reduced motion enabled, it goes straight to the final state.

Run the browser smoke test from the repository root.

```sh
npm run build
python -m tools.ui_character_smoke
```

Use Chromium from Playwright or set `KARYA_CHROMIUM` to a browser executable. Set `KARYA_CAPTURE_DIR` to save screenshots before and after the change.

The test runs on loopback with a test account and a disposable SQLite database. It uses the built client and the actual routes that update tasks. It checks completion, reopening, filters, empty projects and keyboard access. It also checks navigation and both color themes with reduced motion enabled. It skips production sign-in, deployment and external services.
