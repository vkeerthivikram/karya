import { Link } from "react-router-dom";
import { atRisk, dashboardLink } from "./dashboard";

import {
  CircleCheck,
  CircleDashed,
  Clock3,
  ListTodo,
  LoaderCircle,
  TriangleAlert,
  type LucideIcon,
} from "lucide-react";

type Stat = [LucideIcon, string, number, string];

export function HomeStats({
  s,
  overview,
  tasks,

  asOf,
  busy,
  params,
  dashboardOverdue,
}) {
  const { role, id } = s.me;
  let stats: Stat[];
  let percent: number | undefined;
  if (role === "manager") {
    const total = overview?.total ?? tasks.length;
    const done =
      overview?.done ?? tasks.filter((t) => t.status === "Done").length;

    stats = [
      [ListTodo, "Open tasks", total - done, dashboardLink(params, "open")],
      [
        TriangleAlert,
        "At risk",
        overview?.risk_count ?? atRisk(tasks, asOf).length,
        dashboardLink(params, "risk"),
      ],
      [Clock3, "Overdue", dashboardOverdue, dashboardLink(params, "overdue")],
      [CircleCheck, "Done", done, dashboardLink(params, "done")],
    ];
    if (total)
      percent = Math.min(
        done === total ? 100 : 99,
        Math.round((100 * done) / total),
      );
  } else {
    const mine = overview
      ? []
      : tasks.filter((t) => t.owner === id && t.status !== "Done");
    const open = overview ? (overview.assigned[id] ?? 0) : mine.length;
    const todo = overview
      ? overview.my_todo
      : mine.filter((t) => t.status === "To do").length;
    stats = [
      [ListTodo, "My open tasks", open, dashboardLink(params, "mine")],
      [CircleDashed, "To do", todo, dashboardLink(params, "my-todo")],
      [
        LoaderCircle,
        "Underway",
        open - todo,
        dashboardLink(params, "my-underway"),
      ],
      [
        Clock3,
        "Overdue",
        overview
          ? overview.my_overdue
          : mine.filter((t) => t.due < asOf).length,
        dashboardLink(params, "my-overdue"),
      ],
    ];
  }
  return (
    <dl
      className="homeStats"
      aria-busy={busy}
      aria-label={role === "manager" ? "Project progress" : "My workload"}
    >
      {stats.map(([Icon, label, value, to]) => (
        <div key={label}>
          <dt>
            <Icon aria-hidden="true" />
            <span>
              {busy ? (
                label
              ) : (
                <Link to={to} aria-label={label + " · " + value}>
                  {label} <i aria-hidden="true">↗</i>
                </Link>
              )}
            </span>
          </dt>
          <dd>{busy ? "—" : value}</dd>
          {label === "Done" && !busy && percent != null && (
            <dd
              className="homeRing"
              style={{
                backgroundImage: `conic-gradient(var(--accent) ${percent}%, var(--track) 0)`,
              }}
            >
              <span>{percent}%</span>
            </dd>
          )}
        </div>
      ))}
    </dl>
  );
}
