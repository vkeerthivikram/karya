import { weekday } from "./dates";
import { Link } from "react-router-dom";
import {
  CalendarDays,
  CheckCheck,
  CircleCheck,
  Flag,
  Hourglass,
  Mountain,
  TriangleAlert,
  Users,
} from "lucide-react";
import { Plane } from "./Character";
import { atRisk, dashboardLink, waitingOn } from "./dashboard";
import { workflowStages, people } from "./forms";
import { pathFor } from "./routes";
import type { Task } from "./client";

let dateFormat: Intl.DateTimeFormat;

const dueDate = (task: Task) =>
  (dateFormat ??= new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
  })).format(task.due * 1000);
const byDate = (a: Task, b: Task) =>
  a.due - b.due || a.rank - b.rank || a.id - b.id;
function week(offset: number) {
  const today = new Date();
  return Array.from({ length: 7 }, (_, i) => {
    const d = new Date(today);
    d.setDate(d.getDate() + i + offset);
    return {
      key: d.toDateString(),
      label: weekday(d),
    };
  });
}
function taskLink(t: Task) {
  return (
    <a href={"/tasks/" + t.id} data-task-id={t.id}>
      {t.title || "K-" + t.id}
    </a>
  );
}

export function TeamDashboard({
  s,
  tasks,
  overview,
  params,
  asOf,
  busy,
  act,
  members,
}) {
  const projects = s.projects.filter((p) => !p.details.archived);
  const progress: Record<string, [number, number]> =
    overview?.project_progress ?? {};
  const assigned: Record<string, number> = overview?.assigned ?? {};
  if (!overview)
    for (const t of tasks) {
      const row = (progress[t.project] ??= [0, 0]);
      row[0]++;
      if (t.status === "Done") row[1]++;
      else assigned[t.owner] = (assigned[t.owner] ?? 0) + 1;
    }
  const risks = (
    overview
      ? tasks.filter((t) => overview.risks.includes(t.id))
      : atRisk(tasks, asOf)
  ).sort(byDate);
  const attention = risks.slice(0, 5);
  const days = week(-6).map((d) => ({ ...d, count: 0 }));
  for (const e of s.events) {
    if (e.action !== "status Done") continue;
    const key = new Date(e.at * 1000).toDateString();
    const day = days.find((d) => d.key === key);
    if (day) day.count++;
  }
  const peak = Math.max(1, ...days.map((d) => d.count));
  const upcoming = week(0);
  const daily: Record<string, number[]> = overview?.deadlines ?? {};
  if (!overview) {
    const index = new Map(upcoming.map((d, i) => [d.key, i]));
    for (const t of tasks) {
      if (t.status === "Done") continue;
      const i = index.get(new Date(t.due * 1000).toDateString());
      if (i != null) (daily[t.owner] ??= Array(7).fill(0))[i]++;
    }
  }
  const showWeek = !params.get("day") && !params.get("due");
  const team = members
    .map((m) => ({ ...m, n: assigned[m.id] ?? 0, limit: m.capacity || 5 }))
    .sort((a, b) => b.n / b.limit - a.n / a.limit);
  return (
    <div className="roleLayout teamLayout">
      <div className="rolePanel">
        <h2>
          <Mountain />
          Project health
        </h2>
        <p>Completed tasks by project</p>
        <div className="roster">
          {projects.map((p) => {
            const [total, done] = progress[p.id] ?? [0, 0];
            return (
              <Link
                key={p.id}
                className="projectLine"
                to={
                  params.get("day")
                    ? dashboardLink(params, "open", { group: String(p.id) })
                    : pathFor("Analytics", p.id) +
                      (params.size ? "?" + params : "")
                }
              >
                <strong>{p.name}</strong>
                <span className="segmentTrack">
                  <i
                    style={{ transform: "scaleX(" + done / (total || 1) + ")" }}
                  />
                </span>
                <b>{total ? done + " / " + total : "Empty"}</b>
              </Link>
            );
          })}
        </div>
      </div>
      <div className="rolePanel">
        <h2>
          <Users />
          Team capacity
        </h2>
        <p>{showWeek ? "Deadlines by day · " : ""}Open tasks / capacity</p>
        <div className="roster">
          {showWeek && (
            <div className="heatLine" aria-hidden="true">
              <span />
              {upcoming.map((d) => (
                <small key={d.key}>{d.label.slice(0, 2)}</small>
              ))}
              <small>Load</small>
            </div>
          )}
          {team.map((m) => (
            <div key={m.id} className={showWeek ? "heatLine" : "loadLine"}>
              <Link
                aria-label={m.name + " · " + m.n + " open tasks"}
                to={dashboardLink(params, "open", { person: String(m.id) })}
              >
                <strong>{m.name}</strong>
              </Link>
              {showWeek &&
                upcoming.map((d, i) => {
                  const n = daily[m.id]?.[i] ?? 0;
                  const label = m.name + " · " + d.key + " · " + n + " due";
                  return (
                    <Link
                      className="heatCell"
                      key={d.key}
                      data-level={Math.min(n, 3)}
                      title={label}
                      aria-label={label}
                      to={dashboardLink(params, "open", {
                        person: String(m.id),
                        day: d.key,
                      })}
                    >
                      {n || "·"}
                    </Link>
                  );
                })}
              <Link
                className={m.n > m.limit ? "late" : ""}
                to={dashboardLink(params, "open", { person: String(m.id) })}
              >
                <b>
                  {m.n} / {m.limit}
                </b>
              </Link>
            </div>
          ))}
        </div>
      </div>
      <div className="rolePanel">
        <h2>
          <TriangleAlert />
          <Link to={dashboardLink(params, "risk")}>
            Needs attention · {overview?.risk_count ?? risks.length} ↗
          </Link>
        </h2>
        <p>Overdue, due within 24 hours or blocked</p>
        {!attention.length && (
          <div className="clearQueue">
            <CheckCheck />
            No tasks at risk.
          </div>
        )}
        {attention.map((t) => {
          const manage = projects.some(
            (p) =>
              p.id === t.project &&
              p.manager === s.me.id &&
              (!p.details.independent || t.creator === s.me.id),
          );
          const active = new Set(
            s.members
              .filter((m) => m.project === t.project && m.active)
              .map((m) => m.user),
          );
          const eligible = s.users.filter((u) => active.has(u.id));
          return (
            <div className="focusLine" key={t.id}>
              <div>
                {taskLink(t)}
                <small className={t.due < asOf ? "late" : ""}>
                  {t.due < asOf
                    ? "Overdue"
                    : t.due < asOf + 86400
                      ? "Due soon"
                      : "Blocked"}{" "}
                  · {dueDate(t)}
                </small>
              </div>
              {manage && eligible.length > 1 ? (
                <select
                  aria-label={"Assign " + t.title}
                  value={t.owner}
                  disabled={busy}
                  onChange={(e) =>
                    act(
                      "bulk",
                      {
                        project: t.project,
                        action: "assign",
                        owner: Number(e.target.value),
                        items: [{ id: t.id, version: t.version }],
                      },
                      false,
                    )
                  }
                >
                  {people(eligible)}
                </select>
              ) : (
                <small>{s.users.find((u) => u.id === t.owner)?.name}</small>
              )}
            </div>
          );
        })}
      </div>
      <div className="rolePanel deliveryPlot">
        <h2>
          <CircleCheck />
          Delivery
        </h2>
        <p>
          {days.reduce((sum, d) => sum + d.count, 0)} completions in recent
          activity · Last 7 days
        </p>
        <div className="sparkBars">
          {days.map((d) => (
            <Link
              key={d.key}
              aria-label={d.key + " · " + d.count + " completions"}
              to={dashboardLink(params, "completions", { completed: d.key })}
            >
              <b>{d.count}</b>
              <span style={{ height: Math.max(3, (88 * d.count) / peak) }} />
              <small>{d.label}</small>
            </Link>
          ))}
        </div>
      </div>
    </div>
  );
}

