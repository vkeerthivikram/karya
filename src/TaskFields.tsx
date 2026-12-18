import { Link } from "react-router-dom";
export function Properties({ t, s, local }) {
  const d = t.details || {};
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
        <select name="blocked" defaultValue={d.blocked || 0}>
          <option value="0">None</option>
          {s.tasks
            .filter(
              (x) =>
                x.project === t.project &&
                x.id !== t.id &&
                x.id !== t.parent &&
                !x.archived,
            )
            .map((x) => (
              <option key={x.id} value={x.id}>
                K-{x.id} {x.title}
              </option>
            ))}
        </select>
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
}
export function Metadata({ t, s }) {
  const d = t.details || {};
  const dependency = s.tasks.find((x) => x.id === d.blocked);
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
