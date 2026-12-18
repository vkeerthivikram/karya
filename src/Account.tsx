import { useState, useEffect } from "react";
export default function Account({ api, me, config, act, s }) {
  const [sessions, setSessions] = useState<any[]>([]),
    [codes, setCodes] = useState<string[]>([]),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const load = () =>
    api("sessions")
      .then(setSessions)
      .catch((e) => setError(e.message));
  useEffect(() => {
    load();
  }, []);
  async function secure(path) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const result = await api(path, {});
      if (result.codes) setCodes(result.codes);
      await load();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="personalSettings">
      <form
        className="featurePanel"
        onSubmit={(e) => {
          e.preventDefault();
          act("profile", Object.fromEntries(new FormData(e.currentTarget)));
        }}
      >
        <h2>Personal preferences</h2>
        <label>
          Display name
          <input required name="title" maxLength={80} defaultValue={me.name} />
        </label>
        <label>
          Open task capacity
          <input
            name="limit"
            min={1}
            max={100}
            type="number"
            required
            defaultValue={s.preferences.capacity || 5}
          />
        </label>
        <label>
          Inbox notifications
          <select name="action" defaultValue={s.preferences.notify || "all"}>
            <option value="all">All assigned activity</option>
            <option value="mentions">Mentions only</option>
            <option value="none">Mute inbox</option>
          </select>
        </label>
        <small>Deadline emails still follow project policy.</small>
        <button className="primary">Save preferences</button>
      </form>
      <div className="featurePanel">
        <h2>Signed-in sessions</h2>
        {sessions.map((x) => (
          <div className="row" key={x.id}>
            <strong>{x.current ? "This session" : "Other session"}</strong>
            <small>
              Signed in {new Date(x.authenticated * 1000).toLocaleString()}
            </small>
            {!x.current && (
              <button
                disabled={busy}
                onClick={() => secure("sessions/revoke/" + x.id)}
              >
                Sign out device
              </button>
            )}
          </div>
        ))}
        {sessions.length > 1 && (
          <button
            disabled={busy}
            onClick={() => secure("sessions/revoke/others")}
          >
            Sign out other sessions
          </button>
        )}
        {config.workstation && (
          <>
            <h2>Authenticator recovery</h2>
            <p>
              Keep these one-time codes in your password manager. Use one with
              your password to replace a lost authenticator, or with your
              authenticator to reset your password.
            </p>
            {codes.length ? (
              <>
                <pre>{codes.join("\n")}</pre>
                <button onClick={() => setCodes([])}>
                  I’ve saved my codes
                </button>
              </>
            ) : (
              <button
                disabled={busy}
                onClick={() =>
                  confirm("Replace all previous recovery codes?") &&
                  secure("local/recovery-codes")
                }
              >
                Generate recovery codes
              </button>
            )}
          </>
        )}
        {error && <p role="alert">{error}</p>}
      </div>
    </div>
  );
}
