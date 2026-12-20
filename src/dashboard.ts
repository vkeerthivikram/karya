import type { Task } from "./client";

export const metricTitles = {
  open: "Open tasks",
  risk: "At risk",
  overdue: "Overdue",
  done: "Done",
  todo: "To do",
  underway: "In progress",
  mine: "My open tasks",
  "my-todo": "My tasks to do",
  "my-underway": "My work underway",
  "my-done": "My completed tasks",
  "my-waiting": "Waiting on dependencies",
  "my-overdue": "My overdue tasks",
  completions: "Recent completions",
};
export type Metric = keyof typeof metricTitles;

export function metricFor(params: URLSearchParams): Metric | null {
  const key = params.get("metric");
  return key && Object.hasOwn(metricTitles, key) ? (key as Metric) : null;
}

export function dashboardLink(
  params: URLSearchParams,
  metric?: Metric,
  extra: Record<string, string> = {},
) {
  const query = new URLSearchParams(params);
  for (const key of [
    "metric",
    "group",
    "person",
    "completed",
    "page",
    "breakdown",
  ])
    query.delete(key);
  if (metric) query.set("metric", metric);
  for (const [key, value] of Object.entries(extra)) query.set(key, value);
  return "/dashboard" + (query.size ? "?" + query : "");
}

// Mirror reports._overview. A blocked task references its unfinished prerequisite.
export function atRisk(tasks: Task[], at: number) {
  const open = tasks.filter((t) => t.status !== "Done");
  const unfinished = new Set(open.map((t) => t.id));
  return open.filter(
    (t) => t.due < at + 86400 || unfinished.has(Number(t.details.blocked)),
  );
}

export function waitingOn(tasks: Task[], uid: number) {
  const unfinished = new Set(
    tasks.filter((t) => t.status !== "Done").map((t) => t.id),
  );
  return tasks.filter(
    (t) =>
      t.owner === uid &&
      t.status !== "Done" &&
      unfinished.has(Number(t.details.blocked)),
  );
}

export function metricRows(
  tasks: Task[],
  metric: Metric,
  uid: number,
  at: number,
) {
  if (metric === "my-done")
    return tasks.filter((t) => t.owner === uid && t.status === "Done");
  if (metric === "my-waiting") return waitingOn(tasks, uid);
  if (metric === "risk") return atRisk(tasks, at);
  if (metric === "done") return tasks.filter((t) => t.status === "Done");
  const mine = metric === "mine" || metric.startsWith("my-");
  return tasks.filter((t) => {
    if (t.status === "Done" || (mine && t.owner !== uid)) return false;
    switch (metric) {
      case "todo":
      case "my-todo":
        return t.status === "To do";
      case "underway":
      case "my-underway":
        return t.status !== "To do";
      case "overdue":
      case "my-overdue":
        return t.due < at;
      default:
        return true;
    }
  });
}
