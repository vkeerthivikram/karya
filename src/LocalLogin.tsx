import { useLocation, useNavigate } from "react-router-dom";
import { useState, useEffect } from "react";
import { AuthShell, Field, Factor, Submit } from "./AuthShell";
export function LocalLogin({ ready, confirming = false }) {
  const location = useLocation(),
    navigate = useNavigate();
  const register = !confirming && location.pathname === "/register";
  const [isAdminSetup, markSetup] = useState(false),
    [stage, setStage] = useState("loading"),
    [challenge, setChallenge] = useState(""),
    [secret, setSecret] = useState(""),
    [email, setEmail] = useState(""),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/local/setup", {
      signal: controller.signal,
      headers: { "X-Karya": "1" },
    })
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then((r) =>
        setStage(r.needed ? "setup" : register ? "register" : "login"),
      )
      .catch(() => {
        if (!controller.signal.aborted)
          setError("Workspace unavailable. Reload to retry.");
      });
    return () => controller.abort();
  }, [register]);
  const setup = stage === "setup",
    join = stage === "register",
    login = stage === "login",
    factor = stage === "totp" || stage === "replace",
    verify = stage === "verify",
    reset = stage === "reset",
    creating = setup || join;
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const form = e.currentTarget;
    try {
      const data = Object.fromEntries(new FormData(form));
      if ((creating || reset) && data.password !== data.confirm)
        throw Error("Passwords do not match.");
      delete data.confirm;
      if (reset) data.reset = "true";
      const op = e.nativeEvent.submitter?.value || (creating ? stage : "login");
      const r = await fetch("/api/local/" + op, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Karya": "1",
          ...(confirming ? { "X-Karya-Reauth": "1" } : {}),
        },
        body: JSON.stringify(data),
      });
      const out = await r.json();
      if (!r.ok) throw Error(out.detail || "Please try again");
      if (out.signedIn) {
        await ready();
        return;
      }
      setEmail(String(data.email));
      if (setup) markSetup(true);
      setChallenge(out.challenge || "");
      setStage(out.stage);
      setSecret(out.secret || "");
      if (form.elements.code) form.elements.code.value = "";
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  if (stage === "loading" && !error)
    return (
      <AuthShell title="" hint="">
        <span role="status" className="sr-only">
          Opening Karya
        </span>
      </AuthShell>
    );
  return (
    <AuthShell
      step={setup ? 1 : factor && secret && isAdminSetup ? 2 : 0}
      title={
        reset
          ? "Reset password"
          : setup
            ? "Set up Karya"
            : join
              ? "Request access"
              : login
                ? confirming
                  ? "Confirm your identity"
                  : "Welcome back"
                : verify
                  ? "Verify your email"
                  : factor
                    ? "Authenticator"
                    : stage === "recover"
                      ? "Recover access"
                      : "Opening Karya"
      }
      hint={
        setup
          ? "Create the administrator account for this workspace."
          : join
            ? "Your administrator will review your request."
            : login
              ? confirming
                ? "Sign in with the same account to finish your admin action."
                : "Sign in to your workspace."
              : verify
                ? "Enter the verification code sent to your email."
                : factor
                  ? secret
                    ? "Scan this QR code with your authenticator, then enter the six-digit code."
                    : "Enter the six-digit code from your authenticator."
                  : ""
      }
    >
      <form onSubmit={submit}>
        <div
          className="entryFields"
          hidden={!creating && !login && stage !== "recover" && !reset}
        >
          <Field name="email" label="Work email" locked={verify || factor} />
          <div className="passwordGroup">
            <Field
              name="password"
              label={reset ? "New password" : "Password"}
              password
              newPassword={creating || reset}
              locked={verify || factor}
            />
            {login && !confirming && (
              <button
                type="button"
                className="link passwordHelp"
                onClick={() => setStage("reset")}
              >
                Forgot password?
              </button>
            )}
          </div>
          {creating && <small>Use at least 12 characters.</small>}
          {(creating || reset) && (
            <>
              <Field
                name="confirm"
                label="Confirm password"
                password
                newPassword
              />
            </>
          )}
        </div>
        {(reset || stage === "recover" || stage === "replace") && (
          <label className="authField" hidden={stage === "replace"}>
            Single-use recovery code
            <input name="recovery" required autoComplete="off" />
          </label>
        )}
        {challenge && (
          <input type="hidden" name="challenge" value={challenge} />
        )}
        {secret && <Factor secret={secret} email={email} />}
        {(reset || verify || factor) && (
          <label className="authField">
            {verify ? "Email verification code" : "Authenticator code"}
            <input
              autoComplete="one-time-code"
              name="code"
              inputMode={factor ? "numeric" : "text"}
              autoFocus
            />
          </label>
        )}
        {error && <p role="alert">{error}</p>}
        {stage !== "loading" && (
          <Submit op={creating ? stage : "login"} busy={busy}>
            {setup
              ? "Create admin account"
              : join
                ? "Request access"
                : login
                  ? "Sign in"
                  : "Verify"}
          </Submit>
        )}
        {!confirming && (login || join) && (
          <div className="registerLine">
            {login && "New to Karya?"}
            <button
              type="button"
              className="link"
              onClick={() => {
                navigate(login ? "/register" : "/login", {
                  state: location.state,
                });
                setError("");
              }}
            >
              {login ? "Register" : "Back to sign in"}
            </button>
          </div>
        )}
        {login && !confirming && (
          <button
            type="button"
            className="link"
            onClick={() => setStage("recover")}
          >
            Lost your authenticator?
          </button>
        )}
        {verify && (
          <button value="resend" className="link" disabled={busy}>
            Resend code
          </button>
        )}
        {(reset || verify || factor || stage === "recover") && (
          <button
            className="link"
            type="button"
            onClick={() => {
              setStage("login");
              setChallenge("");
              setError("");
              setSecret("");
            }}
          >
            Start over
          </button>
        )}
      </form>
    </AuthShell>
  );
}
