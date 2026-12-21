import { values, opts } from "./forms";
import Account from "./Account";
import { useState as use, useEffect, useMemo } from "react";
import type { Schema } from "./client";
import { Link, useSearchParams } from "react-router-dom";
import { panels } from "./routes";
function Operations({ api, revision }) {
  const [metrics, set] = use<any>(),
    [failed, error] = use(false);
  useEffect(() => {
    api("operations")
      .then(set)
      .catch(() => error(true));
  }, [revision]);
  if (failed) return <p role="status">Unable to load service status.</p>;
  if (!metrics) return <p>Checking service status…</p>;
  return (
    <div className="featurePanel">
      <h2>Service status</h2>
      <small>
        {metrics.sessions} active sessions ·{" "}
        {metrics.receipts
          ? "Delivery receipts enabled"
          : "Delivery receipts not connected"}
      </small>
      <div
        role="status"
        className={
          metrics.delayed || metrics.mailFailures || metrics.locks ? "late" : ""
        }
      >
        {metrics.delayed} checks delayed over five minutes ·{" "}
        {metrics.mailFailures} email failures and {metrics.locks} sign-in
        lockouts in the last day
      </div>
    </div>
  );
}
function MailSettings({ email, api }) {
  const [status, setStatus] = use<any>(null),
    [message, setMessage] = use(""),
    [sending, setSending] = use(false);
  useEffect(() => {
    api("local/mail")
      .then(setStatus)
      .catch((e) => setMessage(e.message));
  }, []);
  async function submit(e) {
    e.preventDefault();
    const form = e.currentTarget;
    const key = String(values(e).resend || "").trim();
    if (form.elements.resend) form.elements.resend.value = "";
    setSending(true);
    setMessage("");
    try {
      const confirmed = await api("local/mail", key ? { key } : {});
      setStatus({ ...status, ...confirmed });
      setMessage("Resend accepted the test. Check your inbox and spam folder.");
    } catch (err: any) {
      setMessage(err.message);
    } finally {
      setSending(false);
    }
  }
  return (
    <form onSubmit={submit} className="mailSettings" autoComplete="off">
      <h2>Email delivery</h2>
      {status && (
        <>
          <p>
            <b>{status.configured ? "Configured" : "Not configured"}</b> ·{" "}
            {status.sender}
          </p>
          <p>
            Create a domain-scoped{" "}
            <a
              href="https://resend.com/api-keys"
              target="_blank"
              rel="noreferrer"
            >
              sending-only key
            </a>
            . You may be asked to confirm your identity.
          </p>
          {!status.managed && (
            <input
              aria-label="Resend sending key"
              type="password"
              autoComplete="new-password"
              name="resend"
              required={!status.configured}
              placeholder={
                status.configured
                  ? "Replace key or leave blank to retest"
                  : "Resend sending key"
              }
            />
          )}
          <small>
            Send one test to {email}. A new key activates employee registration
            emails and reminders once Resend accepts the test.
          </small>
          <button disabled={sending || (status.managed && !status.configured)}>
            {sending
              ? "Sending…"
              : status.managed
                ? "Send test email"
                : "Send test and save"}
          </button>
        </>
      )}
      {message && <p role="status">{message}</p>}
    </form>
  );
}

