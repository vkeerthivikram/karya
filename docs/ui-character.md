# Carbon & Rose in the workspace

The board now gives progress a visual home. The sun rises against the existing rose mountains as tasks move to Done, and a flock appears when the last task closes. An empty project is not treated as complete. A filtered or incomplete snapshot cannot drive the horizon. The numeric task count stays visible independently of the artwork; the sun and birds are decorative and do not change the project, focus, or keyboard flow.

The visual language continues in the Dashboard briefing, folded marks on view headings and board lanes, short navigation cues across project and workspace views, paper-style empty states, and the Astra label. The existing controls, routes, workflow stages, data and auth stay intact. No new fonts, images, client package, polling, or server read was added. The art uses transform and opacity transitions after a progress change; reduced-motion users see the same final state without those transitions.

Run the browser smoke from the repository root after building:

```sh
npm run build
python -m tools.ui_character_smoke
```

Use a Playwright-installed Chromium or set `KARYA_CHROMIUM` to an executable and optionally `KARYA_CAPTURE_DIR` to save before/after screenshots. The test uses the built frontend and real task-write routes against disposable SQLite with synthetic fixture identity on loopback. It verifies project completion and reopening, progress with filters and no tasks, keyboard task opening, appearance in light/dark with reduced motion, and navigation across project and workspace surfaces. This smoke does not test production sign-in, deploy the build, or call external services.
