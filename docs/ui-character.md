# Carbon & Rose in the workspace

On Dashboard, keep Home available beside My work and Work I manage. Only administrators see Delivery desk. Check keyboard focus on a zero-count metric, the empty result and the return link. Open a populated result and confirm the drawer returns to the same filtered view with reduced motion enabled.

The sun rises over the rose mountains as tasks move to Done. Birds appear when the last task closes. Empty projects never count as complete.

The artwork uses the signed-in reader's full totals, even when filters hide cards. Two members of an independent project can see different progress. A partial snapshot cannot set progress. The task count stays visible, and the artwork leaves data, focus and keyboard navigation unchanged.

Dashboard opens after sign-in. Karya loads only the artwork for the current role. Filters narrow task counts. Access counts cover the whole workspace.

- **Managers** see the summit behind project health. Select a person and date on the heatmap to open matching tasks. Managers can reassign at-risk work in Team review. In independent projects, only the creator can reassign a task.
- **Employees** see a balloon beside My day, which lists the next six assignments, deadlines, unfinished dependencies and recent wins. A ring shows personal progress. The paper plane appears only after a confirmed completion. Reduced motion skips the plane and chart animations.
- **Administrators** see the approval queue, role chart, ownership bars, AI usage and recent visible activity in Workspace control. The chart excludes pending registrations. Select a slice or legend entry to open the directory, or an owner to filter the ownership panel. The lighthouse sweeps once on entry and follows the pointer unless reduced motion is on.

Select any headline count to open the matching task list, approval queue, role directory or project ownership page. The status totals, each workload row and the daily completion bars also open details.

Completion bars count recorded status changes in the recent activity feed, so they can differ from the current Done count. Task lists preserve dashboard filters and let you narrow by priority. The Dashboard link returns to the previous filters. The personal ring counts currently assigned completed tasks. The last seven days list includes work the employee completed even if someone else now owns it.

For **My work** and **Work I manage**, compare the weekly bars with [completion history](design.md#reporting). Open a week, filter its records, open a task and return to the filtered list. A zero count opens an empty result. Delivery desk uses daily delivery outcomes instead of task completions.

Headings, board lanes, navigation, empty states and the Astra label share the folded-paper design. Controls, routes, workflow stages, data and authentication stay the same. The three WebP images require no new packages, polling or API calls.

When progress changes, the artwork animates with CSS transforms and opacity. With reduced motion enabled, it goes straight to the final state.

Run the browser smoke test from the repository root.

```sh
npm run build
.venv/bin/python -m tools.ui_character_smoke
.venv/bin/python -m tools.dispatch_smoke
```

Use Chromium from Playwright or set `KARYA_CHROMIUM` to a browser executable. Set `KARYA_CAPTURE_DIR` to save screenshots before and after the change.

The test runs on loopback with a test account and a disposable SQLite database. It uses the built client and the actual routes that update tasks. It checks completion, reopening, filters, empty projects and keyboard access. It also checks navigation and both color themes with reduced motion enabled. It skips production sign-in, deployment and external services.
