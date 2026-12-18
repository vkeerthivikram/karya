import { useState } from "react";
import { Link } from "react-router-dom";
import { CalendarRange, TriangleAlert } from "lucide-react";
const values = (e) => Object.fromEntries(new FormData(e.currentTarget));
export function ProjectEdit({ project: p, act, local }) {
  const d = p.details || {};
  return (
    <details className="featurePanel">
      <summary>Project settings</summary>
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
          <input required name="title" defaultValue={p.name} maxLength={180} />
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
          Additional stages
          <input
            name="workflow"
            defaultValue={d.stages?.join(", ")}
            placeholder="Review, Testing"
          />
        </label>
        <label>
          <input type="checkbox" name="archived" defaultChecked={d.archived} />
          Archive project and pause reminders
        </label>
        <button className="primary">Save project</button>
      </form>
    </details>
  );
}
export function Timeline({ tasks, project, date, T }) {
  const sorted = tasks.slice().sort((a, b) => a.due - b.due);
  const first =
    Math.min(Date.now() / 1000, ...tasks.map((t) => t.details.start || t.due)) -
    86400;
  const last =
    Math.max(
      Date.now() / 1000,
      ...tasks.map((t) => t.due),
      project.details.due || 0,
    ) + 86400;
  const pos = (n) => (100 * (n - first)) / (last - first);
  return (
    <section className="featurePanel timeline">
      <h2>
        <CalendarRange /> {date(first)} – {date(last)}
      </h2>
      {project.details.body && <p>{project.details.body}</p>}
      {project.details.due > 0 && (
        <b>Project deadline · {date(project.details.due)}</b>
      )}
      {project.details.milestones && <p>{project.details.milestones}</p>}
      {!tasks.length && <p>Add tasks to see their deadlines here.</p>}
      {sorted.map((t) => (
        <button key={t.id} onClick={() => T(t)}>
          <strong>{t.title}</strong>
          <div>
            <i
              style={{
                left: pos(t.details.start || t.due) + "%",
                width:
                  Math.max(1, pos(t.due) - pos(t.details.start || t.due)) + "%",
              }}
            />
          </div>
          <small>{date(t.due)}</small>
        </button>
      ))}
    </section>
  );
}
export function Insights({ s, tasks, members, project }) {
  const open = tasks.filter((t) => t.status !== "Done");
  const unfinished = new Set(open.map((t) => t.id));
  const assigned = new Map<number, number>();
  for (const t of open) assigned.set(t.owner, (assigned.get(t.owner) || 0) + 1);
  const risks = open.filter(
    (t) =>
      t.due < Date.now() / 1000 + 86400 || unfinished.has(t.details.blocked),
  );
  const counts = members.map((m) => ({
    ...m,
    count: assigned.get(m.id) || 0,
  }));
  const days = Array.from({ length: 7 }, (_, i) => {
    const d = new Date();
    d.setDate(d.getDate() + i - 6);
    return {
      day: d.toLocaleDateString(undefined, { weekday: "short" }),
      n: s.events.filter(
        (e) =>
          (!project || e.project === project.id) &&
          e.action === "status Done" &&
          new Date(e.at * 1000).toDateString() === d.toDateString(),
      ).length,
    };
  });
  return (
    <div className="insightGrid">
      <div className="featurePanel">
        <h2>Workload</h2>
        {counts
          .sort((a, b) => b.count - a.count)
          .map((m) => (
            <div className="row" key={m.id}>
              <strong>{m.name}</strong>
              <progress
                max={Math.max(m.capacity || 5, m.count)}
                value={m.count}
              />
              <small>
                {m.count} / {m.capacity || 5}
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
                  height: Math.max(
                    2,
                    (60 * x.n) / Math.max(1, ...days.map((d) => d.n)),
                  ),
                }}
              />
              <small>{x.day}</small>
            </div>
          ))}
        </div>
        <small>Based on recent activity</small>
      </div>
      <div className="featurePanel">
        <h2>
          <TriangleAlert />
          Needs attention · {risks.length}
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
  const [ids, select] = useState<number[]>([]),
    [action, setAction] = useState("assign");
  const chosen = tasks.filter((t) => ids.includes(t.id));
  return (
    <details className="featurePanel">
      <summary>Bulk edit · {chosen.length} selected</summary>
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
            <select name="owner">
              {members.map((m) => (
                <option value={m.id} key={m.id}>
                  {m.name}
                </option>
              ))}
            </select>
          )}
          {action === "priority" && (
            <select name="priority">
              <option>High</option>
              <option>Medium</option>
              <option>Low</option>
            </select>
          )}
          {action === "status" && (
            <select name="status">
              <option>To do</option>
              <option>In progress</option>
              <option>Done</option>
            </select>
          )}
          <button className="primary" disabled={!chosen.length || busy}>
            Apply changes
          </button>
        </div>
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
      <summary>Review plan together</summary>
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
          <select name="owner">
            {members.map((m) => (
              <option key={m.id} value={m.id}>
                {m.name}
              </option>
            ))}
          </select>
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
