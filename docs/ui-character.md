# Carbon & Rose in the workspace

On Dashboard, keep Home available beside My work and Work I manage. Only administrators see Delivery desk. Check keyboard focus on a zero-count metric, the empty result and the return link. Open a populated result and confirm the drawer returns to the same filtered view with reduced motion enabled.

As tasks move to Done, the sun rises over the rose mountains. Birds appear when the last task closes. An empty project never counts as complete. The board uses full project totals for the artwork, even when filters hide cards. A partial snapshot cannot set the progress. The task count stays visible. The artwork leaves project data, focus and keyboard navigation unchanged.

The signed-in homepage opens Dashboard. Managers see a compact team report with the summit behind project health. The My day planner pairs a balloon illustration with their next six assignments, unfinished dependencies, a personal completion ring, recent wins and their deadlines. Managers can reassign at-risk work in projects they manage. The heatmap links each person and date to matching tasks. Only confirmed completions trigger the employee’s paper plane celebration. Reduced motion skips chart and plane animations. Workspace control shows admins a lighthouse over the approval queue, a role chart, ownership bars, AI usage and recent visible activity. The chart excludes pending registrations. Select a slice or its legend to open that directory. Selecting an owner filters the ownership panel. The light sweeps once on entry and follows hover, unless reduced motion is enabled. Only the current role’s landscape loads. Task filters narrow the task statistics. Access counts stay workspace-wide.

Select any headline count to open the matching task list, approval queue, role directory or project ownership page. The status totals, each workload row and the daily completion bars also open details. Completion bars count recorded status changes in the recent activity feed, so they can differ from the current Done count. Task lists preserve dashboard filters and let you narrow by priority. The Dashboard link returns to the previous filters. The personal ring counts currently assigned completed tasks. The last seven days list uses the signed-in employee’s recorded completion events, even if work was later reassigned.

The folded marks on headings and board lanes, navigation cues, paper-style empty states and Astra label use the same design. The changes preserve controls, routes, workflow stages, data and authentication. The three WebP landscapes add no packages, polling or extra API calls.

When progress changes, the artwork animates with CSS transforms and opacity. With reduced motion enabled, it goes straight to the final state.

Run the browser smoke test from the repository root.

```sh
npm run build
.venv/bin/python -m tools.ui_character_smoke
.venv/bin/python -m tools.dispatch_smoke
```

Use Chromium from Playwright or set `KARYA_CHROMIUM` to a browser executable. Set `KARYA_CAPTURE_DIR` to save screenshots before and after the change.

The test runs on loopback with a test account and a disposable SQLite database. It uses the built client and the actual routes that update tasks. It checks completion, reopening, filters, empty projects and keyboard access. It also checks navigation and both color themes with reduced motion enabled. It skips production sign-in, deployment and external services.
