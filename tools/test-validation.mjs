import assert from "node:assert/strict";
import test from "node:test";
import { renderToStaticMarkup } from "react-dom/server";
import AssistantAnswer from "../src/AssistantAnswer.ts";

test("Astra renders summaries without activating provider HTML or links", () => {
  const html = renderToStaticMarkup(AssistantAnswer({
    answer: [
      "## Task Summary", "", "**Completed:** 3", "",
      "| Task ID | Status |", "|---|---|", "| #2 | Done |", "",
      "- [Review](https://example.org)", "",
      "<script>alert(1)</script>", "![external](https://example.org/image)",
    ].join("\n"),
  }));
  assert.match(html, /<h2>Task Summary<\/h2>/);
  assert.match(html, /<strong>Completed:<\/strong>/);
  assert.match(html, /<td>#2<\/td>/);
  assert.match(html, /<li>Review<\/li>/);
  assert.doesNotMatch(html, /<script|<img|<a |example\.org/);
});
import { validate } from "../src/validate.ts";
import {
  catalogFilter,
  coversFilter,
  periods,
  scopeFor,
  coveredDay,
  datesExpired,
} from "../src/start.ts";

test("catalog reuse requires matching project, archive and filter coverage", () => {
  const view = (search, pathname = "/projects/7/board") =>
    scopeFor({ pathname, search });
  const base = view("?q=K-7");
  const both = view("?owner=8&q=%2372&priority=Medium");
  assert.equal(catalogFilter(base), "q=%237");
  assert.equal(catalogFilter(view("?q=Caf%C3%A9+%25_")), "q=caf%C3%A9+%25_");
  assert.equal(coversFilter("index:7", both), true);
  assert.equal(coversFilter(base, both), true);
  assert.equal(coversFilter(both, base), false);
  assert.equal(coversFilter(view("?owner=9"), both), false);
  assert.equal(coversFilter(view("?priority=High"), both), false);
  assert.equal(coversFilter(view("?q=K-7", "/projects/70/board"), both), false);
  assert.equal(
    coversFilter(view("?q=K-7", "/projects/7/archive"), both),
    false,
  );
  assert.equal(coversFilter(base, view("")), false);
  assert.equal(catalogFilter(view("?q=" + "a".repeat(2050))), "");
  assert.equal(catalogFilter(view("?q=%00")), "");
});

const task = Object.freeze({
  id: 1,
  project: 2,
  version: 3,
  status: "To do",
  rank: 0,
  details: { labels: "unmodified" },
});
const page = Object.freeze({ tasks: [task] });
const lane = Object.freeze({ ...page, total: 1, next: null });
const listing = { page: 1, total: 1, done: 0 };
const workspace = {
  ...page,
  me: { role: "manager" },
  projects: [],
  revision: 0,
  board: { "To do": lane },
  listing,
};
const save = {
  id: 1,
  changed: [task],
  base: 3,
  revision: 4,
  refill: { ...page, listing, children: { 1: [2, 1] } },
};

test("state and task responses are checked in place", () => {
  validate("state", { me: { role: "pending" } });
  validate("state", workspace);
  validate("tasks/1", task);
  validate("tasks/1/focus", { ...task, related: [], notes: [] });
  assert.throws(() => validate("tasks/1/focus", task));
  assert.throws(() =>
    validate("tasks/1/focus", { ...task, related: [null], notes: [] }),
  );
  assert.throws(() =>
    validate("tasks/1/focus", { ...task, related: [], notes: [{ task: 2 }] }),
  );
  const hit = { id: 123, project: 1, title: "Found" };
  validate("quick", [hit]);
  assert.throws(() => validate("quick", [{ ...hit, id: "123" }]));
  assert.throws(() => validate("quick", Array(61).fill(hit)));
  validate("tasks?after=1", page);
  const context = [[1, 0, "Task", 1, 2, null, "Done"]];
  validate("state", { ...workspace, context });
  validate("tasks?context=true", { ...page, context });
  assert.throws(() => validate("state", { ...workspace, context: [[1]] }));
  assert.throws(() =>
    validate("tasks?context=true", { ...page, context: [null] }),
  );
  validate("choices/2?after=1", { items: [[2, 0, "Deadline"]], more: null });
  assert.throws(() => validate("choices/2", { items: [[2, 0]], more: 1 }));
  const example = {
    id: 2,
    rank: 0,
    title: "Deadline",
    body: "Submit",
    priority: "High",
    details: { labels: "project", custom: "" },
  };
  const choices = { items: [[2, 0, "Deadline"]], more: null };
  const path = "choices/2?templates=true";
  for (const templates of [[], [example]])
    validate(path, { ...choices, templates });
  for (const templates of [
    null,
    [null],
    [{ ...example, body: 0 }],
    [{ ...example, details: {} }],
  ])
    assert.throws(() => validate(path, { ...choices, templates }));
  validate("projects/2/timeline?offset=128", { tasks: [], schedule: [] });
  validate("boards/2/lane", lane);
  validate("boards/2/lane", { ...lane, children: { 1: [3, 2] } });
  for (const children of [{ 1: [1, 2] }, { 1: [0, -1] }, { 1: [0] }, []]) {
    assert.throws(() => validate("boards/2/lane", { ...lane, children }));
    assert.throws(() => validate("state", { ...workspace, children }));
    assert.throws(() =>
      validate("do/order", { id: 1, ordered: { ...lane, children } }),
    );
  }
  assert.equal(workspace.board["To do"].tasks[0], task);
  for (const field of ["id", "project", "version", "status", "rank"]) {
    const broken = { ...task, [field]: null };
    assert.throws(() => validate("tasks/1", broken));
    assert.throws(() => validate("tasks?after=1", { tasks: [task, broken] }));
    assert.throws(() => validate("state", { ...workspace, tasks: [broken] }));
    assert.throws(() => validate("do/status", { ...save, changed: [broken] }));
  }
  for (const broken of [
    { board: [] },
    { revision: "0" },
    { listing: {} },
    { me: null },
  ])
    assert.throws(() => validate("state", { ...workspace, ...broken }));
  assert.throws(() => validate("boards/2/lane", { ...lane, next: 100 }));
});

test("only valid acknowledgements can close the form or replace a page", () => {
  for (const data of [
    save,
    { id: 1, replayed: true },
    { count: 2 },
    { ok: true },
  ])
    validate("do/bulk", data);
  validate("do/ai", { answer: "OK" });
  validate("do/order", { id: 1, changed: [], ordered: lane });
  const project = {
    id: 1,
    manager: 2,
    name: "Test",
    details: { stages: ["Review"] },
  };
  const membership = { project: 1, user: 2, active: true, pending: "remove" };
  validate("do/project-edit", { ...save, project });
  validate("do/request", { ...save, membership });
  assert.throws(() => validate("do/test-provider", {}));
  for (const data of [
    null,
    {},
    { ok: false },
    { id: "1" },
    { count: -1.5 },
    { ...save, base: null },
    { ...save, project: { ...project, id: 2 } },
    { ...save, project: { ...project, details: { stages: 1 } } },
    { ...save, membership: { ...membership, pending: "add" } },
    { ...save, changed: [null] },
    { ...save, ordered: { tasks: [], total: 1, next: null } },
    { ...save, refill: { ...save.refill, children: { 1: [1] } } },
    { ...save, refill: { ...save.refill, tasks: null } },
    { ...save, refill: { ...save.refill, listing: {} } },
  ])
    assert.throws(() => validate("do/bulk", data));
});

test("visible windows have complete counts and ordered local date ranges", () => {
  const progress = { size: 128, total: 300, done: 10 };
  const calendar = {
    ...progress,
    bounds: Array.from({ length: 43 }, (_, i) => i),
    days: Array(42).fill(0),
  };
  const overview = {
    ...progress,
    at: 1000,
    overdue: 2,
    todo: 2,
    my_done: 1, my_todo: 1, my_overdue: 0, waiting_count: 0, waiting: [],
    deadlines: { 1: Array(7).fill(0) }, project_progress: { 1: [300, 10] },
    risk_count: 2,
    risks: [1, 2],
    assigned: { 1: 10 },
    week: Array(7).fill(0),
  };
  const timeline = { ...progress, first: 10, last: 100 };
  for (const state of [
    { overview },
    { calendar },
    { timeline },
    { archive: progress },
  ])
    validate("state", { ...workspace, ...state });
  for (const state of [
    { archive: { ...progress, done: 301 } },
    { archive: { ...progress, total: -1 } },
    { calendar: { ...calendar, days: [] } },
    { calendar: { ...calendar, bounds: Array(43).fill(0) } },
    { overview: { ...overview, week: [1] } },
    { overview: { ...overview, deadlines: {1: [1]} } },
    { overview: { ...overview, project_progress: {1: [1,2]} } },
    { overview: { ...overview, waiting_count: -1 } },
    { overview: { ...overview, next_change: overview.at } },
    { overview: { ...overview, assigned: { 1: -1 } } },
    { overview: { ...overview, day: [12, 10], mine: 2 } },
    { timeline: { ...timeline, size: 0 } },
    { timeline: { ...timeline, last: "today" } },
  ])
    assert.throws(() => validate("state", { ...workspace, ...state }));
});

test("deadlines and local midnight invalidate only time-sensitive snapshots", () => {
  const receivedAt = new Date(2026, 8, 1, 12).getTime() / 1000;
  const state = { receivedAt, overview: { at: 1000, next_change: 1100 } };
  assert.equal(datesExpired(state, receivedAt + 99), false);
  assert.equal(datesExpired(state, receivedAt + 100), true);
  state.overview.next_change = null;
  assert.equal(datesExpired(state, receivedAt + 100), false);
  assert.equal(datesExpired(state, receivedAt + 43200), true);
  assert.equal(
    datesExpired({ receivedAt, calendar: {} }, receivedAt + 43200),
    true,
  );
  assert.equal(
    datesExpired({ receivedAt, board: {} }, receivedAt + 43200),
    false,
  );
});

test("Dashboard days reuse only proven complete windows", () => {
  const [low, high] = periods("overview").split(",").map(Number);
  const day = new Date(low * 1000).toDateString();
  const scope = scopeFor({
    pathname: "/dashboard",
    search: "?day=" + encodeURIComponent(day),
  });
  assert.equal(scope, "overview::" + low + "," + high);
  const overview = { at: low, week: [2], total: 5, done: 1 };
  const state = {
    scope: "overview",
    overview,
    tasks: [
      { due: low, status: "To do" },
      { due: low, status: "Done" },
      { due: high, status: "To do" },
    ],
  };
  assert.equal(coveredDay(state, scope), undefined);
  state.tasks.push({ due: high - 1, status: "To do" });
  assert.deepEqual(coveredDay(state, scope), { overview: null });
  overview.total = 3;
  state.tasks.length = 1;
  assert.deepEqual(coveredDay(state, scope).overview, {
    ...overview,
    total: 2,
    done: 0,
    day: [low, high],
  });
  assert.equal(coveredDay({ ...state, scope: "overview:1" }, scope), undefined);
});

test("calendar queries use local midnight including short and long days", () => {
  const previous = process.env.TZ;
  try {
    process.env.TZ = "America/New_York";
    for (const [month, hours] of [
      ["2026-03", 23],
      ["2026-11", 25],
    ]) {
      const scope = scopeFor({
        pathname: "/projects/7/calendar",
        search: "?month=" + month,
      });
      assert.equal(scope, "dates:7:" + month);
      const bounds = periods(scope).split(",").map(Number);
      assert.equal(bounds.length, 43);
      assert.equal(new Date(bounds[0] * 1000).getDay(), 0);
      assert.ok(
        bounds.every((stamp) => new Date(stamp * 1000).getHours() === 0),
      );
      assert.ok(
        bounds.some((v, i) => i > 0 && v - bounds[i - 1] === hours * 3600),
      );
    }
    assert.equal(periods("overview").split(",").length, 8);
    assert.equal(periods("board:7"), "");
    assert.equal(
      scopeFor({ pathname: "/calendar", search: "?q=hidden" }),
      "index",
    );
    assert.equal(
      scopeFor({ pathname: "/dashboard", search: "?day=Monday" }),
      "schedule",
    );
  } finally {
    if (previous === undefined) delete process.env.TZ;
    else process.env.TZ = previous;
  }
});

import { atRisk, dashboardLink, metricRows } from "../src/dashboard.ts";

test("Dashboard details keep the original selection and request complete data", () => {
  const query = new URLSearchParams("day=Monday&owner=3&q=Review");
  const path = dashboardLink(query, "risk");
  assert.equal(path,"/dashboard?day=Monday&owner=3&q=Review&metric=risk");
  assert.equal(scopeFor(new URL(path,"https://example.invalid")), "index");
  assert.equal(scopeFor({pathname:"/dashboard",search:"?metric=done"}),"schedule");
  assert.equal(dashboardLink(new URLSearchParams("metric=mine&breakdown=Low&priority=High")), "/dashboard?priority=High");
});

test("At risk shows blocked work, excludes the prerequisite and uses a strict 24-hour boundary", () => {
  const task = { status:"To do", due:86400, owner:2, details:{} };
  const tasks = [
    {...task,id:1},
    {...task,id:2,details:{blocked:1},status:"Review"},
    {...task,id:3,due:86399,owner:3},
    {...task,id:4,due:-1,status:"Done"},
    {...task,id:5,details:{blocked:4}},
  ];
  assert.deepEqual(atRisk(tasks,0).map(t=>t.id),[2,3]);
  assert.deepEqual(metricRows(tasks,"my-underway",2,0).map(t=>t.id),[2]);
  assert.deepEqual(metricRows(tasks,"mine",2,0).map(t=>t.id),[1,2,5]);
  assert.deepEqual(metricRows(tasks,"done",2,0).map(t=>t.id),[4]);
});

test("reminder history validates independently of task details", () => {
  const path = "tasks/1500/reminders?page=0";
  const page = { zone: "Asia/Kolkata", more: false, rows: [] };
  const row = { kind: "due", stage: "Pending", reason: null, at: null, attempts: 0 };
  validate(path, page);
  validate(path, { ...page, rows: [row, { ...row, at: 1797800000 }] });
  assert.throws(() => validate("tasks/1500", page));
  assert.throws(() => validate(path, { ...page, zone: "invalid-zone" }));
  assert.throws(() => validate(path, { ...page, rows: [{ ...row, attempts: -1 }] }));
  assert.throws(() => validate(path, { ...page, rows: [null] }));
});
