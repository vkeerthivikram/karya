import Account from "./Account";
import { useState as use, useEffect } from "react";
import { Link } from "react-router-dom";
import { panels } from "./routes";
const values = (e) => Object.fromEntries(new FormData(e.currentTarget));
const val = (e) => e.target.value;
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
  opts,
  events,
  busy,
  api,
  config,
}) {
  const c = s.settings;
  const personRow = (u) => (
    <div className="row" key={u.id}>
      {avatar(u.id)}
      <strong>{u.email}</strong>
      {u.role !== "admin" ? (
        <select
          value={u.role}
          aria-label={"Role for " + u.name}
          onChange={(e) => {
            const role = val(e),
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
            act("role", {
              user: u.id,
              role,
              action: managed ? "takeover" : "",
            });
          }}
        >
          {u.role === "pending" && <option>pending</option>}
          {opts(["member", "manager", "suspended"])}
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
          <div className="settingPanel" hidden={panel !== "Ownership"}>
            <h2>Project succession</h2>
            {!s.oversight.length && <p>No projects have been created.</p>}
            {s.oversight.map((x) => (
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
                  s.users
                    .filter(
                      (v) =>
                        v.role === "manager" &&
                        s.members.some(
                          (m) =>
                            m.project === x.id && m.user === v.id && m.active,
                        ),
                    )
                    .map((v) => (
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
          <div className="settingPanel" hidden={panel !== "Approvals"}>
            <h2>Access requests</h2>
            {!s.members.some((m) => m.pending) &&
              !s.users.some((u) => u.role === "pending") && (
                <p>There are no pending requests.</p>
              )}
            {s.members
              .filter((m) => m.pending)
              .map((m) => (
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
            {s.users.filter((u) => u.role === "pending").map(personRow)}
          </div>
          <div className="settingPanel" hidden={panel !== "Users"}>
            <h2>People</h2>
            {s.users.filter((u) => u.role !== "pending").map(personRow)}
          </div>
          <div className="settingPanel" hidden={panel !== "Email"}>
            {panel === "Email" &&
              (config.workstation ? (
                <MailSettings
                  api={api}
                  email={s.users.find((u) => u.id === me.id)?.email}
                />
              ) : (
                <p>Email delivery is managed in Google Cloud Secret Manager.</p>
              ))}
          </div>
          <div className="settingPanel" hidden={panel !== "Reminders & AI"}>
            <p>
              {c.used} of {c.limit} monthly requests ·{" "}
              {c.provider || "No provider"} · Provider billing is separate.
            </p>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                act("settings", values(e));
                (
                  e.currentTarget.elements.namedItem("key") as HTMLInputElement
                ).value = "";
              }}
            >
              <Link to="/admin/email" className="emailLink">
                Email delivery →
              </Link>
              <h2>Reminder timing · minutes</h2>
              {["before", "repeat", "escalate", "cooldown"].map((k) => (
                <label key={k}>
                  {
                    {
                      before: "Before deadline",
                      repeat: "Repeat every",
                      escalate: "Escalate after",
                      cooldown: "Manual cooldown",
                    }[k]
                  }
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
              <input placeholder="Model" name="model" defaultValue={c.model} />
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
          <div className="settingPanel" hidden={panel !== "Audit log"}>
            {panel === "Audit log" && (
              <Operations api={api} revision={s.revision} />
            )}
            <h2>Audit trail</h2>
            {s.events.length ? (
              events(s.events)
            ) : (
              <p>Changes to access and tasks will appear here.</p>
            )}
          </div>
        </>
      )}
    </>
  );
}
