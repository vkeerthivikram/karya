import { atRisk, dashboardLink } from "./dashboard";
import { values, priorities, stages, opts, people } from "./forms";
import { useState } from "react";
import { Link } from "react-router-dom";
import { LaneCards } from "./client";
import { CalendarRange, TriangleAlert } from "lucide-react";
export function ProjectEdit({ project: p, act, local }) {
  const d = p.details || {};
  const [opened, setOpened] = useState(false);
  return (
    <details
      className="featurePanel"
      onToggle={(event) => {
        if (event.currentTarget.open) setOpened(true);
      }}
    >
      <summary>Project settings</summary>
      {opened && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const data = values(e);
            act("project-edit", {
              ...data,
              due: data.due ? Date.parse(String(data.due)) / 1000 : 0,
              archived: !!data.archived,
              project: p.id,
            });
          }}
        >
          <label>
            Project name
            <input
              required
              name="title"
              defaultValue={p.name}
              maxLength={180}
            />
          </label>
          <label>
            Description
            <textarea name="body" defaultValue={d.body} />
          </label>
          <label>
            Deadline
            <input
              type="datetime-local"
              name="due"
              defaultValue={d.due ? local(d.due) : ""}
            />
          </label>
          <label>
            Milestones
            <textarea
              name="milestones"
              defaultValue={d.milestones}
              placeholder="One milestone per line"
            />
          </label>
          <label>
            Workflow
            <select name="independent" defaultValue={String(!!d.independent)}>
              <option value="false">Team review · recurring reminders</option>
              <option value="true">
                Independent tasks · one overdue email
              </option>
            </select>
            <small>
              Independent tasks close separately. Creators manage their own
              work. Only creators and assignees see each item. Switching cancels
              queued reminders.
            </small>
          </label>
          <label>
            Additional stages
            <input
              name="workflow"
              defaultValue={d.stages?.join(", ")}
              placeholder="Review, Testing"
            />
          </label>
          <label>
            <input
              type="checkbox"
              name="archived"
              defaultChecked={d.archived}
            />
            Archive project and pause reminders
          </label>
          <button className="primary">Save project</button>
        </form>
      )}
    </details>
  );
}
export function Timeline({ tasks, project, date, T, paging }) {
  const sorted = tasks.slice(0, paging?.size).sort((a, b) => a.due - b.due);
  // Spreading a large project into Math.min/max can exceed the argument limit.
  let earliest = Date.now() / 1000;
  let latest = Math.max(earliest, project.details.due || 0);
  if (paging) {
    earliest = Math.min(earliest, paging.first ?? earliest);
    latest = Math.max(latest, paging.last ?? latest);
  } else {
    for (const t of tasks) {
      earliest = Math.min(earliest, t.details.start || t.due);
      latest = Math.max(latest, t.due);
    }
  }
  const today = Date.now() / 1000;
  const first = earliest - 86400;
  const last = latest + 86400;
  const pos = (n) => (100 * (n - first)) / (last - first);
  return (
    <section className="featurePanel timeline">
      <h2>
        <CalendarRange /> {date(first)} – {date(last)}
      </h2>
      <small className="todayKey">
        Vertical line marks today · {date(today)}
      </small>
      {project.details.body && <p>{project.details.body}</p>}
      {project.details.due > 0 && (
        <b>Project deadline · {date(project.details.due)}</b>
      )}
      {project.details.milestones && <p>{project.details.milestones}</p>}
      {!tasks.length && <p>Add tasks to see their deadlines here.</p>}
      <LaneCards
        rows
        items={sorted}
        paging={paging}
        more={null}
        card={(t) => (
          <button key={t.id} onClick={() => T(t)}>
            <strong>{t.title}</strong>
            <div>
              <span
                className="todayPin"
                aria-hidden="true"
                style={{ left: pos(today) + "%" }}
              />
              <i
                style={{
                  left: pos(t.details.start || t.due) + "%",
                  width:
                    Math.max(1, pos(t.due) - pos(t.details.start || t.due)) +
                    "%",
                }}
              />
            </div>
            <small>
              {t.status === "Done"
                ? "Done · "
                : t.due < today
                  ? "Overdue · "
                  : ""}
              {date(t.due)}
            </small>
          </button>
        )}
      />
    </section>
  );
}

let shortWeekday: Intl.DateTimeFormat;