export default function WorkspaceSettings({
  s,
  admin,
  me,
  panel,
  act,
  user,
  avatar,
  events,
  busy,
  api,
  config,
}) {
  const [query] = useSearchParams();
  const role = query.get("role");
  const managerId = Number(query.get("manager"));
  const projects =
    panel === "Ownership"
      ? s.oversight.filter((p) => !managerId || p.manager === managerId)
      : [];
  const directory =
    role === "admin"
      ? "Admins"
      : role === "manager"
        ? "Managers"
        : role === "member"
          ? "Employees"
          : role === "suspended"
            ? "Suspended accounts"
            : "People";
  const kind = query.get("kind");
  const registrations =
    panel === "Approvals" && kind !== "membership"
      ? s.users.filter((u) => u.role === "pending")
      : [];
  const changes =
    panel === "Approvals" && kind !== "account"
      ? s.members.filter((m) => m.pending)
      : [];
  const people =
    panel === "Users"
      ? s.users.filter((u) =>
          directory === "People" ? u.role !== "pending" : u.role === role,
        )
      : [];
  const c = s.settings;
  const managersByProject = useMemo(() => {
    if (!admin || panel !== "Ownership") return;
    // Group once, preserving directory order for each project's transfer buttons.
    const projectsByManager = new Map<number, number[]>();
    for (const u of s.users)
      if (u.role === "manager") projectsByManager.set(u.id, []);
    for (const m of s.members)
      if (m.active) projectsByManager.get(m.user)?.push(m.project);
    const managers = new Map<number, Schema["Person"][]>();
    for (const u of s.users) {
      for (const project of projectsByManager.get(u.id) ?? []) {
        if (!managers.has(project)) managers.set(project, []);
        managers.get(project).push(u);
      }
    }
    return managers;
  }, [admin, panel, s.users, s.members]);
  const personRow = (u) => (
    <div className="row" key={u.id}>
      {avatar(u.id)}
      <strong>{u.email}</strong>
      {u.id !== me.id ? (
        <select
          value={u.role}
          aria-label={"Role for " + u.name}
          onChange={(e) => {
            const role = e.target.value,
              managed =
                role === "suspended" &&
                s.oversight.some((x) => x.manager === u.id);
            if (
              managed &&
              !confirm(
                "Suspend this manager and transfer their projects and open work to you?",
              )
            )
              return;
            if (
              (role === "admin" || u.role === "admin") &&
              !confirm("Change administrator access for " + u.name + "?")
            )
              return;
            act("role", {
              user: u.id,
              role,
              action: managed ? "takeover" : "",
            });
          }}
        >
          {u.role === "pending" && <option>pending</option>}
          {opts(["member", "manager", "suspended"])}
          {["member", "manager", "admin"].includes(u.role) && (
            <option value="admin">admin</option>
          )}
        </select>
      ) : (
        u.role
      )}
    </div>
  );
  return (
    <>
      <h2>
        {me.name} · {me.role}
      </h2>
      {!admin && <Account {...{ api, me, config, act, s }} />}
      {admin && (
        <>
          <nav className="settingTabs">
            <Link
              to="/settings"
              aria-current={!panel ? "page" : undefined}
              className={!panel ? "routeLink active" : "routeLink"}
            >
              Account
            </Link>
            {Object.keys(panels).map((k) => (
              <Link
                to={panels[k]}
                key={k}
                className={panel === k ? "routeLink active" : "routeLink"}
                aria-current={panel === k ? "page" : undefined}
              >
                {k}
              </Link>
            ))}
          </nav>
          {!panel && <Account {...{ api, me, config, act, s }} />}
          {panel === "Ownership" && (
            <div className="settingPanel">
              <h2>Project succession</h2>
              {!!managerId && <Link to={panels.Ownership}>All projects →</Link>}
              {!projects.length && <p>No matching projects.</p>}
              {projects.map((x) => (
                <div className="row" key={x.id}>
                  <strong>
                    Project #{x.id} · {user(x.manager)}
                  </strong>
                  {x.manager !== me.id ? (
                    <button
                      onClick={() =>
                        confirm(
                          "Remove the current manager and take temporary ownership?",
                        ) && act("handover", { project: x.id, user: me.id })
                      }
                    >
                      Take ownership
                    </button>
                  ) : (
                    (managersByProject.get(x.id) || []).map((v) => (
                      <button
                        key={v.id}
                        onClick={() =>
                          act("handover", { project: x.id, user: v.id })
                        }
                      >
                        Transfer to {v.name}
                      </button>
                    ))
                  )}
                </div>
              ))}
            </div>
          )}
          {panel === "Approvals" && (
            <div className="settingPanel">
              <h2>
                {kind === "account"
                  ? "Account requests"
                  : kind === "membership"
                    ? "Membership requests"
                    : "Access requests"}{" "}
                · {registrations.length + changes.length}
              </h2>
              {kind && <Link to={panels.Approvals}>View all requests →</Link>}
              {!registrations.length && !changes.length && (
                <p>There are no pending requests.</p>
              )}
              {changes.map((m) => (
                <div className="row" key={m.project + "-" + m.user}>
                  {m.pending} {user(m.user)} · Project #{m.project}
                  {["accept", "reject"].map((action) => (
                    <button
                      key={action}
                      onClick={() =>
                        act("approve", {
                          project: m.project,
                          user: m.user,
                          action,
                        })
                      }
                    >
                      {action}
                    </button>
                  ))}
                </div>
              ))}
              {registrations.map(personRow)}
            </div>
          )}
          {panel === "Users" && (
            <div className="settingPanel">
              <h2>
                {directory} · {people.length}
              </h2>
              {directory !== "People" && (
                <Link to={panels.Users}>View all people →</Link>
              )}
              {!people.length && <p>No {directory.toLowerCase()} to show.</p>}
              {people.map(personRow)}
            </div>
          )}
          {panel === "Email" && (
            <div className="settingPanel">
              {config.workstation ? (
                <MailSettings
                  api={api}
                  email={s.users.find((u) => u.id === me.id)?.email}
                />
              ) : (
                <p>Email delivery is managed in Google Cloud Secret Manager.</p>
              )}
            </div>
          )}
          {panel === "Reminders & AI" && (
            <div className="settingPanel">
              <p>
                {c.used} of {c.limit} monthly requests ·{" "}
                {c.provider || "No provider"} · Provider billing is separate.
              </p>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  act("settings", values(e));
                  (
                    e.currentTarget.elements.namedItem(
                      "key",
                    ) as HTMLInputElement
                  ).value = "";
                }}
              >
                <Link to="/admin/email" className="emailLink">
                  Email delivery →
                </Link>
                <h2>Reminder timing · minutes</h2>
                {Object.entries({
                  before: "Before deadline",
                  repeat: "Repeat every",
                  escalate: "Escalate after",
                  cooldown: "Manual cooldown",
                }).map(([k, label]) => (
                  <label key={k}>
                    {label}
                    <input
                      name={k}
                      type="number"
                      min="1"
                      required
                      defaultValue={c[k]}
                    />
                  </label>
                ))}
                <h2>AI provider · {c.connected ? "Configured" : "Disabled"}</h2>
                <select name="provider" defaultValue={c.provider}>
                  <option value="">Disabled</option>
                  {opts(["OpenAI", "Gemini", "Anthropic", "Compatible"])}
                </select>
                <input
                  placeholder="Model"
                  name="model"
                  defaultValue={c.model}
                />
                <input
                  type="password"
                  name="key"
                  autoComplete="off"
                  placeholder={c.connected ? "Replace key" : "API key"}
                />
                <label>
                  Monthly request limit · {c.used} used
                  <input name="limit" defaultValue={c.limit} type="number" />
                </label>
                <button className="primary">Save settings</button>
              </form>
              {c.connected && (
                <button disabled={busy} onClick={() => act("test-provider")}>
                  Test provider
                </button>
              )}
            </div>
          )}
          {panel === "Audit log" && (
            <div className="settingPanel">
              <Operations api={api} revision={s.revision} />
              <h2>Audit trail</h2>
              {s.events.length ? (
                events(s.events)
              ) : (
                <p>Changes to access and tasks will appear here.</p>
              )}
            </div>
          )}
        </>
      )}
    </>
  );
}
