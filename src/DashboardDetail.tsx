import { Link } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import {
  dashboardLink,
  metricRows,
  metricTitles,
  type Metric,
} from "./dashboard";
import { priorities } from "./forms";

export function DashboardDetail({
  metric,
  params,
  s,
  tasks,
  asOf,
  list,
  events,
  filter,
  loadingList,
  syncError,
  user,
}) {
  const person = Number(params.get("person"));
  const group = Number(params.get("group"));
  const completed = params.get("completed");
  const activity = metric === "completions";
  const ready = !loadingList && !syncError;
  const rows =
    ready && !activity
      ? metricRows(tasks, metric, s.me.id, asOf)
          .filter(
            (t) =>
              (!person || t.owner === person) &&
              (!group || t.project === group),
          )
          .sort((a, b) => a.due - b.due || a.id - b.id)
      : [];
  const history = activity
    ? s.events.filter(
        (e) =>
          e.action === "status Done" &&
          (!completed || new Date(e.at * 1000).toDateString() === completed),
      )
    : [];
  const priority = params.get("breakdown");
  const matches = priorities.includes(priority)
    ? rows.filter((t) => t.priority === priority)
    : rows;
  const title = metricTitles[metric as Metric];
  return (
    <section className="dashboardDetail">
      <Link className="returnDashboard" to={dashboardLink(params)}>
        <ArrowLeft /> Dashboard
      </Link>
      <h1 tabIndex={-1} autoFocus>
        {title}
        {person ? " · " + user(person) : ""}
        {group
          ? " · " + (s.projects.find((p) => p.id === group)?.name ?? "Project")
          : ""}
        {ready && " · " + (activity ? history.length : matches.length)}
      </h1>
      {activity ? (
        <p>{completed} · Recorded status changes in recent activity</p>
      ) : (
        <>
          {["day", "q", "priority", "owner", "due"].some((k) =>
            params.get(k),
          ) && (
            <p>
              {[
                params.get("day"),
                params.get("q") && "Search “" + params.get("q") + "”",
                params.get("priority") && params.get("priority") + " priority",
                params.get("owner") && user(params.get("owner")),
                params.get("due"),
              ]
                .filter(Boolean)
                .join(" · ")}
            </p>
          )}
          {metric === "risk" && (
            <p>
              Overdue, due within 24 hours or waiting on an unfinished task.
            </p>
          )}
          {metric.endsWith("underway") && (
            <p>Includes custom stages between To do and Done.</p>
          )}
        </>
      )}
      {!ready ? (
        <p role="status">
          {syncError ? "Refresh workspace to retry." : "Loading details…"}
        </p>
      ) : activity ? (
        events(history) || <p>No completions recorded for this day.</p>
      ) : (
        <>
          <div
            className="prioritySummary"
            role="group"
            aria-label="Filter by priority"
          >
            {["", ...priorities].map((key) => {
              const count = key
                ? rows.filter((t) => t.priority === key).length
                : rows.length;
              return (
                <button
                  key={key}
                  aria-pressed={(priority || "") === key}
                  onClick={() => filter({ breakdown: key })}
                >
                  {key || "All priorities"} <b>{count}</b>
                </button>
              );
            })}
          </div>
          {list(matches, "No matching tasks.")}
        </>
      )}
    </section>
  );
}
