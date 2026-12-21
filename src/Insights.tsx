import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import {
  ArrowLeft,
  ArrowUpRight,
  MailCheck,
  Sparkles,
  RefreshCw,
  Telescope,
} from "lucide-react";

export function WorkTabs({ admin, params }) {
  const selected = params.get("scope");
  return (
    <nav className="workTabs" aria-label="Dashboard views">
      {Object.entries({
        "": "Home",
        mine: "My work",
        managed: "Work I manage",
        ...(admin ? { operations: "Delivery desk" } : {}),
      }).map(([key, label]) => (
        <Link
          key={key}
          aria-current={(selected || "") === key ? "page" : undefined}
          to={"/dashboard" + (key ? "?scope=" + key : "")}
        >
          {label}
        </Link>
      ))}
    </nav>
  );
}

export function Insights({ s, api, user, params }) {
  const scope = params.get("scope");
  const office = scope === "operations";
  const metric = params.get("metric");
  const page = Number(params.get("page")) || 0;
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const q = useQuery<any>({
    queryKey: ["insights", s.me.id, s.me.role, s.revision, params.toString()],
    queryFn: ({ signal }) =>
      api("insights?" + params, undefined, true, "", "index", { signal }),
    retry: false,
    refetchOnMount: "always",
    refetchInterval: office ? 30000 : 60000,
  });
  const home = "/dashboard?scope=" + scope;
  const url = (values) => {
    const p = new URLSearchParams(params);
    p.delete("page");
    for (const [k, v] of Object.entries(values))
      v ? p.set(k, String(v)) : p.delete(k);
    return "/dashboard?" + p;
  };
  const title = office
    ? "Delivery desk"
    : scope === "mine"
      ? "My work"
      : "Work I manage";
  const data = q.data;
  const fmt = (at: number) =>
    new Date(at * 1000).toLocaleString("en-GB", {
      timeZone: data.zone,
      dateStyle: "medium",
      timeStyle: "short",
    });
  const retry = async (token) => {
    setBusy(true);
    setNotice("");
    try {
      await api("retry-mail?token=" + encodeURIComponent(token), {});
      setNotice("Retry queued. The worker will check eligibility again.");
      await q.refetch();
    } catch (e) {
      setNotice(e.message);
    } finally {
      setBusy(false);
    }
  };
  if (q.isError)
    return (
      <div role="alert">
        {q.error.message} <Link to={home}>Back to {title}</Link>
      </div>
    );
  if (!data) return <p role="status">Checking the latest records…</p>;
  const trend = data.cards.filter((c) => c.trend);
  const peak = Math.max(1, ...trend.map((c) => c.count));
  const href = (c) => url({ metric: c.key, start: c.start, end: c.end });
  const low = Number(params.get("start")),
    high = Number(params.get("end"));
  const thisWeek = trend.at(-1);
  return (
    <div className="insights" data-scope={scope} data-summary={!metric}>
      <div className="reportHead">
        <div>
          {metric ? (
            <Link to={home}>
              <ArrowLeft size={16} />
              {title}
            </Link>
          ) : (
            <small>
              {office ? <MailCheck /> : <Telescope />}
              {office
                ? "Reminder operations"
                : scope === "mine"
                  ? "Assigned to you"
                  : "Created by you"}{" "}
              · {data.zone}
            </small>
          )}
          <h1>
            {metric
              ? (metric === "week"
                  ? "Completed · "
                  : metric === "results"
                    ? "Delivery results · "
                    : "") +
                data.label +
                (metric === "worker" ? "" : " · " + data.total)
              : title}
          </h1>
          {metric && (
            <p>
              {low ? fmt(low) + " – " + fmt(high - 1) + " · " : ""}
              {data.zone}
              {metric === "week"
                ? " · Latest completion per task, with current status"
                : ""}
            </p>
          )}
        </div>
        <button onClick={() => q.refetch()} disabled={q.isFetching}>
          <RefreshCw size={16} />
          Refresh
        </button>
      </div>
      {notice && <p role="status">{notice}</p>}
      {!metric ? (
        <>
          <div className="reportCards">
            {data.cards
              .filter((c) => !c.trend)
              .map((c) => (
                <Link key={c.key} to={href(c)}>
                  <span>
                    {c.label}
                    <ArrowUpRight size={16} />
                  </span>
                  <strong>{c.count}</strong>
                  {c.key === "upcoming" && <small>Rolling 168 hours</small>}
                </Link>
              ))}
          </div>
          <div className="reportChart">
            <div>
              <h2>
                {office ? "Delivery attempts by day" : "Completions by week"}
              </h2>
              <p>
                {office
                  ? "Sent, retry scheduled or failed"
                  : "Weeks start Monday · One count per task"}
              </p>
              {office ? (
                <Link className="reportWin" to={url({ metric: "worker" })}>
                  <MailCheck />
                  Worker ·{" "}
                  {!data.heartbeat
                    ? "Awaiting first scan"
                    : data.at - data.heartbeat > 300
                      ? "Check overdue"
                      : "Running"}
                </Link>
              ) : (
                <Link className="reportWin" to={href(thisWeek)}>
                  <Sparkles />
                  {thisWeek.count} completed this week
                </Link>
              )}
            </div>
            <div className="reportBars">
              {trend.map((c) => (
                <Link
                  key={c.start}
                  to={href(c)}
                  aria-label={c.label + " · " + c.count}
                >
                  <b>{c.count}</b>
                  <i style={{ height: 4 + (80 * c.count) / peak }} />
                  <span>{c.label}</span>
                </Link>
              ))}
            </div>
          </div>
        </>
      ) : (
        <>
          {!office && (
            <form className="reportFilters" action="/dashboard">
              {["scope", "metric", "start", "end"].map((k) => (
                <input
                  key={k}
                  type="hidden"
                  name={k}
                  value={params.get(k) || ""}
                />
              ))}
              <label>
                Current status
                <select name="status" defaultValue={params.get("status") || ""}>
                  <option value="">All statuses</option>
                  {["To do", "In progress", "Done"].map((v) => (
                    <option key={v}>{v}</option>
                  ))}
                </select>
              </label>
              {scope === "managed" && (
                <label>
                  Assignee
                  <select name="owner" defaultValue={params.get("owner") || ""}>
                    <option value="0">All assignees</option>
                    {s.users.map((u) => (
                      <option value={u.id} key={u.id}>
                        {u.name}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <label>
                Due from
                <input
                  type="date"
                  name="since"
                  defaultValue={params.get("since") || ""}
                />
              </label>
              <label>
                Due through
                <input
                  type="date"
                  name="until"
                  defaultValue={params.get("until") || ""}
                />
              </label>
              <button>Apply filters</button>
              <Link
                to={url({
                  owner: null,
                  status: null,
                  since: null,
                  until: null,
                })}
              >
                Clear
              </Link>
            </form>
          )}
          {data.rows.length === 0 && (
            <p className="emptyReport">No matching records.</p>
          )}
          {data.rows.map((r, i) => {
            const fields = (
              <div>
                <b>{r.title}</b>
                <p>
                  {r.parent ? "Subtask of K-" + r.parent + " · " : ""}
                  {r.owner ? user(r.owner) + " · " : ""}
                  {r.detail}
                </p>
                {r.stamp && (
                  <small>
                    {office ? "" : "Completed "}
                    {fmt(r.stamp)}
                  </small>
                )}
                {r.due && <small>Due {fmt(r.due)}</small>}
                {r.next && (
                  <small>
                    {metric === "Sending" ? "Lease expires" : "Next attempt"}{" "}
                    {fmt(r.next)}
                  </small>
                )}
              </div>
            );
            return r.id ? (
              <a
                className="reportRow"
                key={r.id}
                data-task-id={r.id}
                href={"/tasks/" + r.id}
              >
                {fields}
                <ArrowUpRight />
              </a>
            ) : (
              <div key={r.token || i} className="reportRow">
                {fields}
                {!!r.history?.length && (
                  <details>
                    <summary>History</summary>
                    {r.history.map((h, j) => (
                      <p key={j}>
                        {fmt(h.at)} · {h.stage} {h.reason}{" "}
                        {h.actor ? "· " + user(h.actor) : ""}
                      </p>
                    ))}
                  </details>
                )}
                {metric === "Failed" && (
                  <button disabled={busy} onClick={() => retry(r.token)}>
                    Retry delivery
                  </button>
                )}
              </div>
            );
          })}
          <nav aria-label="Results">
            {page > 0 && <Link to={url({ page: page - 1 })}>← Previous</Link>}
            {(page + 1) * data.size < data.total && (
              <Link to={url({ page: page + 1 })}>Next →</Link>
            )}
          </nav>
        </>
      )}
    </div>
  );
}

export function ReminderHistory({ api, task, revision, uid }) {
  const [open, setOpen] = useState(false);
  const [page, setPage] = useState(0);
  return (
    <details
      className="reminderHistory"
      onToggle={(e) => setOpen(e.currentTarget.open)}
    >
      <summary>Reminder history</summary>
      {open && <HistoryPage {...{ api, task, revision, uid, page, setPage }} />}
    </details>
  );
}

function HistoryPage({ api, task, revision, uid, page, setPage }) {
  const q = useQuery<any>({
    queryKey: ["task-mail", uid, task, revision, page],
    queryFn: () => api("tasks/" + task + "/reminders?page=" + page),
    retry: false,
    staleTime: 0,
  });
  return q.isError ? (
    <p role="alert">{q.error.message}</p>
  ) : !q.data ? (
    <p role="status">Loading delivery history…</p>
  ) : (
    <>
      {!q.data.rows.length && <small>No reminders yet.</small>}
      {q.data.rows.map((r, i) => (
        <p key={i}>
          {r.kind} · {r.stage}
          <small>
            {r.at
              ? new Date(r.at * 1000).toLocaleString("en-GB", {
                  timeZone: q.data.zone,
                }) +
                " · " +
                q.data.zone
              : "Legacy record"}{" "}
            · {r.attempts} attempts {r.reason}
          </small>
        </p>
      ))}
      {page > 0 && <button onClick={() => setPage(page - 1)}>Previous</button>}
      {q.data.more && <button onClick={() => setPage(page + 1)}>Next</button>}
      <button disabled={q.isFetching} onClick={() => q.refetch()}>
        Refresh history
      </button>
    </>
  );
}