export function Insights({
  s,
  tasks,
  members,
  project,
  overview = null,
  params = null,
}) {
  const assigned = new Map<number, number>();
  if (!overview)
    for (const t of tasks) {
      if (t.status === "Done") continue;
      assigned.set(t.owner, (assigned.get(t.owner) || 0) + 1);
    }
  const today = new Date();
  const risks = overview
    ? tasks.filter((t) => overview.risks.includes(t.id))
    : atRisk(tasks, Math.floor(today.getTime() / 1000));
  const counts = members.map((m) => ({
    ...m,
    count: (overview ? overview.assigned[m.id] : assigned.get(m.id)) ?? 0,
  }));
  const completions = new Map<string, number>();
  for (const e of s.events) {
    if (e.action !== "status Done" || (project && e.project !== project.id))
      continue;
    const key = new Date(e.at * 1000).toDateString();
    completions.set(key, (completions.get(key) || 0) + 1);
  }
  shortWeekday ??= new Intl.DateTimeFormat(undefined, { weekday: "short" });
  const days = Array.from({ length: 7 }, (_, i) => {
    const d = new Date(today);
    d.setDate(d.getDate() + i - 6);
    return {
      date: d.toDateString(),
      day: shortWeekday.format(d),
      n: completions.get(d.toDateString()) || 0,
    };
  });
  const peak = Math.max(1, ...days.map((d) => d.n));
  return (
    <div className="insightGrid">
      <div className="featurePanel">
        <h2>Workload</h2>
        {counts
          .sort((a, b) => b.count - a.count)
          .map((m) => (
            <div className="row" key={m.id}>
              <strong>
                {params ? (
                  <Link
                    className="statTarget"
                    aria-label={m.name + " · " + m.count + " open tasks"}
                    to={dashboardLink(params, "open", { person: String(m.id) })}
                  >
                    {m.name}
                  </Link>
                ) : (
                  m.name
                )}
              </strong>
              <progress
                aria-label={
                  m.name +
                  " · " +
                  m.count +
                  " open, capacity " +
                  (m.capacity || 5)
                }
                max={Math.max(m.capacity || 5, m.count)}
                value={m.count}
              />
              <small>
                {m.count} / {m.capacity || 5}
                {m.count > (m.capacity || 5) ? " · over capacity" : ""}
              </small>
            </div>
          ))}
      </div>
      <div className="featurePanel">
        <h2>Recent completions</h2>
        <div className="sparkBars">
          {days.map((x) => (
            <div key={x.day}>
              <small>{x.n}</small>
              <span
                style={{
                  height: Math.max(2, (60 * x.n) / peak),
                }}
              />
              <small>
                {params ? (
                  <Link
                    className="statTarget"
                    to={dashboardLink(params, "completions", {
                      completed: x.date,
                    })}
                    aria-label={x.date + " · " + x.n + " completions"}
                  >
                    {x.day}
                  </Link>
                ) : (
                  x.day
                )}
              </small>
            </div>
          ))}
        </div>
        <small>
          {days.reduce((sum, x) => sum + x.n, 0)} recorded in recent activity ·
          7 days
        </small>
      </div>
      <div className="featurePanel">
        <h2>
          <TriangleAlert />
          {params ? (
            <Link to={dashboardLink(params, "risk")}>
              Needs attention · {overview?.risk_count ?? risks.length} ↗
            </Link>
          ) : (
            <>Needs attention · {overview?.risk_count ?? risks.length}</>
          )}
        </h2>
        {!risks.length && (
          <p>No open deadlines within a day or unresolved blockers.</p>
        )}
        {risks.slice(0, 8).map((t) => (
          <Link key={t.id} to={"/tasks/" + t.id}>
            K-{t.id} · {t.title}
          </Link>
        ))}
      </div>
    </div>
  );
}
export function Batch({ tasks, members, act, busy }) {
  const [opened, setOpened] = useState(false);
  const [ids, select] = useState<number[]>([]),
    [action, setAction] = useState("assign");
  const chosen = tasks.filter((t) => ids.includes(t.id));
  return (
    <details
      className="featurePanel batchPanel"
      onToggle={(e) => {
        if (e.currentTarget.open) setOpened(true);
      }}
    >
      <summary>Bulk edit · {chosen.length} selected</summary>
      {opened && (
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            if (action === "archive" && !confirm("Archive selected tasks?"))
              return;
            if (
              await act("bulk", {
                ...values(e),
                items: chosen.map((t) => ({ id: t.id, version: t.version })),
              })
            )
              select([]);
          }}
        >
          <div className="inlineActions">
            <select
              name="action"
              aria-label="Bulk action"
              value={action}
              onChange={(e) => setAction(e.target.value)}
            >
              <option value="assign">Assign</option>
              <option value="priority">Priority</option>
              <option value="status">Progress</option>
              <option value="archive">Archive</option>
            </select>
            {action === "assign" && (
              <select aria-label="Assign selected tasks to" name="owner">
                {people(members)}
              </select>
            )}
            {action === "priority" && (
              <select aria-label="Priority for selected tasks" name="priority">
                {opts(priorities)}
              </select>
            )}
            {action === "status" && (
              <select aria-label="Status for selected tasks" name="status">
                {opts(stages)}
              </select>
            )}
            <button className="primary" disabled={!chosen.length || busy}>
              Apply changes
            </button>
          </div>
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              select(
                chosen.length === tasks.length
                  ? []
                  : tasks.slice(0, 100).map((t) => t.id),
              )
            }
          >
            {chosen.length === tasks.length
              ? "Clear selection"
              : "Select this page"}
          </button>
          {tasks.slice(0, 100).map((t) => (
            <label key={t.id}>
              <input
                type="checkbox"
                checked={ids.includes(t.id)}
                onChange={() =>
                  select(
                    ids.includes(t.id)
                      ? ids.filter((x) => x !== t.id)
                      : [...ids, t.id],
                  )
                }
              />
              {t.title}
            </label>
          ))}
        </form>
      )}
    </details>
  );
}
export function Plan({ answer, act, busy, members, contextTask }) {
  const titles = answer
    .split("\n")
    .map((x) => x.trim())
    .filter(Boolean);
  if (!titles.length) return null;
  return (
    <details className="featurePanel">
      <summary>Review plan together · {titles.length} suggested</summary>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const data = values(e);
          act("plan", {
            owner: data.owner,
            due: Date.parse(String(data.due)) / 1000,
            parent: contextTask || null,
            titles: String(data.titles)
              .split("\n")
              .map((x) => x.trim())
              .filter(Boolean),
          });
        }}
      >
        <label>
          One title per line
          <textarea name="titles" defaultValue={titles.join("\n")} required />
        </label>
        <label>
          Assignee
          <select name="owner">{people(members)}</select>
        </label>
        <label>
          Deadline
          <input type="datetime-local" name="due" required />
        </label>
        <button className="primary" disabled={busy}>
          Create reviewed {contextTask ? "subtasks" : "tasks"}
        </button>
      </form>
    </details>
  );
}