export function PersonalDashboard({
  s,
  tasks,
  overview,
  params,
  asOf,
  busy,
  act,
  moved,
}) {
  const uid = s.me.id;
  const mine = tasks
    .filter((t) => t.owner === uid && t.status !== "Done")
    .sort(byDate);
  const open = overview ? (overview.assigned[uid] ?? 0) : mine.length;
  const done =
    overview?.my_done ??
    tasks.filter((t) => t.owner === uid && t.status === "Done").length;
  const total = open + done;
  const waiting = overview
    ? mine.filter((t) => overview.waiting?.includes(t.id))
    : waitingOn(tasks, uid);
  const waitingCount = overview?.waiting_count ?? waiting.length;
  const days = week(0);
  const deadlines = overview
    ? (overview.deadlines?.[uid] ?? Array(7).fill(0))
    : days.map(
        (d) =>
          mine.filter((t) => new Date(t.due * 1000).toDateString() === d.key)
            .length,
      );
  const recentDays = new Set(week(-6).map((d) => d.key));
  const wins = s.events.filter(
    (e) =>
      e.actor === uid &&
      e.action === "status Done" &&
      recentDays.has(new Date(e.at * 1000).toDateString()),
  );
  const won =
    moved &&
    !mine.some((t) => t.id === moved) &&
    wins.some((e) => e.task === moved);
  return (
    <div className="roleLayout personalLayout">
      <div className="rolePanel personalQueue">
        <h2>
          <Flag />
          Up next <Link to={dashboardLink(params, "mine")}>All {open} ↗</Link>
        </h2>
        <p>Closest deadlines first</p>
        {!open && (
          <div className="clearQueue">
            <CheckCheck />
            No open assignments.
          </div>
        )}
        {mine.slice(0, 6).map((t) => {
          const project = s.projects.find((p) => p.id === t.project);
          return (
            <div key={t.id} className="focusLine">
              <div>
                {taskLink(t)}
                <small>
                  {project?.name} · {t.priority} priority
                </small>
              </div>
              <time className={t.due < asOf ? "late" : ""}>
                {t.due < asOf ? "Overdue · " : ""}
                {dueDate(t)}
              </time>
              <select
                value={t.status}
                aria-label={"Status for " + t.title}
                disabled={busy}
                onChange={(e) =>
                  act(
                    "status",
                    {
                      project: t.project,
                      id: t.id,
                      version: t.version,
                      status: e.target.value,
                    },
                    false,
                  )
                }
              >
                {workflowStages(project?.details.stages || []).map((stage) => (
                  <option key={stage}>{stage}</option>
                ))}
              </select>
            </div>
          );
        })}
        <h2>
          <Hourglass />
          <Link to={dashboardLink(params, "my-waiting")}>
            Waiting on · {waitingCount} ↗
          </Link>
        </h2>
        {!waitingCount && <p>No unfinished dependencies.</p>}
        {waiting.slice(0, 4).map((t) => (
          <div className="focusLine" key={t.id}>
            {taskLink(t)}
            <Link to={"/tasks/" + t.details.blocked}>
              K-{String(t.details.blocked)} ↗
            </Link>
          </div>
        ))}
      </div>
      <div className="rolePanel flightLog">
        <Link
          to={dashboardLink(params, "my-done")}
          className={"progressFlight" + (won ? " landed" : "")}
        >
          <div
            className="flightRing"
            style={{
              backgroundImage:
                "conic-gradient(#d65b20 " +
                (100 * done) / (total || 1) +
                "%,#ffffffaa 0)",
            }}
          >
            <strong>
              {done} of {total}
              <small>done ↗</small>
            </strong>
          </div>
          <svg className="flightPath" viewBox="0 0 130 90" aria-hidden="true">
            <path
              d="M0 60 Q46 98 69 56 C90 21 29 38 60 57 Q90 75 109 18"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.8"
              strokeDasharray="5 5"
            />
          </svg>
          <Plane />
        </Link>
        <h2>
          <CircleCheck />
          Last 7 days
        </h2>
        <p>{wins.length} completions in your recent activity</p>
        {wins.slice(0, 4).map((e) => {
          const task = s.tasks.find((t) => t.id === e.task);
          return (
            <div key={e.id} className="winRow">
              <CheckCheck />
              {task ? taskLink(task) : "Completed K-" + e.task}
            </div>
          );
        })}
        <h2>
          <CalendarDays />
          My deadlines
        </h2>
        {params.get("day") ? (
          <Link to={dashboardLink(params, "mine")}>
            View {params.get("day")} ↗
          </Link>
        ) : (
          <>
            {!deadlines.some(Boolean) && (
              <p>No deadlines in the next 7 days.</p>
            )}
            {days.map(
              (d, i) =>
                deadlines[i] > 0 && (
                  <Link
                    className="flightDay"
                    key={d.key}
                    to={dashboardLink(params, "mine", { day: d.key })}
                  >
                    {i === 0 ? "Today" : d.key.slice(0, -5)}
                    <b>{deadlines[i]} due →</b>
                  </Link>
                ),
            )}
          </>
        )}
      </div>
    </div>
  );
}
