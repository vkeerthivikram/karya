import { memo, useLayoutEffect, useMemo, useRef } from "react";
import { Link } from "react-router-dom";
import type { Schema, Task } from "./client";

type Titles = Schema["Choices"]["items"];
type ContextTask = Pick<
  Task,
  "id" | "project" | "title" | "rank" | "parent" | "status"
> & { archived?: string };

function useTitles(rows: Titles, initial: number, context: boolean) {
  // The native select owns the options. A large project can have thousands
  // of titles. Build the list once without a React tree per option, and
  // preserve the user's selection if a new list arrives during an edit.
  const ref = useRef<HTMLSelectElement>(null);
  useLayoutEffect(() => {
    const select = ref.current;
    const previous = select.options.length ? select.value : String(initial);
    const options = document.createDocumentFragment();
    options.append(new Option(context ? "Whole project" : "None", "0"));
    const prefix = context ? "#" : "K-";
    for (const [id, , title] of rows) {
      options.append(new Option(prefix + id + " " + (title ?? ""), String(id)));
    }
    select.replaceChildren(options);
    select.value = previous;
    if (select.selectedIndex < 0) select.value = "0";
  }, [rows, initial, context]);
  return ref;
}

export function TaskContext({
  tasks,
  project,
  plan,
  value,
  disabled,
  choose,
}: {
  tasks: ContextTask[];
  project: number;
  plan: boolean;
  value: number;
  disabled: boolean;
  choose: (value: number) => void;
}) {
  const rows = useMemo<Titles>(() => {
    const titles: Titles = [];
    for (const t of tasks) {
      if (t.project !== project || t.archived) continue;
      if (plan && (t.parent || t.status === "Done")) continue;
      titles.push([t.id, t.rank, t.title]);
    }
    return titles;
  }, [tasks, project, plan]);
  const ref = useTitles(rows, 0, true);
  useLayoutEffect(() => {
    const select = ref.current;
    select.value = String(value);
    if (select.selectedIndex < 0) select.value = "0";
  }, [rows, value]);
  return (
    <select
      ref={ref}
      className="taskTitles"
      aria-label="Task context"
      disabled={disabled}
      onChange={(e) => choose(Number(e.target.value))}
    />
  );
}

export const Properties = memo(function Properties({
  t,
  s,
  local,
  choices,
}: any) {
  const d = t.details || {};
  const rows = useMemo<Titles>(() => {
    if (choices)
      return choices.filter(([id]) => id !== t.id && id !== t.parent);
    return s.tasks
      .filter(
        (x) =>
          x.project === t.project &&
          !x.archived &&
          x.id !== t.id &&
          x.id !== t.parent,
      )
      .map((x) => [x.id, x.rank, x.title]);
  }, [choices, s.tasks, t.project, t.id, t.parent]);
  const prerequisites = useTitles(rows, d.blocked || 0, false);
  return (
    <details className="moreFields" open={!!t.id}>
      <summary>Schedule, dependencies and labels</summary>
      <label>
        Start
        <input
          type="datetime-local"
          name="start"
          defaultValue={d.start ? local(d.start) : ""}
        />
      </label>
      <label>
        Blocked by
        <select className="taskTitles" name="blocked" ref={prerequisites} />
      </label>
      {!t.parent && (
        <label>
          Repeat on completion
          <select name="recur" defaultValue={d.recur || 0}>
            <option value="0">Never</option>
            {[1, 7, 14, 30].map((n) => (
              <option key={n} value={n}>
                Every {n} {n === 1 ? "day" : "days"}
              </option>
            ))}
          </select>
        </label>
      )}
      <label>
        Labels
        <input
          name="labels"
          maxLength={250}
          placeholder="Finance, review"
          defaultValue={d.labels}
        />
      </label>
      <label>
        Custom fields
        <textarea
          name="custom"
          maxLength={500}
          placeholder="One field per line, e.g. Client = Karya"
          defaultValue={d.custom}
        />
      </label>
      <label>
        <input type="checkbox" name="template" defaultChecked={d.template} />
        Offer as a template
      </label>
    </details>
  );
});
export function Metadata({ t, s }) {
  const d = t.details || {};
  const dependency = d.blocked
    ? (t.related ?? s.tasks).find((x) => x.id === d.blocked)
    : null;
  return (
    <div className="taskMeta">
      {d.labels
        ?.split(",")
        .filter(Boolean)
        .map((x, i) => (
          <small key={i}>{x.trim()}</small>
        ))}
      {d.start > 0 && <p>Starts {new Date(d.start * 1000).toLocaleString()}</p>}
      {d.recur > 0 && <p>Repeats every {d.recur}d on completion</p>}
      {dependency && (
        <Link to={"/tasks/" + dependency.id}>
          {dependency.status === "Done"
            ? "Prerequisite complete"
            : "Blocked by"}{" "}
          · K-{dependency.id} {dependency.title}
        </Link>
      )}
      {d.custom && <p>{d.custom}</p>}
    </div>
  );
}
